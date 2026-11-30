import { AlertTriangle, Languages } from "lucide-react";
import type { TranslationQuality } from "@/features/evidence-search/types/evidenceSearch";
import { useI18n } from "@/lib/i18n";

function percent(value: number | null | undefined): string {
  return value == null ? "—" : `${Math.round(value * 100)}%`;
}

function statusColor(status: string): string {
  if (status === "completed") return "var(--color-success-text)";
  if (status === "failed") return "var(--color-error-text)";
  return "var(--color-text-secondary)";
}

export function TranslationQualityPanel({ quality }: { quality: TranslationQuality }) {
  const { t } = useI18n();
  const statusLabel = t(`evidenceDb.translation.status.${quality.status}`);
  const warningCount = quality.warnings.length;

  return (
    <section
      className="edb-card"
      style={{
        borderRadius: "var(--radius-card)",
        padding: 16,
        display: "flex",
        flexDirection: "column",
        gap: 10,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <Languages style={{ width: 16, height: 16, color: "var(--color-text-muted)" }} aria-hidden />
        <h3 style={{ margin: 0, fontSize: 14, fontWeight: 600, color: "var(--color-text-strong)" }}>
          {t("evidenceDb.translation.title")}
        </h3>
        <span
          style={{
            borderRadius: 999,
            border: `1px solid ${statusColor(quality.status)}`,
            padding: "1px 8px",
            fontSize: 12,
            fontWeight: 500,
            color: statusColor(quality.status),
          }}
        >
          {statusLabel}
        </span>
        <span style={{ marginLeft: "auto", fontSize: 12, color: "var(--color-text-muted)" }}>
          {[quality.provider, quality.model].filter(Boolean).join(" · ")}
          {quality.duration_seconds != null ? ` · ${quality.duration_seconds.toFixed(1)}s` : ""}
        </span>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))",
          gap: 8,
        }}
      >
        {[
          [t("evidenceDb.translation.coverage"), percent(quality.block_coverage)],
          [t("evidenceDb.translation.cjkResidue"), percent(quality.untranslated_cjk_ratio)],
          [t("evidenceDb.translation.redactions"), quality.redaction_count.toLocaleString()],
          [
            t("evidenceDb.translation.glossary"),
            `${quality.terminology_hits}/${quality.terminology_size}`,
          ],
        ].map(([label, value]) => (
          <div
            key={label}
            style={{
              borderRadius: 8,
              backgroundColor: "var(--color-subtle-bg)",
              padding: "8px 10px",
            }}
          >
            <div style={{ fontSize: 11, color: "var(--color-text-muted)" }}>{label}</div>
            <div style={{ marginTop: 2, fontFamily: "var(--font-mono)", fontSize: 14, color: "var(--color-text-strong)" }}>
              {value}
            </div>
          </div>
        ))}
      </div>

      {quality.error ? (
        <p style={{ margin: 0, fontSize: 12, color: "var(--color-error-text)" }}>
          {t("evidenceDb.translation.error")}: {quality.error}
        </p>
      ) : warningCount > 0 ? (
        <details style={{ fontSize: 12, color: "var(--color-warning-text)" }}>
          <summary style={{ cursor: "pointer" }}>
            <AlertTriangle style={{ display: "inline", width: 12, height: 12, marginRight: 4 }} aria-hidden />
            {t("evidenceDb.translation.warnings", { count: String(warningCount) })}
          </summary>
          <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
            {quality.warnings.slice(0, 5).map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </details>
      ) : (
        <p style={{ margin: 0, fontSize: 12, color: "var(--color-text-muted)" }}>
          {t("evidenceDb.translation.noWarnings")}
        </p>
      )}
    </section>
  );
}
