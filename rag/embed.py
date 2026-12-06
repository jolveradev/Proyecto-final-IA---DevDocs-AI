"""Embeddings con Google AI: convierte texto en una lista de números (un vector).

Un embedding resume el SIGNIFICADO de un texto: dos textos que hablan de lo
mismo dan vectores parecidos, aunque estén en idiomas distintos. Así, en lugar
de buscar palabras iguales, el RAG busca textos que significan algo parecido a
la pregunta.

Reglas del enunciado:
    - El MISMO modelo vectoriza los documentos y las preguntas.
    - Los vectores salen de Google AI, no de un modelo local.
"""

import os

from dotenv import load_dotenv        # lee el archivo .env y carga la clave
from google import genai              # cliente oficial de Google AI
from google.genai import errors, types

MODEL = "gemini-embedding-001"

# Cuántos textos se mandan en cada llamada. Si hay más, se envían en varias
BATCH_SIZE = 20


def get_client() -> genai.Client:
    """Crea el cliente de Google AI con la clave guardada en .env."""
    load_dotenv()                                # busca .env y lo carga
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Falta GOOGLE_API_KEY. Pégala en el archivo .env "
            "(se obtiene en https://aistudio.google.com/apikey)."
        )
    return genai.Client(api_key=api_key)


def embed_texts(texts: list[str], task_type: str) -> list[list[float]]:
    """Devuelve un vector por cada texto, en el mismo orden.

    task_type le dice al modelo para qué se usará el vector:
        "RETRIEVAL_DOCUMENT"  textos que se guardan para buscar en ellos
        "RETRIEVAL_QUERY"     la pregunta del usuario
    """
    if not texts:
        return []
    client = get_client()
    config = types.EmbedContentConfig(task_type=task_type)

    vectors = []
    # Recorremos los textos de BATCH_SIZE en BATCH_SIZE (texts[0:20], texts[20:40]...)
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start:start + BATCH_SIZE]
        try:
            response = client.models.embed_content(
                model=MODEL, contents=batch, config=config
            )
        except errors.APIError as error:
            # 429 = demasiadas peticiones (se agotó la cuota); 400/403 = clave mala
            raise RuntimeError(
                f"Google AI rechazó la petición (código {error.code}): {error.message}"
            ) from error
        vectors.extend(item.values for item in response.embeddings)
    return vectors


def embed_documents(texts: list[str]) -> list[list[float]]:
    """Vectores de los chunks que se van a guardar."""
    return embed_texts(texts, "RETRIEVAL_DOCUMENT")


def embed_query(question: str) -> list[float]:
    """Vector de la pregunta del usuario."""
    return embed_texts([question], "RETRIEVAL_QUERY")[0]

