import json
from pathlib import Path


class VectorRetriever:
    def __init__(self, chunks, embedder, cache_dir="vectors"):
        self.chunks = chunks
        self.embedder = embedder
        Path(cache_dir).mkdir(exist_ok=True)
        self.path = Path(cache_dir) / f"{embedder.name}.json"
        self.cache = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.vecs = [self._get(c["heading"] + "\n" + c["text"]) for c in chunks]
        self._save()

    def _get(self, text, query=False):
        # 查詢與條文前綴不同的模型，快取也要分開
        embed_query = getattr(self.embedder, "embed_query", None) if query else None
        key = "query::" + text if embed_query else text
        if key not in self.cache:
            self.cache[key] = (embed_query or self.embedder.embed)(text)
        return self.cache[key]

    def _save(self):
        self.path.write_text(json.dumps(self.cache, ensure_ascii=False), encoding="utf-8")

    def search(self, query, k=3):
        q = self._get(query, query=True)
        self._save()
        scored = [(sum(a * b for a, b in zip(q, v)), c) for v, c in zip(self.vecs, self.chunks)]
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:k]
