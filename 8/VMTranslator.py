'''
N2T VM Translator, Project 8, main driver
stough F26
'''

import os
import sys
from vm_codewriter import CodeWriter
from vm_parser import (CommandType,
                       Parser)


def translate_file(vmfile, coder):
    '''
    (split out of vm_translate). Translate ONE .vm file, appending its
    code via the CodeWriter passed in. The CodeWriter is shared between
    files so label counters keep counting instead of restarting at 0.
    '''
    parser = Parser(inputfile=vmfile)
    coder.setFileName(vmfile)        # so 'static i' becomes FileName.i

    while parser.hasMoreLines():
        parser.advance()
        ctype = parser.commandType()
        # Put the original VM line into the .asm as a comment.
        coder.writeComment(parser.curLine())

        if ctype == CommandType.C_ARITMETIC:
            coder.writeArithmetic(parser.arg1())
        elif ctype in (CommandType.C_PUSH, CommandType.C_POP):
            coder.writePushPop(ctype, parser.arg1(), parser.arg2())
        # --- NEW in Project 8: one branch per new command type ---
        elif ctype == CommandType.C_LABEL:
            coder.writeLabel(parser.arg1())     # arg1 = label name
        elif ctype == CommandType.C_GOTO:
            coder.writeGoto(parser.arg1())      # arg1 = label name
        elif ctype == CommandType.C_IF:
            coder.writeIf(parser.arg1())        # arg1 = label name
        elif ctype == CommandType.C_FUNCTION:
            coder.writeFunction(parser.arg1(), parser.arg2())  # name, nVars
        elif ctype == CommandType.C_CALL:
            coder.writeCall(parser.arg1(), parser.arg2())      # name, nArgs
        elif ctype == CommandType.C_RETURN:
            coder.writeReturn()                 # no arguments
        else:
            raise ValueError(f'VMTranslator: unhandled command {parser.curLine()}')


def vm_translate(inputpath, bootstrap=None):
    '''
    CHANGED: input may now be a single .vm file OR a directory of them.
    bootstrap=None means "pick the default for this kind of input".
    '''
    if os.path.isdir(inputpath):
        # Directory case: translate every .vm file inside into ONE .asm.
        # abspath so that '.' or a trailing slash still gives a real name.
        dirpath = os.path.abspath(inputpath)
        # sorted() just makes the order predictable; any order is legal
        # because the bootstrap jumps straight to Sys.init.
        vmfiles = sorted(os.path.join(dirpath, f)
                         for f in os.listdir(dirpath) if f.endswith('.vm'))
        assert vmfiles, f'VMTranslator: no .vm files in {inputpath}'
        # Dir/ -> Dir/Dir.asm
        outputfile = os.path.join(dirpath, os.path.basename(dirpath) + '.asm')
        if bootstrap is None:
            bootstrap = True     # multi-file programs start at Sys.init
    else:
        # Single-file case: same behavior as Project 7 (Foo.vm -> Foo.asm).
        vmfiles = [inputpath]
        outputfile = os.path.splitext(inputpath)[0] + '.asm'
        if bootstrap is None:
            bootstrap = False    # simple tests have no Sys.init to call

    coder = CodeWriter(outputfile)
    if bootstrap:
        coder.writeInit()        # SP=256 ; call Sys.init, before all code

    for vmfile in vmfiles:
        translate_file(vmfile, coder)

    coder.close()   # append the infinite end loop
    coder.writeComment('VMTranslator: finished translation.')
    print(f'VMTranslator: wrote {outputfile}')


if __name__ == '__main__':
    # NEW: separate the path from optional --flags so either order works.
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    flags = [a for a in sys.argv[1:] if a.startswith('--')]
    boot = None
    if '--bootstrap' in flags:
        boot = True
    if '--no-bootstrap' in flags:
        boot = False
    vm_translate(args[0], boot)
