"""Read a CSV or Excel export safely, keeping every cell as text."""

import csv
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime

from openpyxl import DEFUSEDXML, load_workbook

MAX_BYTES = 5_000_000
MAX_UNZIPPED = 50_000_000
MAX_ROWS = 10_000
MAX_COLUMNS = 200
MAX_CELL = 1_000
# Characters that XML does not allow, and marks that show text in a different order than it is.
HIDDEN = re.compile(
    "[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]|[\u202a-\u202e\u2066-\u2069]"
)
if not DEFUSEDXML:
    raise ImportError("Install defusedxml, so Excel files cannot use harmful XML.")


class FileProblem(ValueError):
    """The file cannot be read. The message is safe to show to the user."""


@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]


def read_table(content: bytes, filename: str) -> Table:
    if len(content) > MAX_BYTES:
        raise FileProblem("The file is larger than 5 MB.")
    kind = filename.lower().rpartition(".")[2]
    if kind == "csv":
        rows = read_csv(content)
    elif kind == "xlsx":
        rows = read_xlsx(content)
    else:
        raise FileProblem("Use a .csv or .xlsx file.")

    rows = [row for row in rows if any(row)]
    if len(rows) < 2:
        raise FileProblem("The file needs a header row and at least one data row.")
    if len(rows) > MAX_ROWS or max(map(len, rows)) > MAX_COLUMNS:
        raise FileProblem(f"The limit is {MAX_ROWS:,} rows and {MAX_COLUMNS} columns.")
    headers = rows[0]
    if not all(headers) or len(set(headers)) != len(headers):
        raise FileProblem("Every column needs its own name in the first row.")
    for number, row in enumerate(rows[1:], start=2):
        if len(row) != len(headers):
            raise FileProblem(f"Row {number} has {len(row)} cells, but there are {len(headers)}.")
    for number, row in enumerate(rows, start=1):
        if any(len(cell) > MAX_CELL for cell in row):
            raise FileProblem(f"Row {number} has a cell with more than {MAX_CELL:,} characters.")
        if any(HIDDEN.search(cell) for cell in row):
            raise FileProblem(f"Row {number} has a hidden control character. Remove it first.")
    return Table(headers, rows[1:])


def read_csv(content: bytes) -> list[list[str]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")  # common in older Windows exports
    if "\0" in text:
        raise FileProblem("This does not look like a text file.")
    first = text.partition("\n")[0]
    delimiter = max(";,\t|", key=first.count)
    try:
        reader = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
        return [[cell.strip() for cell in row] for row in reader]
    except csv.Error as error:
        raise FileProblem(f"The CSV file is damaged: {error}.") from error


def read_xlsx(content: bytes) -> list[list[str]]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNZIPPED:
                raise FileProblem("The Excel file is too large when unpacked.")
        # data_only reads saved values. Formulas are never run.
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        rows = []
        sheet = next(s for s in book.worksheets if s.sheet_state == "visible")
        sheet.reset_dimensions()  # the size written in the file can be wrong and hide rows
        for row in sheet.iter_rows(max_col=MAX_COLUMNS + 1, values_only=True):
            rows.append([cell_text(cell) for cell in row])
            if len(rows) > MAX_ROWS + 1:
                break
    except FileProblem:
        raise
    except Exception as error:  # openpyxl raises many types for damaged files
        raise FileProblem("The Excel file could not be read.") from error
    width = max((i + 1 for row in rows for i, cell in enumerate(row) if cell), default=0)
    return [row[:width] for row in rows]


def cell_text(cell) -> str:
    if cell is None:
        return ""
    if isinstance(cell, datetime):
        cell = cell.date()
    if isinstance(cell, date):
        return cell.isoformat()
    if isinstance(cell, float) and cell.is_integer():
        return str(int(cell))
    return str(cell).strip()
