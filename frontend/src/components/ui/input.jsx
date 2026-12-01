// shadcn Input (이음 모양으로 맞춤): 질문 입력창
//  테두리 없이 바탕색(input)으로 구분, 알약 모양. 오른쪽은 아이콘 3개(보내기·마이크·카메라) 자리만큼 비움
//  안내 문구: 보조 글자색, 휴대폰처럼 좁으면 들어갈 만큼만 글자를 줄임(--phfs, voice.js 의 fitPlaceholder)
//  듣는 동안은 파형 자리만큼 오른쪽을 더 비움 (styles.css 의 form.query.listening input)
import * as React from "react";
import { cn } from "@/lib/utils";

const Input = React.forwardRef(function Input({ className, type = "text", ...props }, ref) {
  return (
    <input ref={ref} type={type} data-slot="input"
           className={cn("w-full rounded-full border-0 bg-input py-[15px] pl-5 pr-[126px] text-[1rem] text-foreground outline-none " +
                         "placeholder:text-muted-foreground placeholder:opacity-100 placeholder:text-[length:var(--phfs,1em)]", className)}
           {...props} />
  );
});

export { Input };
