"""Download the official files at fixed versions and check them."""

import hashlib
import io
import json
import re
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw"
CHECKSUMS = ROOT / "results/source_checksums.json"

GITHUB = "https://codeload.github.com"
SOURCES = {
    "en16931": f"{GITHUB}/ConnectingEurope/eInvoicing-EN16931/tar.gz/refs/tags/validation-1.3.17",
    "xrechnung": f"{GITHUB}/itplr-kosit/xrechnung-testsuite/tar.gz/"
    "ccc5018b5e5793794728e362407b95aa025b607f",
}

UBL_SITE = "https://docs.oasis-open.org/ubl/os-UBL-2.1/xsd/"
UBL_SCHEMAS = ["maindoc/UBL-Invoice-2.1.xsd", "maindoc/UBL-CreditNote-2.1.xsd"]

# A small model that turns text into numbers, so search can match meaning (MIT licence).
SEARCH_MODEL = (
    "https://huggingface.co/minishlab/potion-base-8M/resolve/"
    "bf8b056651a2c21b8d2565580b8569da283cab23/"
)
SEARCH_MODEL_FILES = ["config.json", "model.safetensors", "tokenizer.json"]


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "sample-download"})
    for attempts_left in (2, 1, 0):  # a stalled connection usually works when tried again
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.read()
        except OSError:
            if not attempts_left:
                raise


def folder_digest(folder: Path) -> str:
    """One checksum for all files, because GitHub may repack its archives."""
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        digest.update(path.relative_to(folder).as_posix().encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def download(name: str) -> Path:
    target = RAW / name
    if not target.exists():
        archive = tarfile.open(fileobj=io.BytesIO(fetch(SOURCES[name])))
        partial = RAW / f"{name}.partial"
        # The "data" filter refuses files that try to land outside the folder.
        archive.extractall(partial, filter="data")
        next(partial.iterdir()).rename(target)
        partial.rmdir()
    return target


def download_schemas() -> Path:
    """Fetch the two UBL schemas and only the files they import."""
    target = RAW / "ubl-xsd"
    if not target.exists():
        files, waiting = {}, list(UBL_SCHEMAS)
        while waiting:
            name = waiting.pop()
            if name not in files:
                files[name] = fetch(UBL_SITE + name)
                imported = re.findall(rb'schemaLocation="([^"]+)"', files[name])
                waiting += [f"common/{Path(i.decode()).name}" for i in imported]
        save(files, target)
    return target


def download_search_model() -> Path:
    target = RAW / "search-model"
    if not target.exists():
        save({name: fetch(SEARCH_MODEL + name) for name in SEARCH_MODEL_FILES}, target)
    return target


def save(files: dict[str, bytes], target: Path) -> None:
    """Write to a temporary folder first, so a stopped download is never used."""
    partial = target.with_name(target.name + ".partial")
    for name, content in files.items():
        path = partial / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    partial.rename(target)


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    found = {name: folder_digest(download(name)) for name in SOURCES}
    found["search-model"] = folder_digest(download_search_model())
    found["ubl-xsd"] = folder_digest(download_schemas())
    if CHECKSUMS.exists():
        expected = json.loads(CHECKSUMS.read_text())
        if any(found[name] != digest for name, digest in expected.items()):
            raise SystemExit(f"Checksum mismatch.\nExpected {expected}\nFound    {found}")
        print("Sources match the saved checksums.")
    CHECKSUMS.write_text(json.dumps(found, indent=2) + "\n")


if __name__ == "__main__":
    main()
