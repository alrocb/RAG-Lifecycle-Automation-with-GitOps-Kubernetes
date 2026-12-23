# RAG-Lifecycle-Automation-with-GitOps-Kubernetes
An end-to-end DevOps project focused on automating the deployment, operation, and lifecycle management of RAG systems using Kubernetes (k3s), Terraform, Helm, and Argo CD. Includes CI/CD pipelines, automated knowledge base updates with zero downtime, and observability with Prometheus, Grafana, and Loki.

Trabajo fin de máster (UNIR, Máster en DevOps): asistente RAG sobre los materiales de las asignaturas, desplegado y operado con infraestructura como código y GitOps.

## Estructura

| Carpeta | Qué contiene |
| --- | --- |
| `app/` | API, chat web e ingesta (FastAPI, Qdrant, fastembed), con sus pruebas |
| `mock-llm/` | LLM simulado compatible con OpenAI, para desarrollo y pruebas de carga |
| `charts/rag/` | Chart de Helm de la aplicación |
| `gitops/` | Aplicaciones de Argo CD y valores del entorno desplegado |
| `infra/` | Terraform (AWS) y scripts de operación |
| `.github/workflows/` | CI: pruebas, imágenes en GHCR y actualización de la versión desplegada |

## Arrancar en local

Requiere Docker Desktop.

```bash
docker compose up -d --build              # Qdrant + mock-llm + API
docker compose run --rm ingest            # indexa los datos de prueba (app/tests/fixtures/data)
```

El chat queda en http://localhost:8000 (API key: `dev-key`).

Con los materiales reales (carpeta `data/`, que nunca se sube a Git):

```bash
docker compose run --rm convert-ppt              # una vez: .ppt antiguos -> PDF con LibreOffice
DATA_DIR=./data docker compose run --rm ingest   # ~7 min para ~130 ficheros
```

Estructura esperada: `data/<asignatura>/<fichero>.{vtt,pdf,pptx,docx}`; el nombre de la carpeta es la asignatura.

Para usar un LLM real en lugar del simulado: copiar `.env.example` a `.env`, rellenar `LLM_BASE_URL`, `LLM_MODEL` y `LLM_API_KEY`, y volver a ejecutar `docker compose up -d`.

## Configuración de la aplicación

Variables de entorno de la API y la ingesta:

| Variable | Por defecto | Para qué |
|---|---|---|
| `QDRANT_URL` | `http://localhost:6333` | Dónde está Qdrant |
| `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY` | `http://localhost:8001/v1` / `mock` / `not-needed` | Qué LLM usar (cualquier API compatible con OpenAI) |
| `API_KEY` | vacío = sin autenticación (solo local) | Clave que exige la API |
| `EMBED_MODEL` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Modelo de embeddings |
| `RERANK_MODEL` / `RERANK_MIN_SCORE` | vacío = sin reordenación / `-3` | Reordenación opcional (p. ej. `BAAI/bge-reranker-v2-m3-int8`) y umbral de relevancia |
| `LLM_MAX_TOKENS` | `4096` | Tope de tokens por respuesta: acota el coste |
| `CANDIDATES` / `RERANK_MAX_CHARS` / `TOP_K` / `MAX_HISTORY` | `15` / `400` / `15` / `6` | Ajustes de la búsqueda y del historial |
| `NER_MODEL` | `es_core_news_md` | Detección de nombres (vacío = desactivada) |
| `NAMES_FILE` | — | Fichero con nombres concretos a anonimizar, uno por línea |
| `MATERIALS_BUCKET` | — | Bucket S3 del que la ingesta descarga los materiales |
| `MOCK_LATENCY_SECONDS` / `MOCK_TOKEN_SECONDS` (mock-llm) | `0.5` / `0.02` | Latencia simulada |

## Pruebas

```bash
cd app
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # en Linux/macOS: .venv/bin/python
.venv/Scripts/python -m pytest -q
```

En Windows con *Control inteligente de aplicaciones* activado, spaCy no puede cargarse y su prueba se salta; se ejecuta en el CI y en Docker.
