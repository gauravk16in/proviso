"""Local invite-only accounts for the supervised pilot."""
import argparse
from collections import deque
import hashlib
import hmac
import os
import re
import secrets
from threading import Lock
import time
from getpass import getpass

from . import chat_runtime

COOKIE = "proviso_pilot_session"
SESSION_SECONDS = 8 * 60 * 60
USERNAME = r"^[a-z][a-z0-9._-]{2,39}$"
SCHEMA = """
CREATE TABLE IF NOT EXISTS pilot_accounts (
    username TEXT PRIMARY KEY, salt BLOB NOT NULL, password_key BLOB NOT NULL, enabled INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS pilot_sessions (
    fingerprint TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES pilot_accounts(username),
    expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS matter_reviewers (
    matter_id TEXT NOT NULL REFERENCES matters(id),
    username TEXT NOT NULL REFERENCES pilot_accounts(username),
    PRIMARY KEY (matter_id, username)
);
CREATE TABLE IF NOT EXISTS private_review_actors (
    review_id TEXT NOT NULL, finding INTEGER NOT NULL, revision INTEGER NOT NULL, username TEXT NOT NULL,
    PRIMARY KEY (review_id, finding, revision),
    FOREIGN KEY (review_id, finding, revision) REFERENCES private_review_events(review_id, finding, revision) ON DELETE CASCADE
);
"""
login_lock = Lock()
login_attempts = deque()


def active():
    return os.environ.get("PROVISO_PILOT") == "1" or chat_runtime.hosted()


def password_key(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**17, r=8, p=1, maxmem=192 * 1024 * 1024, dklen=32)


def add_account(connection, username, password):
    if not re.fullmatch(USERNAME, username):
        raise ValueError("Use 3–40 lowercase letters, numbers, dots, underscores, or hyphens, starting with a letter.")
    if not 15 <= len(password) <= 128:
        raise ValueError("Use a password between 15 and 128 characters.")
    salt = secrets.token_bytes(16)
    connection.execute("INSERT INTO pilot_accounts(username, salt, password_key) VALUES (?, ?, ?)",
                       (username, salt, password_key(password, salt)))


def fingerprint(token):
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(account, password):
    salt = account["salt"] if account else bytes(16)
    expected = account["password_key"] if account else bytes(32)
    valid = hmac.compare_digest(password_key(password, salt), expected)
    return bool(valid and account and account["enabled"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("add", "disable"))
    parser.add_argument("username")
    args = parser.parse_args()
    os.environ["PROVISO_PILOT"] = "1"
    # Import through the application, which initializes private routes after its helpers.
    from . import server
    from .private_matters import database
    import sqlite3

    if args.operation == "add":
        password = getpass("Pilot password: ")
        if password != getpass("Confirm password: "):
            raise SystemExit("Passwords do not match.")
    try:
        with database(write=True) as connection:
            if args.operation == "add":
                add_account(connection, args.username, password)
            else:
                if not connection.execute("UPDATE pilot_accounts SET enabled=0 WHERE username=?", (args.username,)).rowcount:
                    raise SystemExit("Account not found.")
                connection.execute("DELETE FROM pilot_sessions WHERE username=?", (args.username,))
    except sqlite3.IntegrityError as exc:
        raise SystemExit("That account already exists.") from exc
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"{args.operation}: {args.username}")


if __name__ == "__main__":
    main()
