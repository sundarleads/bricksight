import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export function Card({ className, ...props }: HTMLAttributes<HTMLElement>) {
  return <section className={cn("rounded-[14px] border border-line bg-white p-5", className)} {...props} />;
}

export function CardTitle({ className, ...props }: HTMLAttributes<HTMLHeadingElement>) {
  return <h2 className={cn("mb-3.5 text-base font-semibold", className)} {...props} />;
}

/** Grey bar that shows while data loads. */
export function Placeholder({ className }: { className?: string }) {
  return <span className={cn("inline-block h-3.5 animate-pulse rounded bg-grey-bg", className)} />;
}
