"""Walk one invented customer through every step, using the real database and web API.

    make demo

A simulated person confirms and answers from the answer key. Delivery is a mock.
"""

import sys
import time
from collections import Counter

from fastapi.testclient import TestClient

from .access import new_key
from .app import app, get_workflow
from .generate import OUT, load_answer_key


def main(folder: str = "C16") -> None:
    api, key = TestClient(app), load_answer_key("tune", folder)
    customer = f"demo-{int(time.time())}"  # a new customer for every run
    base = f"/api/customers/{customer}"
    access = {"Authorization": f"Bearer {new_key(get_workflow().store, customer, 'Asha')}"}
    truth = {}
    for row in key["truth"]:
        truth[row["invoice_number"], row["line_id"]] = row
        truth.setdefault((row["invoice_number"], ""), row)

    def call(method: str, path: str, **given):
        reply = api.request(method, base + path, headers=access, **given)
        if reply.status_code != 200:
            raise SystemExit(f"{path}: {reply.status_code} {reply.json()['detail']}")
        return reply.json()

    def upload(content: bytes, name: str) -> dict:
        return call("POST", f"/files?name={name}", content=content)

    content = (OUT / "tune" / folder / "export.csv").read_bytes()
    file_id = upload(content, "october.csv")["id"]
    path = f"/files/{file_id}"
    print("1. Uploaded. Same file again:", upload(content, "copy.csv")["already_uploaded"])

    file = call("POST", path + "/suggest")
    columns = file["suggestion"]["columns"]
    print(f"2. AI {file['ai']}. Sure about {sum(c['sure'] for c in columns)} of {len(columns)}.")

    right = [{"header": c["header"], "fields": c["fields"], "part": c["part"]}
             for c in key["columns"]]  # fmt: skip
    changed = sum(c["sure"] and c["fields"] != r["fields"]
                  for c, r in zip(columns, right, strict=True))  # fmt: skip
    body = {"revision": file["revision"], "columns": right}
    file = call("POST", path + "/confirm", json=body)
    print(f"3. Confirmed by a person, who corrected {changed} sure suggestion(s).")

    asked = 0
    for _ in range(4):
        answers = [
            {"invoice": i["number"], "field": q["field"], "line": q["line"],
             "value": str(truth[i["number"], q["line"]][q["field"]])}
            for i in file["invoices"] for q in i["issues"] if not q["safe"]
        ]  # fmt: skip
        if not answers:
            break
        asked += len(answers)
        body = {"revision": file["revision"], "answers": answers}
        file = call("POST", path + "/answers", json=body)
    print(f"4. {asked} question(s) answered.")

    numbers = [i["number"] for i in file["invoices"]]
    body = {"revision": file["revision"], "invoices": numbers}
    file = call("POST", path + "/approve", json=body)
    print("5. Approved and checked:", dict(Counter(i["state"] for i in file["invoices"])))

    print("6. Mock delivery round:", call("POST", "/deliver"))
    second = upload(content + b"\r\n", "november.csv")["id"]
    file = call("POST", f"/files/{second}/suggest")
    print(f"7. Next file with the same columns: {file['state']}, AI {file['ai']}.")
    print("8. Changes recorded:", len(call("GET", path + "/events")))
    print("   Monitoring:", call("GET", "/monitoring"))


if __name__ == "__main__":
    main(*sys.argv[1:])
