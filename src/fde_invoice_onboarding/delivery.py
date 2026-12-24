"""A MOCK delivery network. It is not Peppol, and no invoice leaves this computer.

It behaves badly on purpose: some calls are busy, some time out, and some time out
after the invoice was already accepted. That last case is what creates duplicates
in real systems, so every invoice carries a fixed key.
"""

import hashlib

from .store import Store


class TryLater(Exception):
    """The network was busy or gave no answer. Trying again with the same key is safe."""


class Rejected(Exception):
    """The network refused the invoice. Trying again will not help."""


def number_from(text: str) -> int:
    """A fixed number from 0 to 99, so the same delivery always behaves the same way."""
    return int(hashlib.sha256(text.encode()).hexdigest(), 16) % 100


class MockNetwork:
    def __init__(self, store: Store):
        self.store = store

    def mood(self, key: str, attempt: int) -> str:
        if number_from(key) < 5:
            return "reject"
        roll = number_from(f"{key}|{attempt}")
        return "busy" if roll < 10 else "lost answer" if roll < 20 else "fine"

    def send(self, key: str, xml: str, attempt: int) -> str:
        mood, content = self.mood(key, attempt), hashlib.sha256(xml.encode()).hexdigest()
        if mood == "reject":
            raise Rejected("The mock network does not know this receiver.")
        if mood == "busy":
            raise TryLater("The mock network is busy.")
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO mock_network (key, xml_sha256, receipt) VALUES (%s, %s, %s) "
                "ON CONFLICT (key) DO NOTHING",
                (key, content, f"MOCK-{key[:12]}"),
            )
            saved = db.execute("SELECT * FROM mock_network WHERE key = %s", (key,)).fetchone()
        if saved["xml_sha256"] != content:
            raise Rejected("This key was already used for a different invoice.")
        if mood == "lost answer":
            raise TryLater("The mock network did not answer in time.")
        return saved["receipt"]
