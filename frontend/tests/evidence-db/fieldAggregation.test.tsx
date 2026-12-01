import { describe, expect, it } from "vitest";

import { aggregateEvidenceFields } from "../../src/features/evidence-db/utils/fieldAggregation";
import type { EvidenceGroupItem } from "../../src/features/evidence-search/types/evidenceSearch";

function item(
  id: string,
  fieldId: string,
  overrides: Partial<EvidenceGroupItem> = {},
): EvidenceGroupItem {
  return {
    canonical_evidence_id: id,
    field_id: fieldId,
    field_name: fieldId,
    category: fieldId.split(".")[0],
    value: "v",
    review_status: "provisional",
    confidence: 0.8,
    track: "original",
    page: 1,
    ...overrides,
  };
}

describe("aggregateEvidenceFields", () => {
  it("collapses mentions of one field and marks mixed statuses provisional", () => {
    const groups = aggregateEvidenceFields([
      item("a", "gene.name", { value: "BRCA1", page: 3 }),
      item("b", "gene.name", { value: "BRCA1", page: 1, track: "translated" }),
      item("c", "gene.name", { value: "BRCA2", review_status: "approved" }),
    ]);

    expect(groups).toHaveLength(1);
    expect(groups[0].itemIds).toEqual(["a", "b", "c"]);
    expect(groups[0].mentionCount).toBe(3);
    expect(groups[0].values).toEqual(["BRCA1", "BRCA2"]);
    expect(groups[0].pages).toEqual([1, 3]);
    expect(groups[0].reviewStatus).toBe("provisional");
    expect(groups[0].confidence).toBeCloseTo(0.8);
  });

  it("sorts fields by category then name", () => {
    const groups = aggregateEvidenceFields([
      item("a", "variant.hgvs", { field_name: "HGVS" }),
      item("b", "gene.name", { field_name: "Gene" }),
      item("c", "gene.role", { field_name: "Role" }),
    ]);

    expect(groups.map((group) => group.key)).toEqual([
      "gene.name",
      "gene.role",
      "variant.hgvs",
    ]);
  });
});

describe("aggregateEvidenceFields mention expansion", () => {
  it("retains every mention so one field can expand to its sources", () => {
    const groups = aggregateEvidenceFields([
      item("a", "gene.name", { value: "BRCA1", page: 3 }),
      item("b", "gene.name", { value: "BRCA1", page: 1, track: "translated" }),
    ]);

    expect(groups).toHaveLength(1);
    expect(groups[0].items).toHaveLength(2);
    expect(groups[0].items.map((mention) => mention.canonical_evidence_id)).toEqual(["a", "b"]);
    expect(groups[0].items[1].track).toBe("translated");
  });
});
