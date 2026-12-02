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
    <div className="cv-welcome">
      <div>
        <h2 className="ls-section-title">{t("chat.welcome.heading")}</h2>
        <p className="ls-section-sub">{t("chat.welcome.description")}</p>
      </div>

      <div className="cv-suggestion-list ls-panel ls-panel--flush">
        {suggestions.map((chip) => (
          <button
            key={chip.title}
            type="button"
            onClick={() => onPick?.(chip.action)}
            disabled={!onPick}
            className="cv-suggestion-row"
          >
            <span className="cv-suggestion-icon" aria-hidden>{chip.icon}</span>
            <span className="cv-suggestion-copy">
              <span className="cv-suggestion-title">{chip.title}</span>
              <span className="cv-suggestion-desc">{chip.description}</span>
            </span>
            <ChevronRight className="cv-suggestion-icon" size={16} strokeWidth={1.5} aria-hidden />
          </button>
        ))}
      </div>

      <p className="cv-welcome-disclaimer">{t("chat.welcome.disclaimer")}</p>
    </div>
  );
}
