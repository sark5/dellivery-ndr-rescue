import re

from pathlib import Path
from functools import lru_cache

from rank_bm25 import BM25Okapi

from app.agent.rag.document_loader import load_documents
from app.agent.rag.chunker import chunk_documents


def tokenize(text: str) -> list[str]:

    return re.findall(
        r"[\w]+",
        text.lower(),
        flags=re.UNICODE
    )


class KnowledgeRetriever:

    def __init__(self, knowledge_root: Path):

        self.knowledge_root = knowledge_root

        self._indexes = {}

    def build_index(self, brand_id: str):

        documents = load_documents(
            self.knowledge_root,
            brand_id
        )

        chunks = chunk_documents(documents)

        if not chunks:
            self._indexes[brand_id] = None
            return

        corpus = [
            tokenize(chunk.text)
            for chunk in chunks
        ]

        token_sets = [
            set(tokens)
            for tokens in corpus
        ]

        self._indexes[brand_id] = (
            BM25Okapi(corpus),
            chunks,
            token_sets
        )

    def retrieve(
        self,
        query: str,
        brand_id: str = "default",
        top_k: int = 4
    ) -> list[str]:

        if not query.strip():
            return []

        if not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be positive")

        query_tokens = tokenize(query)

        if not query_tokens:
            return []

        if brand_id not in self._indexes:
            self.build_index(brand_id)

        index = self._indexes[brand_id]

        if index is None:
            return []

        bm25, chunks, token_sets = index

        scores = bm25.get_scores(query_tokens)
        query_token_set = set(query_tokens)

        candidates = []

        for index_number, score in enumerate(scores):
            overlap = len(query_token_set & token_sets[index_number])
            if overlap == 0:
                continue

            # On small corpora (e.g. 1-2 chunks), BM25Okapi IDF can be <= 0
            # even for exact term matches; rank positive BM25 scores first,
            # then fall back to lexical overlap.
            rank_key = (
                score > 0,
                score if score > 0 else overlap,
                overlap
            )
            candidates.append((rank_key, index_number))

        candidates.sort(key=lambda item: item[0], reverse=True)

        results = []

        for _, index_number in candidates[:top_k]:
            chunk = chunks[index_number]
            results.append(
                f"Source: {chunk.source}\n"
                f"Content: {chunk.text}"
            )

        return results