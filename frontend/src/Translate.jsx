// 번역 모드 화면: 맨 위 모드 전환 아래 상자 하나
//  1줄: 왼쪽 언어 | 가운데 ⇌ 버튼 | 오른쪽 언어 — ⇌ 를 누르면 두 언어가 0.3초 동안 서로 자리를 바꿈 (모드 전환과 같은 곡선)
//  (커튼) 한글 → 수어에서 ↓ 를 누르면 입력창 아래로 같은 상자가 스르륵 늘어나며 아바타·수어 단어·다시 보기가 보임.
//         카메라 팝업에서 단어 칸이 늘어날 때와 같은 움직임(0.5초, sign/app.js 의 ROLL). 다 내려온 순간 아바타 재생
//  2줄: 입력창 + 오른쪽 아이콘 [↓ 보내기][마이크 또는 카메라] — 한글 → 수어는 마이크, 수어 → 한글은 카메라 (채팅 입력창과 같은 배치)
//  ⇌ 는 누를 때마다 시계 방향으로 180도 돎 (버튼 상자는 그대로). 커튼이 열린 상태에서 ↓ 를 다시 누르면 지금 입력한 글로 다시 번역·재생
//  아바타는 번역 탭 전용(평상복, models/avatar_casual.glb): 번역 탭을 처음 열 때 불러옴 (boot.js loadTranslateAvatar, App.jsx)
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { translateText } from "./api.js";
import { ArrowIcon, CameraIcon, MicIcon } from "./icons.jsx";
import { balanceRows } from "./layout.js";
import { loadPlayback, play, stop } from "./player.js";
import { Glosses, buildItems } from "./Results.jsx";
import { SR, fitPlaceholder, makeVoice } from "./voice.js";

const LANG = { ko: "한글", ksl: "수어" };
const EASE = "cubic-bezier(.3,.7,.2,1)";
const ROLL = { duration: 500, easing: EASE };   // 카메라 팝업 단어 칸이 늘어날 때와 같은 값 (sign/app.js ROLL)

const SpeakerIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z" fill="currentColor" /><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11" />
  </svg>
);

// 소리로 읽기: 말하는 위치(글자 경계 알림)를 따라 입력창 글을 왼쪽부터 주황으로 칠함.
//  경계 알림 사이와, 알림을 주지 않는 음성에서는 말하는 속도를 어림해 부드럽게 이어 감 (물 흐르듯)
function makeTTS({ input, mirror, form, onState }) {
  const synth = window.speechSynthesis;
  let id = 0, raf = 0, shown = 0, target = 0, t0 = 0, total = 0, textW = 0, rate = 0;
  const width = (text, n) => {                            // 앞 n 글자의 그려진 폭 (입력창 글꼴로)
    const cs = getComputedStyle(input()), g = document.createElement("canvas").getContext("2d");
    g.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    return g.measureText(text.slice(0, n)).width;
  };
  function paint() {
    const m = mirror(); if (!m) return;
    m.style.setProperty("--p", `${shown.toFixed(1)}px`);
  }
  function loop(now) {
    const est = Math.min(textW, (now - t0) / 1000 * rate);   // 어림: 시간 × 말하는 속도 (경계 알림이 오면 그쪽으로 당김)
    target = Math.max(target, Math.min(est, textW));
    shown += (target - shown) * 0.18;                      // 부드럽게 따라감
    paint();
    raf = requestAnimationFrame(loop);
  }
  function end(my) {
    if (my !== id) return;
    cancelAnimationFrame(raf);
    shown = target = textW; paint();
    setTimeout(() => { if (my === id) { form()?.classList.remove("speaking"); onState(false); } }, 400);
  }
  function stop() {
    id++; cancelAnimationFrame(raf); synth?.cancel();
    form()?.classList.remove("speaking"); onState(false);
  }
  function speak(text) {
    if (!synth || !text) return;
    stop();
    const my = ++id;
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "ko-KR";
    const v = synth.getVoices().find((x) => /^ko/i.test(x.lang)); if (v) u.voice = v;
    const inp = input(); inp.scrollLeft = 0;
    const m = mirror(); m.textContent = text;
    textW = width(text, text.length); total = text.length; shown = target = 0; paint();
    rate = textW / Math.max(0.8, total / 6.5);             // 한국어 보통 속도 약 초당 6.5글자
    u.onstart = () => { if (my !== id) return; t0 = performance.now(); raf = requestAnimationFrame(loop); };
    u.onboundary = (e) => { if (my === id) target = Math.max(target, width(text, e.charIndex + (e.charLength || 1))); };
    u.onend = () => end(my);
    u.onerror = () => end(my);
    form()?.classList.add("speaking"); onState(true);
    t0 = performance.now();
    synth.speak(u);
  }
  return { speak, stop };
}

const SwapIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M4 9.5h16l-5-5M20 14.5H4l5 5" />   {/* ⇌ 반쪽 화살표 둘: 위는 오른쪽(날개 위), 아래는 왼쪽(날개 아래) */}
  </svg>
);

export function TranslatePane(props) {
  const [from, setFrom] = useState("ko");                 // 왼쪽(입력) 언어: ko 한글 → ksl 수어, 또는 반대
  const [turns, setTurns] = useState(0);                  // ↓ 를 누른 횟수 (홀수면 커튼이 열린 상태)
  const [spins, setSpins] = useState(0);                  // ⇌ 가 시계 방향으로 180도씩 돈 횟수
  const [data, setData] = useState(null);                 // 번역 결과 (/translate)
  const [shownFrom, setShownFrom] = useState("ko");       // 커튼 안 내용의 방향: 커튼이 다 올라간 뒤에만 바뀜 (올라가는 동안 다른 내용이 비치지 않게)
  const [view, setView] = useState("speak");              // 수어 → 한글 커튼 안: cam(카메라 수어 입력) · speak(스피커)
  const camHost = useRef(null), composeSeq = useRef(0);
  const order = from === "ko" ? ["ko", "ksl"] : ["ksl", "ko"];
  const label = useRef({}), before = useRef(null);
  const qRef = useRef(null), curtain = useRef(null), olRef = useRef(null), roll = useRef(null), seq = useRef(0), timer = useRef(0);
  const items = useRef([]);
  const [busy, setBusy] = useState(false);                // 번역을 받는 동안 ↓ 흐리게 (채팅 입력창과 같음)
  const form = useRef(null), mic = useRef(null), wave = useRef(null), voice = useRef(null);
  // 음성 입력: 채팅 입력창과 같은 방식 (voice.js) — 듣는 동안 마이크 주황, 왼쪽에 소리 파형, 말한 내용이 입력창에
  useEffect(() => {
    voice.current = makeVoice({ q: () => qRef.current, form: () => form.current, mic: () => mic.current, wave: () => wave.current });
    const fit = () => fitPlaceholder(qRef.current);       // 좁은 화면은 안내 문구가 잘리지 않을 만큼 글자를 줄임
    fit(); addEventListener("resize", fit); document.fonts?.ready.then(fit);
    return () => removeEventListener("resize", fit);
  }, []);
  // 소리로 읽기 (브라우저 내장 한국어 음성). 읽은 만큼 입력창 글이 왼쪽부터 물 흐르듯 주황으로
  const mirror = useRef(null);
  const [speaking, setSpeaking] = useState(false);
  const tts = useRef(null);
  if (!tts.current) tts.current = makeTTS({ input: () => qRef.current, mirror: () => mirror.current, form: () => form.current, onState: setSpeaking });
  const stopVoice = () => { if (voice.current?.isListening()) voice.current.endListening(); };
  if (data && items.current.data !== data) { items.current = buildItems(data); items.current.data = data; }
  const open = turns % 2 === 1;

  // 커튼: 내려가기(열기) · 올라가기(닫기). 도중에 반대로 누르면 지금 높이에서 이어서
  function rollTo(show, done) {
    const el = curtain.current;
    const cur = el.hidden ? 0 : el.getBoundingClientRect().height;
    if (roll.current) { roll.current.cancel(); roll.current = null; }
    el.hidden = false;
    el.style.height = "";
    const h = el.getBoundingClientRect().height;
    el.style.overflow = "hidden";
    const a = el.animate([{ height: `${show ? cur : cur || h}px` }, { height: show ? `${h}px` : "0px" }], ROLL);
    roll.current = a;
    a.onfinish = () => {
      roll.current = null;
      el.style.overflow = "";
      if (!show) el.hidden = true;
      done?.();
    };
  }
  async function send() {
    const my = ++seq.current;
    const text = qRef.current.value.trim();
    if (!text) { qRef.current.focus(); return; }
    qRef.current.blur();                                   // 보낸 뒤에는 입력창 커서를 끔 (휴대폰은 키보드도 내려감)
    stopVoice();
    if (from === "ksl") {                                  // 수어 → 한글: 커튼에 스피커 하나. 누르면 소리로 읽어 줌
      tts.current.stop();
      if (view === "cam" && open) {                        // 카메라로 고르던 중이면: 끝까지 올렸다가 스피커로 다시 내려옴
        rollTo(false, () => { window.__sign?.unembed(); flushSync(() => setView("speak")); rollTo(true); });
        return;
      }
      flushSync(() => setView("speak"));
      if (!open) setTurns((t) => t + 1);
      rollTo(true);
      return;
    }
    if (!open) setTurns((t) => t + 1);                     // 커튼 열림 (열려 있으면 새 글로 바꿔 다시 재생)
    let d;
    setBusy(true);
    try { d = await translateText(text); } catch { return; } finally { setBusy(false); }
    if (my !== seq.current) return;
    flushSync(() => setData(d));                           // 단어 블록을 그린 뒤 높이를 재고 내려감
    balanceRows(olRef.current);
    loadPlayback(d, items.current);
    rollTo(true, () => {                                   // 다 내려온 순간 재생 (아바타가 아직이면 준비되는 대로)
      if (my !== seq.current) return;
      if (window.avatar) play(); else addEventListener("translate-avatar-ready", () => { if (my === seq.current) play(); }, { once: true });
    });
  }
  // 입력하다 잠시 멈추면 번역을 미리 받아 둠 → 화살표를 누르는 순간 바로 내려감
  const prefetch = () => {
    clearTimeout(timer.current);
    const t = qRef.current.value.trim();
    if (from === "ko" && t) timer.current = setTimeout(() => translateText(t).catch(() => {}), 400);
  };

  // 카메라(수어 → 한글): 카메라 칸 크기를 미리 맞춰 그만큼 커튼을 내리고, 다 내려오면 카메라를 켬. 인식·단어 칸은 카메라 팝업과 같음.
  //  단어를 고르면 입력창에: 하나면 그 단어, 둘 이상이면 고른 단어로 만든 가장 자연스러운 문장 (/compose). 고르고 빼면 늘 새로 만듦
  async function openCam() {
    if (from !== "ksl" || !window.__sign?.embed) return;
    tts.current.stop(); stopVoice();
    if (open && view === "cam") { setTurns((t) => t + 1); rollTo(false, () => window.__sign.unembed()); return; }   // 켜져 있으면 끔
    const pre = await window.__sign.embedAsk();           // 누르는 순간 권한부터 (거절·카메라 없음이면 열지 않음)
    if (!pre) return;
    const stream = pre === "granted" ? null : pre;
    const go = () => {
      flushSync(() => setView("cam"));
      const box = curtain.current.parentElement;            // 입력창 + 커튼 상자: 그 폭 - 좌우 여백(24)이 카메라 칸 폭
      window.__sign.embed(camHost.current, onPick, box.clientWidth - 48);   // 팝업 모양 안쪽 여백(12)까지 빼서
      if (!open) setTurns((t) => t + 1);
      rollTo(true, () => window.__sign.embedStart(stream));
    };
    if (open && view === "cam") {                          // 켜져 있으면 다시 누르면 끔: 커튼이 다 올라간 뒤 카메라를 원래 자리로
      setTurns((t) => t + 1);
      rollTo(false, () => window.__sign.unembed());
      return;
    }
    if (open) rollTo(false, go); else go();
  }
  async function onPick(words) {
    const my = ++composeSeq.current;
    if (words.length < 2) { qRef.current.value = words[0] || ""; return; }
    try {
      const r = await fetch("/compose", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ words }) });
      const d = await r.json();
      if (my === composeSeq.current) qRef.current.value = d.text || words.join(" ");
    } catch { if (my === composeSeq.current) qRef.current.value = words.join(" "); }
  }

  const swap = () => {
    tts.current.stop();
    window.__sign?.unembed?.();
    qRef.current.value = "";                               // 언어를 바꾸면 입력창도 비움
    before.current = Object.fromEntries(Object.entries(label.current).map(([k, el]) => [k, el?.getBoundingClientRect().left]));
    stopVoice();
    const next = from === "ko" ? "ksl" : "ko";
    if (open) { seq.current++; stop(); rollTo(false, () => setShownFrom(next)); setTurns((t) => t + 1); }   // 열려 있으면 커튼을 다 올린 뒤에 내용 바꿈
    else setShownFrom(next);
    setFrom(next);
    setSpins((n) => n + 1);                                // ⇌ 는 누를 때마다 시계 방향으로 180도 (버튼 상자는 그대로)
  };
  // 언어 자리 바꾸기: 바뀐 자리에서 예전 자리만큼 되돌려 놓고 0.3초 동안 새 자리로 (FLIP)
  useLayoutEffect(() => {
    const b = before.current;
    if (!b) return;
    before.current = null;
    for (const [k, el] of Object.entries(label.current)) {
      if (!el || b[k] == null) continue;
      const dx = b[k] - el.getBoundingClientRect().left;
      if (Math.abs(dx) > 0.5) el.animate([{ transform: `translateX(${dx}px)` }, { transform: "none" }], { duration: 300, easing: EASE });
    }
  }, [from]);
  const Lang = (k) => <span key={k} ref={(el) => { label.current[k] = el; }} className="lang">{LANG[k]}</span>;
  const its = data ? items.current : [];
  return (
    <section className="translate" aria-label="번역" {...props}>
      <div className="langs">
        {Lang(order[0])}
        <Button variant="secondary" size="pill" className="swap" aria-label={`${LANG[order[0]]}와 ${LANG[order[1]]} 바꾸기`} onClick={swap}
                ><span className="tspin" style={{ rotate: `${spins * 180}deg` }}><SwapIcon /></span></Button>
        {Lang(order[1])}
      </div>
      <div className="tbox">   {/* 입력창 + 커튼(아바타·단어)을 한 상자에: 커튼이 내려가면 상자가 아래로 늘어남 */}
      <form className="tquery" ref={form} onSubmit={(e) => { e.preventDefault(); send(); }}>
        <div className="tmirror" ref={mirror} aria-hidden="true" />   {/* 소리로 읽는 동안 입력창 글 위에 겹쳐 그려 읽은 만큼 주황으로 */}
        <Input ref={qRef} className="bg-background pl-8 pr-[88px]" placeholder="번역할 내용을 입력하세요" aria-label="번역할 내용"
               autoComplete="off" spellCheck="false" autoCorrect="off" autoCapitalize="off" onInput={prefetch} />
        <div className="ttools">
          <canvas className="twave" ref={wave} aria-hidden="true" />
          <Button variant="ghost" size="icon" className="tgo" aria-label="번역하기" disabled={busy} onClick={() => { stopVoice(); send(); }}>
            <ArrowIcon />
          </Button>
          {from === "ko"
            ? <Button key="mic" ref={mic} variant="ghost" size="icon" className="tswapin tmic" aria-label="음성으로 질문하기" hidden={!SR}
                      onClick={() => voice.current?.listen()}><MicIcon /></Button>
            : <Button key="cam" variant="ghost" size="icon" className={"tswapin" + (open && view === "cam" ? " text-camera-on hover:text-camera-on" : "")} aria-pressed={open && view === "cam"} aria-label="카메라로 수어 입력" onClick={openCam}><CameraIcon /></Button>}
        </div>
      </form>
      {/* 커튼: 입력창 아래, 같은 상자 안. 처음엔 접혀 있음 (높이 0) */}
      <div className="tcurtain" ref={curtain} hidden>
        <div className="tshow">
          {/* 한글 → 수어: 아바타·수어 단어·다시 보기 (아바타 그림판은 늘 남겨 둠: 숨기기만) */}
          <div className="tsign" hidden={shownFrom !== "ko"}>
            <div className="stage tstage"><canvas className="tav" aria-label="수어 아바타 (번역)" /></div>
            <Glosses items={its} olRef={olRef} id={null} />
            <Button className="treplay" onClick={() => { if (data) { loadPlayback(data, items.current); play(); } }}>다시 보기</Button>
          </div>
          {/* 수어 → 한글: 큰 스피커. 누르면 입력창 글을 소리로 (말하는 동안 주황, 말하는 중에 누르면 처음부터) */}
          <div className="tcam" ref={camHost} hidden={shownFrom !== "ksl" || view !== "cam"} />   {/* 카메라 수어 입력 (sign/app.js 의 팝업을 옮겨 옴) */}
          <div className="tspeak" hidden={shownFrom !== "ksl" || view !== "speak"}>
            <Button variant="secondary" className={`tspeaker${speaking ? " on" : ""}`} aria-label={speaking ? "처음부터 다시 듣기" : "소리로 듣기"}
                    onClick={() => tts.current.speak(qRef.current.value.trim())}><SpeakerIcon /></Button>
          </div>
        </div>
      </div>
      </div>
    </section>
  );
}
