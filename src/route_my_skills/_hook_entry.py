"""Start file of the hook: `python -I -S _hook_entry.py <index> [<log>]`. See hook.py.

It is a separate, tiny file because Python compiles the start file on every run, but caches imported modules.
Nothing here may block the message: every failure ends with exit code 0 and no output.
"""
import os
import sys

if __name__ == "__main__":
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from route_my_skills.hook import main

        main(sys.argv[1:])
    except BaseException:
        pass
    os._exit(0)  # skips the interpreter's shutdown, and anything it could print or raise
