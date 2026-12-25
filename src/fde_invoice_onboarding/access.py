"""Access keys and use limits.

A key is a long random text. It belongs to one person at one customer, so nobody can read
another customer's files or act under another name. Only a fingerprint of it is stored.

    make key CUSTOMER=acme PERSON=Asha        # shown once
    make remove-key CUSTOMER=acme PERSON=Asha
"""

import hashlib
import os
import re
import secrets
import sys

from .store import Store

NOT_PEOPLE = {"ai", "program", "saved mapping"}  # names the audit trail uses for software

# What: (most uses, within how many seconds). Counted in the database, so a restart does not reset.
LIMITS = {
    "request": (300, 60),  # per person
    "upload": (60, 3600),  # per customer
    "ai": (20, 3600),  # per customer. One use is one suggestion or one agent run
    "ai, all customers": (200, 86400),
}


def fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_key(store: Store, customer: str, person: str) -> str:
    if not re.fullmatch("[a-z0-9-]{1,60}", customer):
        raise ValueError("A customer name may use small letters, digits and hyphens.")
    if not re.fullmatch(r"[^\W_][\w .'-]{0,99}", person) or person.strip().lower() in NOT_PEOPLE:
        raise ValueError("Give the name of a real person.")
    key = secrets.token_urlsafe(32)
    with store.connect() as db:
        db.execute(
            "INSERT INTO access_keys (fingerprint, customer, person) VALUES (%s, %s, %s)",
            (fingerprint(key), customer, person),
        )
    return key


def remove_keys(store: Store, customer: str, person: str) -> int:
    with store.connect() as db:
        return db.execute(
            "DELETE FROM access_keys WHERE customer = %s AND person = %s", (customer, person)
        ).rowcount


def owner(store: Store, key: str) -> dict | None:
    """Return the customer and person this key belongs to."""
    with store.connect() as db:
        return db.execute(
            "SELECT customer, person FROM access_keys WHERE fingerprint = %s", (fingerprint(key),)
        ).fetchone()


def allowed(store: Store, who: str, what: str) -> bool:
    """Count one use and say whether it is still within the limit."""
    most, seconds = LIMITS[what]
    with store.connect() as db:
        used = db.execute(
            "INSERT INTO uses (who, what) VALUES (%(who)s, %(what)s) "
            "ON CONFLICT (who, what) DO UPDATE SET "
            "used = CASE WHEN uses.since < now() - %(age)s * interval '1 second' "
            "THEN 1 ELSE uses.used + 1 END, "
            "since = CASE WHEN uses.since < now() - %(age)s * interval '1 second' "
            "THEN now() ELSE uses.since END RETURNING used",
            {"who": who, "what": what, "age": seconds},
        ).fetchone()["used"]
    return used <= most


def main(action: str, customer: str, person: str) -> None:
    store = Store(os.environ["DATABASE_URL"])
    store.create_tables()
    if action == "add":
        print("Shown only once. Keep it like a password:\n" + new_key(store, customer, person))
    else:
        print("Keys removed:", remove_keys(store, customer, person))


if __name__ == "__main__":
    main(*sys.argv[1:])
