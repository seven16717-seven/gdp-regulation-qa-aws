import json
import logging
import os
from pathlib import Path

from generators import get_generator
from rag import citation, find_clauses
from retrieve import BM25Retriever

logger = logging.getLogger()
logger.setLevel(logging.INFO)

TOP_K = int(os.environ.get("TOP_K", "3"))
MAX_QUESTION_LEN = 500
NOT_FOUND = "找不到相關條文"
CONFIRM = "以下是最相關的條文，請自行確認是否適用"

_chunks = json.loads((Path(__file__).parent / "chunks.json").read_text(encoding="utf-8"))


def _build_retriever():
    if os.environ.get("RETRIEVER", "bm25") == "vector":
        from embedders import get_embedder
        from vector_retrieve import VectorRetriever
        return VectorRetriever(
            _chunks,
            get_embedder(os.environ.get("EMBEDDER", "hash")),
            cache_dir=os.environ.get("VECTOR_CACHE", "vectors"),
        )
    return BM25Retriever(_chunks)


_retriever = _build_retriever()
_generator = get_generator(os.environ.get("GENERATOR", "none"))


def _response(status, payload):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps(payload, ensure_ascii=False),
    }


def _parse_question(event):
    if not isinstance(event, dict):
        return None
    data = event
    if "body" in event:
        body = event["body"]
        if isinstance(body, str):
            try:
                data = json.loads(body)
            except ValueError:
                return None
        else:
            data = body
    if not isinstance(data, dict):
        return None
    question = data.get("question")
    return question.strip() if isinstance(question, str) else None


def _log(question, clauses, status):
    # 只記問題長度，不記問題內容
    logger.info(json.dumps({"event": "ask", "question_len": len(question), "status": status,
                            "top_clause": citation(clauses[0]) if clauses else None}, ensure_ascii=False))


def lambda_handler(event, context):
    question = _parse_question(event)
    if not question:
        return _response(400, {"error": "請在請求內容提供 question 欄位"})
    if len(question) > MAX_QUESTION_LEN:
        return _response(400, {"error": f"問題長度不可超過 {MAX_QUESTION_LEN} 字"})

    clauses = find_clauses(question, _retriever, k=TOP_K)
    if not clauses:
        _log(question, clauses, "none")
        return _response(200, {"status": "none", "message": NOT_FOUND, "clauses": []})

    payload = {"status": "candidates", "message": CONFIRM,
               "clauses": [{"citation": citation(c), "text": c["text"]} for c in clauses]}
    if _generator:
        try:
            payload["draft_answer"] = _generator.generate(question, clauses)
        except Exception as e:
            code = getattr(e, "response", {}).get("Error", {}).get("Code", type(e).__name__)
            logger.error(json.dumps({"event": "generate_error", "code": code}, ensure_ascii=False))
            if code in ("ThrottlingException", "ServiceUnavailableException"):
                return _response(503, {"error": "服務目前忙碌，請稍後再試"})
            return _response(500, {"error": "系統發生錯誤，請稍後再試"})

    _log(question, clauses, "candidates")
    return _response(200, payload)
