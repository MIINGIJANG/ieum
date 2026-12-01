// shadcn Card (이음 모양으로 맞춤): 답변·출처 상자
//  테두리·그림자 없이 바탕색(card)으로 구분, 모서리 14px, 안쪽 여백 18px. 제목은 보조 글자색(muted-foreground)
import * as React from "react";
import { cn } from "@/lib/utils";

const Card = React.forwardRef(function Card({ className, as: Comp = "div", ...props }, ref) {
  return <Comp ref={ref} data-slot="card" className={cn("block rounded-[14px] border-0 bg-card p-[18px] text-card-foreground", className)} {...props} />;
});

function CardTitle({ className, as: Comp = "h2", ...props }) {
  return <Comp data-slot="card-title" className={cn("m-0 mb-1.5 text-[1rem] font-medium text-muted-foreground", className)} {...props} />;
}

function CardContent({ className, as: Comp = "div", ...props }) {
  return <Comp data-slot="card-content" className={cn("m-0 text-[1rem]", className)} {...props} />;
}

export { Card, CardTitle, CardContent };
