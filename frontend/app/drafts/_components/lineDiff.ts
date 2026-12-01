// AI 초안과 담당자 본문을 줄 단위로 비교한다 (KHW). 새 라이브러리 없이 가장 긴 공통 줄(LCS)로 찾는다.
// 결과: 담당자 본문에서 새로 쓰거나 고친 줄, AI 초안에서 바뀌거나 지운 줄의 번호.

export interface LineDiff {
  aiChanged: Set<number>; // AI 초안에서 바뀌거나 지운 줄
  editChanged: Set<number>; // 담당자 본문에서 새로 쓰거나 고친 줄
  blocks: number; // 고친 곳 개수 (붙어 있는 고친 줄은 한 군데로 센다)
}

export function lineDiff(ai: string, edited: string): LineDiff {
  const a = ai.split("\n");
  const b = edited.split("\n");
  const n = a.length;
  const m = b.length;
  // dp[i][j] = a[i..]와 b[j..]의 가장 긴 공통 줄 수
  const dp: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }
  const aiChanged = new Set<number>();
  const editChanged = new Set<number>();
  let blocks = 0;
  let inBlock = false;
  let i = 0;
  let j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && a[i] === b[j]) {
      i += 1;
      j += 1;
      inBlock = false;
      continue;
    }
    if (!inBlock) {
      blocks += 1;
      inBlock = true;
    }
    if (j < m && (i >= n || dp[i][j + 1] >= dp[i + 1][j])) {
      editChanged.add(j);
      j += 1;
    } else {
      aiChanged.add(i);
      i += 1;
    }
  }
  return { aiChanged, editChanged, blocks };
}
