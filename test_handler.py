import json

import handler


def call(event):
    r = handler.lambda_handler(event, None)
    return r["statusCode"], json.loads(r["body"])


def check(name, cond):
    print(("通過 " if cond else "失敗 ") + name)
    assert cond, name


Q = "庫存應依照什麼原則出貨？"

# 1 直接呼叫與 API Gateway 格式
s, b = call({"question": Q})
check("直接格式：回 200 並列出三條", s == 200 and b["status"] == "candidates" and len(b["clauses"]) == 3)
check("第一條為 5.5.4，出處含附表與條號", b["clauses"][0]["citation"] == "西藥優良運銷準則 附表五 5.5.4（儲存）")
check("提醒使用者自行確認", "請自行確認" in b["message"])
check("API Gateway 格式：結果相同", call({"body": json.dumps({"question": Q})}) == (s, b))

# 2 沒有任何共同字詞
s, b = call({"question": "hello world"})
check("沒有相關字詞：不列條文", s == 200 and b["status"] == "none" and b["clauses"] == [])
check("只有標點符號：不當機", all(call({"question": q})[1]["status"] == "none" for q in ("。。。", "?")))

# 3 輸入驗證
check("缺少 question：400", call({})[0] == 400)
check("body 不是 JSON：400", call({"body": "不是json"})[0] == 400)
check("問題過長：400", call({"question": "問" * 501})[0] == 400)


# 4 開啟生成器時的錯誤處理
class Throttle(Exception):
    response = {"Error": {"Code": "ThrottlingException"}}


class Stub:
    def __init__(self, result):
        self.result = result

    def generate(self, question, passages):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


handler._generator = Stub("草稿")
check("生成成功：附草稿並保留條文", call({"question": Q})[1].get("draft_answer") == "草稿"
      and len(call({"question": Q})[1]["clauses"]) == 3)
handler._generator = Stub(Throttle())
check("節流：回 503", call({"question": Q})[0] == 503)
handler._generator = Stub(RuntimeError("內部細節不應外洩"))
s, b = call({"question": Q})
check("未知錯誤：回 500 且不洩漏細節", s == 500 and "內部細節" not in json.dumps(b, ensure_ascii=False))
handler._generator = None

print("\n全部通過")
