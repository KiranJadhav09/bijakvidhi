import csv
from itertools import product

import pytest

from fde_invoice_onboarding.fields import FIELDS, names
from fde_invoice_onboarding.generate import load_answer_key, make_customer, read_items
from fde_invoice_onboarding.official_cases import run
from fde_invoice_onboarding.rules import RULES, Failure
from fde_invoice_onboarding.sources import ROOT

needs_data = pytest.mark.skipif(not RULES.exists(), reason="run `make data` first")


@pytest.fixture(scope="module")
def pools():
    return read_items()


@needs_data
def test_same_seed_gives_same_customer(pools):
    first, second = (make_customer(3, "build", pools["build"]) for _ in range(2))
    assert first["rows"] == second["rows"] and first["faults"] == second["faults"]


@needs_data
def test_no_item_is_shared_between_splits(pools):
    build, tune, locked = ({i["name"] for i in pools[s]} for s in ("build", "tune", "locked"))
    assert build and tune and locked
    assert not (build & tune or build & locked or tune & locked)


@needs_data
@pytest.mark.parametrize("number", range(1, 16))
def test_answer_key_explains_every_cell(pools, number):
    """Only recorded faults may separate the export from the truth."""
    customer = make_customer(number, "build", pools["build"])
    headers = [c["header"] for c in customer["columns"]]
    assert len(headers) == len(set(headers))

    keys = [(t["invoice_number"], t["line_id"]) for t in customer["truth"]]
    extra = [f for f in customer["faults"] if f["kind"] == "duplicate row"]
    assert len(customer["rows"]) == len(keys) + len(extra)

    changed = {(f["invoice"], f["line"], f["field"]) for f in customer["faults"]}
    truth = {(t["invoice_number"], t["line_id"]): t for t in customer["truth"]}
    column = {}
    for index, item in enumerate(customer["columns"]):
        for field in item["fields"]:
            column.setdefault(field, []).append((item["part"] or 1, index))

    def read(row, field):
        return "-".join(row[index] for _, index in sorted(column[field]))

    for row, field in product(customer["rows"], ("item_name", "seller_name", "unit", "line_id")):
        key = (read(row, "invoice_number"), read(row, "line_id"))
        if (*key, field) not in changed:
            assert read(row, field) == str(truth[key][field])


def test_unseen_names_are_kept_out_of_building():
    for field, (_, _, languages) in FIELDS.items():
        for language, pool in languages.items():
            seen = names(field, language, locked=False)
            assert seen and pool[2] not in seen


def test_locked_answers_need_a_deliberate_step(monkeypatch):
    monkeypatch.delenv("OPEN_LOCKED_TEST", raising=False)
    with pytest.raises(PermissionError):
        load_answer_key("locked", "C21")


@needs_data
def test_official_case_runner_can_fail():
    """A checker that reports nothing must not score well."""

    class Silent:
        def check(self, xml) -> list[Failure]:
            return []

    result = run(Silent())
    assert result["matched"] < result["cases"] * 0.6


def test_erp_labels_use_known_fields():
    with (ROOT / "evals/erp_headers.csv").open() as file:
        for row in csv.DictReader(file):
            assert set(row["accepted_fields"].split("|")) <= {*FIELDS, "none"}, row
