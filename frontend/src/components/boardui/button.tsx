import type { ButtonHTMLAttributes, ComponentType } from "react";
import { cn } from "@/lib/utils";

// Adapted from BoardUI's Button. See frontend/BOARDUI-LICENSE.
type BoardButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary";
  leadingIcon?: ComponentType<{
    className?: string;
    "aria-hidden"?: boolean;
  }>;
};

export function BoardButton({
  children,
  className,
  leadingIcon: LeadingIcon,
  type = "button",
  variant = "primary",
  ...props
}: BoardButtonProps) {
  return (
    <button
      type={type}
      data-variant={variant}
      className={cn(
        "inline-flex h-9 cursor-pointer items-center justify-center gap-0.5 rounded-lg border p-2 text-sm font-medium select-none focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring",
        className,
      )}
      {...props}
    >
      {LeadingIcon && <LeadingIcon className="size-5 shrink-0" aria-hidden />}
      <span className="px-1">{children}</span>
    </button>
  );
}
