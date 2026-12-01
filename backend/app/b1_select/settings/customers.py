"""B1-15 고객사 키워드 보기 (가명 ID). 드라이브·샘플은 읽기 전용.

화면에서 입력한 화주 + 품목은 match/manual_customers.py가 저장한다(settings/router.py).
"""

from app.b1_select.match.customers import Customer, load_customers


def load() -> list[Customer]:
    return load_customers()
