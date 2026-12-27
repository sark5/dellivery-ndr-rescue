from dataclasses import dataclass

from app.agent.rag.document_loader import KnowledgeDocument


@dataclass(frozen=True)
class DocumentChunk:

    source: str
    scope: str
    text: str


def chunk_documents(
    documents: list[KnowledgeDocument],
    max_chars: int = 1000
) -> list[DocumentChunk]:

    if max_chars < 100:
        raise ValueError("max_chars is too small")

    chunks = []

    for document in documents:

        paragraphs = [
            paragraph.strip()
            for paragraph in document.text.split("\n\n")
            if paragraph.strip()
        ]

        current = ""

        for paragraph in paragraphs:

            if len(paragraph) > max_chars:

                if current:
                    chunks.append(
                        DocumentChunk(
                            document.source,
                            document.scope,
                            current
                        )
                    )
                    current = ""

                for start in range(0, len(paragraph), max_chars):

                    part = paragraph[
                        start:start + max_chars
                    ]

                    chunks.append(
                        DocumentChunk(
                            document.source,
                            document.scope,
                            part
                        )
                    )

                continue

            candidate = (
                current + "\n\n" + paragraph
                if current else paragraph
            )

            if len(candidate) > max_chars:

                chunks.append(
                    DocumentChunk(
                        document.source,
                        document.scope,
                        current
                    )
                )

                current = paragraph

            else:
                current = candidate

        if current:

            chunks.append(
                DocumentChunk(
                    document.source,
                    document.scope,
                    current
                )
            )

    return chunks