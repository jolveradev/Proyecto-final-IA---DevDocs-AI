"""Evaluación de recuperación sobre evaluation/preguntas_integrante1.json.

Usa únicamente embed_query + store.search (0 peticiones de generación),
reportando el mejor score, si coincide con la fuente esperada y cómo se
comportaría frente al umbral de abstención.
"""

import argparse
import json
from pathlib import Path

from rag import store
from rag.embed import embed_query
from rag.generate import MIN_SCORE

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATASET = PROJECT_ROOT / "evaluation" / "preguntas_integrante1.json"


def main() -> None:
    parser = argparse.ArgumentParser(description="Evalúa recuperación con preguntas de prueba.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument("--threshold", type=float, default=MIN_SCORE)
    args = parser.parse_args()

    if store.count() == 0:
        raise SystemExit("ChromaDB está vacío. Indexa documentos primero.")

    items = json.loads(args.dataset.read_text(encoding="utf-8"))
    print(f"Evaluando {len(items)} preguntas (top_k={args.top_k}, umbral={args.threshold})\n")

    for item in items:
        q = item["question"]
        tech = item.get("technology")
        in_domain = bool(item.get("in_domain", True))
        hint = item.get("expected_source_hint")

        results = store.search(embed_query(q), top_k=args.top_k, technology=tech)
        if not results:
            print(f"[{item['id']}] sin resultados para tech={tech!r}")
            continue

        top = results[0]
        abstained_pred = top["score"] < args.threshold
        hint_ok = (hint in top["source"]) if hint else None

        status = "OK"
        if in_domain and abstained_pred:
            status = "REVISAR (falsa abstención)"
        elif not in_domain and not abstained_pred:
            status = "REVISAR (no se abstuvo)"
        elif in_domain and hint_ok is False:
            status = "REVISAR (fuente distinta)"

        print(
            f"[{item['id']}] score={top['score']:.4f} | abstained={abstained_pred} | "
            f"hint_match={hint_ok} | {status}"
        )
        print(f"    Pregunta: {q}")
        print(f"    Top-1: {top['source']} ({top['title']} > {top['section']})\n")


if __name__ == "__main__":
    main()