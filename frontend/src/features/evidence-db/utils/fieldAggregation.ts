import type {
  EvidenceGroupItem,
  ReviewStatusValue,
} from "@/features/evidence-search/types/evidenceSearch";

export interface AggregatedEvidenceField {
  key: string;
  fieldId: string;
  fieldName: string;
  category: string | null;
  itemIds: string[];
  values: string[];
  pages: number[];
  mentionCount: number;
  reviewStatus: ReviewStatusValue;
  confidence: number | null;
  items: EvidenceGroupItem[];
}

function categoryOf(item: EvidenceGroupItem): string | null {
  return (
    item.category ??
    (item.field_id.includes(".") ? item.field_id.split(".")[0] : null)
  );
}

/** Collapse repeated mentions of one field into a single review unit. */
export function aggregateEvidenceFields(
  items: EvidenceGroupItem[],
): AggregatedEvidenceField[] {
  const groups = new Map<string, {
    fieldName: string;
    category: string | null;
    itemIds: string[];
    values: Set<string>;
    pages: Set<number>;
    statuses: Record<string, number>;
    confidences: number[];
    items: EvidenceGroupItem[];
  }>();

  for (const item of items) {
    const fieldId = item.field_id;
    let group = groups.get(fieldId);
    if (!group) {
      group = {
        fieldName: item.field_name ?? fieldId,
        category: categoryOf(item),
        itemIds: [],
        values: new Set<string>(),
        pages: new Set<number>(),
        statuses: {},
        confidences: [],
        items: [],
      };
      groups.set(fieldId, group);
    }
    group.itemIds.push(item.canonical_evidence_id);
    group.items.push(item);
    const value = item.value?.trim();
    if (value) group.values.add(value);
    if (typeof item.page === "number") group.pages.add(item.page);
    group.statuses[item.review_status] =
      (group.statuses[item.review_status] ?? 0) + 1;
    if (typeof item.confidence === "number") {
      group.confidences.push(item.confidence);
    }
  }

  return [...groups.entries()]
    .map(([fieldId, group]) => {
      const statuses = Object.entries(group.statuses).sort(
        (a, b) => b[1] - a[1],
      );
      const reviewStatus =
        statuses.length === 1
          ? (statuses[0][0] as ReviewStatusValue)
          : "provisional";
      const confidence = group.confidences.length
        ? group.confidences.reduce((sum, value) => sum + value, 0) /
          group.confidences.length
        : null;
      return {
        key: fieldId,
        fieldId,
        fieldName: group.fieldName,
        category: group.category,
        itemIds: group.itemIds,
        values: [...group.values],
        pages: [...group.pages].sort((a, b) => a - b),
        mentionCount: group.itemIds.length,
        reviewStatus,
        confidence,
        items: group.items,
      };
    })
    .sort((a, b) => {
      const byCategory = (a.category ?? "~").localeCompare(
        b.category ?? "~",
      );
      return byCategory || a.fieldName.localeCompare(b.fieldName);
    });
}
