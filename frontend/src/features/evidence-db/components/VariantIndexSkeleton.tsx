import { Skeleton } from "@/components/ui/Skeleton";

/** Placeholder rows for the results pane; the real filters stay visible. */
export function VariantIndexSkeleton() {
  return (
    <div className="viv-skeleton viv-skeleton-list" aria-hidden="true">
      <div className="viv-skeleton-head">
        {Array.from({ length: 8 }).map((_, i) => (
          <Skeleton key={i} variant="text" style={{ width: 48, height: 10 }} />
        ))}
      </div>
      {Array.from({ length: 8 }).map((_, i) => (
        <div key={i} className="viv-skeleton-row">
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <Skeleton variant="text" style={{ width: 120, height: 16 }} />
            <Skeleton variant="line" style={{ width: 80 }} />
          </div>
          <Skeleton variant="text" style={{ width: "80%" }} />
          <Skeleton variant="pill" style={{ width: 52, height: 20 }} />
          <Skeleton variant="line" style={{ width: 48 }} />
          <Skeleton variant="line" style={{ width: 40 }} />
          <Skeleton variant="block" style={{ height: 4, borderRadius: 2 }} />
          <Skeleton variant="line" style={{ width: 60 }} />
          <Skeleton variant="line" style={{ width: 60 }} />
        </div>
      ))}
    </div>
  );
}