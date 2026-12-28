import sys

from rag import citation, find_clauses
from retrieve import load_retriever

question = " ".join(sys.argv[1:]) or input("請輸入問題：")
clauses = find_clauses(question, load_retriever())
if not clauses:
    print("找不到相關條文。")
else:
    print("以下是最相關的條文，請自行確認是否適用：")
    for i, c in enumerate(clauses, 1):
        print(f"\n[{i}] {citation(c)}\n{c['text']}")
