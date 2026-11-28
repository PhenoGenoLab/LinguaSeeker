import type { ReactNode, CSSProperties } from "react";

interface MetricTileProps {
  label: string;
  value: ReactNode;
  unit?: string;
  /** Tone for the value (e.g. success for positive counts). */
  tone?: "default" | "primary" | "success" | "warning" | "error";
  /** Optional icon at top-left. */
  icon?: ReactNode;
  className?: string;
}

const toneColors: Record<NonNullable<MetricTileProps["tone"]>, string> = {
  default: "var(--color-text-strong)",
  primary: "var(--color-primary-600)",
  success: "var(--color-success-text)",
  warning: "var(--color-warning-text)",
  error: "var(--color-error-text)",
};

const containerStyle: CSSProperties = {
  borderRadius: "var(--radius-deco)",
  backgroundColor: "var(--color-bg-muted)",
  padding: "12px 16px",
  minWidth: 0,
};

const labelRowStyle: CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: 6,
  fontSize: 12,
  lineHeight: "16px",
  fontWeight: 400,
  letterSpacing: "var(--tracking-cn)",
  color: "var(--color-text-muted)",
};

const valueRowStyle: CSSProperties = {
  marginTop: 4,
  display: "flex",
  alignItems: "baseline",
  gap: 4,
};

const unitStyle: CSSProperties = {
  fontSize: 12,
  color: "var(--color-text-muted)",
};

/**
 * Compact label / value tile used to surface a single quantitative fact.
 * Optimised for tabular display inside phase cards.
 */
export function MetricTile({
  label,
  value,
  unit,
  tone = "default",
  icon,
  className,
}: MetricTileProps) {
  const valueStyle: CSSProperties = {
    fontFamily: "var(--font-mono)",
    fontSize: 18,
    lineHeight: "28px",
    fontWeight: 500,
    fontVariantNumeric: "tabular-nums",
    letterSpacing: "var(--tracking-num)",
    color: toneColors[tone],
  };

  return (
    <div className={className} style={containerStyle}>
      <div style={labelRowStyle}>
        {icon}
        <span>{label}</span>
      </div>
      <div style={valueRowStyle}>
        <span style={valueStyle}>{value}</span>
        {unit && <span style={unitStyle}>{unit}</span>}
      </div>
    </div>
  );
}