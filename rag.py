def find_clauses(question, retriever, k=3):
    """回傳最相關的 k 條；與問題沒有任何共同字詞的條文不列出。"""
    return [c for score, c in retriever.search(question, k=k) if score > 0]


def citation(chunk):
    """例：西藥優良運銷準則 附表六 6.3.2（退回品）"""
    number, _, title = chunk["heading"].partition(" ")
    parts = chunk["file"].split("-")
    table = f" {parts[1]}" if len(parts) > 2 else ""
    return f"西藥優良運銷準則{table} {number}" + (f"（{title}）" if title else "")
