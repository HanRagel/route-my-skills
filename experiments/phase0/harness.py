"""Shared `claude -p` invocation for phase 0, so every condition runs with the same tools and permissions.

Only the working directory and the --settings file (hook or no hook) differ between conditions A, B and C.
"""
import os, shutil

# Tools that run commands, write files or reach the network stay off in every condition.
DISALLOWED = ["Bash", "PowerShell", "Write", "Edit", "NotebookEdit", "WebFetch", "WebSearch"]

# Variables inherited from the Claude Code session that launches the experiment. They mark the child as a
# nested or child session (and CLAUDE_EFFORT changes the effort level), so they are removed. Login is not
# affected: Claude Code reads it from its own credentials store, not from these variables.
DROP_EXACT = {"CLAUDECODE", "CLAUDE_PID", "CLAUDE_EFFORT"}


def clean_env():
    return {k: v for k, v in os.environ.items() if not (k.startswith("CLAUDE_CODE_") or k in DROP_EXACT)}


def command(settings_file, debug_file, isolation="setting-sources"):
    """isolation: "setting-sources" (project settings only) or "restricted" (diagnostic only)."""
    cmd = [shutil.which("claude"), "-p", "--output-format", "stream-json", "--verbose",
           "--no-session-persistence", "--strict-mcp-config", "--settings", str(settings_file),
           "--permission-mode", "default", "--debug-file", str(debug_file)]
    if isolation == "restricted":
        cmd += ["--restricted"]
    else:
        cmd += ["--setting-sources", "project"]
    return cmd + ["--disallowedTools", *DISALLOWED]
