import { type HTMLAttributes } from "react";

type BadgeVariant = "default" | "success" | "warning" | "error" | "info";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

/**
 * Functional status chip. The label carries the meaning; the tint and dot
 * only reinforce it, so status is never encoded in colour alone.
 */
export function Badge({
  variant = "default",
  className,
  children,
  style,
  ...props
}: BadgeProps) {
  return (
    <span
      className={["ls-badge", `ls-badge--${variant}`, className]
        .filter(Boolean)
        .join(" ")}
      style={style}
      {...props}
    >
      <span className="ls-badge-dot" aria-hidden="true" />
      {children}
    </span>
  );
}