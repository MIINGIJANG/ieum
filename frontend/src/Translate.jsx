// 번역 모드 화면: 맨 위 모드 전환 아래 상자 하나
//  1줄: 왼쪽 언어 | 가운데 ⇌ 버튼 | 오른쪽 언어 — ⇌ 를 누르면 두 언어가 0.3초 동안 서로 자리를 바꿈 (모드 전환과 같은 곡선)
//  (커튼) 한글 → 수어에서 ↓ 를 누르면 입력창이 아래로 스르륵 내려가며 그 자리에 아바타·수어 단어·다시 보기가 보임.
//         카메라 팝업에서 단어 칸이 늘어날 때와 같은 움직임(0.5초, sign/app.js 의 ROLL). 다 내려온 순간 아바타 재생
//  2줄: 입력창 + 오른쪽 아이콘 [↓ 보내기][마이크 또는 카메라] — 한글 → 수어는 마이크, 수어 → 한글은 카메라 (채팅 입력창과 같은 배치)
//  ⇌ 는 누를 때마다 시계 방향으로 180도 돎 (버튼 상자는 그대로). 커튼이 열린 상태에서 ↓ 를 다시 누르면 커튼이 올라감
//  아바타는 하나뿐이라 번역 모드에서는 채팅 화면의 아바타(#stage)를 이 상자의 자리(.tslot)로 옮겨 씀 (App.jsx)
import { useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { translateText } from "./api.js";
import { ArrowIcon, CameraIcon, MicIcon } from "./icons.jsx";
import { balanceRows } from "./layout.js";
import { loadPlayback, play, stop } from "./player.js";
import { Glosses, buildItems } from "./Results.jsx";

const LANG = { ko: "한글", ksl: "수어" };
const EASE = "cubic-bezier(.3,.7,.2,1)";
const ROLL = { duration: 500, easing: EASE };   // 카메라 팝업 단어 칸이 늘어날 때와 같은 값 (sign/app.js ROLL)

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
  const order = from === "ko" ? ["ko", "ksl"] : ["ksl", "ko"];
  const label = useRef({}), before = useRef(null);
  const qRef = useRef(null), curtain = useRef(null), olRef = useRef(null), roll = useRef(null), seq = useRef(0), timer = useRef(0);
  const items = useRef([]);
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
    if (from !== "ko") return;                             // 수어 → 한글은 아직 (카메라)
    const my = ++seq.current;
    if (open) {                                            // ↑ (열린 상태): 커튼을 다시 올림
      setTurns((t) => t + 1);
      stop();
      rollTo(false);
      return;
    }
    const text = qRef.current.value.trim();
    if (!text) { qRef.current.focus(); return; }
    setTurns((t) => t + 1);                                // 누르는 순간 화살표가 돎
    let d;
    try { d = await translateText(text); } catch { if (my === seq.current) { setTurns((t) => t + 1); } return; }
    if (my !== seq.current) return;
    flushSync(() => setData(d));                           // 단어 블록을 그린 뒤 높이를 재고 내려감
    balanceRows(olRef.current);
    loadPlayback(d, items.current);
    rollTo(true, () => {                                   // 다 내려온 순간 재생 (아바타가 아직이면 준비되는 대로)
      if (my !== seq.current) return;
      if (window.avatar) play(); else addEventListener("avatar-ready", () => { if (my === seq.current) play(); }, { once: true });
    });
  }
  // 입력하다 잠시 멈추면 번역을 미리 받아 둠 → 화살표를 누르는 순간 바로 내려감
  const prefetch = () => {
    clearTimeout(timer.current);
    const t = qRef.current.value.trim();
    if (from === "ko" && t) timer.current = setTimeout(() => translateText(t).catch(() => {}), 400);
  };

  const swap = () => {
    before.current = Object.fromEntries(Object.entries(label.current).map(([k, el]) => [k, el?.getBoundingClientRect().left]));
    if (open) { seq.current++; stop(); rollTo(false); setTurns((t) => t + 1); }   // 열려 있으면 커튼을 올리고 화살표도 ↓ 로
    setFrom((f) => (f === "ko" ? "ksl" : "ko"));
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
      {/* 커튼: 처음엔 접혀 있음. 안쪽 위 12px 은 위 줄과의 틈 (접혀 있을 때는 높이 0 이라 자리가 전혀 없음) */}
      <div className="tcurtain" ref={curtain} hidden>
        <div className="tshow">
          <div className="tslot" />
          <Glosses items={its} olRef={olRef} id={null} />
          <Button className="treplay" onClick={() => { if (data) { loadPlayback(data, items.current); play(); } }}>다시 보기</Button>
        </div>
      </div>
      <form className="tquery" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <Input ref={qRef} className="bg-background pr-[88px]" placeholder="번역할 내용을 입력하세요" aria-label="번역할 내용" autoComplete="off"
               onInput={prefetch} />
        <div className="ttools">
          <Button variant="ghost" size="icon" className="tgo" aria-label={open ? "접기" : "번역하기"} onClick={send}>
            <ArrowIcon />
          </Button>
          <Button key={from} variant="ghost" size="icon" className="tswapin"
                  aria-label={from === "ko" ? "음성으로 입력" : "카메라로 수어 입력"}>{from === "ko" ? <MicIcon /> : <CameraIcon />}</Button>
        </div>
      </form>
    </section>
  );
}
