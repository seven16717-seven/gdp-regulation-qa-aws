SYSTEM_PROMPT = (
    "你是知識庫問答助理。只能根據【資料】作答，不可使用資料以外的知識。"
    "如果資料沒有回答這個問題所需的資訊，只回答：找不到相關內容。"
    "有答案時，用簡短的繁體中文回答，並在最後標註來源，格式為 [來源：檔名 / 標題]。"
)


def build_user_message(question, passages):
    blocks = [f"[{i}] 來源：{c['file']} / {c['heading']}\n{c['text']}"
              for i, c in enumerate(passages, 1)]
    return "【資料】\n" + "\n\n".join(blocks) + f"\n\n【問題】\n{question}"


class BedrockGenerator:
    def __init__(self, region="ap-southeast-2", model_id="amazon.nova-micro-v1:0"):
        import boto3
        self.client = boto3.client("bedrock-runtime", region_name=region)
        self.model_id = model_id

    def generate(self, question, passages):
        resp = self.client.converse(
            modelId=self.model_id,
            system=[{"text": SYSTEM_PROMPT}],
            messages=[{"role": "user", "content": [{"text": build_user_message(question, passages)}]}],
            inferenceConfig={"maxTokens": 400, "temperature": 0.0},
        )
        return resp["output"]["message"]["content"][0]["text"]
