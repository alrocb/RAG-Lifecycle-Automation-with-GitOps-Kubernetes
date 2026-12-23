from rag import llm

FRAGMENT = {"subject": "devops", "source": "tema1.pdf", "location": "página 2", "text": "Qué es DevOps."}


def test_messages_include_catalog_fragments_and_question():
    messages = llm.build_messages("¿Qué temas hay?", [FRAGMENT], [], {"devops": ["tema1.pdf", "tema2.pdf"]})
    assert "- devops: tema1.pdf; tema2.pdf" in messages[0]["content"]
    assert "[1] (devops · tema1.pdf · página 2)\nQué es DevOps." in messages[-1]["content"]
    assert messages[-1]["content"].endswith("Pregunta: ¿Qué temas hay?")


def test_old_citations_are_removed_from_history():
    # [2] apuntaba a un fragmento de la pregunta anterior; en esta sería otro.
    history = [{"role": "assistant", "content": "Se usa Packer [2]."}]
    messages = llm.build_messages("¿Y Terraform?", [FRAGMENT], history, {})
    assert messages[1]["content"] == "Se usa Packer."
