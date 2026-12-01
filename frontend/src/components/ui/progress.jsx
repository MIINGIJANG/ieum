// shadcn Progress (이음 모양으로 맞춤): 첫 로딩 막대
//  바탕은 박스색(secondary), 채워지는 막대는 글자색(foreground). 화면 읽기 프로그램이 진행률(0~100)을 읽을 수 있음
import * as React from "react";
import { cn } from "@/lib/utils";

const Progress = React.forwardRef(function Progress({ className, value = 0, ...props }, ref) {
  const v = Math.max(0, Math.min(100, Math.round(value)));
  return (
    <div ref={ref} role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={v} data-slot="progress"
         className={cn("relative h-1.5 w-[min(240px,60vw)] overflow-hidden rounded-[3px] bg-secondary", className)} {...props}>
      <div data-slot="progress-indicator" className="h-full rounded-[3px] bg-foreground transition-[width] duration-300 ease-[ease]" style={{ width: `${v}%` }} />
    </div>
  );
});

export { Progress };
