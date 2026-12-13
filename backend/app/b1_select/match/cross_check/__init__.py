"""B1-11 AI 교차검증 (LSH, 12-12).

규칙(match/rules/)이 확정하지 않은 고객사(△ 검토 필요·✖ 관련 없음)를 OpenAI·Claude가
원문을 읽고 각자 판단한다. 두 답을 비교해 다르면 한 번만 서로의 답을 보여 주고 다시 묻는다.
- targets.py : AI에 보낼 정보와 고객사 고르기 (✔ 확정 고객사·담당자가 정한 값은 빼기)
- ask.py     : 두 회사 호출, 답 검사, 재질문
- compare.py : 두 답 비교 → 일치·의견 갈림·확인 못 함
- store.py   : 결과를 고객사 판단(customer_match)·선별에 반영, 원래 답은 data/b1_cross_check.json
- service.py : 위 순서 묶기
"""
