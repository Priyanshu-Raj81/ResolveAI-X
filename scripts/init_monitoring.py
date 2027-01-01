"""Generate local control and Grafana credentials without printing them."""

import secrets
from pathlib import Path


def initialize(directory: Path):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in ("webhook", "grafana"):
        file = directory / name
        if not file.exists():
            with file.open("x", encoding="ascii") as secret:
                secret.write(secrets.token_hex(32))


if __name__ == "__main__":
    initialize(Path(__file__).resolve().parents[1] / ".rx-monitor")
