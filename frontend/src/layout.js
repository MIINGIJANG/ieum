// 화면 맞추기 도우미 (채팅·번역 화면이 같이 씀)
// 단어 박스가 두 줄 이상이면 줄마다 개수가 비슷하도록: 줄 수가 늘지 않는 가장 좁은 폭을 찾아 그 폭으로 맞춤
export function balanceRows(box) {
  if (!box) return;
  // 1) 글자 크기는 항상 그대로 (PC·휴대폰 모두). 단어가 많으면 줄이 늘어남
  box.style.maxWidth = ""; box.style.fontSize = "";
  const lines = () => new Set([...box.children].map((c) => c.offsetTop)).size;
  // 2) 여러 줄이면 줄마다 개수가 비슷하도록: 줄 수가 늘지 않는 가장 좁은 폭 + 여유
  const n = lines();
  if (n <= 1) return;
  let lo = 0, hi = box.getBoundingClientRect().width;
  while (hi - lo > 2) {
    const mid = (lo + hi) / 2;
    box.style.maxWidth = mid + "px";
    if (lines() > n) lo = mid; else hi = mid;
  }
  box.style.maxWidth = Math.ceil(hi) + 6 + "px";
}
