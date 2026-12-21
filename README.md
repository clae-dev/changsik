<p align="center">
  <img src="docs/readme/banner.jpg" alt="창식이 - 심사표 점검 비서" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12-0b3a57?style=flat-square" alt="python 3.12">
  <img src="https://img.shields.io/badge/LangChain-Deep%20Agents-0b3a57?style=flat-square" alt="Deep Agents">
  <img src="https://img.shields.io/badge/trace-LangSmith-0b3a57?style=flat-square" alt="LangSmith">
  <img src="https://img.shields.io/badge/시험-65%20%2F%2065-e8801a?style=flat-square" alt="시험 결과">
</p>

<p align="center">
  <a href="docs/설명서/창식이_설명서.pdf"><b>설명서 (PDF 10쪽)</b></a> ·
  <a href="docs/기술문서.md"><b>기술 문서</b></a> ·
  <a href="실행기록/README.md"><b>실행 기록</b></a> ·
  <a href="실행기록/내제출물점검/README.md"><b>내 제출물로 돌려본 기록</b></a>
</p>

<br>

공모전 혼자 나가면 공고 해석, 심사 기준 파악, 제출물 점검을 다 혼자 함.
AI 한테 매번 공고랑 파일 올려서 물어보면 버전마다 다시 설명해야 하고, 고친 것도 또 지적받음.

창식이는 폴더에 저장만 하면 알아서 봄.

- 공고를 넣으면 **심사표(체크리스트)** 로 바꿈. 항목마다 공고 원문이 붙음
- 제출물을 저장하면 **빠진 것만** 짚음. 한 번에 3개까지
- **고친 건 말 안 하고, 이미 말한 건 반복 안 하고, 거절한 건 다시 안 꺼냄**
- 지난 대회에서 내가 뭘 자주 빠뜨렸는지 기억함

> 제출물을 대신 써주지 않음. 빠진 증거랑 근거 조항 짚는 데까지만 함.

<br>

## 이렇게 나옴

설명서를 v1 → 같은 내용 다시 저장 → v2 → 지적 하나 거절 → v3 순서로 저장했을 때 실제로 찍힌 화면.

<p align="center">
  <img src="docs/readme/terminal.png" alt="실행 화면" width="92%">
</p>

저장할 때마다 남는 점검 메모. 지적마다 공고 원문 인용이랑 고칠 곳이 붙음.

<p align="center">
  <img src="docs/설명서/memo.png" alt="점검 메모" width="62%">
</p>

<br>

## 숫자로 보면

정답을 정해둔 사례 13건을 빈 폴더에서 재생하고 기대 행동이랑 맞춰봄. 같은 설명서 v1 → v2 → v3 를 "매번 통째로 질문" 하는 방식이랑도 비교함.

| | 창식이 | 매번 통째로 질문 |
|---|:---:|:---:|
| 기대 행동 일치 (13건 × 5회) | **65 / 65** | - |
| 같은 지적 반복 | **0번** | 11번 |
| 내용 그대로인 저장 | 모델 안 부르고 침묵 | 다시 전부 답함 |
| 없는 걸 있다고 한 판정 (16항목 × 5회) | **0 / 80** | - |
| 글에 없는 항목을 빠짐으로 잡음 | **50 / 50** | - |
| 돌릴 때마다 같은 판정 | 77 / 80 | - |

처음부터 이랬던 건 아님. 같은 시험을 반복하니까 52건 중 3건이 틀렸고, 원인을 찾아서 코드로 막은 뒤 결과가 위 표임.
아래 세 줄은 세 문단짜리 초안을 5번 점검시킨 것. 정답은 낱말 검색으로 정했고 `python tests/판정시험.py` 로 다시 돌릴 수 있음. 내가 16개 항목에 직접 단 판정이랑은 62 / 80건이 같았고, 다른 18건은 전부 창식이가 나보다 엄하게 본 쪽임 (`tests/정답표/정답표.md`).
틀렸던 기록은 `tests/수정전/` 에 그대로 둠. 자세한 건 [기술 문서 4번](docs/기술문서.md).

<br>

## 바로 돌려보기

```bash
python -m venv .venv
.venv\Scripts\activate            # 맥/리눅스: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # ANTHROPIC_API_KEY 채우기 (LangSmith 키는 있으면 trace 남음)

python -m changsik replay examples/replay_00_full.json    # 전체 흐름 13단계 (3분쯤)
python -m changsik report                                 # 시험표 + 비교군 (7분쯤)
```

결과는 `contests/langchain-hackathon/메모/` 에 점검 메모(md + html), 기록은 `runs/log.jsonl`.
짧게 보려면 `examples/replay_02_review.json` (공고 → v1 → 다시 저장 → v2).

<br>

## 어떻게 도나

<p align="center">
  <img src="docs/readme/flow.png" alt="창식이 흐름" width="100%">
</p>

**판정은 에이전트가 하고, 말할지 말지는 코드가 정함.** 모델 기분에 안 맡김 (`changsik/review.py`).

| 상황 | 창식이가 하는 일 |
|---|---|
| 처음 빠진 항목 | 말함 |
| 이미 말한 항목 | 숫자로만 셈. 다시 안 적음 |
| 고친 항목 | 해결로 기록만 |
| `reject` 한 항목 | 그 대회 끝날 때까지 안 꺼냄 (`unreject` 로 취소, 기록은 `실행기록/거절취소/`) |
| 고쳤다가 다시 빠진 항목 | 다시 말함 |

| 이벤트 | 언제 | 하는 일 |
|---|---|---|
| E1 공고 도착 | `공고/` 에 첫 파일 | 심사표 만듦. 배점은 공고에 숫자 있을 때만. 없으면 주최 측 문의 초안 (승인 대기) |
| E2 제출물 새 버전 | `제출물/` 파일 추가 · 변경 | 폴더 통째로 점검 → 아직 안 말한 빠진 것 |
| E3 공고 변경 | 공고 새 사본 | 진짜 새 기준이 내 제출물에 걸릴 때만 말함. 띄어쓰기만 바뀐 건 침묵 |
| E4 마감 24시간 전 | 시계 | 남은 필수 항목 한 번만 다시. 없으면 침묵 (모델 안 씀) |

<br>

## 명령

```
python -m changsik watch [대회]               폴더 계속 지켜봄
python -m changsik scan [대회]                한 번만 훑기
python -m changsik replay <이벤트.json>       기록해 둔 이벤트 순서대로 재생
python -m changsik reject <대회> <F-번호> "이유"
python -m changsik unreject <대회> <F-번호>
python -m changsik pending / approve / deny   문의 초안 승인 (승인하면 outbox/ 에 글만 남음. 게시는 사람이 함)
python -m changsik history                   지난 대회 다시 점검 → 자주 빠뜨리는 패턴
python -m changsik report                    시험표 + 비교군
python -m changsik log                       실행 기록
```

<br>

## 나한테 맞추기

`profile/profile.yaml`

| 설정 | 뜻 |
|---|---|
| `max_findings` | 한 번에 들을 지적 수. 많으면 안 읽게 돼서 기본 3 |
| `focus` | 더 신경 쓸 항목. 먼저 말함 |

`profile/history/patterns.yaml` 에는 지난 대회 3건(KAMP 제조AI, 청년 AI무역, SVC 하나투어)을 창식이로 다시 점검해서 뽑은 '자주 빠뜨리는 것' 이 들어 있음.
새 대회에서 같은 게 걸리면 "지난 대회에서도 빠졌던 부분" 을 붙여서 앞으로 올림.

지난 대회 원본(공고, 제출물)은 팀 작업물이라 안 올림. 올라간 건 빠진 항목 요약이랑 패턴뿐.

<br>

## 알려진 한계

- 영상은 못 봄. 대본 파일로 대신 넣어야 함
- 그림 속 글자(이미지 PDF, 그림만 있는 PPT)는 못 읽음. 내 설명서도 이걸로 한 번 걸렸음
- 폴더에 없는 건 없다고 봄. 다른 데 올린 영상이나 저장소 주소는 모름
- 사이트 자동 게시 안 함. 승인하면 `outbox/` 에 글만 남김
- 예상 점수는 판정에 배점을 곱한 넓은 범위. 실제 점수 아님
- 채움 · 부족 · 빠짐 판정은 내가 단 정답이랑 62 / 80건 일치. 정답 단 사람이 나 하나고 초안도 하나뿐이고, 창식이 판정을 본 뒤에 적은 것임. 시험표는 "말해야 할 때 말하고 침묵해야 할 때 침묵했나" 만 봄
- 모델(claude-haiku-5-5)이 temperature 를 안 받아서 판정 흔들림은 코드 쪽(인용 대조, 항목 번호 고정, 지적 규칙)으로 막음. 그래도 지적 문구는 실행마다 조금씩 다름

<br>

## 폴더

| 폴더 | 들어 있는 것 |
|---|---|
| `changsik/` | 코드 |
| `profile/` | 내 선호, 지난 대회 패턴 |
| `examples/` | 예제 공고 · 설명서 · 재생 파일 |
| `tests/` | 시험표, 결과, 고치기 전 결과 |
| `실행기록/` | 전체 흐름 재생 기록, 내 제출물로 돌려본 기록 |
| `docs/` | 설명서(PDF), 기술 문서 |
| `contests/` | 대회마다 폴더 (공고 · 제출물 · 메모 · state). 돌리면 생김 |
| `runs/` | 실행 기록. 돌리면 생김 |

<br>

<p align="center"><sub>2026 LangChain Personal Agent Hackathon · 팀 아기창식 · 조창래</sub></p>
