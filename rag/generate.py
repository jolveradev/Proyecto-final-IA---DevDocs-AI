"""Generación de respuestas con Gemini anclada a los chunks recuperados.

Reglas que cumple:
    - Responde en español usando únicamente la evidencia recuperada.
    - Cita las fuentes con [1], [2], ...
    - Si el mejor score queda por debajo de MIN_SCORE, se abstiene sin llamar a
      Gemini (ahorra cuota y evita alucinaciones).
"""

import os

from google.genai import errors, types

from rag.embed import get_client

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
MIN_SCORE = 0.65

ABSTAIN_MESSAGE = (
    "No tengo evidencia suficiente en la documentación indexada para responder "
    "a esta pregunta."
)

SYSTEM_PROMPT = """Eres DevDocs AI, un asistente técnico para desarrolladores.
Responde la pregunta del usuario en español usando EXCLUSIVAMENTE los fragmentos
de documentación numerados [1], [2], ... que se te proporcionan.

Reglas estrictas:
1. No uses conocimiento externo ni inventes funciones, parámetros o versiones.
2. Incluye citas con el formato [1], [2], etc., junto a cada afirmación o ejemplo
   que tomes de los fragmentos.
3. Si los fragmentos no contienen información suficiente para responder con
   precisión, responde ÚNICAMENTE con la palabra exacta: SIN_EVIDENCIA
"""


def build_context(chunks: list[dict]) -> str:
    """Formatea los chunks recuperados con numeración [1], [2], ..."""
    blocks = []
    for index, chunk in enumerate(chunks, start=1):
        blocks.append(
            f"[{index}] {chunk['title']} > {chunk['section']}\n"
            f"Tecnología: {chunk['technology']} (v{chunk['version']}) | Fuente: {chunk['source']}\n"
            f"{chunk['text']}"
        )
    return "\n\n---\n\n".join(blocks)


def generate_answer(
    question: str,
    chunks: list[dict],
    min_score: float = MIN_SCORE,
) -> dict:
    """Genera una respuesta anclada a `chunks` o se abstiene si falta evidencia."""
    if not chunks or chunks[0]["score"] < min_score:
        return {"answer": ABSTAIN_MESSAGE, "abstained": True}

    context = build_context(chunks)
    prompt = (
        f"Fragmentos de documentación:\n\n{context}\n\n"
        f"Pregunta del usuario: {question}\n\n"
        "Respuesta en español con citas [n]:"
    )

    client = get_client()
    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.2,
            ),
        )
    except errors.APIError as error:
        raise RuntimeError(
            f"Google AI rechazó la generación (código {error.code}): {error.message}"
        ) from error

    answer = (response.text or "").strip()
    if not answer or "SIN_EVIDENCIA" in answer:
        return {"answer": ABSTAIN_MESSAGE, "abstained": True}

    return {"answer": answer, "abstained": False}