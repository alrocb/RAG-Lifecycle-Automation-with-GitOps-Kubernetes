import re
from collections.abc import Iterator
from typing import NamedTuple

from openai import OpenAI

from rag.config import settings

client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)

SYSTEM_PROMPT = (
    "Eres un asistente que responde preguntas sobre los materiales del máster. "
    "Responde en español, de forma directa y breve, usando solo los fragmentos proporcionados. "
    "Cita cada dato con su número entre corchetes, uno por corchete, por ejemplo [1][3]. "
    "Quien pregunta no ve los fragmentos: llámalos «los materiales». "
    "Salen de una búsqueda automática: ignora los que no vengan al caso. "
    "Si la respuesta no está en ellos, dilo. "
    "Para saber qué temas, clases o actividades hay, usa además la lista de documentos de cada "
    "asignatura; esa lista no se cita, y un título no basta para explicar el contenido de un documento."
)


class Usage(NamedTuple):
    prompt_tokens: int
    completion_tokens: int


def build_messages(
    question: str, fragments: list[dict], history: list[dict], documents: dict[str, list[str]]
) -> list[dict]:
    catalog = "\n".join(f"- {subject}: {'; '.join(names)}" for subject, names in documents.items())
    context = "\n\n".join(
        f"[{i}] ({f['subject']} · {f['source']} · {f['location']})\n{f['text']}"
        for i, f in enumerate(fragments, start=1)
    )
    # Los números de las citas anteriores apuntan a otros fragmentos: se quitan para que no confundan.
    previous = [{**m, "content": re.sub(r" ?\[\d+\]", "", m["content"])} for m in history]
    return [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n\nDocumentos disponibles:\n{catalog}"},
        *previous[-settings.max_history :],
        {"role": "user", "content": f"Fragmentos:\n{context}\n\nPregunta: {question}"},
    ]


def answer(
    question: str, fragments: list[dict], history: list[dict], documents: dict[str, list[str]]
) -> tuple[str, Usage]:
    response = client.chat.completions.create(
        model=settings.llm_model,
        messages=build_messages(question, fragments, history, documents),
        max_completion_tokens=settings.llm_max_tokens,
    )
    usage = response.usage
    return response.choices[0].message.content, Usage(usage.prompt_tokens, usage.completion_tokens)


def stream(
    question: str, fragments: list[dict], history: list[dict], documents: dict[str, list[str]]
) -> Iterator[str | Usage]:
    """Va devolviendo trozos de texto y, al final, el consumo de tokens."""
    chunks = client.chat.completions.create(
        model=settings.llm_model,
        messages=build_messages(question, fragments, history, documents),
        max_completion_tokens=settings.llm_max_tokens,
        stream=True,
        stream_options={"include_usage": True},
    )
    usage = Usage(0, 0)
    for chunk in chunks:
        if chunk.choices and chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content
        if chunk.usage:
            usage = Usage(chunk.usage.prompt_tokens, chunk.usage.completion_tokens)
    yield usage
