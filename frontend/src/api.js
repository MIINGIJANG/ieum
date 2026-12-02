// 서버와 주고받기: 질문 답(/query) · 단어 동작(/motions) · 예시 질문(/examples) · 첫 로딩 준비(/warmup, /pages)
// (예전 web/index.html 의 같은 부분을 그대로 옮김)
export const API = location.protocol.startsWith("http") ? "" : "http://localhost:8000";

const post = (path, body) => fetch(`${API}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

// 예시 질문의 답을 미리 받아 둠 → 예시를 골라 보내면 기다림 없이 바로 답 (보이는 예시는 로딩 중에, 새로 보이는 예시는 그때그때)
export const answers = new Map();
export function prefetchAnswer(q) {
  if (!answers.has(q))
    answers.set(q, post("/query", { text: q, prefetch: true })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status))))
      .then((d) => { setTimeout(() => fetchWords(wordsOf(d)), 0); return d; })   // 그 답의 단어 동작도 미리 → 단어를 눌러도 기다림 없음 (오프라인 포함)
      .catch((e) => { answers.delete(q); throw e; }));
  return answers.get(q);
}

// 번역 모드: 입력한 글 → 수어 단어·동작 (/translate, 문서 검색 없음). 입력하는 동안 잠시 멈추면 미리 받아 둠
//  → 화살표를 누르는 순간 기다림 없이 내려가기 시작. 같은 글은 다시 받지 않음 (최근 20개만 기억)
const translations = new Map();
export function translateText(text) {
  if (!translations.has(text)) {
    translations.set(text, post("/translate", { text })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status))))
      .catch((e) => { translations.delete(text); throw e; }));
    if (translations.size > 20) translations.delete(translations.keys().next().value);
  }
  return translations.get(text);
}

// 질문 보내기: 미리 받아 둔 답(예시 질문)이 있으면 바로 씀 (서버에는 물어봤다는 기록만)
export async function query(q) {
  if (answers.has(q)) {
    try {
      const d = await answers.get(q);
      post("/query", { text: q, seen: true }).catch(() => {});
      return d;
    } catch { /* 미리 받기 실패 → 새로 물어봄 */ }
  }
  // 서버가 문서 검색 후 답변 (답하지 않으면 data.mode 가 none)
  const res = await post("/query", { text: q });
  if (res.status === 404 || res.status === 405)
    throw new Error("서버가 예전 버전입니다. 터미널에서 Ctrl+C로 끄고 다시 실행하세요");
  if (!res.ok) throw new Error(`서버 응답 ${res.status}`);
  return res.json();
}

// 단어 블록을 누르면 그 단어만 다시 보기: 답이 나오면 단어마다의 동작을 뒤에서 한 번에 미리 받아 둠 → 단어를 누르면 기다림 없이 바로
export const wordMotion = new Map();                  // 글로스 → Promise(동작 또는 null)
export const wordsOf = (d) => ((d && d.motion && d.motion.segments) || []).filter((s) => s.has_motion && s.gloss).map((s) => s.gloss);   // 답에 나온(동작이 있는) 단어들
export function fetchWords(gs) {
  const need = [...new Set(gs)].filter((g) => !wordMotion.has(g));
  if (!need.length) return;
  // 서버는 한 번에 40개까지 → 나눠서 요청
  const parts = []; for (let i = 0; i < need.length; i += 40) parts.push(need.slice(i, i + 40));
  const req = Promise.all(parts.map((part) => post("/motions", { glosses: part })
    .then((r) => (r.ok ? r.json() : {})).catch(() => ({})))).then((rs) => Object.assign({}, ...rs));
  need.forEach((g) => wordMotion.set(g, req.then((all) => {
    const m = all[g];
    if (!m || !m.frames || !m.frames.length) { wordMotion.delete(g); return null; }   // 실패하면 다음에 누를 때 다시
    return m;
  })));
}

export const fetchExamples = () => fetch(`${API}/examples`).then((r) => (r.ok ? r.json() : []));
export const warmServer = () => fetch(`${API}/warmup`, { method: "POST" });
export const preloadPages = () => fetch(`${API}/pages`).then((r) => (r.ok ? r.json() : [])).then((list) =>
  Promise.all(list.map((u) => new Promise((res) => { const i = new Image(); i.onload = i.onerror = res; i.src = u; }))));
export const markSeen = (q) => post("/query", { text: q, seen: true });
