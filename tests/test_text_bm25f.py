import pytest

from route_my_skills.bm25f import BM25F
from route_my_skills.text import tokens


def test_tokens_split_and_fold():
    assert tokens("PDF-Tools: read file.pdf") == ["pdf", "tools", "read", "file", "pdf"]
    assert tokens("İSTANBUL şehri ılık") == ["istanbul", "sehri", "ilik"]
    assert tokens("The quick fox") == ["quick", "fox"]


def test_bm25f_prefers_name_field_and_rare_terms():
    m = BM25F()
    a = m.add({"name": ["pdf"], "description": ["read", "documents"]})
    b = m.add({"name": ["docs"], "description": ["read", "pdf", "and", "many", "other", "documents"]})
    m.add({"name": ["git"], "description": ["commit", "changes"]})
    top = m.top(["pdf"], 3)
    assert [d for d, _ in top] == [a, b]
    assert m.top(["nothing"], 3) == []


def test_impacts_add_up_to_the_bm25f_score():
    m = BM25F()
    m.add({"name": ["pdf"], "description": ["read", "pdf"], "body": ["commit", "extra", "words"]})
    m.add({"name": ["git"], "description": ["commit"]})
    total = {}
    for term, docs, scores in m.impacts():
        if term in ("pdf", "commit"):
            for d, s in zip(docs, scores):
                total[d] = total.get(d, 0.0) + s
    assert total == pytest.approx(m.scores(["pdf", "commit"]))
