"""API HTTP de DevDocs AI (FastAPI).

Endpoints:
    GET  /health  -> estado de la API y de ChromaDB
    POST /ingest  -> sube documentos (.md, .txt), los fragmenta e indexa
    POST /query   -> recupera top-k chunks y genera respuesta con citas
"""

from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from rag import store
from rag.chunking import chunk_document
from rag.embed import embed_documents, embed_query
from rag.generate import ABSTAIN_MESSAGE, generate_answer

app = FastAPI(title="DevDocs AI", version="1.0.0")

# Permite que Streamlit (localhost:8501) llame a FastAPI (localhost:8000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8501",
        "http://127.0.0.1:8501",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# Esquemas de entrada y salida
# =============================================================================

class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Pregunta del usuario")
    top_k: int = Field(default=4, ge=1, le=10, description="Número de chunks a recuperar")
    technology: str | None = Field(default=None, description="Filtro opcional por tecnología")
    version: str | None = Field(default=None, description="Filtro opcional por versión")


class Citation(BaseModel):
    id: str
    source: str
    text: str
    score: float
    title: str
    section: str
    technology: str
    version: str


class QueryResponse(BaseModel):
    answer: str
    citations: list[Citation]
    abstained: bool


class IngestResponse(BaseModel):
    documents_indexed: int
    chunks_indexed: int
    total_chunks: int


# =============================================================================
# Endpoints
# =============================================================================

@app.get("/health")
def health():
    try:
        total = store.count()
        return {"status": "ok", "chroma": "ok", "chunks_count": total}
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=f"ChromaDB no está disponible: {error}",
        ) from error


@app.post("/ingest", response_model=IngestResponse)
async def ingest(
    files: list[UploadFile] = File(...),
    technology: str = Form("custom"),
    version: str = Form("latest"),
    document_type: str = Form("guide"),
):
    if not files:
        raise HTTPException(status_code=400, detail="Debes subir al menos un archivo.")

    all_chunks = []
    documents_indexed = 0

    for uploaded in files:
        filename = uploaded.filename or "documento.txt"
        suffix = Path(filename).suffix.lower()
        if suffix not in {".md", ".txt"}:
            raise HTTPException(
                status_code=400,
                detail=f"Formato no soportado ({filename}). Usa archivos .md o .txt.",
            )

        raw = await uploaded.read()
        text = raw.decode("utf-8-sig", errors="replace").strip()
        if not text:
            continue

        document = {
            "technology": technology.strip().lower() or "custom",
            "version": version.strip() or "latest",
            "document_type": document_type.strip().lower() or "guide",
            "title": Path(filename).stem,
            "source_url": filename,
            "source_path": filename,
            "text": text,
        }
        chunks = chunk_document(document)
        if chunks:
            all_chunks.extend(chunks)
            documents_indexed += 1

    if not all_chunks:
        raise HTTPException(
            status_code=400,
            detail="No se pudo extraer texto indexable de los archivos enviados.",
        )

    texts_to_embed = [f"{c['section']}\n\n{c['text']}" for c in all_chunks]
    try:
        vectors = embed_documents(texts_to_embed)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    store.add_chunks(all_chunks, vectors)
    return IngestResponse(
        documents_indexed=documents_indexed,
        chunks_indexed=len(all_chunks),
        total_chunks=store.count(),
    )


@app.post("/query", response_model=QueryResponse)
def query(payload: QueryRequest):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="La pregunta no puede estar vacía.")

    if store.count() == 0:
        return QueryResponse(
            answer="El índice está vacío. Carga documentos primero para poder consultar.",
            citations=[],
            abstained=True,
        )

    tech = payload.technology.strip().lower() if payload.technology else None
    ver = payload.version.strip() if payload.version else None

    try:
        query_vector = embed_query(question)
        results = store.search(
            query_vector=query_vector,
            top_k=payload.top_k,
            technology=tech,
            version=ver,
        )
        generated = generate_answer(question, results)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    citations = [
        Citation(
            id=item["id"],
            source=item["source"],
            text=item["text"],
            score=item["score"],
            title=item["title"],
            section=item["section"],
            technology=item["technology"],
            version=item["version"],
        )
        for item in results
    ]

    return QueryResponse(
        answer=generated["answer"] if generated["answer"] else ABSTAIN_MESSAGE,
        citations=citations,
        abstained=generated["abstained"],
    )