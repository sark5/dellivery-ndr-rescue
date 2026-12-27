import re

from pathlib import Path
from dataclasses import dataclass


@dataclass(frozen=True)
class KnowledgeDocument:

    source: str
    scope: str
    text: str


def load_documents(
    root: Path,
    brand_id: str = "default"
) -> list[KnowledgeDocument]:

    if not re.fullmatch(r"[a-zA-Z0-9_-]+", brand_id):
        raise ValueError("Invalid brand identifier")

    documents = []

    folders = [
        ("global", root / "global"),
        (
            brand_id,
            root / "brands" / brand_id
        )
    ]

    for scope, folder in folders:

        if not folder.exists():
            continue

        for path in sorted(folder.glob("*.md")):

            text = path.read_text(
                encoding="utf-8"
            )

            if not text.strip():
                continue

            documents.append(
                KnowledgeDocument(
                    source=path.name,
                    scope=scope,
                    text=text
                )
            )

    return documents