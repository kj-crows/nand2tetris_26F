'''
N2T VM Translator, Project 8, CodeWriter class
stough F26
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
standard_popd = '@SP\nAM=M-1\nD=M\n'

# Segments whose address is "base pointer + index".
indirect_segments = {
    'local': 'LCL',
    'argument': 'ARG',
    'this': 'THIS',
    'that': 'THAT'
}

# Segments at a FIXED place in RAM.
direct_segments = {
    'temp': 5,
    'pointer': 3
}

# At that point (after gettwo) D holds y and M holds x.
binary_ops = {
    'add': 'M=D+M',
    'sub': 'M=M-D',
    'and': 'M=D&M',
    'or':  'M=D|M'
}

unary_ops = {
    'neg': 'M=-M',
    'not': 'M=!M'
}

comp_jumps = {
    'eq': 'JEQ',
    'gt': 'JGT',
    'lt': 'JLT'
}

# (Project 8): the four pointers that make up a function's "frame".
# The caller saves them on the stack in this order when it calls, and the
# callee restores them (in REVERSE order) when it returns.
frame_regs = ('LCL', 'ARG', 'THIS', 'THAT')


class CodeWriter(object):

    def __init__(self, outfile=None):
        if outfile is None:
            outfile = './Garbage.asm'
            print(f'CodeWriter: default outfile {outfile}.')
        self._outfile = outfile
        with open(self._outfile, 'w') as f:
            f.write(f'// CodeWriter Hack assembly output file {outfile}\n\n')
        # Labels must be unique in the whole program. These counters are
        # shared across ALL .vm files being translated into this output.
        self.comp_counts = {
            'lt': 0,
            'eq': 0,
            'gt': 0
        }
        # counts calls so every 'call' gets its own return label
        # (e.g. Foo.bar$ret.0, Foo.bar$ret.1, ...). Two calls to the same
        # function must return to DIFFERENT places.
        self.call_count = 0
        self.static_count = 0
        # Name used for static variables; updated by setFileName().
        self.static_name = self.extract_static_name(self._outfile)
        # NEW: name of the function we are currently inside. Used to scope
        # labels. Empty string means "not inside any function yet".
        self.cur_function = ''

    def _write(self, s: str):
        '''Small helper: append a string of assembly to the output file.'''
        with open(self._outfile, 'a') as f:
            f.write(s)

    # Project 8: file name / bootstrap
    def setFileName(self, vmfile: str):
        '''
        Call this when starting to translate a new .vm file.
        '''
        self.static_name = self.extract_static_name(vmfile)

    def writeInit(self):
        '''
        Bootstrap code, placed at the very start of the .asm file.
        The Hack computer begins executing at address 0, so this is the
        first thing that runs:
            SP = 256        (the stack starts at RAM[256])
            call Sys.init   (Sys.init then calls Main.main and loops forever)
        '''
        # @256 ; D=A ; @SP ; M=D     =>   RAM[SP] = 256
        self._write('// bootstrap\n@256\nD=A\n@SP\nM=D\n')
        # A normal call with 0 arguments. We reuse writeCall so the frame
        # layout is identical to every other call.
        self.writeCall('Sys.init', 0)

    
    # Project 8: branching
    def _scoped(self, label: str) -> str:
        '''
        Labels in VM code are local to the function that contains them:
        two functions may both use a label called LOOP. In assembly all
        labels are global, so we make them unique by prefixing the function
        '''
        if self.cur_function:
            return f'{self.cur_function}${label}'
        return label   # label used outside any function: leave unchanged

    def writeLabel(self, label: str):
        '''
        'label X'  ->  just an assembly label declaration (X).
        Generates no instructions; it only marks a spot to jump to.
        '''
        self._write(f'({self._scoped(label)})\n')

    def writeGoto(self, label: str):
        '''
        'goto X' -> unconditional jump.
            @Func$X     load the address of the label into A
            0;JMP       jump to A (the 0 is a dummy value, JMP ignores it)
        '''
        self._write(f'@{self._scoped(label)}\n0;JMP\n')

    def writeIf(self, label: str):
        '''
        'if-goto X' -> pop the top of the stack; if it is NOT zero,
        jump to X. Otherwise fall through to the next command.

        VM booleans are -1 (true) and 0 (false), so "not zero" means "true".
        Note the pop happens EITHER WAY (the condition is consumed).
            @SP ; AM=M-1 ; D=M     pop into D (standard_popd)
            @Func$X                load label address into A
            D;JNE                  jump if D != 0
        '''
        self._write(standard_popd + f'@{self._scoped(label)}\nD;JNE\n')

    # Project 8: functions
    def writeFunction(self, name: str, nvars: int):
        '''
        'function Foo.bar 2' marks the start of a function that has
        nvars local variables.

        1. Declare the label (Foo.bar) so callers can jump here.
        2. Locals must start at 0, so push 0 nvars times. After the
           caller set LCL = SP, these pushes create the local segment:
               LCL -> [0][0]...   SP -> just past the last local
        3. Remember the function name so labels inside get scoped to it.
        '''
        self.cur_function = name
        s = f'({name})\n'
        if nvars > 0:
            # Same result as 'push constant 0' nvars times, but D=0 is set
            # only once and then reused by each push.
            s += '@0\nD=A\n' + standard_pushd * nvars
        self._write(s)

    def writeCall(self, name: str, nargs: int):
        '''
        Caller's side of 'call Foo.bar nargs'.

        Before: the nargs arguments are already on the stack:
            [... arg0 arg1 ... argN-1]   SP -> just past last arg
        We then build the "frame" on top of them:
            [... args | retAddr LCL ARG THIS THAT]   SP -> here
        and set ARG to point at arg0, LCL to point at the new SP
        (the callee's locals will be built starting there), then jump.
        '''
        # Unique label for "the instruction after this call".
        ret = f'{name}$ret.{self.call_count}'
        self.call_count += 1

        # push return-address.  '@label ; D=A' puts the label's ADDRESS
        # (not the value stored there) into D.
        s = f'@{ret}\nD=A\n' + standard_pushd

        # push LCL, ARG, THIS, THAT: save the CALLER's pointers.
        # Here we want the VALUE stored in each register, hence D=M.
        for reg in frame_regs:
            s += f'@{reg}\nD=M\n' + standard_pushd

        # ARG = SP - 5 - nargs
        #   5 = the five words we just pushed (retAddr + 4 pointers)
        #   so SP-5-nargs is where arg0 sits.
        # We fold "5 + nargs" into one constant at translation time.
        s += f'@SP\nD=M\n@{5 + nargs}\nD=D-A\n@ARG\nM=D\n'

        # LCL = SP  (callee's locals begin right here)
        s += '@SP\nD=M\n@LCL\nM=D\n'

        # goto the function
        s += f'@{name}\n0;JMP\n'

        # (return-address): execution resumes here after the callee returns.
        s += f'({ret})\n'
        self._write(s)

    def writeReturn(self):
        '''
        Callee's side: 'return'. Undo everything call/function built.

        Stack layout at the moment of return:
            ARG-> [arg0 ... ][retAddr][LCL][ARG][THIS][THAT][locals...][...]
                                ^                            ^
                           FRAME-5                        FRAME-1 = LCL-1
            LCL ->  start of locals, which is FRAME (we call it FRAME)

        Steps (R13 = FRAME, R14 = RET; they are scratch registers):
            FRAME = LCL
            RET   = *(FRAME - 5)        return address
            *ARG  = pop()               return value replaces arg0
            SP    = ARG + 1             caller's stack is just past it
            THAT  = *(FRAME - 1)
            THIS  = *(FRAME - 2)
            ARG   = *(FRAME - 3)
            LCL   = *(FRAME - 4)        restore caller's pointers
            goto RET

        IMPORTANT: RET must be read BEFORE '*ARG = pop()'. If the function
        had 0 arguments, ARG points at the very cell where the return
        address is stored, so writing the return value there would destroy
        it.
        '''
        # FRAME = LCL   (R13)
        s = '@LCL\nD=M\n@R13\nM=D\n'

        # RET = *(FRAME - 5)   (R14).  D still holds FRAME from above.
        #   @5 ; A=D-A  -> A = FRAME - 5     D=M -> D = RAM[FRAME-5]
        s += '@5\nA=D-A\nD=M\n@R14\nM=D\n'

        # *ARG = pop():  pop the return value into D, store at RAM[ARG]
        s += standard_popd + '@ARG\nA=M\nM=D\n'

        # SP = ARG + 1
        s += '@ARG\nD=M+1\n@SP\nM=D\n'

        # Restore THAT, THIS, ARG, LCL (reverse of the order they were
        # pushed). Each step does:  FRAME = FRAME - 1 ; reg = *FRAME
        #   @R13 ; AM=M-1   decrement R13 in memory AND point A at it
        #   D=M             read the saved value
        #   @reg ; M=D      store it into the register
        for reg in reversed(frame_regs):
            s += f'@R13\nAM=M-1\nD=M\n@{reg}\nM=D\n'

        # goto RET: jump to the address saved in R14
        s += '@R14\nA=M\n0;JMP\n'
        self._write(s)

    # Project 7 code
    def writeArithmetic(self, command: str):
        '''
        Write asm for an arithmetic/logic command. Every one of these takes
        its operands from the stack and leaves the result on the stack.
        '''
        assert command in arithmetic_all, \
            f'CodeWriter writeArithmetic: unknown command {command}'

        if command in arithmetic_binary:
            self._write(self.gettwo() + binary_ops[command] + '\n')

        elif command in arithmetic_unary:
            self._write(self.getone() + unary_ops[command] + '\n')

        else:
            # eq/gt/lt: true = -1, false = 0.
            n = self.comp_counts[command]
            self.comp_counts[command] += 1
            true_lbl = f'{command.upper()}_TRUE_{n}'
            end_lbl = f'{command.upper()}_END_{n}'

            s = self.gettwo()                 # D = y, M = x, SP just past x
            s += 'D=M-D\n'                    # D = x - y
            s += f'@{true_lbl}\n'
            s += f'D;{comp_jumps[command]}\n'
            s += '@SP\nA=M-1\nM=0\n'          # false
            s += f'@{end_lbl}\n0;JMP\n'
            s += f'({true_lbl})\n'
            s += '@SP\nA=M-1\nM=-1\n'         # true
            s += f'({end_lbl})\n'
            self._write(s)

    def writePushPop(self, command: CommandType, segment: str, index: int):
        '''
        Write asm for 'push segment index' or 'pop segment index'.
        '''
        assert command in [CommandType.C_PUSH, CommandType.C_POP], \
            f'CodeWriter writePushPop: unknown command {command}'
        is_push = command == CommandType.C_PUSH

        if segment == 'constant':
            assert is_push, 'CodeWriter: cannot pop to constant'
            self._write(f'@{index}\nD=A\n' + standard_pushd)

        elif segment in indirect_segments:
            base = indirect_segments[segment]
            if is_push:
                self._write(f'@{index}\nD=A\n@{base}\nA=D+M\nD=M\n'
                            + standard_pushd)
            else:
                self._write(f'@{index}\nD=A\n@{base}\nD=D+M\n@R13\nM=D\n'
                            + standard_popd
                            + '@R13\nA=M\nM=D\n')

        elif segment in direct_segments:
            addr = direct_segments[segment] + index
            if segment == 'pointer':
                assert index in (0, 1), 'CodeWriter: pointer index must be 0 or 1'
            if segment == 'temp':
                assert 0 <= index <= 7, 'CodeWriter: temp index must be 0-7'
            if is_push:
                self._write(f'@{addr}\nD=M\n' + standard_pushd)
            else:
                self._write(standard_popd + f'@{addr}\nM=D\n')

        elif segment == 'static':
            self.staticPushPop(command, index)

        else:
            raise ValueError(f'CodeWriter: unknown segment {segment}')

    def staticPushPop(self, command, index):
        '''
        'push static i' becomes a named variable like Foo.i, which the
        assembler places at the next free RAM address starting at 16.
        '''
        varname = f'{self.static_name}.{index}'
        if command == CommandType.C_PUSH:
            self._write(f'@{varname}\nD=M\n' + standard_pushd)
        else:
            self._write(standard_popd + f'@{varname}\nM=D\n')

    def gettwo(self):
        '''
        Before:   [... x y]   SP -> just past y
        After:    D = y, M = x (the cell at A), and SP points just past x.
        '''
        return '@SP\nAM=M-1\nD=M\nA=A-1\n'

    def getone(self):
        '''Points A at the top element, so M = x. SP is unchanged.'''
        return '@SP\nA=M-1\n'

    def extract_static_name(self, filename):
        # 'dir/Foo.asm' or 'dir/Foo.vm' -> 'Foo'
        base, file = os.path.split(filename)
        name, ext = os.path.splitext(file)
        return name

    def close(self):
        # End in an infinite loop so the CPU doesn't run off into garbage.
        with open(self._outfile, 'a') as f:
            f.write('(END)\n@END\n0;JMP\n')

    def writeComment(self, comment):
        with open(self._outfile, 'a') as f:
            f.write(f'\n//{comment}\n')
