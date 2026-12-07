"""Interfaz web de DevDocs AI en Streamlit.

Habla con FastAPI únicamente por HTTP (httpx); no accede directamente a
ChromaDB ni a Google AI.
"""

import os

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")

st.set_page_config(
    page_title="DevDocs AI — Asistente RAG",
    page_icon="📚",
    layout="wide",
)

st.title("DevDocs AI")
st.caption("Consulta fundamentada en documentación técnica oficial con citas y abstención")


def fetch_health() -> dict | None:
    try:
        response = httpx.get(f"{API_URL}/health", timeout=5.0)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        return None


health_data = fetch_health()

with st.sidebar:
    st.header("Estado del sistema")
    if health_data is None:
        st.error(f"API no disponible en `{API_URL}`. Levanta Uvicorn en el puerto 8000.")
    else:
        chunks_total = health_data.get("chunks_count", 0)
        st.success(f"API conectada · Chunks indexados: **{chunks_total}**")
        if chunks_total == 0:
            st.warning("El índice está vacío. Sube documentos en la pestaña 'Cargar documentos'.")

    st.divider()
    st.subheader("Parámetros de consulta")
    top_k = st.slider("Fragmentos (top_k)", min_value=1, max_value=10, value=4)
    tech_filter = st.text_input(
        "Filtrar por tecnología (opcional)",
        placeholder="ej. fastapi, python, django",
    ).strip().lower()
    version_filter = st.text_input(
        "Filtrar por versión (opcional)",
        placeholder="ej. 3.13, 5.2, latest",
    ).strip()


tab_query, tab_ingest = st.tabs(["💬 Consultar", "📥 Cargar documentos"])

with tab_query:
    question = st.text_area(
        "Escribe tu pregunta técnica",
        height=90,
        placeholder="Ej. ¿Cómo funciona la inyección de dependencias con Depends en FastAPI?",
    )

    if st.button("Consultar", type="primary", disabled=(health_data is None)):
        if not question.strip():
            st.warning("La pregunta no puede estar en blanco.")
        else:
            payload = {
                "question": question.strip(),
                "top_k": top_k,
                "technology": tech_filter or None,
                "version": version_filter or None,
            }
            try:
                with st.spinner("Recuperando evidencia y generando respuesta..."):
                    res = httpx.post(f"{API_URL}/query", json=payload, timeout=60.0)
                if res.status_code >= 400:
                    detail = res.json().get("detail", res.text)
                    st.error(f"Error de la API ({res.status_code}): {detail}")
                else:
                    data = res.json()
                    if data.get("abstained"):
                        st.info(f"**Abstención:** {data.get('answer', '')}")
                    else:
                        st.markdown("### Respuesta")
                        st.markdown(data.get("answer", ""))

                    citations = data.get("citations", [])
                    if citations:
                        st.markdown("### Fragmentos recuperados y citas")
                        for idx, item in enumerate(citations, start=1):
                            header = (
                                f"[{idx}] score {item.get('score', 0):.4f} · "
                                f"{item.get('technology', '')} — "
                                f"{item.get('title', '')} > {item.get('section', '')}"
                            )
                            with st.expander(header, expanded=(idx == 1 and not data.get("abstained"))):
                                st.markdown(f"**Origen:** {item.get('source', '')}")
                                st.text(item.get("text", ""))
            except httpx.HTTPError as exc:
                st.error(f"No se pudo conectar con la API en `{API_URL}`: {exc}")

with tab_ingest:
    st.subheader("Indexar nuevos documentos (.md o .txt)")
    col1, col2, col3 = st.columns(3)
    with col1:
        ingest_tech = st.text_input("Tecnología", value="custom", key="ingest_tech")
    with col2:
        ingest_ver = st.text_input("Versión", value="latest", key="ingest_ver")
    with col3:
        ingest_type = st.text_input("Tipo de documento", value="guide", key="ingest_type")

    uploaded_files = st.file_uploader(
        "Selecciona uno o más archivos",
        type=["md", "txt"],
        accept_multiple_files=True,
    )

    if st.button("Indexar archivos", disabled=(health_data is None)):
        if not uploaded_files:
            st.warning("Selecciona al menos un archivo `.md` o `.txt` antes de indexar.")
        else:
            multipart_files = [
                ("files", (f.name, f.getvalue(), "text/plain; charset=utf-8"))
                for f in uploaded_files
            ]
            form_data = {
                "technology": ingest_tech.strip() or "custom",
                "version": ingest_ver.strip() or "latest",
                "document_type": ingest_type.strip() or "guide",
            }
            try:
                with st.spinner("Fragmentando, calculando embeddings e indexando en ChromaDB..."):
                    res = httpx.post(
                        f"{API_URL}/ingest",
                        files=multipart_files,
                        data=form_data,
                        timeout=120.0,
                    )
                if res.status_code >= 400:
                    detail = res.json().get("detail", res.text)
                    st.error(f"Error al indexar ({res.status_code}): {detail}")
                else:
                    info = res.json()
                    st.success(
                        f"Indexación completada: **{info['documents_indexed']}** documento(s) y "
                        f"**{info['chunks_indexed']}** chunk(s) añadidos "
                        f"(total en índice: **{info['total_chunks']}**)."
                    )
            except httpx.HTTPError as exc:
                st.error(f"Error de conexión con `{API_URL}`: {exc}")