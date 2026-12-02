// 수어 재생: 아바타에 동작 프레임을 넘기고, 지금 표현 중인 단어 블록을 강조 (예전 web/index.html 의 같은 부분을 그대로 옮김)
// 화면 그리기는 React 가, 프레임마다 바뀌는 강조(active)는 여기서 직접 (프레임마다 화면을 다시 그리지 않게)
import { fetchWords, wordMotion } from "./api.js";

export const state = { data: null, motion: null, items: [] };   // items: [{ gloss, li, seg, nms, cont }]
let frameF = 0, raf = 0, lastT = 0, playId = 0;
const HOLD_MS = 100, LOWER_MS = 200;   // 손 내리기는 동작 데이터 끝에 포함됨 → 짧게 마무리

function totalFrames(m) {
  if (m) return m.frames.length;               // 동작 없는 단어는 프레임이 없어서 자동으로 건너뜀
  // 동작 데이터가 없으면 timeline(예상 시간)으로 글로스만 순서대로 강조
  return Math.round((state.data?.sentences || []).flatMap((s) => s.timeline).reduce((t, x) => t + x.duration, 0) * 30);
}
// 지금 강조할 단어와 그 단어의 구간(segment)
function currentItem(f, m, only) {
  if (only) return { it: only, seg: m.segments[0] };
  if (m && m.segments.length) {
    let cur = null;
    for (const it of state.items) if (it.seg && it.seg.has_motion && f >= it.seg.start) cur = it;
    return cur && { it: cur, seg: cur.seg };
  }
  const t = f / 30;
  let acc = 0;
  const tl = (state.data?.sentences || []).flatMap((s) => s.timeline);
  for (let i = 0; i < tl.length; i++) { acc += tl[i].duration; if (t < acc) return { it: state.items[i], seg: null }; }
  return { it: state.items[state.items.length - 1], seg: null };
}
// 입 모양으로 말할 한국어: 글로스에서 번호·기호를 떼고, 동사·형용사는 '다' 를 뗌 (입다1 → 입, 위험1 → 위험). 지문자(FS:)는 없음
function mouthText(g) {
  if (!g || g.startsWith("FS:")) return "";
  const w = g.replace(/[\d#]+$/, "");
  return w.length > 1 ? w.replace(/다$/, "") : w;
}
const setActive = (it) => state.items.forEach((x) => x.li && x.li.classList.toggle("active", !!it && x.li === it.li));   // 대체 표현은 블록 하나를 함께 씀

// m: 재생할 동작 (기본: 답변 전체), only: 단어 하나만 다시 볼 때 그 단어
export function play(m = state.motion, only = null) {
  cancelAnimationFrame(raf);
  const id = ++playId;
  frameF = 0; lastT = performance.now();
  const loop = (now) => {
    const fps = m?.fps || 30;
    frameF += (now - lastT) / 1000 * fps; lastT = now;
    const n = totalFrames(m);
    const f = Math.min(Math.floor(frameF), Math.max(n - 1, 0));
    const fr = m && m.frames.length ? m.frames[f] : null;
    const cur = currentItem(f, m, only), it = cur && cur.it, seg = cur && cur.seg;
    const word = seg && seg.end > seg.start
      ? { gloss: seg.gloss || it.gloss, t: (f - seg.start) / (seg.end - seg.start), nms: it && it.nms, text: mouthText(seg.gloss || it.gloss) } : null;
    // 단어 표정·고개·입 모양 + 단어 사이 연결 구간(회전으로 섞기)용 동작 전체. 프레임 사이는 보간 (화면 주사율로 부드럽게)
    if (window.avatar) { if (fr && window.avatar.setFrameAt) window.avatar.setFrameAt(m, Math.min(frameF, n - 1), word); else window.avatar.setFrame(fr, word, m); }
    setActive(it);
    if (frameF < n) raf = requestAnimationFrame(loop);
    else {
      // 동작이 화면에서 완전히 끝난 뒤(손 내리기까지)에 강조를 끔
      setTimeout(() => {
        if (id !== playId) return;               // 그 사이 다시 보기·새 질문이면 무시
        if (window.avatar) window.avatar.setFrame(null);
        setTimeout(() => { if (id === playId) state.items.forEach((x) => x.li && x.li.classList.remove("active")); }, LOWER_MS);
      }, HOLD_MS);
    }
  };
  raf = requestAnimationFrame(loop);
}
// 재생할 답 바꾸기 (채팅 답 · 번역 결과가 번갈아 씀). 대체 표현의 이어지는 단어는 앞 블록과 같은 칸을 강조
export function loadPlayback(data, items) {
  items.forEach((it) => { if (it.cont) it.li = items[it.owner].li; });
  state.data = data; state.motion = data ? data.motion : null; state.items = items;
}
// 답하지 않을 때: 재생을 멈추고 아바타를 쉬는 자세로
export function stop() {
  cancelAnimationFrame(raf);
  if (window.avatar) window.avatar.setFrame(null);
}
// 단어 블록을 누르면 그 단어만 다시 보기 (손 올리기 → 그 단어 → 손 내리기)
export async function playWord(it) {
  const g = it.seg.gloss || it.gloss;
  if (!wordMotion.has(g)) fetchWords([g]);
  const m = await wordMotion.get(g);
  if (m) play(m, it);
}
