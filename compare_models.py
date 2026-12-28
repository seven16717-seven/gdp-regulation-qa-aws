"""比較嵌入模型。預設只用開發題；選定後才以 --final 跑一次第二組驗證題。

python compare_models.py
python compare_models.py --final bge vector
"""
import json
import sys
from pathlib import Path

from embedders import get_embedder
from evaluate import evaluate, load_chunks
from hybrid_retrieve import HybridRetriever
from retrieve import BM25Retriever
from vector_retrieve import VectorRetriever

chunks = load_chunks()
bm25 = BM25Retriever(chunks)
load = lambda n: json.loads(Path(f"evals/gdp_{n}.json").read_text(encoding="utf-8"))


def row(label, ret, names, detail=False):
    cells, top3, rr, total = [], 0, 0.0, 0
    for n in names:
        t1, t3, k, mrr, *_ = evaluate(ret, load(n), detail)
        cells.append(f"{n} {t1}/{k} {t3}/{k} {mrr:.2f}")
        top3, rr, total = top3 + t3, rr + mrr * k, total + k
    print(f"{label} | " + " | ".join(cells) + f" | 合計前三 {top3}/{total}、MRR {rr / total:.3f}", flush=True)


if "--final" in sys.argv:
    model, mode = sys.argv[-2:]
    vec = VectorRetriever(chunks, get_embedder(model))
    row("BM25", bm25, ["val2"])
    row(f"{model} {mode}", vec if mode == "vector" else HybridRetriever([bm25, vec]), ["val2"], True)
else:
    print("設定 | 各題組：第一名 前三名 MRR | 合計")
    row("BM25", bm25, ["basic", "hard"])
    for m in ["local", "bge", "e5"]:
        vec = VectorRetriever(chunks, get_embedder(m))
        row(f"{m} vector", vec, ["basic", "hard"])
        row(f"{m} hybrid", HybridRetriever([bm25, vec]), ["basic", "hard"])
