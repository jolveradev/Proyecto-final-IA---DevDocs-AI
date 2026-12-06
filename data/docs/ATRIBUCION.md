# Atribución de la documentación

El contenido de las subcarpetas de `data/docs/` **no es obra de este proyecto**
y **no está cubierto por la licencia del repositorio**. Cada carpeta conserva la
licencia de su fuente. Los textos de licencia están en `licencias/`.

Los archivos de `data/processed/` y `data/chunks/` son versiones **modificadas**
de esta documentación (los segundos, además, divididos en fragmentos): se separó el encabezado, se quitaron las etiquetas y comentarios
del sitio, se añadieron marcas como "Note:" y se cambió el formato de las anclas.
En TypeScript, además, las tablas y ejemplos en HTML se convirtieron a texto y se
quitaron o tradujeron instrucciones para el sitio dentro de los ejemplos de
código. En Node.js, los datos de versión se convirtieron en texto y se quitó la
lista de definiciones de enlaces. En JavaScript, las macros de MDN se
convirtieron a texto o se quitaron junto con las secciones que genera el sitio.
Los exponentes y fórmulas se reescribieron como texto. En Docker se insertaron
los fragmentos compartidos y los valores del sitio, los códigos de formato se
convirtieron a texto o se quitaron y los tokens de ejemplo de Swarm se
reemplazaron por un marcador. Pro Git se convirtió de AsciiDoc a Markdown y se
dividió por secciones. Las versiones modificadas conservan la licencia de su
fuente.
En FastAPI se insertaron los ejemplos de código desde docs_src/, se quitaron bloques de mkdocstrings y se convirtieron las directivas de MkDocs. En OpenAPI se conservó únicamente la especificación 3.1.2 sin su tabla de contenidos inicial. Python, Flask, Django y SQLAlchemy se convirtieron de reStructuredText/Sphinx a Markdown limpio.

DevDocs AI es un proyecto universitario sin fines comerciales, sin afiliación ni
respaldo de los autores de estas fuentes.

| Carpeta | Obra y autores | Origen | Licencia |
|---|---|---|---|
| `javascript/` | MDN Web Docs, por Mozilla Contributors | [mdn/content](https://github.com/mdn/content) | Texto: [CC BY-SA 2.5](https://creativecommons.org/licenses/by-sa/2.5/). Ejemplos de código: CC0 o MIT según su fecha (ver `licencias/javascript-LICENSE.md`) |
| `typescript/` | TypeScript Documentation, por Microsoft y colaboradores | [microsoft/TypeScript-Website](https://github.com/microsoft/TypeScript-Website) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); código: ver `licencias/typescript-LICENSE-CODE` |
| `react/` | React Documentation, por Meta y colaboradores | [reactjs/react.dev](https://github.com/reactjs/react.dev) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `nodejs/` | Node.js API Documentation, por Node.js contributors | [nodejs/node](https://github.com/nodejs/node) | MIT y avisos incluidos en `licencias/nodejs-LICENSE` |
| `git/` | *Pro Git*, 2.ª edición, por Scott Chacon y Ben Straub | [progit/progit2](https://github.com/progit/progit2) | [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/) (no comercial) |
| `docker/` | Docker Documentation, por Docker, Inc. y colaboradores | [docker/docs](https://github.com/docker/docs) | [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| `fastapi/` | FastAPI Documentation, por Sebastián Ramírez y colaboradores | [fastapi/fastapi](https://github.com/fastapi/fastapi) | MIT (ver `licencias/fastapi-LICENSE`) |
| `openapi/` | OpenAPI Specification 3.1.2, por OpenAPI Initiative | [OAI/OpenAPI-Specification](https://github.com/OAI/OpenAPI-Specification) | [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) (ver `licencias/openapi-LICENSE`) |
| `python/` | Python 3.13 Documentation, por Python Software Foundation | [python/cpython](https://github.com/python/cpython) | PSF-2.0 (ver `licencias/python-LICENSE`) |
| `flask/` | Flask Documentation, por Pallets | [pallets/flask](https://github.com/pallets/flask) | BSD-3-Clause (ver `licencias/flask-LICENSE`) |
| `django/` | Django 5.2 Documentation, por Django Software Foundation | [django/django](https://github.com/django/django) | BSD-3-Clause (ver `licencias/django-LICENSE`) |
| `sqlalchemy/` | SQLAlchemy 2.0 Documentation, por SQLAlchemy authors | [sqlalchemy/sqlalchemy](https://github.com/sqlalchemy/sqlalchemy) | MIT (ver `licencias/sqlalchemy-LICENSE`) |