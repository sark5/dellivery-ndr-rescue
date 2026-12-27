from pathlib import Path

from app.agent.rag.retriever import KnowledgeRetriever


def test_retrieves_relevant_policy(tmp_path):

    global_dir = tmp_path / "global"
    global_dir.mkdir()

    (global_dir / "payment.md").write_text(
        "# Payment Policy\n\n"
        "Never promise refunds or cashback. "
        "Prepaid conversion requires customer confirmation.",
        encoding="utf-8"
    )

    retriever = KnowledgeRetriever(tmp_path)

    results = retriever.retrieve(
        "Can I receive cashback?",
        brand_id="default"
    )

    assert len(results) > 0

    assert "cashback" in results[0].lower()


def test_brand_isolation(tmp_path):

    global_dir = tmp_path / "global"
    brand_a = tmp_path / "brands" / "brand_a"
    brand_b = tmp_path / "brands" / "brand_b"

    global_dir.mkdir()
    brand_a.mkdir(parents=True)
    brand_b.mkdir(parents=True)

    (brand_a / "policy.md").write_text(
        "Brand A allows a particular delivery arrangement.",
        encoding="utf-8"
    )

    (brand_b / "policy.md").write_text(
        "Brand B uses a different delivery arrangement.",
        encoding="utf-8"
    )

    retriever = KnowledgeRetriever(tmp_path)

    result_a = retriever.retrieve(
        "delivery arrangement",
        brand_id="brand_a"
    )

    assert any("Brand A" in x for x in result_a)
    assert not any("Brand B" in x for x in result_a)


def test_empty_query_returns_nothing(tmp_path):

    retriever = KnowledgeRetriever(tmp_path)

    assert retriever.retrieve("") == []