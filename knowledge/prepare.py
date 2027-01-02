"""Explicit one-time download. Indexing and retrieval are always offline."""

import hashlib
import secrets
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".rx-knowledge"
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}


def verified(path: Path, digest: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def prepare():
    CACHE.mkdir(exist_ok=True, mode=0o700)
    password = CACHE / "password"
    if not password.exists():
        with password.open("x") as secret:
            secret.write(secrets.token_hex(32))
    for name, digest in FILES.items():
        target = CACHE / Path(name).name
        if verified(target, digest):
            continue
        url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}"
        temp = target.with_suffix(".part")
        with (
            urllib.request.urlopen(url, timeout=120) as response,
            temp.open("wb") as output,
        ):
            shutil.copyfileobj(response, output)
        if not verified(temp, digest):
            raise ValueError("Invalid model checksum")
        temp.replace(target)
    print("Local model verified and database secret ready.")


if __name__ == "__main__":
    prepare()
