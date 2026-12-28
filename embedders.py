import json
import math
import time
import zlib

from retrieve import tokenize


class HashEmbedder:
    """測試用：把字詞雜湊進固定維度，只用來驗證流程，沒有語意理解。"""
    name = "hash256"

    def __init__(self, dims=256):
        self.dims = dims

    def embed(self, text):
        vec = [0.0] * self.dims
        for t in tokenize(text):
            vec[zlib.crc32(t.encode("utf-8")) % self.dims] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


class BedrockEmbedder:
    name = "titan-v2-512"

    def __init__(self, region="ap-southeast-2", dims=512):
        import boto3
        self.client = boto3.client("bedrock-runtime", region_name=region)
        self.dims = dims

    def embed(self, text):
        resp = self.client.invoke_model(
            modelId="amazon.titan-embed-text-v2:0",
            body=json.dumps({"inputText": text, "dimensions": self.dims, "normalize": True}),
            contentType="application/json",
            accept="application/json",
        )
        time.sleep(0.5)
        return json.loads(resp["body"].read())["embedding"]



class LocalEmbedder:
    """本機開源嵌入模型（支援中文，384 維），不需呼叫雲端 API。"""
    name = "minilm-multi-384"

    def __init__(self, model="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model)

    def embed(self, text):
        return self.model.encode(text, normalize_embeddings=True).tolist()


class SentenceEmbedder:
    """其他本機模型。查詢與條文依各模型的規定加上不同前綴。"""
    SPECS = {
        "bge": ("BAAI/bge-small-zh-v1.5", "为这个句子生成表示以用于检索相关文章：", ""),
        "e5": ("intfloat/multilingual-e5-small", "query: ", "passage: "),
    }

    def __init__(self, key):
        from sentence_transformers import SentenceTransformer
        repo, self.query_prefix, self.passage_prefix = self.SPECS[key]
        self.name = repo.split("/")[1]
        self.model = SentenceTransformer(repo)

    def embed(self, text):
        return self.model.encode(self.passage_prefix + text, normalize_embeddings=True).tolist()

    def embed_query(self, text):
        return self.model.encode(self.query_prefix + text, normalize_embeddings=True).tolist()


def get_embedder(name):
    if name in SentenceEmbedder.SPECS:
        return SentenceEmbedder(name)
    if name == "hash":
        return HashEmbedder()
    if name == "bedrock":
        return BedrockEmbedder()
    if name == "local":
        return LocalEmbedder()
    raise ValueError("嵌入模型只能是 hash、local、bge、e5 或 bedrock")
