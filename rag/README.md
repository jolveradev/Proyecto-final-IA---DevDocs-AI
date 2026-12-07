# rag/

Lógica del RAG, una pieza por etapa: chunking, embeddings, almacenamiento en
ChromaDB y generación con Gemini. Esta carpeta no depende de FastAPI: la usan
`app/`, `ingestion/` y `evaluation/`.

## Estado

| Etapa | Archivo | Estado |
|---|---|---|
| Descargar la documentación | `ingestion/descargar_docs.py` | Hecho |
| Limpiar | `ingestion/limpiar.py`, `ingestion/limpieza/` | Hecho |
| Chunking | `rag/chunking.py`, `ingestion/fragmentar.py` | Hecho (64 052 chunks de 18 fuentes en `data/chunks/`) |
| Embeddings con Google AI | `rag/embed.py` | Hecho |
| Guardar y buscar en ChromaDB | `rag/store.py`, `ingestion/indexar.py` | Hecho |
| Generar la respuesta con Gemini | `rag/generate.py` | Hecho |
| API: `/health`, `/ingest`, `/query` | `app/main.py` | Hecho |
| Interfaz Streamlit | `ui/streamlit_app.py` | Hecho |
| Evaluación | `evaluation/` | Parcial: `evaluation/evaluar.py` solo mide la recuperación |

## Cómo dejar funcionando lo que ya está

Desde la carpeta del proyecto, en PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env        # y pega tu GOOGLE_API_KEY en .env
python -m ingestion.indexar javascript --type guide   # tarda unos 15 minutos
python -m ingestion.buscar "¿Qué es un closure?" --top-k 3
```

- `chroma/` (la base de vectores) **no se sube a GitHub**: cada persona la genera
  con su propia clave. Repetir `indexar` es seguro: salta lo que ya está guardado.
- La clave va **solo** en `.env`. Cada persona usa su propio proyecto de Google AI
  Studio, y los límites de cuota se ven en https://aistudio.google.com/rate-limit.

## Cómo usar las piezas desde la API

```python
from rag.embed import embed_documents, embed_query
from rag import store
from rag.chunking import chunk_document

# 1) Buscar: el vector de la pregunta -> los chunks más parecidos
results = store.search(embed_query("¿Qué es un closure?"), top_k=4,
                       technology="javascript", version=None)
# Cada resultado: id, text, score (1 = igual), source (URL), title, section,
# technology, version, document_type, source_path

# 2) Indexar un archivo subido por el usuario (para /ingest)
document = {"technology": "...", "version": "...", "document_type": "guide",
            "title": "...", "source_url": "...", "source_path": "...", "text": "..."}
chunks = chunk_document(document)
store.add_chunks(chunks, embed_documents([c["section"] + "\n\n" + c["text"] for c in chunks]))
```

## Requisitos (para revisar lo ya hecho)

- `/query` recibe `question` y, opcionalmente, `top_k`, y devuelve `answer`,
  `citations` (con `id`, `source`, `text` y `score`) y `abstained`. Una pregunta
  fuera del corpus **no** debe dar error 500: debe abstenerse.
- `generate.py`: el prompt lleva los chunks numerados `[1]`, `[2]`... y pide
  responder **solo** con esa evidencia, en español y con citas. No se arma la
  respuesta pegando chunks a mano.
- **Abstención**: si el mejor `score` queda por debajo de un umbral, se responde
  "no tengo evidencia suficiente" **sin llamar a Gemini** (así tampoco gasta cuota).
  Hay que documentar la regla en el README principal.
- Streamlit solo habla con FastAPI por HTTP (`httpx` ya está instalado); nunca
  con ChromaDB ni con Google AI directamente.
- El mismo modelo (`gemini-embedding-001`) vectoriza documentos y preguntas.
  No se usa el modelo de embeddings que trae Chroma.
- Pregunta imposible para la demo: una cuyo tema no esté en el corpus (por
  ejemplo, "¿Cómo configurar el motor de físicas PhysX en Unreal Engine 5?").
  Ojo: "list comprehension en Python" ya **no** sirve, porque Python está indexado.

## Umbral para abstenerse: primeras mediciones

Con la guía de JavaScript indexada (622 chunks), la similitud (`score`) del mejor
resultado fue:

| Tipo | Pregunta | Mejor score | ¿Encontró el documento correcto? |
|---|---|---|---|
| Del corpus | ¿Qué es un closure y para qué sirve? | 0,748 | Sí ("Closures") |
| Del corpus | ¿Cómo se encadenan promesas con then? | 0,771 | Sí ("Using promises > Chaining") |
| Del corpus | ¿Cómo funciona la herencia por prototipos? | 0,742 | Sí ("Inheritance and the prototype chain") |
| Imposible (medida cuando solo estaba JavaScript) | ¿Cómo hago una list comprehension en Python? | 0,596 | No hay respuesta: debe abstenerse |
| Imposible (con JavaScript y Python indexados) | ¿Cómo configurar el motor de físicas PhysX en Unreal Engine 5? | 0,554 | No hay respuesta: se abstuvo sin llamar a Gemini |

Un texto sin relación **no da 0**: ronda 0,6. Por eso el `min_score = 0,05` del
ejemplo no sirve aquí. Un punto de partida razonable es **0,65**,
pero son solo cuatro preguntas: hay que recalibrarlo con más preguntas (también
imposibles) en la etapa de evaluación.

## Cuotas del plan gratuito (según el panel de AI Studio de quien indexó; confirma el tuyo)

| Modelo | Por minuto | Tokens por minuto | Por día |
|---|---|---|---|
| `gemini-embedding-001` | 100 | 30 000 | 1000 |
| Gemini Flash (generación) | 5 | 250 000 | **20** |

Cada pregunta gasta una petición de embedding y, si no se abstiene, una de
generación: con 20 al día hay que ahorrar las pruebas de generación.
