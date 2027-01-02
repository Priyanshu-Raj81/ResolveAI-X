"""Parse the versioned, reviewed Markdown repository, never arbitrary URLs."""

import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from knowledge.prepare import ROOT

SECTIONS = (
    "Symptoms",
    "Possible causes",
    "Required evidence",
    "Investigation steps",
    "Permitted remediation options",
    "Recovery verification",
    "Escalation conditions",
)


@dataclass(frozen=True)
class Runbook:
    incident: str
    title: str
    service: str
    version: int
    digest: str
    sections: dict[str, str]


def load(path: Path) -> Runbook:
    text = path.read_text(encoding="utf-8-sig")
    text = "\n".join(line.rstrip() for line in text.strip().splitlines())
    header, *parts = text.split("\n## ")
    match = re.fullmatch(
        r"# ([^\n]+)\n+Incident type: ([a-z0-9-]+)\nService: ([a-z0-9-]+)\nDocument version: ([1-9]\d*)",
        header.strip(),
    )
    if not match or match[2] != path.stem:
        raise ValueError(f"Invalid runbook metadata in {path.name}")
    sections = {}
    for part in parts:
        heading, _, body = part.partition("\n")
        if heading in sections or not body.strip():
            raise ValueError("Duplicate or empty section")
        sections[heading] = " ".join(body.split())
    if set(sections) != set(SECTIONS):
        raise ValueError("Missing or unsupported runbook section")
    return Runbook(
        match[2],
        match[1],
        match[3],
        int(match[4]),
        sha256(text.encode()).hexdigest(),
        sections,
    )


def runbooks() -> list[Runbook]:
    return [load(p) for p in sorted((ROOT / "runbooks").glob("*.md"))]


def chunks(book: Runbook):
    """Preserve section anchors and use overlap for longer paragraphs."""
    for heading, body in book.sections.items():
        words = body.split()
        for offset in range(0, len(words), 75):
            yield heading, " ".join(words[offset : offset + 90])
            if offset + 90 >= len(words):
                break
