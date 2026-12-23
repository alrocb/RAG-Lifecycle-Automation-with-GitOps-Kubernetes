from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from rag import retrieval
from rag.config import settings
from rag.ingest import indexer

DATA = Path(__file__).parent / "fixtures" / "data"


@pytest.fixture
def client(fake_models):
    client = QdrantClient(":memory:")
    indexer.reindex(client, indexer.load_documents(DATA, names=[]), settings.collection_alias)
    return client


def test_hybrid_search_finds_exact_keywords(client):
    hits = retrieval.search(client, ["StatefulSet DaemonSet"])
    assert hits[0].payload["subject"] == "kubernetes"


def test_search_filters_by_subject(client):
    hits = retrieval.search(client, ["Deployment"], subject="devops")
    assert hits and all(h.payload["subject"] == "devops" for h in hits)


def test_rerank_sorts_and_keeps_top_k(client, monkeypatch):
    monkeypatch.setattr(settings, "rerank_model", "falso")
    monkeypatch.setattr(settings, "top_k", 1)
    hits = retrieval.search(client, ["actividad pipeline"])
    best = retrieval.rerank_hits("actividad pipeline", hits)
    assert len(best) == 1
    assert "pipeline" in best[0].payload["text"]


def test_rerank_drops_irrelevant_fragments(client, monkeypatch):
    monkeypatch.setattr(settings, "rerank_model", "falso")
    # El reranker falso puntúa con el nº de palabras en común: 2 exige que coincidan ambas.
    monkeypatch.setattr(settings, "rerank_min_score", 2)
    hits = retrieval.search(client, ["actividad pipeline"])
    best = retrieval.rerank_hits("actividad pipeline", hits)
    assert best and all(h.score >= 2 for h in best)
    assert len(best) < len(hits)


def test_subjects(client):
    assert retrieval.subjects(client) == ["devops", "kubernetes"]


def test_documents_lists_files_by_subject(client):
    everything = retrieval.documents(client)
    assert list(everything) == ["devops", "kubernetes"]
    assert everything["devops"] == sorted(p.name for p in (DATA / "devops").iterdir())
    assert retrieval.documents(client, "devops") == {"devops": everything["devops"]}


def test_search_merges_results_of_several_queries(client):
    found = {h.payload["subject"] for h in retrieval.search(client, ["StatefulSet DaemonSet", "pipeline"])}
    assert found == {"devops", "kubernetes"}


@pytest.fixture
def two_topics(fake_models, monkeypatch):
    monkeypatch.setattr(settings, "opening_size", 2)
    client = QdrantClient(":memory:")
    payloads = [
        {"text": text, "subject": "gp", "material_type": "pdf", "source": source, "location": f"p. {i}"}
        for source in ("Tema4_Kanban.pdf", "tema14.pdf")
        for i, text in enumerate([f"índice de {source}", "objetivos", "detalle", "más"], start=1)
    ]
    indexer.reindex(client, payloads, settings.collection_alias)
    return client


def test_add_opening_uses_the_topic_named_in_the_question(two_topics):
    hits = retrieval.add_opening(two_topics, "¿Y el tema 4 de qué trata?", "gp", [])
    assert [h.payload["text"] for h in hits] == ["índice de Tema4_Kanban.pdf", "objetivos"]


def test_add_opening_uses_the_most_frequent_document_without_repeating(two_topics):
    found = [h for h in retrieval.search(two_topics, ["detalle"]) if h.payload["source"] == "tema14.pdf"]
    hits = retrieval.add_opening(two_topics, "detalle", None, found)
    assert {h.payload["source"] for h in hits} == {"tema14.pdf"}
    assert len({h.id for h in hits}) == len(hits) == 4


def test_add_opening_ignores_transcripts(client):
    hits = retrieval.search(client, ["Deployment"])
    assert retrieval.add_opening(client, "Deployment", None, hits) == hits  # solo hay transcripciones
