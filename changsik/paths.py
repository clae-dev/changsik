"""폴더 위치 모아둔 곳. 경로 바뀌면 여기만 고치면 됨"""
import os
from pathlib import Path

# 저장소 맨 위 폴더
ROOT = Path(__file__).resolve().parent.parent

# 대회마다 폴더 하나씩. CHANGSIK_HOME 주면 거기를 씀 (시험표 돌릴 때 임시 폴더로 바꾸려고)
HOME = Path(os.getenv("CHANGSIK_HOME", ROOT))
CONTESTS = HOME / "contests"
# 프로필은 따로 지정 가능. 시험표에서 선호만 바꿔 같은 입력 돌려보려고
PROFILE = Path(os.getenv("CHANGSIK_PROFILE", ROOT / "profile"))
RUNS = HOME / "runs"
OUTBOX = HOME / "outbox"

# 대회 폴더 안 하위 폴더 이름
NOTICE_DIR = "공고"
SUBMIT_DIR = "제출물"
STATE_DIR = "state"
MEMO_DIR = "메모"


def contest_dir(name: str) -> Path:
    """대회 폴더"""
    return CONTESTS / name


def state_dir(name: str) -> Path:
    """대회 폴더 안 state/ (체크리스트, 지적 기록 등). 없으면 만듦"""
    d = contest_dir(name) / STATE_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d
