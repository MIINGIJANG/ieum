// shadcn Button (이음 모양으로 맞춤): 모든 누르는 버튼이 같은 규칙
//  - 마우스 올림: accent 색, 누르는 순간: 살짝 작아짐, 키보드로 옮기면: ring 테두리, 못 누를 때: 흐리게
//  - variant: secondary(회색 박스) · ghost(배경 없는 아이콘) · sos(빨간 테두리 원) · default(진한 강조)
//  - size: default(단어 블록과 같은 크기) · pill(예시 질문 알약) · icon(입력창 안 아이콘) · sos(입력창 높이의 원)
import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-1.5 border-0 m-0 cursor-pointer font-medium leading-[inherit] select-none " +
    "transition-[background-color,color,transform] duration-150 active:scale-[0.97] " +
    "focus-visible:outline-[3px] focus-visible:outline-solid focus-visible:outline-ring focus-visible:outline-offset-2 " +
    "disabled:cursor-default disabled:opacity-50 disabled:active:scale-100 [&_svg]:shrink-0 [&_svg]:pointer-events-none",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground hover:opacity-90",
        secondary: "bg-secondary text-secondary-foreground hover:bg-accent",
        ghost: "bg-transparent text-foreground hover:bg-accent disabled:hover:bg-transparent",
        sos: "rounded-full border-2 border-solid border-destructive bg-secondary text-destructive font-bold tracking-[.02em] hover:bg-accent " +
             "[&.on]:bg-destructive [&.on]:text-destructive-foreground",   // .on: SOS 팝업이 떠 있는 동안 (sos.js 가 붙임)
      },
      size: {
        default: "rounded-md px-2.5 py-1",
        pill: "rounded-full px-3 py-1 max-w-full text-center",
        icon: "rounded-md w-8 h-10 p-0 [&_svg]:size-[22px]",
        sos: "size-14 p-0 text-base",
      },
    },
    defaultVariants: { variant: "secondary", size: "default" },
  },
);

const Button = React.forwardRef(function Button({ className, variant, size, asChild = false, type = "button", ...props }, ref) {
  const Comp = asChild ? Slot : "button";
  return <Comp ref={ref} type={asChild ? undefined : type} data-slot="button" className={cn(buttonVariants({ variant, size }), className)} {...props} />;
});

export { Button, buttonVariants };
