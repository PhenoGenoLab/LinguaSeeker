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

  return (
    <form
      onSubmit={handleSubmit}
      className="ls-panel"
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="ls-panel-head">
        <div style={{ minWidth: 0 }}>
          <h2 className="ls-section-title">{t("evidence.search.heading")}</h2>
          <p className="ls-section-sub">{t("evidence.search.description")}</p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Button type="primary" htmlType="submit" loading={isSearching}>
            <Search size={18} />
            {t("evidence.search.btn")}
          </Button>
          <Button type="text" onClick={onClear}>
            <X size={18} />
            {t("evidence.search.clear")}
          </Button>
        </div>
      </div>

      {/* Input fields with icons */}
      <div className="edb-search-grid">
        <div>
          <label className="ls-field-label">{t("evidence.search.gene")}</label>
          <Input
            prefix={<Dna size={16} strokeWidth={1.5} style={{ color: "var(--color-text-muted)" }} />}
            placeholder={t("evidence.search.genePh")}
            value={filters.gene ?? ""}
            onChange={(e) => onUpdateFilter("gene", e.target.value)}
          />
        </div>
        <div>
          <label className="ls-field-label">{t("evidence.search.variant")}</label>
          <Input
            prefix={<FlaskConical size={16} strokeWidth={1.5} style={{ color: "var(--color-text-muted)" }} />}
            placeholder={t("evidence.search.variantPh")}
            value={filters.variant ?? ""}
            onChange={(e) => onUpdateFilter("variant", e.target.value)}
          />
        </div>
        <div>
          <label className="ls-field-label">{t("evidence.search.disease")}</label>
          <Input
            prefix={<Stethoscope size={16} strokeWidth={1.5} style={{ color: "var(--color-text-muted)" }} />}
            placeholder={t("evidence.search.diseasePh")}
            value={filters.disease ?? ""}
            onChange={(e) => onUpdateFilter("disease", e.target.value)}
          />
        </div>
        <div>
          <label className="ls-field-label">{t("evidence.search.pmid")}</label>
          <Input
            prefix={<Hash size={16} strokeWidth={1.5} style={{ color: "var(--color-text-muted)" }} />}
            placeholder={t("evidence.search.pmidPh")}
            value={filters.pmid ?? ""}
            onChange={(e) => onUpdateFilter("pmid", e.target.value)}
          />
        </div>
      </div>
    </form>
  );
}