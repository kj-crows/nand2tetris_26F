'''
N2T VM Translator, Project 7, CodeWriter class
stough F26

Example processes in a comment at the bottom. Some of these
ops are going to lead to a lot of assembly instructions.

Notes:
    - Following the API specified in N2T Ch 7
'''

import os
from vm_parser import (CommandType,
                        arithmetic_all,
                        arithmetic_comp,
                        arithmetic_binary,
                        arithmetic_unary)

# Push the value in D onto the stack:
#   *SP = D ; SP = SP + 1
standard_pushd = '@SP\nA=M\nM=D\n@SP\nM=M+1\n'

# Pop the top of the stack into D:
#   SP = SP - 1 ; D = *SP
# "AM=M-1" decrements SP in memory AND puts the new SP in A, so the next
# line "D=M" reads the popped value.
standard_popd = '@SP\nAM=M-1\nD=M\n'

# Segments whose address is "base pointer + index" (we must add at runtime
# because the base pointer's value changes as the program runs).
indirect_segments = {
    'local': 'LCL',
    'argument': 'ARG',
    'this': 'THIS',
    'that': 'THAT'
}

# Segments that sit at a FIXED place in RAM: temp is RAM[5..12], pointer is
# RAM[3..4] (that is, THIS and THAT themselves). Address = base + index.
direct_segments = {
    'temp': 5,
    'pointer': 3
}

# The one line of assembly that does each binary op. At that point
# (after gettwo) D holds y and M holds x.
# Note sub is x - y, so it must be M-D (not D-M).
binary_ops = {
    'add': 'M=D+M',
    'sub': 'M=M-D',
    'and': 'M=D&M',
    'or':  'M=D|M'
}

# Unary ops act directly on the top-of-stack cell M.
unary_ops = {
    'neg': 'M=-M',   # arithmetic negation
    'not': 'M=!M'    # bitwise not
}

# Which jump instruction implements each comparison (applied to D = x - y).
comp_jumps = {
    'eq': 'JEQ',     # x - y == 0
    'gt': 'JGT',     # x - y >  0
    'lt': 'JLT'      # x - y <  0
}


class CodeWriter(object):

    def __init__(self, outfile=None):
        if outfile is None:
            outfile = './Garbage.asm'
            print(f'CodeWriter: default outfile {outfile}.')
        self._outfile = outfile
        # Open with 'w' once to create/empty the file. Every later write
        # opens with 'a' (append) so output accumulates.
        with open(self._outfile, 'w') as f:
            f.write(f'// CodeWriter Hack assembly output file {outfile}\n\n')
        # Assembly labels must be unique in the whole program. Each eq/gt/lt
        # needs its own jump labels, so we number them with these counters.
        self.comp_counts = {
            'lt': 0,
            'eq': 0,
            'gt': 0
        }
        self.static_count = 0
        # 'push static 3' in file Foo.vm must become the variable Foo.3,
        # so we remember the file name (without extension).
        self.static_name = self.extract_static_name(self._outfile)

    def _write(self, s: str):
        '''Small helper: append a string of assembly to the output file.'''
        with open(self._outfile, 'a') as f:
            f.write(s)

    def writeArithmetic(self, command: str):
        '''
        Write asm for an arithmetic/logic command. Every one of these takes
        its operands from the stack and leaves the result on the stack.
        '''
        assert command in arithmetic_all, \
            f'CodeWriter writeArithmetic: unknown command {command}'

        if command in arithmetic_binary:
            # add/sub/and/or: take y (top) and x (below it), push x op y.
            # gettwo() sets up D=y, M=x, so one line does the op and writes
            # the result over x, which becomes the new top of stack.
            self._write(self.gettwo() + binary_ops[command] + '\n')

        elif command in arithmetic_unary:
            # neg/not: operate in place on the top of stack.
            self._write(self.getone() + unary_ops[command] + '\n')

        else:
            # eq/gt/lt (comparisons). The result must be a boolean:
            # true = -1 (all bits 1), false = 0.
            # Strategy: compute D = x - y, then jump on D's sign.
            n = self.comp_counts[command]
            self.comp_counts[command] += 1
            # e.g. EQ_TRUE_0, EQ_END_0, EQ_TRUE_1, ... (unique per use)
            true_lbl = f'{command.upper()}_TRUE_{n}'
            end_lbl = f'{command.upper()}_END_{n}'

            s = self.gettwo()                 # D = y, M = x, SP just past x
            s += 'D=M-D\n'                    # D = x - y
            s += f'@{true_lbl}\n'             # load jump target into A
            s += f'D;{comp_jumps[command]}\n' # if the condition holds, jump
            # --- fall through = condition FALSE ---
            s += '@SP\nA=M-1\nM=0\n'          # top of stack = 0 (false)
            s += f'@{end_lbl}\n0;JMP\n'       # skip over the "true" code
            # --- jump landed here = condition TRUE ---
            s += f'({true_lbl})\n'
            s += '@SP\nA=M-1\nM=-1\n'         # top of stack = -1 (true)
            s += f'({end_lbl})\n'             # both paths rejoin here
            self._write(s)

    def writePushPop(self, command: CommandType, segment: str, index: int):
        '''
        Write asm for 'push segment index' or 'pop segment index'.
        Different segments need different address computations.
        '''
        assert command in [CommandType.C_PUSH, CommandType.C_POP], \
            f'CodeWriter writePushPop: unknown command {command}'
        is_push = command == CommandType.C_PUSH

        if segment == 'constant':
            # 'push constant 7': there is no memory behind it. Just put
            # the number in D and push. (Popping a constant is meaningless.)
            assert is_push, 'CodeWriter: cannot pop to constant'
            self._write(f'@{index}\nD=A\n' + standard_pushd)

        elif segment in indirect_segments:
            base = indirect_segments[segment]  # e.g. 'LCL'
            if is_push:
                # push local 3:  D = RAM[RAM[LCL] + 3] ; push D
                #   @3 ; D=A        D = index
                #   @LCL ; A=D+M    A = index + RAM[LCL]  (the target address)
                #   D=M             D = value at that address
                self._write(f'@{index}\nD=A\n@{base}\nA=D+M\nD=M\n'
                            + standard_pushd)
            else:
                # pop local 3: we can't hold the target address AND the
                # popped value in D at once, so park the address in R13.
                #   @3 ; D=A ; @LCL ; D=D+M ; @R13 ; M=D   R13 = LCL + 3
                #   (pop into D)
                #   @R13 ; A=M ; M=D                       RAM[R13] = value
                self._write(f'@{index}\nD=A\n@{base}\nD=D+M\n@R13\nM=D\n'
                            + standard_popd
                            + '@R13\nA=M\nM=D\n')

        elif segment in direct_segments:
            # temp and pointer: the address is known now, at translation
            # time, so we just do the arithmetic in Python.
            addr = direct_segments[segment] + index
            if segment == 'pointer':
                assert index in (0, 1), 'CodeWriter: pointer index must be 0 or 1'
            if segment == 'temp':
                assert 0 <= index <= 7, 'CodeWriter: temp index must be 0-7'
            if is_push:
                # D = RAM[addr] ; push D
                self._write(f'@{addr}\nD=M\n' + standard_pushd)
            else:
                # pop into D ; RAM[addr] = D
                self._write(standard_popd + f'@{addr}\nM=D\n')

        elif segment == 'static':
            self.staticPushPop(command, index)

        else:
            raise ValueError(f'CodeWriter: unknown segment {segment}')

    def staticPushPop(self, command, index):
        '''
        'push static i' becomes a named variable like Foo.i. When the
        assembler sees '@Foo.i' for the first time, it assigns it a free RAM
        address starting at 16, so we never pick addresses ourselves.
        '''
        varname = f'{self.static_name}.{index}'
        if command == CommandType.C_PUSH:
            self._write(f'@{varname}\nD=M\n' + standard_pushd)
        else:
            self._write(standard_popd + f'@{varname}\nM=D\n')

    def gettwo(self):
        '''
        Returns asm for the first step of every binary op.

        Before:   [... x y]   SP -> just past y
        Code:
            @SP ; AM=M-1   SP now points AT y; A also = that address
            D=M            D = y
            A=A-1          A now points at x
        After:    D = y, M = x (the cell at A), and SP points just past x.

        So writing a result into M overwrites x and the stack is already the
        right height, with no need to touch SP again.
        '''
        return '@SP\nAM=M-1\nD=M\nA=A-1\n'

    def getone(self):
        '''
        Returns asm that points A at the top element, so M = x. SP is
        unchanged because unary ops replace the top in place.
        '''
        return '@SP\nA=M-1\n'

    def extract_static_name(self, filename):
        # 'dir/Foo.asm' -> 'Foo'
        base, file = os.path.split(filename)
        name, ext = os.path.splitext(file)
        return name

    def close(self):
        # A Hack program should end in an infinite loop; otherwise the CPU
        # would keep executing whatever garbage follows our code.
        with open(self._outfile, 'a') as f:
            f.write('(END)\n@END\n0;JMP\n')

    def writeComment(self, comment):
        # Writes a comment into the .asm (the assembler ignores it); used
        # to show the original VM line above its translation.
        with open(self._outfile, 'a') as f:
            f.write(f'\n//{comment}\n')
