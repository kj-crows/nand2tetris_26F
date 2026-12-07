'''
N2T VM Translator, Project 8, Parser
stough F26

'''
from enum import Enum

class CommandType(Enum):
    C_ARITMETIC = 0
    C_PUSH      = 1
    C_POP       = 2
    C_LABEL     = 3
    C_GOTO      = 4
    C_IF        = 5
    C_FUNCTION  = 6
    C_RETURN    = 7
    C_CALL      = 8
    C_NONE      = 9   # "no current command yet" (before the first advance)

# Lists used to classify a command by its first word.
arithmetic_all = [ 'add', 'sub', 'neg', 'eq', 'gt', 'lt', 'and', 'or', 'not' ]
arithmetic_comp = [ 'eq', 'gt', 'lt' ]
arithmetic_unary = [ 'neg', 'not' ]
arithmetic_binary = [ 'add', 'sub', 'and', 'or' ]

# Project 8: the three branching commands. Each takes exactly one
# argument (a label name), so they can share one branch in _interpretLine.
# The dictionary maps the command's first word to its CommandType.
branching = {
    'label':   CommandType.C_LABEL,
    'goto':    CommandType.C_GOTO,
    'if-goto': CommandType.C_IF
}

class Parser(object):
    def __init__(self, inputfile):
        self._inputfile = inputfile
        self._lines = []              # cleaned lines (no comments/blanks)
        self._preprocessFile()        # fills self._lines
        self._cur = -1                # index of current line; -1 = none yet
        self._ctype = CommandType.C_NONE
        self._carg1 = None
        self._carg2 = None

    def hasMoreLines(self):
        # True if there is a line after the current one.
        return self._cur + 1 < len(self._lines)

    def advance(self) -> None:
        # Move to the next line and parse it into type/arg1/arg2.
        if self.hasMoreLines():
            self._cur += 1
            self._interpretLine()

    def curLine(self):
        # The raw text of the current command (used for debug comments).
        assert self._cur >= 0, 'Parser error curLine: no current line.\n'
        return self._lines[self._cur]

    def commandType(self):
        assert self._ctype != CommandType.C_NONE, \
            f'Parser Error: no current line at #{self._cur}.\n'
        return self._ctype

    def arg1(self):
        # 'return' has no arguments at all, so asking is a bug.
        assert self._ctype != CommandType.C_RETURN, \
            f'Parser Error: no arg1 for {self._lines[self._cur]}.\n'
        return self._carg1

    def arg2(self):
        # Only these four command types have a second argument.
        assert self._ctype in [CommandType.C_PUSH, CommandType.C_POP, \
                               CommandType.C_FUNCTION, CommandType.C_CALL], \
                                f'Parser Error: no arg2 for {self._lines[self._cur]}.\n'
        return self._carg2

    def _interpretLine(self) -> None:
        line = self._lines[self._cur]
        # split() with no argument splits on any run of whitespace,
        # so extra spaces or tabs don't matter.
        tokens = line.split()

        assert len(tokens) > 0, f'Parser Error: could not tokenize {line}.\n'

        first = tokens[0]
        if first in arithmetic_all:
            # e.g. 'add', 'lt'. One word, no further arguments.
            self._ctype = CommandType.C_ARITMETIC
            self._carg1 = first
            self._carg2 = None
        elif first == 'push' or first == 'pop':
            # e.g. 'push local 3' -> ['push', 'local', '3']
            assert len(tokens) == 3, f'Parser Error: malformed {line}.\n'
            self._ctype = CommandType.C_PUSH if first == 'push' else CommandType.C_POP
            self._carg1 = tokens[1]       # segment name (string)
            self._carg2 = int(tokens[2])  # index (convert text -> number)
        elif first in branching:
            # 'label LOOP', 'goto LOOP', 'if-goto LOOP'
            # -> ['if-goto', 'LOOP']: two tokens, the second is the label.
            assert len(tokens) == 2, f'Parser Error: malformed {line}.\n'
            self._ctype = branching[first]   # look up which of the 3 it is
            self._carg1 = tokens[1]          # the label name (string)
            self._carg2 = None
        elif first == 'function' or first == 'call':
            # 'function Foo.bar 2' -> arg2 is nVars (number of locals)
            #      'call Foo.bar 2'     -> arg2 is nArgs (arguments pushed)
            # Same shape, so we parse them together.
            assert len(tokens) == 3, f'Parser Error: malformed {line}.\n'
            self._ctype = (CommandType.C_FUNCTION if first == 'function'
                           else CommandType.C_CALL)
            self._carg1 = tokens[1]          # function name, e.g. Foo.bar
            self._carg2 = int(tokens[2])     # nVars or nArgs (text -> number)
        elif first == 'return':
            # NEW. A lone word with no arguments at all (like add, but it
            # is not arithmetic). arg1() asserts if you ask for it.
            assert len(tokens) == 1, f'Parser Error: malformed {line}.\n'
            self._ctype = CommandType.C_RETURN
            self._carg1 = None
            self._carg2 = None
        else:
            # CHANGED from Project 7: we used to pretend unknown commands
            # were labels. Now every valid command is handled above, so
            # anything left over is a typo or a bug: fail loudly.
            raise ValueError(f'Parser Error: unknown command "{line}".\n')

    def _preprocessFile(self) -> None:
        '''
        Read the whole file and keep only real commands, stored in
        self._lines.
        '''
        with open(self._inputfile, 'r') as f:  # a missing file raises an error
            all_lines = f.read().split('\n')
        for line in all_lines:
            # Drop everything from '//' onward (handles both full-line and
            # trailing comments), then trim surrounding whitespace.
            line = line.split('//')[0].strip()
            if line == '':
                continue                       # skip blank/comment-only lines
            self._lines.append(line)
