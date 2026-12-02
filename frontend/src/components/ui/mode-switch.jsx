// 모드 전환 (페이지 맨 위): 왼쪽 채팅 · 오른쪽 번역
//  뒤 상자는 일반 상자색(secondary), 그 위에 올라간 블럭은 '표현 중인 수어' 색(active)이고 뒤 상자보다 사방으로 1.5px 크게.
//  누르면 블럭이 0.3초 동안 옆으로 미끄러져 이동. 키보드: 화살표로도 바꿈 (라디오 묶음)
import * as React from "react";
import { cn } from "@/lib/utils";

const OVER = 1.5;   // 블럭이 뒤 상자보다 사방으로 나오는 길이 (px)

const ModeSwitch = React.forwardRef(function ModeSwitch({ value, onChange, options, className, ...props }, ref) {
  const i = Math.max(0, options.findIndex((o) => o.value === value));
  const pick = (k) => onChange?.(options[(k + options.length) % options.length].value);
  return (
    <div ref={ref} role="radiogroup" data-slot="mode-switch"
         className={cn("relative grid grid-flow-col auto-cols-fr rounded-full bg-secondary select-none", className)}
         onKeyDown={(e) => {
           if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); pick(i + 1); }
           if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); pick(i - 1); }
         }} {...props}>
      {/* 올라간 블럭: 칸 하나 크기 + 사방 1.5px. 칸 하나만큼씩 미끄러짐 (translate 의 % 는 블럭 폭 기준이라 1.5px×2 를 뺌) */}
      <span aria-hidden="true"
            className="absolute rounded-full bg-active transition-transform duration-300 ease-[cubic-bezier(.3,.7,.2,1)]"
            style={{ top: -OVER, bottom: -OVER, left: -OVER, width: `calc(100% / ${options.length} + ${2 * OVER}px)`,
                     transform: `translateX(calc((100% - ${2 * OVER}px) * ${i}))` }} />
      {options.map((o, k) => (
        <button key={o.value} type="button" role="radio" aria-checked={k === i} tabIndex={k === i ? 0 : -1}
                onClick={() => pick(k)}
                className={cn("relative z-[1] m-0 cursor-pointer rounded-full border-0 bg-transparent px-8 py-2 text-[1rem] font-medium leading-[inherit]",
                              "transition-colors duration-200 focus-visible:outline-[3px] focus-visible:outline-solid focus-visible:outline-ring focus-visible:outline-offset-4",
                              k === i ? "text-active-foreground" : "text-foreground")}>
          {o.label}
        </button>
      ))}
    </div>
  );
});

export { ModeSwitch };
