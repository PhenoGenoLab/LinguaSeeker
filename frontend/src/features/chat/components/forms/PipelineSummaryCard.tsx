import { useRef, useState } from "react";
import { Button, Input } from "antd";
import { Badge } from "@/components/ui/Badge";
import { useI18n } from "@/lib/i18n";
import {
  CheckCircle2,
  FileText,
  Globe,
  Search,
  Tag,
  Upload,
} from "lucide-react";

/** Slot schema mirrors the backend-emitted `action.slots` for
 *  `confirm-pipeline`. Keys are snake_case to avoid a mapping layer. */
export interface PipelineSummarySlots {
  [key: string]: string | undefined;
  source_type?: string;
  query?: string;
  identifiers?: string;
  gene_symbol?: string;
  disease_name?: string;
  variant_hgvs_p?: string;
  filename?: string;
  workflow?: string;
}

interface PipelineSummaryCardProps {
  slots: PipelineSummarySlots;
  onConfirm: (slots: PipelineSummarySlots) => Promise<void>;
  onModify?: () => void;
  isSubmitting?: boolean;
}

interface FieldRowProps {
  icon: React.ReactNode;
  label: string;
  value: string;
  mono?: boolean;
}

function FieldRow({ icon, label, value, mono }: FieldRowProps) {
  return (
    <div style={{ display: "flex", alignItems: "flex-start", gap: 10, padding: "6px 0" }}>
      <span style={{
        marginTop: 2,
        display: "flex",
        width: 20,
        height: 20,
        flexShrink: 0,
        alignItems: "center",
        justifyContent: "center",
        color: "var(--color-text-muted)",
      }}>
        {icon}
      </span>
      <div style={{ minWidth: 0, flex: 1 }}>
        <span style={{
          display: "block",
          fontSize: 12,
          fontWeight: 500,
          color: "var(--color-text-muted)",
        }}>
          {label}
        </span>
        <span
          style={{
            display: "block",
            fontSize: 13,
            color: "var(--color-text)",
            fontFamily: mono ? "var(--font-mono)" : undefined,
          }}
        >
          {value}
        </span>
      </div>
    </div>
  );
}

const targetFields = [
  ["gene_symbol", "chat.upload.gene"],
  ["disease_name", "chat.upload.disease"],
  ["variant_hgvs_p", "chat.upload.variant"],
] as const;

/** Reviews the source and optional extraction scope before starting a task. */
export function PipelineSummaryCard({
  slots,
  onConfirm,
  onModify,
  isSubmitting,
}: PipelineSummaryCardProps) {
  const { t } = useI18n();
  const [draft, setDraft] = useState(slots);
  const [submitState, setSubmitState] = useState<"idle" | "submitting" | "error" | "submitted">("idle");
  const submitting = useRef(false);
  const busy = isSubmitting || submitState === "submitting";
  const locked = busy || submitState === "submitted";

  const handleConfirm = async () => {
    if (submitting.current || locked || !hasData) return;
    submitting.current = true;
    setSubmitState("submitting");
    try {
      await onConfirm(draft);
      setSubmitState("submitted");
    } catch {
      submitting.current = false;
      setSubmitState("error");
    }
  };

  const isOnline = slots.source_type !== "local";
  const sourceLabel = isOnline ? t("chat.summary.onlineSearch") : t("chat.summary.pdfUpload");
  const sourceIcon = isOnline ? (
    <Globe style={{ width: 14, height: 14 }} />
  ) : (
    <Upload style={{ width: 14, height: 14 }} />
  );

  const hasData = isOnline
    ? Boolean(slots.query?.trim() || slots.identifiers?.split(/[,\s]+/).some(Boolean))
    : true;

  return (
    <div style={{
      width: "100%",
      maxWidth: 448,
      overflow: "hidden",
      borderRadius: "var(--radius-deco)",
      border: "1px solid var(--color-border)",
      backgroundColor: "var(--color-surface)",
    }}>
      <div style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        borderBottom: "1px solid var(--color-bg-muted)",
        padding: "10px 16px",
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <FileText style={{ width: 16, height: 16, color: "var(--color-primary-600)" }} aria-hidden />
          <span style={{ fontSize: 13, fontWeight: 600, color: "var(--color-text)" }}>
            {t("chat.summary.heading")}
          </span>
        </div>
        <Badge variant="info">
          <span style={{ display: "flex", alignItems: "center", gap: 4 }}>
            {sourceIcon}
            {sourceLabel}
          </span>
        </Badge>
      </div>

      <div style={{ padding: "8px 16px" }}>
        {isOnline && slots.identifiers && (
          <div style={{ borderBottom: "1px solid var(--color-surface)" }}>
            <FieldRow
              icon={<Tag style={{ width: 14, height: 14 }} />}
              label={t("chat.summary.identifiers")}
              value={slots.identifiers}
              mono
            />
          </div>
        )}
        {isOnline && slots.query && (
          <div style={{ borderBottom: "1px solid var(--color-surface)" }}>
            <FieldRow
              icon={<Search style={{ width: 14, height: 14 }} />}
              label={t("chat.summary.searchQuery")}
              value={slots.query}
            />
          </div>
        )}
        {!isOnline && slots.filename && (
          <div style={{ borderBottom: "1px solid var(--color-surface)" }}>
            <FieldRow
              icon={<FileText style={{ width: 14, height: 14 }} />}
              label={t("chat.summary.document")}
              value={slots.filename}
            />
          </div>
        )}
        {!isOnline && !slots.filename && (
          <div style={{ borderBottom: "1px solid var(--color-surface)" }}>
            <FieldRow
              icon={<Upload style={{ width: 14, height: 14 }} />}
              label={t("chat.summary.document")}
              value={t("chat.summary.uploadHint")}
            />
          </div>
        )}
        {slots.workflow === "bilingual-source-review" && (
          <FieldRow
            icon={<FileText style={{ width: 14, height: 14 }} />}
            label={t("chat.summary.workflow")}
            value={t("chat.summary.bilingualReview")}
          />
        )}
        <fieldset disabled={locked} style={{ border: 0, margin: "8px 0", padding: 0, minWidth: 0 }}>
          <legend style={{ fontSize: 12, color: "var(--color-text-muted)" }}>
            {t("chat.upload.targetHeading")}
          </legend>
          <div style={{ display: "grid", gap: 6 }}>
            {targetFields.map(([field, label]) => (
              <label key={field} style={{ fontSize: 12 }}>
                {t(label)}
                <Input
                  size="small"
                  value={draft[field] ?? ""}
                  onChange={(event) => setDraft((prev) => ({ ...prev, [field]: event.target.value }))}
                />
              </label>
            ))}
          </div>
        </fieldset>
        {submitState === "error" && <p role="alert" style={{ color: "var(--color-error-text)" }}>{t("chat.summary.startError")}</p>}
      </div>

      <div style={{
        display: "flex",
        alignItems: "center",
        gap: 8,
        borderTop: "1px solid var(--color-bg-muted)",
        padding: "10px 16px",
      }}>
        <Button
          size="small"
          onClick={handleConfirm}
          disabled={!hasData || locked}
          loading={busy}
          style={{ flex: 1 }}
        >
          <CheckCircle2 style={{ width: 14, height: 14, marginRight: 6 }} />
          {t("chat.summary.confirm")}
        </Button>
        {onModify && (
          <Button size="small" type="text" onClick={onModify} disabled={locked}>
            {t("chat.summary.modify")}
          </Button>
        )}
      </div>
    </div>
  );
}
