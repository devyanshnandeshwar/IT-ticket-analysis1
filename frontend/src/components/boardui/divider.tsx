import { cn } from "@/lib/utils";

// BoardUI Divider's single, empty variant. See frontend/BOARDUI-LICENSE.
export function BoardDivider({ className }: { className?: string }) {
  return <hr className={cn("h-px w-full border-0 bg-border", className)} />;
}
