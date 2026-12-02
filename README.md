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

El sistema tiene dos fases:

**Indexación** (se ejecuta al cargar o actualizar la documentación)

1. **Obtención y limpieza:** se obtiene la documentación técnica y se extrae su
   texto, sin menús ni contenido ajeno.
2. **Chunking:** el texto se divide en fragmentos por secciones y encabezados,
   sin cortar los bloques de código a la mitad.
3. **Embeddings:** cada fragmento se convierte en un vector con el modelo de
   embeddings de Google AI.
4. **Almacenamiento:** los vectores, el texto y sus metadatos (tecnología,
   versión, sección y URL de origen) se guardan en **ChromaDB**.

**Consulta** (se ejecuta en cada pregunta)

5. **Recuperación:** la pregunta se convierte en vector con el mismo modelo y se
   buscan los fragmentos más cercanos, filtrando por tecnología y versión. Si
   ninguno es suficientemente relevante, el sistema se abstiene.
6. **Generación:** **Gemini** recibe la pregunta y solo los fragmentos
   recuperados, y responde citando las fuentes.

```
Documentación → limpieza → chunks → embeddings → ChromaDB
                                                     │
Pregunta → embedding → recuperación ─────────────────┘
                            │
                            ▼
                Gemini → respuesta + citas (o abstención)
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

5. **Iniciar el servidor**

   ```powershell
   uvicorn app.main:app --reload
   ```

6. **Comprobar que funciona**

   - http://127.0.0.1:8000/health debe responder `{"status":"ok"}`.
   - http://127.0.0.1:8000/docs muestra la documentación interactiva de la API.

---

## Equipo

| Integrante | 
|---|
| Jorge Olvera Piña | 
| Luis Kumul Varguez | 
| Raúl Kumul Varguez | 
