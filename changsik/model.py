"""모델 만드는 곳. .env 의 MODEL 만 바꾸면 전부 바뀜"""
import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

from . import paths

load_dotenv(paths.ROOT / ".env")

# LangSmith 키 없으면 trace 끔. 켜놓고 키 없으면 실행할 때마다 경고 뜸
if not os.getenv("LANGSMITH_API_KEY"):
    os.environ["LANGSMITH_TRACING"] = "false"


def get_model():
    """모델 하나 만들어 줌. 메인 · 하위 에이전트 · 패턴 뽑기 전부 이거 씀"""
    name = os.getenv("MODEL", "anthropic:claude-haiku-5-5")
    kw = {}
    # 원래 temperature 0 으로 고정하려 했는데 haiku-5-5 는 temperature 를 아예 안 받음 (400 에러)
    # 그래서 흔들림은 코드 쪽에서 막음: 인용 대조, item_id 고정, 지적 규칙은 전부 코드가 판정
    # 다른 모델 쓸 때 고정하고 싶으면 .env 에 MODEL_TEMPERATURE=0
    if os.getenv("MODEL_TEMPERATURE"):
        kw["temperature"] = float(os.getenv("MODEL_TEMPERATURE"))
    ws = os.getenv("ANTHROPIC_WORKSPACE_ID")
    if name.startswith("anthropic:") and ws:
        # 작업공간에 안 묶인 키는 이 헤더 있어야 통과함
        kw["default_headers"] = {"anthropic-workspace-id": ws}
    return init_chat_model(name, **kw)
