import { AlertCircle, CheckCircle2, Cpu, Package } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { formatDuration } from "@/lib/utils/format";
import { useRunObservability } from "../hooks/useRunObservability";
import { Skeleton } from "@/components/ui/Skeleton";

function formatBytes(value: number | null): string {
  if (value == null) return "—";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function stageLabel(stage: string, t: (key: string) => string): string {
  const key = `pipeline.manifest.stage.${stage}`;
  const label = t(key);
  return label === key ? stage.replace(/_/g, " ") : label;
}

function artifactLabel(key: string, t: (key: string) => string): string {
  const i18nKey = `pipeline.manifest.artifact.${key}`;
  const label = t(i18nKey);
  return label === i18nKey ? key.replace(/_/g, " ") : label;
}

export function RunManifestPanel({ runId }: { runId: string }) {
  const { t } = useI18n();
  const { data, isLoading, isError } = useRunObservability(runId);

  if (isLoading && !data) {
    return (
      <section className="edb-card" style={{ borderRadius: "var(--radius-panel)", padding: 20 }}>
        <Skeleton variant="line" width={220} height={12} />
        <div style={{ marginTop: 12 }}>
          <Skeleton variant="line" width="100%" height={8} />
        </div>
      </section>
    );
  }
  if (isError || !data) return null;

  return (
    <section
      className="edb-card"
      style={{
        borderRadius: "var(--radius-panel)",
        padding: 20,
        display: "flex",
        flexDirection: "column",
        gap: 16,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <Package style={{ width: 18, height: 18, color: "var(--color-text-muted)" }} aria-hidden />
        <h2 style={{ margin: 0, fontSize: 18, fontWeight: 600, color: "var(--color-text-strong)" }}>
          {t("pipeline.manifest.title")}
        </h2>
        <span style={{ fontSize: 12, color: "var(--color-text-muted)" }}>
          {formatDuration(data.elapsed_seconds ?? 0)} · {data.pipeline_status}
        </span>
        {data.source_hash && (
          <span
            title={data.source_hash}
            style={{
              marginLeft: "auto",
              borderRadius: 6,
              backgroundColor: "var(--color-bg-muted)",
              padding: "2px 8px",
              fontFamily: "var(--font-mono)",
              fontSize: 11,
              color: "var(--color-text-muted)",
            }}
          >
            sha256:{data.source_hash.slice(0, 12)}
          </span>
        )}
      </div>

      {data.error_message && (
        <div
          style={{
            border: "1px solid var(--color-error-border)",
            backgroundColor: "var(--color-error-bg)",
            borderRadius: 8,
            padding: "8px 12px",
            fontSize: 12,
            color: "var(--color-error-text)",
          }}
        >
          <AlertCircle style={{ display: "inline", width: 14, height: 14, marginRight: 6 }} aria-hidden />
          {data.error_message}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 16 }}>
        <div>
          <h3 style={{ display: "flex", alignItems: "center", gap: 6, margin: "0 0 8px", fontSize: 13, color: "var(--color-text-strong)" }}>
            <Cpu style={{ width: 14, height: 14 }} aria-hidden />
            {t("pipeline.manifest.models")}
          </h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {data.models.map((model) => (
              <div
                key={`${model.stage}-${model.model ?? ""}`}
                style={{
                  display: "grid",
                  gridTemplateColumns: "minmax(110px, 1fr) minmax(0, 1.4fr)",
                  gap: 8,
                  borderRadius: 6,
                  backgroundColor: "var(--color-subtle-bg)",
                  padding: "6px 8px",
                  fontSize: 12,
                }}
              >
                <span style={{ color: "var(--color-text-secondary)" }}>{stageLabel(model.stage, t)}</span>
                <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontFamily: "var(--font-mono)", color: "var(--color-code-text)" }} title={model.model ?? ""}>
                  {[model.provider, model.model].filter(Boolean).join(" / ") || "—"}
                </span>
              </div>
            ))}
            {data.models.length === 0 && (
              <span style={{ fontSize: 12, color: "var(--color-text-muted)" }}>{t("pipeline.manifest.noModels")}</span>
            )}
          </div>
        </div>

        <div>
          <h3 style={{ display: "flex", alignItems: "center", gap: 6, margin: "0 0 8px", fontSize: 13, color: "var(--color-text-strong)" }}>
            <Package style={{ width: 14, height: 14 }} aria-hidden />
            {t("pipeline.manifest.artifacts")}
          </h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            {data.artifacts.map((artifact) => (
              <div
                key={`${artifact.key}-${artifact.path}`}
                title={artifact.path}
                style={{
                  display: "grid",
                  gridTemplateColumns: "16px minmax(100px, 0.8fr) minmax(0, 2fr) auto",
                  alignItems: "center",
                  gap: 6,
                  fontSize: 11,
                  color: "var(--color-text-secondary)",
                }}
              >
                {artifact.exists ? (
                  <CheckCircle2 style={{ width: 12, height: 12, color: "var(--color-success-text)" }} aria-hidden />
                ) : (
                  <AlertCircle style={{ width: 12, height: 12, color: "var(--color-error-text)" }} aria-hidden />
                )}
                <span>{artifactLabel(artifact.key, t)}</span>
                <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontFamily: "var(--font-mono)" }}>
                  {artifact.path}
                </span>
                <span style={{ fontFamily: "var(--font-mono)" }}>{formatBytes(artifact.size_bytes)}</span>
              </div>
            ))}
            {data.artifacts.length === 0 && (
              <span style={{ fontSize: 12, color: "var(--color-text-muted)" }}>{t("pipeline.manifest.noArtifacts")}</span>
            )}
          </div>
        </div>
      </div>

      {Object.keys(data.prompt_versions).length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6, fontSize: 11, color: "var(--color-text-muted)" }}>
          {Object.entries(data.prompt_versions).map(([stage, version]) => (
            <span key={stage} style={{ borderRadius: 4, backgroundColor: "var(--color-bg-muted)", padding: "2px 6px" }}>
              {stage}: {version}
            </span>
          ))}
        </div>
      )}
    </section>
  );
}
