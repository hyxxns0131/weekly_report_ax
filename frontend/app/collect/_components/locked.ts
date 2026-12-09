import { createContext, useContext } from "react";

/** 마감한 주차면 true (12-10). 고치는 버튼만 잠그고 보기(펼치기·원문·도움말)는 그대로 둔다.
 *  서버도 마감한 주차의 수정은 409로 막는다 (b1_select/closed.py). */
export const LockedContext = createContext(false);

export function useLocked(): boolean {
  return useContext(LockedContext);
}
