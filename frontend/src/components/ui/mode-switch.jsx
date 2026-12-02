// 모드 전환 (페이지 맨 위): 왼쪽 채팅 · 오른쪽 번역
//  뒤 상자는 일반 상자색(secondary), 그 위에 올라간 블럭은 '표현 중인 수어' 색(active)이고, 누르면 옆으로 미끄러져 이동
//  키보드: 화살표로도 바꿈 (라디오 묶음)
import * as React from "react";
import { cn } from "@/lib/utils";

const ModeSwitch = React.forwardRef(function ModeSwitch({ value, onChange, options, className, ...props }, ref) {
  const i = Math.max(0, options.findIndex((o) => o.value === value));
  const pick = (k) => onChange?.(options[(k + options.length) % options.length].value);
  return (
    <div ref={ref} role="radiogroup" data-slot="mode-switch"
         className={cn("relative grid grid-flow-col auto-cols-fr rounded-full bg-secondary p-1 select-none", className)}
         onKeyDown={(e) => {
           if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); pick(i + 1); }
           if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); pick(i - 1); }
         }} {...props}>
      {/* 올라간 블럭: 고른 칸 위치로 미끄러짐 */}
      <span aria-hidden="true"
            className="absolute inset-y-1 left-1 rounded-full bg-active transition-transform duration-[400ms] ease-[cubic-bezier(.3,.7,.2,1)]"
            style={{ width: `calc((100% - 0.5rem) / ${options.length})`, transform: `translateX(${i * 100}%)` }} />
      {options.map((o, k) => (
        <button key={o.value} type="button" role="radio" aria-checked={k === i} tabIndex={k === i ? 0 : -1}
                onClick={() => pick(k)}
                className={cn("relative z-[1] m-0 cursor-pointer rounded-full border-0 bg-transparent px-7 py-1.5 text-[1rem] font-medium leading-[inherit]",
                              "transition-colors duration-200 focus-visible:outline-[3px] focus-visible:outline-solid focus-visible:outline-ring focus-visible:outline-offset-2",
                              k === i ? "text-active-foreground" : "text-foreground")}>
          {o.label}
        </button>
      ))}
    </div>
  );
});

export { ModeSwitch };
