"""Create local credentials once. Never overwrite an existing configuration."""

import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
template = (root / ".env.example").read_text(encoding="utf-8")
with (root / ".env").open("x", encoding="utf-8") as target:
    for line in template.splitlines():
        if line.endswith("_PASSWORD="):
            line += secrets.token_hex(32)
        target.write(line + "\n")
print("Created .env for the local ResolveAI-X stack.")
