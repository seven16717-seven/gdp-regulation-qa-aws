"""在 GDP 題組上比較檢索方式與拒答。

python evaluate.py                     基礎與困難題，只跑 BM25
python evaluate.py --embedder local    加上向量與 RRF 混合檢索
python evaluate.py --val               另外跑驗證題（設定決定之後才使用）
python evaluate.py --detail            列出每一題
python evaluate.py --check             低於最低標準時以錯誤結束（CI 使用）
"""
import argparse
import json
import sys
from pathlib import Path

from chunk import chunk_file
from hybrid_retrieve import HybridRetriever
from retrieve import BM25Retriever, tokenize

# 以下兩種拒答方法都評測過，效果不足，正式版沒有採用（見 README）
THRESHOLD = 0.25                      # 字詞涵蓋率
ANSWER_MIN, SUGGEST_MIN = 0.60, 0.30  # 向量相似度的三級回覆

# CI 的最低標準：正式版 BM25 前三名至少要命中的題數（目前的實測值）。
# 只看基礎與困難題；驗證題不參與，避免為了通過 CI 而針對驗證題調整。
MIN_TOP3 = {"basic": 12, "hard": 5}


def coverage(query, chunk):
    q = set(tokenize(query))
    if not q:
        return 0.0
    return len(q & set(tokenize(chunk["heading"] + " " + chunk["text"]))) / len(q)


def tier(score):
    return "answer" if score >= ANSWER_MIN else "suggest" if score >= SUGGEST_MIN else "none"


def load_chunks():
    return [c for p in sorted(Path("regulations").glob("*.md")) for c in chunk_file(p)]


def clause(chunk):
    return chunk["heading"].split(" ")[0]


def evaluate(ret, questions, detail=False):
    n = top1 = top3 = answered = refused = 0
    rr = 0.0
    for q in questions:
        res = ret.search(q["question"], k=len(ret.chunks))
        cov = coverage(q["question"], res[0][1])
        rank = None
        if q["clauses"]:
            n += 1
            rank = next(i for i, (_, c) in enumerate(res, 1) if clause(c) in q["clauses"])
            top1 += rank == 1
            top3 += rank <= 3
            rr += 1 / rank
            answered += cov >= THRESHOLD
        else:
            refused += cov < THRESHOLD
        if detail:
            print(f'  {q["id"]} 名次 {rank or "-":>3} 涵蓋率 {cov:.2f} '
                  f'第一名 {clause(res[0][1])} 標準 {"/".join(q["clauses"]) or "無答案"} | {q["question"]}')
    return top1, top3, n, rr / n, answered, refused, len(questions) - n


def report_tiers(ret, questions):
    """向量檢索的三級回覆：每一級各有幾題，以及內容對不對。"""
    rows = []
    for q in questions:
        res = ret.search(q["question"], k=3)
        hit = [clause(c) in q["clauses"] for _, c in res]
        rows.append((tier(res[0][0]), bool(q["clauses"]), hit[0], any(hit)))
    ans = [r for r in rows if r[0] == "answer"]
    sug = [r for r in rows if r[0] == "suggest"]
    non = [r for r in rows if r[0] == "none"]
    print(f"三級回覆（{ANSWER_MIN} / {SUGGEST_MIN}）")
    print(f"  直接回答 {len(ans)} 題：引用正確 {sum(r[2] for r in ans)}、"
          f"引用錯條 {sum(r[1] and not r[2] for r in ans)}、無答案卻回答 {sum(not r[1] for r in ans)}")
    print(f"  列出三條 {len(sug)} 題：含正確條文 {sum(r[3] for r in sug)}、"
          f"有答案但沒列到 {sum(r[1] and not r[3] for r in sug)}、本來就無答案 {sum(not r[1] for r in sug)}")
    print(f"  找不到   {len(non)} 題：無答案 {sum(not r[1] for r in non)}、有答案卻漏掉 {sum(r[1] for r in non)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", choices=["hash", "local", "bedrock"])
    ap.add_argument("--val", action="store_true")
    ap.add_argument("--detail", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    chunks = load_chunks()
    bm25 = BM25Retriever(chunks)
    retrievers = {"BM25": bm25}
    if args.embedder:
        from embedders import get_embedder
        from vector_retrieve import VectorRetriever
        vec = VectorRetriever(chunks, get_embedder(args.embedder))
        retrievers[f"向量（{args.embedder}）"] = vec
        retrievers["混合（RRF k=60）"] = HybridRetriever([bm25, vec])

    failed = []
    print(f"{len(chunks)} 段，拒答門檻 {THRESHOLD}")
    for name in ["basic", "hard"] + (["val"] if args.val else []):
        questions = json.loads(Path(f"evals/gdp_{name}.json").read_text(encoding="utf-8"))
        print(f"\n=== {name}（{len(questions)} 題）===")
        print("設定 | 第一名 | 前三名 | MRR | 有答案題作答 | 無答案題拒答")
        for label, ret in retrievers.items():
            t1, t3, n, mrr, a, r, m = evaluate(ret, questions, args.detail)
            print(f"{label} | {t1}/{n} | {t3}/{n} | {mrr:.2f} | {a}/{n} | {r}/{m}")
            if label == "BM25" and t3 < MIN_TOP3.get(name, 0):
                failed.append(f"{name}：前三名命中 {t3}，低於最低標準 {MIN_TOP3[name]}")
        if args.embedder:
            report_tiers(vec, questions)

    if args.check:
        if failed:
            print("\n未達最低標準\n" + "\n".join(failed))
            sys.exit(1)
        print("\n達到最低標準")


if __name__ == "__main__":
    main()
