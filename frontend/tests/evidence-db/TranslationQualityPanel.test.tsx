import "@testing-library/jest-dom/vitest";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/i18n", () => ({
  useI18n: () => ({ t: (key: string, params?: Record<string, unknown>) => `${key}${params ? JSON.stringify(params) : ""}` }),
}));

import { TranslationQualityPanel } from "../../src/features/evidence-db/components/TranslationQualityPanel";

describe("TranslationQualityPanel", () => {
  it("shows provenance, coverage, residue, and warnings", () => {
    render(
      <TranslationQualityPanel
        quality={{
          status: "completed",
          provider: "tokenhub.example",
          model: "hy-mt3-pro",
          duration_seconds: 12.5,
          source_chars: 100,
          translated_chars: 120,
          block_coverage: 0.5,
          untranslated_cjk_ratio: 0.02,
          redaction_count: 3,
          terminology_size: 4,
          terminology_hits: 2,
          warnings: ["manual_review: 1 blocks flagged"],
          error: null,
        }}
      />,
    );

    expect(screen.getByText("evidenceDb.translation.title")).toBeInTheDocument();
    expect(screen.getByText(/tokenhub\.example · hy-mt3-pro · 12\.5s/)).toBeInTheDocument();
    expect(screen.getByText("50%")).toBeInTheDocument();
    expect(screen.getByText("2%")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("2/4")).toBeInTheDocument();
    expect(screen.getByText(/evidenceDb\.translation\.warnings/)).toBeInTheDocument();
  });

  it("shows a failed translation error", () => {
    render(
      <TranslationQualityPanel
        quality={{
          status: "failed",
          source_chars: 10,
          translated_chars: 0,
          redaction_count: 0,
          terminology_size: 0,
          terminology_hits: 0,
          warnings: [],
          error: "RuntimeError: timeout",
        }}
      />,
    );

    expect(screen.getByText(/RuntimeError: timeout/)).toBeInTheDocument();
  });
});
