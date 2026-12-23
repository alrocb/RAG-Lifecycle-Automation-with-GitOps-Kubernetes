import re
from collections import Counter

from qdrant_client import QdrantClient
from qdrant_client.models import (
    FieldCondition,
    Filter,
    Fusion,
    FusionQuery,
    MatchValue,
    Prefetch,
    ScoredPoint,
)

from rag.config import settings
from rag.context import title, with_context
from rag.embeddings import embed, embed_sparse, rerank


def by_subject(subject: str) -> Filter:
    return Filter(must=[FieldCondition(key="subject", match=MatchValue(value=subject))])


def search(client: QdrantClient, queries: list[str], subject: str | None = None) -> list[ScoredPoint]:
    """Búsqueda híbrida: semántica (densa) + palabras exactas (BM25), fusionadas con RRF.

    Con varias consultas se fusionan los resultados de todas.
    """
    # Siempre se consulta el alias, nunca la colección física: así la reindexación no corta el servicio.
    query_filter = by_subject(subject) if subject else None
    limit = settings.candidates
    return client.query_points(
        settings.collection_alias,
        prefetch=[
            Prefetch(query=vector, using=using, filter=query_filter, limit=limit)
            for using, vectors in (("dense", embed(queries)), ("bm25", embed_sparse(queries, query=True)))
            for vector in vectors
        ],
        query=FusionQuery(fusion=Fusion.RRF),
        limit=limit,
        with_payload=True,
    ).points


def rerank_hits(query: str, hits: list[ScoredPoint]) -> list[ScoredPoint]:
    """Reordena los candidatos con un cross-encoder, descarta los irrelevantes y deja los top_k."""
    if settings.rerank_model and hits:
        # El reranker es la etapa más cara: se recorta el texto (medido: 20x800 car. 9,9 s -> 10x400 1,6 s
        # con el mismo mejor resultado).
        scores = rerank(query, [with_context(h.payload)[: settings.rerank_max_chars] for h in hits])
        for hit, score in zip(hits, scores):
            hit.score = score
        relevant = [hit for hit in hits if hit.score >= settings.rerank_min_score]
        hits = sorted(relevant, key=lambda hit: hit.score, reverse=True)
    return hits[: settings.top_k]


def main_documents(
    client: QdrantClient, question: str, subject: str | None, hits: list[ScoredPoint]
) -> list[tuple[str, str]]:
    """(asignatura, documento) de los que trata la pregunta.

    Los del tema o la actividad que se nombra ("¿de qué trata el tema 4?") o, si no se nombra
    ninguno, el que más aparece en los resultados. Las transcripciones no cuentan: no tienen índice.
    """
    asked = re.search(r"\b(?:tema|actividad) \d+\b", question.lower())
    if asked and subject:
        named = [
            (subject, source)
            for source in documents(client, subject)[subject]
            if re.search(rf"\b{asked.group()}\b", title(source).lower()) and not source.endswith(".vtt")
        ]
        if named:
            return named[:2]
    found = Counter(
        (h.payload["subject"], h.payload["source"]) for h in hits if h.payload["material_type"] != "vtt"
    )
    return [document for document, _ in found.most_common(1)]


def add_opening(
    client: QdrantClient, question: str, subject: str | None, hits: list[ScoredPoint]
) -> list[ScoredPoint]:
    """Añade el comienzo (título, índice y objetivos) de los documentos de los que trata la pregunta.

    Sin él, "¿de qué trata el tema 4?" solo vería trozos sueltos del tema.
    """
    found = {h.id for h in hits}
    for document_subject, source in main_documents(client, question, subject, hits):
        query_filter = by_subject(document_subject)
        query_filter.must.append(FieldCondition(key="source", match=MatchValue(value=source)))
        # Los identificadores siguen el orden de lectura: los primeros son el comienzo del documento.
        opening, _ = client.scroll(
            settings.collection_alias, scroll_filter=query_filter, limit=settings.opening_size
        )
        hits = hits + [
            ScoredPoint(id=p.id, version=0, score=0, payload=p.payload)
            for p in opening
            if p.id not in found
        ]
    return hits


def subjects(client: QdrantClient) -> list[str]:
    result = client.facet(settings.collection_alias, key="subject", limit=100)
    return sorted(hit.value for hit in result.hits)


def documents(client: QdrantClient, subject: str | None = None) -> dict[str, list[str]]:
    """Nombres de los documentos de cada asignatura (o solo de la indicada)."""
    found = {}
    for name in [subject] if subject else subjects(client):
        result = client.facet(
            settings.collection_alias, key="source", facet_filter=by_subject(name), limit=500
        )
        found[name] = sorted(hit.value for hit in result.hits)
    return found
