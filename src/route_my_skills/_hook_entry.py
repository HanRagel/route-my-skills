"""Start of the hook. The settings entry runs `python -I -S -c <install.BOOT> <this file> <index> [<log>]`.

BOOT checks that this file exists, because `python <missing file>` ends with exit code 2, and Claude Code blocks the
message on that code. Entries written before that change run this file directly, which still works.
Nothing here may block the message: every failure ends with exit code 0 and no output.
"""
import os
import sys


def run(args):
    try:
        from route_my_skills.hook import main

        main(args)
    except BaseException:
        pass
    os._exit(0)  # skips the interpreter's shutdown, and anything it could print or raise


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    run(sys.argv[1:])
