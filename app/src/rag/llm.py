import re
from collections.abc import Iterator
from typing import NamedTuple

from openai import OpenAI

from rag.config import settings

client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)

SYSTEM_PROMPT = """\
Eres el asistente de un máster: ayudas a estudiar con los materiales de sus asignaturas.

Recibes extractos numerados de los materiales, elegidos por una búsqueda automática, y la lista de \
documentos de cada asignatura. Responde en español solo con esa información:
- Empieza por la respuesta y desarróllala: explica las ideas, no solo las menciones, y añade los \
ejemplos que den los materiales. Usa listas o una tabla cuando ayuden a leerla.
- Si preguntan de qué trata un tema, da una visión completa a partir de su índice y sus objetivos, y \
después explica lo más importante.
- Cita cada dato con el número de su extracto, uno por corchete, por ejemplo [1][3]. La lista de \
documentos no se cita; sirve para saber qué temas, clases y actividades hay.
- Ignora los extractos que no vengan al caso, sin comentarlo.
- Las clases están transcritas automáticamente: corrige los términos mal transcritos.
- [PERSONA] y [CORREO] son datos ocultos por privacidad: redacta la frase sin ellos.
- Si solo hay parte de la respuesta, da esa parte y di en una frase final qué falta. Si no hay nada, \
dilo y propón una pregunta relacionada que sí se pueda responder. No inventes ni \
pidas que te pasen materiales.
- Quien pregunta no ve los extractos: habla siempre de «los materiales».
"""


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
        {"role": "user", "content": f"Materiales:\n{context}\n\nPregunta: {question}"},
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
