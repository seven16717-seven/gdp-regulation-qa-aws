class HybridRetriever:
    """Reciprocal Rank Fusion of several retrievers. k is fixed at 60 and never tuned."""

    def __init__(self, retrievers, k=60):
        self.retrievers = retrievers
        self.k = k
        self.chunks = retrievers[0].chunks

    def search(self, query, k=3):
        scores, lookup = {}, {}
        for r in self.retrievers:
            for rank, (_, c) in enumerate(r.search(query, k=len(self.chunks)), 1):
                key = (c["file"], c["heading"])
                scores[key] = scores.get(key, 0.0) + 1.0 / (self.k + rank)
                lookup[key] = c
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return [(s, lookup[key]) for key, s in ranked[:k]]
