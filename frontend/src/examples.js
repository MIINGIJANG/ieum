// 예시 질문: 서버(/examples)의 목록에서 무작위로 2개. 이번 접속에서 이미 한 질문과
// 주제가 같거나(같은 안내 문장·같은 문서 문단으로 답이 감) 글자가 비슷하면 숨김. 새로고침하면 다시 무작위.
// (예전 web/index.html 의 같은 부분을 그대로 옮김)
export const SHOW = 2;   // 한 줄에 1개씩 2줄
const asked = { texts: [], topics: new Set() };
const shuffle = (a) => { for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
const bigrams = (t) => { const s = t.replace(/[\s?.!,~]/g, ""), g = new Set(); for (let i = 0; i < s.length - 1; i++) g.add(s.slice(i, i + 2)); return g; };
function similar(a, b) {                       // 글자 2개 단위 겹침 비율 (짧은 쪽 기준)
  const A = bigrams(a), B = bigrams(b); let n = 0;
  A.forEach((x) => { if (B.has(x)) n++; });
  return n / Math.max(1, Math.min(A.size, B.size));
}
const usable = (e) => !(e.topic && asked.topics.has(e.topic)) && !asked.texts.some((t) => similar(t, e.question) >= 0.6);

let POOL = shuffle([
  "위험한 곳에서는 어떻게 해요?",
  "낙하물은 어떻게 조심해요?",
  "감전 위험이 있으면 뭘 착용해야 해요?",
  "보호구에 이상이 있는지 어떻게 확인해요?",
  "정화통은 언제 교체해요?",
].map((q) => ({ question: q, topic: null })));
let shown = [];                                // 지금 보이는 예시 (자리 고정)

export function visibleExamples() {
  // 숨겨야 할 예시만 그 자리에서 새 예시로 바꾸고, 나머지는 자리를 그대로 둠
  const fresh = POOL.filter((e) => usable(e) && !shown.includes(e));
  shown = shown.map((e) => (usable(e) ? e : fresh.shift())).filter(Boolean);
  while (shown.length < SHOW && fresh.length) shown.push(fresh.shift());
  return shown;
}
export const currentShown = () => shown;
export function setPool(list) { POOL = shuffle(list); shown = []; }
export function markAsked(q, topic) {          // 한 질문(과 같은 주제)은 예시에서 빼기
  asked.texts.push(q);
  if (topic) asked.topics.add(topic);
}
