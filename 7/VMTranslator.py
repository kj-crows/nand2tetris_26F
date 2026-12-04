'''
N2T VM Translator, Project 7, Parser
stough F26

Parser class and the CommandType constants
follow the API specified in N2T Ch 7.
'''


from vm_codewriter import CodeWriter
from vm_parser import (CommandType,
                       Parser)
import sys


def vm_translate(inputfile):
    # Output goes next to the input
    outputfile = inputfile.replace('.vm', '.asm')
    parser = Parser(inputfile=inputfile)
    coder = CodeWriter(outputfile)

    # Main loop: handle one VM command per iteration.
    while (parser.hasMoreLines()):
        parser.advance()                      # load the next command

        ctype = parser.commandType()
        # Put the original VM line into the .asm as a comment, so you can
        # see which assembly belongs to which command.
        coder.writeComment(parser.curLine())

        if ctype == CommandType.C_ARITMETIC:
            # arg1 is the op name, e.g. 'add'
            coder.writeArithmetic(parser.arg1())
        elif ctype in (CommandType.C_PUSH, CommandType.C_POP):
            # arg1 = segment, arg2 = index
            coder.writePushPop(ctype, parser.arg1(), parser.arg2())
        else:
            # labels/functions/etc. are not part of this project
            print(f'VMTranslator: skipping unsupported command {parser.curLine()}')

    coder.close()   # append the infinite end loop
    coder.writeComment('VMTranslator: finished translation.')


if __name__ == '__main__':
    vm_translate(sys.argv[1])   # first command-line argument is the .vm path