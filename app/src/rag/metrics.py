from prometheus_client import Counter, Histogram

# Los intervalos por defecto acaban en 10 s, y en la t3.large una pregunta puede tardar más: los
# percentiles se quedarían en ese tope. Van de la búsqueda (~20 ms) a una consulta bajo carga.
BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 5, 6, 8, 10, 15, 20, 30, 60)
# stage = retrieval | rerank | llm | total
LATENCY = Histogram(
    "rag_request_duration_seconds", "Latencia de /ask por etapa", ["stage"], buckets=BUCKETS
)
# type = prompt | completion
TOKENS = Counter("rag_llm_tokens_total", "Tokens consumidos en el LLM", ["type"])
ERRORS = Counter("rag_request_errors_total", "Peticiones a /ask que han fallado")
