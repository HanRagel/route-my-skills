"""Start of the MCP server: `python -I <this file> <index>`, which is what the printed `claude mcp add` command runs.

It puts the package on the path itself, so Claude Code can start the server with any Python that has no virtual
environment or installed package behind it. `rms mcp` does the same thing inside an installed package.
"""
import os
import sys


def run(args):
    from route_my_skills.mcp_server import main

    sys.exit(main(args[0]))


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    run(sys.argv[1:])
