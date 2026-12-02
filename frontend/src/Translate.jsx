// 번역 모드 화면 (지금은 구성만, 기능은 아직): 맨 위 모드 전환 아래 상자 하나
//  1줄: 왼쪽 언어 | 가운데 ⇄ 버튼 | 오른쪽 언어 — ⇄ 를 누르면 두 언어가 0.3초 동안 서로 자리를 바꿈 (모드 전환과 같은 곡선)
//  2줄: 입력창 + 오른쪽 아이콘 [↓ 보내기][마이크 또는 카메라] — 한글 → 수어는 마이크, 수어 → 한글은 카메라 (채팅 입력창과 같은 배치)
import { useLayoutEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ArrowIcon, CameraIcon, MicIcon } from "./icons.jsx";

const LANG = { ko: "한글", ksl: "수어" };
const EASE = "cubic-bezier(.3,.7,.2,1)";

const SwapIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M4 9.5h16l-5-5M20 14.5H4l5 5" />   {/* ⇌ 반쪽 화살표 둘: 위는 오른쪽(날개 위), 아래는 왼쪽(날개 아래) */}
  </svg>
);

export function TranslatePane(props) {
  const [from, setFrom] = useState("ko");                 // 왼쪽(입력) 언어: ko 한글 → ksl 수어, 또는 반대
  const order = from === "ko" ? ["ko", "ksl"] : ["ksl", "ko"];
  const label = useRef({}), before = useRef(null);
  const swap = () => {
    before.current = Object.fromEntries(Object.entries(label.current).map(([k, el]) => [k, el?.getBoundingClientRect().left]));
    setFrom((f) => (f === "ko" ? "ksl" : "ko"));
  };
  // 자리 바꾸기: 바뀐 자리에서 예전 자리만큼 되돌려 놓고 0.3초 동안 새 자리로 (FLIP)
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
  return (
    <section className="translate" aria-label="번역" {...props}>
      <div className="langs">
        {Lang(order[0])}
        <Button variant="secondary" size="pill" className="swap" aria-label={`${LANG[order[0]]}와 ${LANG[order[1]]} 바꾸기`} onClick={swap}
                style={{ rotate: from === "ko" ? "0deg" : "180deg" }}><SwapIcon /></Button>
        {Lang(order[1])}
      </div>
      <form className="tquery" onSubmit={(e) => e.preventDefault()}>
        <Input className="bg-background pr-[88px]" placeholder="번역할 내용을 입력하세요" aria-label="번역할 내용" autoComplete="off" />
        <div className="ttools">
          <Button variant="ghost" size="icon" aria-label="번역하기"><ArrowIcon /></Button>
          <Button key={from} variant="ghost" size="icon" className="tswapin"
                  aria-label={from === "ko" ? "음성으로 입력" : "카메라로 수어 입력"}>{from === "ko" ? <MicIcon /> : <CameraIcon />}</Button>
        </div>
      </form>
    </section>
  );
}
