# 창식이 - 심사표 점검 비서

공고 넣으면 심사표로 바꾸고, 내 제출물이 바뀔 때마다 **빠진 것만** 짚어주는 1인 참가자 비서.
고친 건 말 안 하고, 이미 말한 건 반복 안 하고, 거절한 건 다시 안 꺼냄.

공모전 혼자 나가면 공고 해석, 심사 기준 파악, 제출물 점검을 다 혼자 함.
ChatGPT 에 매번 공고랑 파일 올려서 물어보면 버전마다 다시 설명해야 하고, 고친 것도 또 지적받음.
창식이는 폴더에 저장만 하면 알아서 보고, 지난 대회에서 내가 뭘 자주 빠뜨렸는지도 기억함.

> 제출물을 대신 쓰지 않음. 빠진 증거랑 근거 조항 짚는 데까지만.

## 바로 돌려보기

```bash
python -m venv .venv
.venv\Scripts\activate            # 맥/리눅스: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # ANTHROPIC_API_KEY 채우기 (LangSmith 키는 있으면 trace 남음)

# 예제 한 줄 재현: 공고 도착 → 설명서 v1 → 같은 내용 다시 저장(침묵) → v2
python -m changsik replay examples/replay_02_review.json
```

결과는 `contests/langchain-hackathon/메모/` 에 점검 메모(md + html), 기록은 `runs/log.jsonl`.

## 어떻게 도나

```
폴더 변화 ──> [사전 차단: 코드] ──> [메인 에이전트 (Deep Agents)]
 공고/ 제출물/   내용 그대로면           ├ 기준정리가: 공고 원문 → 체크리스트 (항목마다 원문 인용, 코드가 대조)
 마감 시각       모델 안 부르고 침묵      └ 채점가    : 제출물 x 체크리스트 → 채움 / 부족 / 빠짐 (증거 문장 코드가 대조)
                                    메인이 지적 기록 · 거절 · 내 선호 · 지난 대회 패턴 보고 말할 것 고름
                                ──> 점검 메모 / 침묵 / 승인 대기 ──> runs/log.jsonl
```

| 이벤트 | 언제 | 하는 일 |
|---|---|---|
| E1 공고 도착 | `공고/` 에 첫 파일 | 심사표 체크리스트. 배점은 공고에 숫자 있을 때만, 없으면 주최 측 문의 초안(승인 대기) |
| E2 제출물 새 버전 | `제출물/` 파일 추가 · 변경 | 폴더 통째로 채점 → 아직 안 말한 빠진 것 최대 N개 |
| E3 공고 변경 | 공고 새 사본 | 체크리스트 차이만. 진짜 새 기준이 내 제출물에 걸릴 때만 말함 |
| E4 마감 24시간 전 | 시계 | 남은 필수 항목 한 번만 다시. 없으면 침묵 (모델 안 씀) |

말할지 말지는 모델 기분에 안 맡기고 코드가 정함 (`changsik/review.py`).
- 고친 항목 → 해결로 기록만
- 이미 말한 항목 → 숫자로만
- `reject` 한 항목 → 그 대회 끝날 때까지 안 꺼냄 (`unreject` 로 취소)
- 고쳤다가 다시 빠지면 → 다시 말함

## 명령

```
python -m changsik watch [대회]               폴더 계속 지켜봄
python -m changsik scan [대회]                한 번만 훑기
python -m changsik replay <이벤트.json>       기록해 둔 이벤트 순서대로 재생 (심사 재현용)
python -m changsik reject <대회> <F-번호> "이유"
python -m changsik unreject <대회> <F-번호>
python -m changsik pending / approve / deny   문의 초안 승인 (승인하면 outbox/ 에 게시용 글. 게시는 사람이 함)
python -m changsik history                   지난 대회 다시 점검 → 자주 빠뜨리는 패턴
python -m changsik report                    시험표 + 비교군
python -m changsik log                       실행 기록
```

## 나한테 맞추기 (개인화)

`profile/profile.yaml`
- `max_findings` 한 번에 들을 지적 수
- `focus` 더 신경 쓸 항목 → 먼저 말함
- `profile/history/patterns.yaml` 지난 대회 3건(KAMP, 청년 AI무역, SVC 하나투어)에서 뽑은 '자주 빠뜨리는 것'.
  새 대회에서 걸리면 "지난 대회에서도 빠졌던 부분" 붙여서 앞으로 올림

지난 대회 원본(공고, 제출물)은 팀 작업물이라 저장소에 안 올림. 올라간 건 빠진 항목 요약이랑 패턴뿐.

## 시험표

`python -m changsik report` → `tests/결과_*.md`
정답 정해둔 13개 사례 (사소한 저장, 고친 문제, 반복 유도, 거절 후 재발, 공고 변경, 마감, 배점 없는 공고, 선호 변경)를
빈 폴더에서 재생하고 기대 행동이랑 맞춰봄. 같은 설명서 v1→v2→v3 를 "매번 통째로 질문"하는 방식이랑도 비교.

## 알려진 한계

- 영상은 못 봄. 대본 파일로 대신 넣어야 함
- 그림 속 글자(이미지 PDF, 그림만 있는 PPT)는 못 읽음
- 사이트 자동 게시 안 함 (로그인 · 사이트 정책). 승인하면 outbox/ 에 글만 남김
- 예상 점수는 채움/부족/빠짐을 배점에 곱한 넓은 범위. 실제 점수 아님
- haiku-5-5 는 temperature 를 안 받아서 판정 흔들림은 코드 쪽(인용 대조, 항목 번호 고정, 지적 규칙)으로 막음.
  그래도 채점가의 채움/부족 판정은 실행마다 조금 다를 수 있음
- 이력 폴더엔 글자로 읽히는 문서만 넣어서, 패턴 중 '증빙 파일 누락'은 실제보다 세게 잡혔을 수 있음

## 폴더

```
changsik/      코드
contests/      대회마다 폴더 (공고/ 제출물/ 메모/ state/)   ← git 에 안 올라감
profile/       내 선호, 지난 대회 패턴
examples/      예제 공고 · 설명서 · 재생 파일
tests/         시험표, 시험용 프로필, 결과
runs/          실행 기록                                  ← git 에 안 올라감
```
