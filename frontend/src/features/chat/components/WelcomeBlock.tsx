import { useI18n } from "@/lib/i18n";
import { ChevronRight, ClipboardCheck, Database, FlaskConical, Upload } from "lucide-react";

interface SuggestionRow {
  icon: React.ReactNode;
  title: string;
  description: string;
  /** Action dispatched when the chip is clicked. */
  action: WelcomeAction;
}

export interface WelcomeAction {
  kind: "send-message";
  message: string;
}

function getSuggestions(t: (key: string) => string): SuggestionRow[] {
  return [
    {
      icon: <FlaskConical style={{ width: 16, height: 16, strokeWidth: 1.5 }} />,
      title: t("chat.welcome.pipeline.title"),
      description: t("chat.welcome.pipeline.desc"),
      action: {
        kind: "send-message",
        message:
          "Start an online evidence pipeline. Identifier: PMID 28499369. Use bilingual extraction and source-grounded evidence review.",
      },
    },
    {
      icon: <Upload style={{ width: 16, height: 16, strokeWidth: 1.5 }} />,
      title: t("chat.welcome.upload.title"),
      description: t("chat.welcome.upload.desc"),
      action: {
        kind: "send-message",
        message:
          "I want to upload a PDF source paper for bilingual evidence extraction. Please collect any needed target details and ask for final confirmation before showing the in-chat upload control.",
      },
    },
    {
      icon: <Database style={{ width: 16, height: 16, strokeWidth: 1.5 }} />,
      title: t("chat.welcome.search.title"),
      description: t("chat.welcome.search.desc"),
      action: {
        kind: "send-message",
        message:
          "Help me search the evidence base by gene, variant, disease, PMID, or DOI.",
      },
    },
    {
      icon: <ClipboardCheck style={{ width: 16, height: 16, strokeWidth: 1.5 }} />,
      title: t("chat.welcome.review.title"),
      description: t("chat.welcome.review.desc"),
      action: {
        kind: "send-message",
        message:
          "Help me review evidence items that need expert review and prepare an evidence summary report.",
      },
    },
  ];
}

export interface WelcomeBlockProps {
  onPick?: (action: WelcomeAction) => void;
}

export function WelcomeBlock({ onPick }: WelcomeBlockProps) {
  const { t } = useI18n();
  const suggestions = getSuggestions(t);

  return (
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        <div>
          <h2 style={{ fontSize: 20, lineHeight: "30px", fontWeight: 600, letterSpacing: "var(--tracking-title)", color: "var(--color-text-strong)", margin: 0 }}>
            {t("chat.welcome.heading")}
          </h2>
          <p style={{ margin: "4px 0 0", fontSize: 14, lineHeight: "20px", color: "var(--color-text-muted)" }}>
            {t("chat.welcome.description")}
          </p>
        </div>

        <div className="cv-suggestion-list">
          {suggestions.map((chip) => {
            const isInteractive = Boolean(onPick);
            return (
              <button
                key={chip.title}
                type="button"
                onClick={() => onPick?.(chip.action)}
                disabled={!isInteractive}
                className="cv-suggestion-row"
              >
                <span className="cv-suggestion-icon">{chip.icon}</span>
                <span style={{ minWidth: 0, flex: 1 }}>
                  <span className="cv-suggestion-title">{chip.title}</span>
                  <span className="cv-suggestion-desc">{chip.description}</span>
                </span>
                <ChevronRight size={16} strokeWidth={1.5} aria-hidden="true" />
              </button>
            );
          })}
        </div>

        <p
          style={{
            borderTop: "1px solid var(--color-border)",
            paddingTop: 12,
            margin: 0,
            fontSize: 12,
            lineHeight: "18px",
            color: "var(--color-text-muted)",
          }}
        >
          {t("chat.welcome.disclaimer")}
        </p>
      </div>
  );
}
