import { CATEGORY_COLORS } from "@/features/evidence-search/utils/evidenceDocument";
import { categoryLabel } from "@/features/evidence-search/utils/categoryStyles";
import type { AggregatedEvidenceField } from "../utils/fieldAggregation";

/* ── Category Toggle ────────────────────────────────────── */

export function CategoryToggle({
  category,
  count,
  checked,
  onChange,
}: {
  category: string;
  count: number;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  const hex = CATEGORY_COLORS[category]?.hex ?? "#64748B";

  return (
    <label
      style={{
        display: "flex",
        alignItems: "center",
        gap: 8,
        borderRadius: 8,
        border: checked ? "1px solid var(--color-border)" : "1px solid transparent",
        backgroundColor: checked ? "var(--color-surface)" : "var(--color-bg)",
        opacity: checked ? 1 : 0.5,
        padding: "6px 10px",
        fontSize: 12,
        fontWeight: 500,
        cursor: "pointer",
        transition: "background-color 150ms ease-out, border-color 150ms ease-out, opacity 150ms ease-out",
      }}
    >
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        style={{
          position: "absolute",
          width: 1,
          height: 1,
          padding: 0,
          margin: -1,
          overflow: "hidden",
          clip: "rect(0,0,0,0)",
          whiteSpace: "nowrap",
          borderWidth: 0,
        }}
      />
      <div
        style={{
          display: "flex",
          width: 16,
          height: 16,
          flexShrink: 0,
          alignItems: "center",
          justifyContent: "center",
          borderRadius: 4,
          border: checked ? "1px solid transparent" : "1px solid var(--color-text-muted)",
          backgroundColor: checked ? hex : "var(--color-surface)",
          color: checked ? "var(--color-text-strong)" : undefined,
          transition: "background-color 0.15s",
        }}
      >
        {checked && (
          <svg style={{ width: 12, height: 12 }} viewBox="0 0 12 12" fill="none">
            <path
              d="M2 6l3 3 5-5"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        )}
      </div>
      <span style={{ color: "var(--color-text-strong)" }}>
        <span style={{ fontFamily: "var(--font-mono)" }}>{category}</span>: {categoryLabel(category)}
      </span>
      <span style={{ marginLeft: "auto", fontFamily: "var(--font-mono)", color: "var(--color-text-secondary)" }}>{count}</span>
    </label>
  );
}

/* ── Evidence Navigator ─────────────────────────────────── */

export function EvidenceNavigator({
  groups,
  selectedId,
  onSelect,
  selectedKeys,
  onToggleSelected,
}: {
  groups: AggregatedEvidenceField[];
  selectedId?: string;
  onSelect: (id: string) => void;
  selectedKeys: Set<string>;
  onToggleSelected: (key: string) => void;
}) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      {groups.map((group) => {
        const hex = group.category
          ? CATEGORY_COLORS[group.category]?.hex ?? "#64748B"
          : "#64748B";
        const isSelected = selectedId
          ? group.itemIds.includes(selectedId)
          : false;
        const confidence = group.confidence ?? 0;
        const confColor = confidence >= 0.7 ? "#059669" : confidence >= 0.4 ? "#D97706" : "#EF4444";
        const statusColor =
          group.reviewStatus === "approved"
            ? "#059669"
            : group.reviewStatus === "rejected"
              ? "#EF4444"
              : group.reviewStatus === "corrected"
                ? "#D97706"
                : "#64748B";

        return (
          <div
            key={group.key}
            className={isSelected ? "bev-nav-item bev-nav-item--selected" : "bev-nav-item"}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              borderRadius: 8,
              padding: "6px 8px",
              fontSize: 12,
              transition: "background-color 150ms ease-out, border-color 150ms ease-out, opacity 150ms ease-out",
              border: isSelected ? undefined : "1px solid transparent",
            }}
          >
            <input
              type="checkbox"
              checked={selectedKeys.has(group.key)}
              onChange={() => onToggleSelected(group.key)}
              aria-label={`Select ${group.fieldName}`}
              style={{ flexShrink: 0, cursor: "pointer" }}
            />
            <button
              type="button"
              onClick={() => onSelect(group.itemIds[0])}
              title={`${group.fieldName} · ${group.mentionCount} mentions`}
              style={{
                display: "flex",
                minWidth: 0,
                flex: 1,
                alignItems: "center",
                gap: 8,
                padding: 0,
                textAlign: "left",
                cursor: "pointer",
                border: "none",
                background: "none",
              }}
            >
              <span
                style={{
                  width: 8,
                  height: 8,
                  flexShrink: 0,
                  borderRadius: "50%",
                  backgroundColor: hex,
                }}
              />
              <span style={{
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
                flex: 1,
                color: "var(--color-text-strong)",
                fontWeight: 500,
              }}>
                {group.fieldName}
              </span>
              <span style={{
                fontFamily: "var(--font-mono)",
                fontSize: 11,
                color: "var(--color-text-muted)",
              }}>
                ×{group.mentionCount}
              </span>
              <span
                aria-label={group.reviewStatus}
                title={group.reviewStatus}
                style={{
                  width: 6,
                  height: 6,
                  flexShrink: 0,
                  borderRadius: "50%",
                  backgroundColor: statusColor,
                }}
              />
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: confColor }}>
                {Math.round(confidence * 100)}%
              </span>
            </button>
          </div>
        );
      })}
    </div>
  );
}
