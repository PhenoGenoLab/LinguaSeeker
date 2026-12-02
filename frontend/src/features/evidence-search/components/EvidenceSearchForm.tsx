import { useId } from "react";
import { Search, X, Dna, FlaskConical, Stethoscope, Hash } from "lucide-react";
import { Button, Input } from "antd";
import type { EvidenceSearchQuery } from "../types/evidenceSearch";
import { useI18n } from "@/lib/i18n";

interface EvidenceSearchFormProps {
  filters: EvidenceSearchQuery;
  onUpdateFilter: (key: keyof EvidenceSearchQuery, value: string) => void;
  onSearch: () => void;
  onClear: () => void;
  isSearching?: boolean;
}

export function EvidenceSearchForm({
  filters,
  onUpdateFilter,
  onSearch,
  onClear,
  isSearching,
}: EvidenceSearchFormProps) {
  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    onSearch();
  }
  const { t } = useI18n();
  const formId = useId();

  return (
    <form
      onSubmit={handleSubmit}
      className="ls-panel ls-panel--flush edb-search-form"
    >
      <div className="ls-toolbar ls-toolbar--ruled">
        <div>
          <h2 className="ls-section-title">{t("evidence.search.heading")}</h2>
          <p className="ls-section-sub">{t("evidence.search.description")}</p>
        </div>
      </div>
      {/* Input fields with icons */}
      <div className="edb-search-grid ls-toolbar">
        <div>
          <label className="ls-field-label" htmlFor={`${formId}-gene`}>{t("evidence.search.gene")}</label>
          <Input
            id={`${formId}-gene`}
            prefix={<Dna size={16} strokeWidth={1.5} style={{ color: "var(--color-text-muted)" }} />}
            placeholder={t("evidence.search.genePh")}
            value={filters.gene ?? ""}
            onChange={(e) => onUpdateFilter("gene", e.target.value)}
          />
        </div>
        <div>
          <label className="ls-field-label" htmlFor={`${formId}-variant`}>{t("evidence.search.variant")}</label>
          <Input
            id={`${formId}-variant`}
            prefix={<FlaskConical size={16} strokeWidth={1.5} style={{ color: "var(--color-text-muted)" }} />}
            placeholder={t("evidence.search.variantPh")}
            value={filters.variant ?? ""}
            onChange={(e) => onUpdateFilter("variant", e.target.value)}
          />
        </div>
        <div>
          <label className="ls-field-label" htmlFor={`${formId}-disease`}>{t("evidence.search.disease")}</label>
          <Input
            id={`${formId}-disease`}
            prefix={<Stethoscope size={16} strokeWidth={1.5} style={{ color: "var(--color-text-muted)" }} />}
            placeholder={t("evidence.search.diseasePh")}
            value={filters.disease ?? ""}
            onChange={(e) => onUpdateFilter("disease", e.target.value)}
          />
        </div>
        <div>
          <label className="ls-field-label" htmlFor={`${formId}-pmid`}>{t("evidence.search.pmid")}</label>
          <Input
            id={`${formId}-pmid`}
            prefix={<Hash size={16} strokeWidth={1.5} style={{ color: "var(--color-text-muted)" }} />}
            placeholder={t("evidence.search.pmidPh")}
            value={filters.pmid ?? ""}
            onChange={(e) => onUpdateFilter("pmid", e.target.value)}
          />
        </div>
      </div>
      <div className="ls-toolbar" style={{ justifyContent: "flex-end", paddingTop: 0 }}>
        <Button type="text" htmlType="button" onClick={onClear} icon={<X size={16} />}>
          {t("evidence.search.clear")}
        </Button>
        <Button type="primary" htmlType="submit" loading={isSearching} icon={<Search size={18} />}>
          {t("evidence.search.btn")}
        </Button>
      </div>
    </form>
  );
}