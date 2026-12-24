"""Download the official files at fixed versions and check them."""

import hashlib
import io
import json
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
        request = urllib.request.Request(SOURCES[name], headers={"User-Agent": "sample-download"})
        with urllib.request.urlopen(request, timeout=60) as response:
            archive = tarfile.open(fileobj=io.BytesIO(response.read()))
        partial = RAW / f"{name}.partial"
        # The "data" filter refuses files that try to land outside the folder.
        archive.extractall(partial, filter="data")
        next(partial.iterdir()).rename(target)
        partial.rmdir()
    return target


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    found = {name: folder_digest(download(name)) for name in SOURCES}
    if CHECKSUMS.exists():
        expected = json.loads(CHECKSUMS.read_text())
        if expected != found:
            raise SystemExit(f"Checksum mismatch.\nExpected {expected}\nFound    {found}")
        print("Sources match the saved checksums.")
    else:
        CHECKSUMS.write_text(json.dumps(found, indent=2) + "\n")
        print(f"Saved first checksums to {CHECKSUMS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
