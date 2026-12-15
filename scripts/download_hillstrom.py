"""Download the public Hillstrom mirror and verify its checksums."""

from __future__ import annotations

import hashlib
import shutil
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
OUTPUT_PATH = RAW_DIR / "hillstrom.csv.gz"
URL = "https://hillstorm1.s3.us-east-2.amazonaws.com/hillstorm_no_indices.csv.gz"
EXPECTED_MD5 = "a68a81291f53a14f4e29002629803ba3"
EXPECTED_SHA256 = "bab6578f60db5d792f1c2372c502f029152a5249cf5ea84390f3b7f885d7234f"


def hashes(path: Path) -> tuple[str, str]:
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            md5.update(chunk)
            sha256.update(chunk)
    return md5.hexdigest(), sha256.hexdigest()


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if OUTPUT_PATH.exists():
        md5_value, sha256_value = hashes(OUTPUT_PATH)
        if md5_value == EXPECTED_MD5 and sha256_value == EXPECTED_SHA256:
            print(f"Dataset already verified: {OUTPUT_PATH}")
            return 0

    temporary_path = OUTPUT_PATH.with_suffix(".download")
    print(f"Downloading Hillstrom mirror to {OUTPUT_PATH} ...")
    try:
        with urllib.request.urlopen(URL, timeout=60) as response, temporary_path.open(
            "wb"
        ) as target:
            shutil.copyfileobj(response, target)
        md5_value, sha256_value = hashes(temporary_path)
        if md5_value != EXPECTED_MD5 or sha256_value != EXPECTED_SHA256:
            raise AssertionError(
                "Checksum mismatch: "
                f"md5={md5_value}, sha256={sha256_value}"
            )
        temporary_path.replace(OUTPUT_PATH)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()

    print(f"Verified MD5: {EXPECTED_MD5}")
    print(f"Verified SHA-256: {EXPECTED_SHA256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
