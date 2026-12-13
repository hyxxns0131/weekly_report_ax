// 화면에 보여 주는 보고 기간 (12/7 KHW).
// 수집 기간은 월~일 그대로지만(주말 자료가 빠지지 않게), 화면에는 메일 "부적합일자"와 같은 월~금으로 보여 준다.
// 서버 쪽 같은 규칙: backend/app/core/period.py unfit_end(). 공휴일은 빼지 않는다.

const FRIDAY_OFFSET = 4;

/** 보고 기간 시작(월요일 "YYYY-MM-DD") → 화면에 쓰는 끝날(그 주 금요일 "YYYY-MM-DD") */
export function shownEnd(periodStart: string): string {
  const [y, m, d] = periodStart.slice(0, 10).split("-").map(Number);
  const f = new Date(y, m - 1, d + FRIDAY_OFFSET);
  const mm = String(f.getMonth() + 1).padStart(2, "0");
  const dd = String(f.getDate()).padStart(2, "0");
  return `${f.getFullYear()}-${mm}-${dd}`;
}
