import os


def get_generator(name):
    """none：只列出條文，不產生文字。bedrock：由模型根據條文作答。"""
    if name == "none":
        return None
    if name == "bedrock":
        from generate import BedrockGenerator
        return BedrockGenerator(
            region=os.environ.get("BEDROCK_REGION", "us-east-1"),
            model_id=os.environ.get("MODEL_ID", "us.amazon.nova-micro-v1:0"),
        )
    raise ValueError("GENERATOR 只能是 none 或 bedrock")
