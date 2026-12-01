// shadcn 기본 도우미: 클래스 이름을 합치고 겹치는 Tailwind 클래스는 뒤의 것으로
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs) {
  return twMerge(clsx(inputs));
}
