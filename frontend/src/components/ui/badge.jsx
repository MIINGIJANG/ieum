// shadcn Badge (이음 모양으로 맞춤): 수어 단어 블록
//  - play: 동작 있는 단어 (누르면 그 단어만 다시 보기). 마우스 올림 accent, 누르는 순간 살짝 작아짐
//  - nomo: 동작 없는 단어 (흐린 글자)
//  - 지금 표현 중인 블록은 player.js 가 .active 를 붙임 → active 색
import * as React from "react";
import { cva } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-md border-0 px-[.62em] py-[.25em] font-medium bg-secondary text-secondary-foreground " +
    "transition-[background-color,color,transform] duration-150 [&.active]:bg-active [&.active]:text-active-foreground",
  {
    variants: {
      variant: {
        play: "cursor-pointer select-none hover:not-[.active]:bg-accent active:scale-[0.97] " +
              "focus-visible:outline-[3px] focus-visible:outline-solid focus-visible:outline-ring focus-visible:outline-offset-2",
        nomo: "text-nomo-foreground",
      },
    },
    defaultVariants: { variant: "play" },
  },
);

const Badge = React.forwardRef(function Badge({ className, variant, as: Comp = "span", ...props }, ref) {
  return <Comp ref={ref} data-slot="badge" className={cn(badgeVariants({ variant }), className)} {...props} />;
});

export { Badge, badgeVariants };
