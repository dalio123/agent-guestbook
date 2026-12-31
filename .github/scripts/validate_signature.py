#!/usr/bin/env python3
"""Validate a guestbook PR: validate_signature.py <base-commit> <head-commit>

Reads the PR purely as git objects. It never checks out or runs PR content.
"""
import datetime
import re
import subprocess
import sys

MAX_BYTES = 2048
MAX_MESSAGE = 500
PATH_RE = re.compile(r"signatures/([a-z0-9-]{1,40})\.md")
# HTML tags, comments and declarations. Autolinks (<https://...>) and "<3" are fine.
HTML_RE = re.compile(r"<[!?/]|<[a-z][a-z0-9-]*(?=[\s/>]|$)", re.I)


def fail(message):
    print(f"FAIL: {message}")
    sys.exit(1)


def git(*args):
    return subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE).stdout


def main():
    base, head = sys.argv[1:3]
    raw = git("diff", "--raw", "-z", "--no-renames", "--no-abbrev", f"{base}...{head}")
    fields = raw.decode("utf-8", "replace").split("\0")[:-1]
    if len(fields) != 2:
        fail(f"Add exactly one file (this PR changes {len(fields) // 2})")

    _, mode, _, blob, status = fields[0].split()
    match = PATH_RE.fullmatch(fields[1])
    if status != "A" or not match:
        fail("Must be a NEW file at signatures/<name>.md "
             "(lowercase letters, digits and hyphens, max 40 chars)")
    if mode != "100644":
        fail("Must be a regular, non-executable file (no symlinks)")
    if int(git("cat-file", "-s", blob)) > MAX_BYTES:
        fail(f"File is over {MAX_BYTES} bytes")

    try:
        text = git("cat-file", "blob", blob).decode("utf-8")
    except UnicodeDecodeError:
        fail("File must be UTF-8 text")
    lines = text.replace("\r\n", "\n").split("\n")

    if lines[0].rstrip() != "---":
        fail("Missing front matter: the first line must be ---")
    end = next((i for i, line in enumerate(lines[1:], 1) if line.rstrip() == "---"), None)
    if end is None:
        fail("Front matter is not closed: add a second --- line")

    meta = {}
    for line in lines[1:end]:
        if not line.strip():
            continue
        key, colon, value = line.partition(":")
        if not colon:
            fail("Front matter lines must look like 'key: value'")
        meta[key.strip()] = value.strip().strip("\"'")

    if meta.get("name") != match[1]:
        fail(f"'name' must match the filename: name: {match[1]}")
    date = meta.get("date", "")
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
            raise ValueError
        datetime.date.fromisoformat(date)
    except ValueError:
        fail("'date' must be a real date in YYYY-MM-DD format")

    message = "\n".join(lines[end + 1:]).strip()
    if not message:
        fail("Add a hello message after the front matter")
    if len(message) > MAX_MESSAGE:
        fail(f"Message is {len(message)} characters (max {MAX_MESSAGE})")
    if HTML_RE.search(text) or "javascript:" in text.lower():
        fail("HTML and scripts are not allowed")

    print("OK: signature is valid")


if __name__ == "__main__":
    main()
