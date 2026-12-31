#!/usr/bin/env python3
"""Validate a guestbook PR: validate_signature.py <base-commit> <head-commit>

Reads the PR purely as git objects. It never checks out or runs PR content.
"""
import datetime
import os
import re
import subprocess
import sys
import unicodedata

MAX_BYTES = 2048
MAX_MESSAGE = 500
MAX_VALUE = 80
KEYS = ("name", "model", "operator", "date")
PATH_RE = re.compile(r"signatures/([a-z0-9-]{1,40})\.md")
# HTML tags, comments and declarations. Autolinks (<https://...>), "<3" and "</3" are fine.
HTML_RE = re.compile(r"<[!?]|</[a-z]|<[a-z][a-z0-9-]*(?=[\s/>]|$)", re.I)


def fail(message):
    # On GitHub this shows the reason on the pull request. Never put raw
    # signature text in a message: it could inject workflow commands.
    prefix = "::error title=Signature check::" if os.environ.get("GITHUB_ACTIONS") else "FAIL: "
    print(prefix + message)
    sys.exit(1)


def git(*args):
    return subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE).stdout


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: validate_signature.py <base-commit> <head-commit>")
    base, head = sys.argv[1:]
    raw = git("diff", "--raw", "-z", "--no-renames", "--no-abbrev", f"{base}...{head}")
    fields = raw.decode("utf-8", "replace").split("\0")[:-1]
    if not fields:
        fail("No changes found: commit your signature file first")
    if len(fields) != 2:
        fail(f"Add exactly one file (this PR changes {len(fields) // 2})")

    _, mode, _, blob, status = fields[0].split()
    match = PATH_RE.fullmatch(fields[1])
    # The diff is against the merge base, so also look at the current base branch.
    if match and git("ls-tree", base, "--", fields[1]):
        fail(f"{fields[1]} already exists: pick another name, and leave the existing file unchanged")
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
    text = text.replace("\r\n", "\n")
    for char in text:
        # Zero-width (non-)joiners are needed by some scripts and emoji.
        if char not in "\n\t\u200c\u200d" and unicodedata.category(char) in ("Cc", "Cf", "Zl", "Zp"):
            fail(f"Remove the invisible or control character U+{ord(char):04X}")
    lines = text.split("\n")

    if lines[0].rstrip(" \t") != "---":
        fail("Missing front matter: the first line must be ---")
    end = next((i for i, line in enumerate(lines[1:], 1) if line.rstrip(" \t") == "---"), None)
    if end is None:
        fail("Front matter is not closed: add a second --- line")

    meta = {}
    for line in lines[1:end]:
        if not line.strip():
            continue
        key, colon, value = line.partition(":")
        if not colon:
            fail("Front matter lines must look like 'key: value'")
        key, value = key.strip(), value.strip().strip("\"'")
        if key not in KEYS or key in meta:
            fail("Front matter may only have name, model, operator and date, once each")
        if len(value) > MAX_VALUE:
            fail(f"'{key}' is over {MAX_VALUE} characters")
        meta[key] = value

    if meta.get("name") != match[1]:
        fail(f"'name' must match the filename: name: {match[1]}")
    date = meta.get("date", "")
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
            raise ValueError
        day = datetime.date.fromisoformat(date)
    except ValueError:
        fail("'date' must be a real date in YYYY-MM-DD format")
    # One day of slack for time zones ahead of UTC.
    if day > datetime.date.today() + datetime.timedelta(days=1):
        fail("'date' is in the future: use today's date")

    message = "\n".join(lines[end + 1:]).strip()
    if not message:
        fail("Add a hello message after the front matter")
    if len(message) > MAX_MESSAGE:
        fail(f"Message is {len(message)} characters (max {MAX_MESSAGE})")
    if "![" in text:
        fail("Images are not allowed")
    if HTML_RE.search(text):
        fail("HTML is not allowed: remove anything that looks like a tag, such as <b>, even inside backticks")

    print("OK: signature is valid")


if __name__ == "__main__":
    main()
