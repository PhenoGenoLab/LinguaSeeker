import "@testing-library/jest-dom/vitest";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/i18n", () => ({
  useI18n: () => ({
    t: (key: string, params?: Record<string, unknown>) =>
      `${key}${params ? JSON.stringify(params) : ""}`,
  }),
}));

import { PhaseDetailCard } from "../../src/features/pipeline/components/PhaseDetailCard";

describe("PhaseDetailCard translation stage", () => {
  it("renders the 3.5 translation summary inside phase 3", () => {
    render(
      <PhaseDetailCard
        phaseId="fact_chain"
        phase={{
          status: "completed",
          started_at: "2026-11-30T10:00:00",
          completed_at: "2026-11-30T10:01:00",
          duration_seconds: 60,
          summary: {
            translation: {
              status: "completed",
              provider: "tokenhub.example",
              model: "hy-mt3-pro",
              duration_seconds: 20,
              block_coverage: 0.8,
              untranslated_cjk_ratio: 0.01,
              redaction_count: 2,
              terminology_hits: 1,
              terminology_size: 3,
              warnings: [],
            },
          },
        }}
      />,
    );

    expect(screen.getByText("pipeline.translation.title")).toBeInTheDocument();
    expect(screen.getByText("pipeline.translation.status.completed")).toBeInTheDocument();
    expect(screen.getByText(/hy-mt3-pro/)).toBeInTheDocument();
    expect(screen.getByText(/80%/)).toBeInTheDocument();
    expect(screen.getByText(/1%/)).toBeInTheDocument();
    expect(screen.getByText("1/3")).toBeInTheDocument();
  });
});
