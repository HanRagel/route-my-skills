"""Scan what a push would send for secrets, personal e-mail addresses and local user paths.

Usage: python -I tools/prepush_scan.py [<base_ref>]   (default base: origin/main)
Scans every file changed between <base_ref> and HEAD, as it is in HEAD, text and binary alike, plus the
commit messages in that range. Exits 1 and lists the hits if anything is found; then do not push.
"""
import re, subprocess, sys

ALLOWED_EMAILS = {"noreply@anthropic.com", "hanragel@users.noreply.github.com"}
ALLOWED_EMAIL_DOMAINS = ("example.invalid", "example.com", "users.noreply.github.com")
PATTERNS = {
    "private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "anthropic key": rb"sk-ant-[A-Za-z0-9_-]{10,}",
    "github token": rb"\b(ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}",
    "aws key": rb"\bAKIA[0-9A-Z]{16}\b",
    "google api key": rb"\bAIza[0-9A-Za-z_-]{35}\b",
    "secret assignment": rb"(?i)\b(api[_-]?key|secret|password|passwd|token)\b\s*[:=]\s*['\"][^'\"\s]{8,}['\"]",
    "windows user path": rb"(?i)[a-z]:[\\/]+users[\\/]+(?!\.\.\.|<)[^\\/\s\"'`]+",
    "posix user path": rb"(?i)(/c/users/|/home/|/Users/)(?!\.\.\.|<)[A-Za-z0-9._-]+",
}
EMAIL = rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def scan(name, data, hits):
    for label, pat in PATTERNS.items():
        for m in re.finditer(pat, data):
            hits.append(f"{name}: {label}: {m.group(0)[:60].decode('latin1')}")
    for m in re.finditer(EMAIL, data):
        e = m.group(0).decode("latin1").lower()
        if e not in ALLOWED_EMAILS and not e.endswith(ALLOWED_EMAIL_DOMAINS):
            hits.append(f"{name}: e-mail: {e}")


def main():
    base = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
    hits = []
    files = [f for f in git("diff", "--name-only", "--diff-filter=AMR", f"{base}..HEAD").decode().splitlines() if f]
    for f in files:
        if f == "tools/prepush_scan.py":
            continue  # holds the patterns themselves
        scan(f, git("show", f"HEAD:{f}"), hits)
    scan("commit messages", git("log", "--format=%an <%ae>%n%B", f"{base}..HEAD"), hits)
    if hits:
        print("Pre-push scan found possible secrets or personal data. Do not push:")
        print("\n".join(sorted(set(hits))))
        sys.exit(1)
    print(f"Pre-push scan clean: {len(files)} changed file(s) since {base}.")


if __name__ == "__main__":
    main()
