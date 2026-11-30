import "@testing-library/jest-dom/vitest";

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { TranslationQualityPanel } from "../../../src/features/evidence-db/components/TranslationQualityPanel";
import type { TranslationQuality } from "../../../src/features/evidence-search/types/evidenceSearch";

vi.mock("../../../src/lib/i18n", () => ({
  useI18n: () => ({
    t: (key: string, params?: Record<string, unknown>) =>
      `${key}${params ? JSON.stringify(params) : ""}`,
  }),
}));

function quality(overrides: Partial<TranslationQuality> = {}): TranslationQuality {
  return {
    status: "completed",
    source_chars: 100,
    translated_chars: 100,
    redaction_count: 0,
    terminology_size: 0,
    terminology_hits: 0,
    warnings: [],
    ...overrides,
  };
}

describe("TranslationQualityPanel", () => {
  afterEach(() => {
    cleanup();
  });

  it("shows the translation error and unavailable metrics", () => {
    render(
      <TranslationQualityPanel
        quality={quality({
          status: "failed",
          source_chars: 20000,
          translated_chars: 0,
          block_coverage: null,
          untranslated_cjk_ratio: null,
          error: "context window exceeded",
        })}
      />,
    );

    expect(screen.getByText("evidenceDb.translation.status.failed")).toBeInTheDocument();
    expect(screen.getByText(/context window exceeded/)).toBeInTheDocument();
    expect(screen.getAllByText("—")).toHaveLength(2);
  });

  it("caps overlong warning lists at five entries", () => {
    render(
      <TranslationQualityPanel
        quality={quality({
          warnings: ["w1", "w2", "w3", "w4", "w5", "w6"],
        })}
      />,
    );

    expect(screen.getByText(/evidenceDb\.translation\.warnings/)).toBeInTheDocument();
    for (const warning of ["w1", "w2", "w3", "w4", "w5"]) {
      expect(screen.getByText(warning)).toBeInTheDocument();
    }
    expect(screen.queryByText("w6")).not.toBeInTheDocument();
  });
});
