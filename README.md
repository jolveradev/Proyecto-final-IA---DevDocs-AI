# DevDocs AI

Chatbot que responde dudas técnicas sobre tecnologías de software (lenguajes,
frameworks, bases de datos y herramientas) usando una arquitectura **RAG**
(Retrieval-Augmented Generation): busca los fragmentos más relevantes de la
documentación oficial y genera la respuesta con **Gemini**, citando las fuentes.

Proyecto final de la materia de Inteligencia Artificial.

---

## ¿Qué problema resuelve?

Consultar documentación técnica extensa toma tiempo: hay que saber en qué página
buscar, leer secciones largas y comparar ejemplos. DevDocs AI agiliza esa tarea
con respuestas fundamentadas en la documentación, que incluyen **ejemplos de
código tomados de ella, con su fuente**.

Un modelo de lenguaje sin contexto puede **alucinar**: inventar funciones,
parámetros o versiones que suenan creíbles. En DevDocs AI:

- **Cada respuesta cita los fragmentos que usó**, así que el desarrollador puede
  comprobarla contra la documentación original. Las citas reducen el riesgo de
  información inventada y la hacen verificable, aunque no lo eliminan por
  completo: el modelo todavía puede interpretar mal un fragmento. Por eso se
  evalúa la fidelidad de las respuestas a sus fuentes.
- **Si la documentación no contiene la respuesta, el sistema se abstiene** en
  lugar de inventarla. La respuesta de `/query` lo indica con el campo
  `abstained`.

---

## Cómo funciona

### Diagrama de arquitectura

El funcionamiento de DevDocs AI se divide en dos fases:
la indexación de la documentación técnica y la consulta
mediante una arquitectura RAG.

```mermaid
flowchart TD
    subgraph INDEX["Fase 1: Indexación"]
        A["Documentación oficial"] --> B["Obtención y limpieza"]
        B --> C["Chunking"]
        C --> D["Embeddings - Google AI"]
        D --> E[("ChromaDB")]
    end

    subgraph QUERY["Fase 2: Consulta"]
        U["Usuario"] --> UI["Interfaz Streamlit"]
        UI --> API["Backend FastAPI"]
        API --> F["Embedding de la pregunta"]
        F --> G["Recuperación por similitud"]
        G --> H{"¿Contexto relevante?"}
        H -->|Sí| I["Construcción del prompt"]
        I --> J["Gemini"]
        J --> K["Respuesta con citas"]
        H -->|No| L["Abstención"]
        K --> M["Respuesta al usuario"]
        L --> M
    end

    E --> G

    classDef storage fill:#166534,stroke:#15803d,color:#fff
    classDef process fill:#1e40af,stroke:#2563eb,color:#fff
    classDef decision fill:#92400e,stroke:#d97706,color:#fff
    classDef output fill:#115e59,stroke:#0d9488,color:#fff

    class A,B,C,D,F,G,I,J,UI,API process
    class E storage
    class H decision
    class K,L,M output
```

---

## Stack

| Componente | Tecnología | Rol |
|---|---|---|
| Backend | **FastAPI** | API HTTP con los endpoints del sistema |
| Interfaz | **Streamlit** | Chat para el usuario; se comunica con FastAPI solo por HTTP |
| Base vectorial | **ChromaDB** | Almacena vectores, fragmentos y metadatos de forma persistente |
| Modelos | **Google AI (Gemini)** | Embeddings y generación de respuestas |

### Endpoints

| Endpoint | Propósito |
|---|---|
| `GET /health` | Comprueba que el servidor está activo |
| `/ingest` | Indexa documentación en ChromaDB |
| `/query` | Responde una pregunta con citas y el campo `abstained` |

---

## Estructura del repositorio

```
.
├── app/            # Backend FastAPI: endpoints (/health, /ingest, /query)
├── rag/            # Lógica RAG: chunking, embeddings, ChromaDB, recuperación y generación
├── ingestion/      # Scripts para obtener, limpiar e indexar la documentación
├── ui/             # Interfaz Streamlit (habla con FastAPI por HTTP)
├── data/           # Documentación técnica usada como fuente
├── evaluation/     # Preguntas de prueba y métricas
├── docs/           # Planeación, reporte y evidencias
├── requirements.txt
└── README.md
```

### ¿Por qué `rag/` está separado de `app/`?

`app/` es una capa delgada: recibe la petición HTTP, la valida y llama a `rag/`.
Toda la lógica del RAG vive en `rag/`, sin depender de FastAPI. Así:

- `ingestion/` y `evaluation/` reutilizan el mismo código sin levantar el
  servidor.
- La lógica se puede probar de forma aislada.
- Cambiar la interfaz o el framework web no obliga a reescribir el RAG.

---

## Cómo ejecutarlo (Windows / PowerShell)

Requiere **Python 3.11 o superior** (probado con Python 3.13) y Git.

1. **Clonar el repositorio y entrar a la carpeta**

   ```powershell
   git clone <URL-del-repositorio>
   cd <carpeta-del-repositorio>
   ```

2. **Crear y activar el entorno virtual**

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   El prompt debe mostrar `(.venv)`. En macOS o Linux se activa con
   `source .venv/bin/activate`.

3. **Instalar las dependencias**

   ```powershell
   pip install -r requirements.txt
   ```

4. **Configurar la clave de Google AI**

   Copia la plantilla `.env.example` a `.env` y escribe tu clave en
   `GOOGLE_API_KEY` (se obtiene en [Google AI Studio](https://aistudio.google.com/apikey)):

   ```powershell
   Copy-Item .env.example .env
   ```

5. **Indexar la documentación de la demo** (una sola vez, unos 15 minutos)

   ```powershell
   python -m ingestion.indexar javascript --type guide
   ```

6. **Iniciar la API**

   ```powershell
   uvicorn app.main:app --reload
   ```

7. **Iniciar la interfaz** (en otra terminal, con el entorno activado)

   ```powershell
   streamlit run ui/streamlit_app.py
   ```

8. **Comprobar que funciona**

   - http://127.0.0.1:8000/health debe responder `status: ok` y el número de chunks.
   - http://127.0.0.1:8000/docs muestra la documentación interactiva de la API.
   - http://localhost:8501 abre la interfaz: escribe una pregunta, por ejemplo
     "¿Qué es un closure?".

---

## Documentación fuente

La documentación ya está incluida en `data/docs/` (18 fuentes): JavaScript,
TypeScript, React, Node.js 26, Git (*Pro Git*), Docker, FastAPI, OpenAPI, Python,
Flask, Django, SQLAlchemy, Java, Spring Boot, Maven, PostgreSQL, MongoDB y Redis.
No necesitas descargarla para usar el proyecto.

Para actualizarla (requiere Git y el entorno virtual activo):

```powershell
python ingestion/descargar_docs.py react          # una fuente
python ingestion/descargar_docs.py react nodejs   # varias
python ingestion/descargar_docs.py --all          # todas
```

- Qué se descarga se define en `config/fuentes.yaml`.
- El script usa `git sparse-checkout` para traer solo las carpetas elegidas.
- Si la rama no cambió, la fuente se omite; `--force` obliga a descargarla.
- `data/docs/manifiesto.json` registra el commit y la fecha de cada fuente.
- Actualizar trae la versión más reciente de cada rama: revisa los cambios antes
  de subirlos.

### Limpieza

Implementada para las 18 fuentes:

```powershell
python -m ingestion.limpiar react          # una o varias fuentes
python -m ingestion.limpiar --all          # todas las que tienen limpieza
```

Genera `data/processed/<tecnología>.jsonl`, con un documento por línea y los
campos `technology`, `version`, `document_type`, `title`, `source_url`,
`source_path` y `text`. Quita las etiquetas propias de cada sitio y conserva los
ejemplos de código; en TypeScript solo retira o traduce las instrucciones que el
sitio usa dentro de ellos. Los archivos de `data/docs/` no se alteran.

Pro Git se convierte de AsciiDoc a Markdown. En Docker, los valores globales del
sitio están en `config/docker_params.yaml`: revísalos al actualizar esa fuente.
No se incluyen las tablas de compatibilidad con navegadores de JavaScript ni los
avisos de disponibilidad o suscripción de las páginas de Docker.

### Chunking

Divide los documentos limpios en fragmentos (*chunks*) para los embeddings:

```powershell
python -m ingestion.fragmentar git          # una o varias fuentes
python -m ingestion.fragmentar --all        # todas las de data/processed/
```

Genera `data/chunks/<tecnología>.jsonl` (64 052 chunks en total, de las 18
fuentes) con los campos
`chunk_id`, `chunk_index`, `technology`, `version`, `document_type`, `title`,
`section`, `source_url`, `source_path` y `text`. La lógica está en
`rag/chunking.py`:

- Corta por títulos y guarda la ruta en `section` (por ejemplo, `Instalar > Linux`).
- Apunta a 1800 caracteres por chunk, con un máximo de 2500 (el modelo
  `gemini-embedding-001` admite 2048 tokens).
- No parte los bloques de código; si uno supera el máximo, cada parte lleva su
  propia cerca de apertura y de cierre.
- Repite unos 300 caracteres entre chunks consecutivos de una misma sección.
- Las secciones de menos de 900 caracteres se unen con su vecina.

Los tamaños se pueden cambiar con `--target`, `--max` y `--overlap`.

### Embeddings e indexación (ChromaDB)

Calcula los embeddings con `gemini-embedding-001` y guarda los chunks en
`chroma/` (no se sube a GitHub). Requiere la clave `GOOGLE_API_KEY` en `.env`:

```powershell
python -m ingestion.indexar javascript --type guide    # unos 15 minutos
python -m ingestion.buscar "¿Qué es un closure?"       # prueba la búsqueda
```

Repetir el comando es seguro: salta los chunks que ya están guardados. Con la
cuota gratuita de Google no se pueden indexar las 18 fuentes completas (64 052
chunks); para la demo se indexa la guía de JavaScript (622 chunks). El estado de
cada etapa está en [rag/README.md](rag/README.md).

### Licencias de la documentación

El contenido de `data/docs/` pertenece a sus autores y **no está cubierto por la
licencia de este repositorio**. Consulta
[data/docs/ATRIBUCION.md](data/docs/ATRIBUCION.md).

---

## Demostración del programa

Video demostrativo del funcionamiento de DevDocs AI.

[![Demostración de DevDocs AI](https://img.youtube.com/vi/39wKVdHmP8c/0.jpg)](https://www.youtube.com/watch?v=39wKVdHmP8c)

## Equipo

| Integrante | 
|---|
| Jorge Olvera Piña | 
| Luis Kumul Varguez | 
| Raúl Kumul Varguez | 
