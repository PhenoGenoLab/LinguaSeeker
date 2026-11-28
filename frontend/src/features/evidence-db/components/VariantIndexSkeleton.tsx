import { Skeleton } from "@/components/ui/Skeleton";

/**
 * Structural skeleton matching VariantIndexView: stats, filters and list.
 * Geometry lives in evidence-db.css so mobile stacks instead of overflowing.
 */
export function VariantIndexSkeleton() {
  return (
    <div className="viv-skeleton">
      <section className="viv-skeleton-stats">
        {Array.from({ length: 4 }).map((_, i) => (
          <div
            key={i}
            className="stagger-in viv-skeleton-stat"
            style={{ animationDelay: `${i * 50}ms` }}
          >
            <Skeleton
              variant="block"
              style={{ width: 36, height: 36, borderRadius: 8, flexShrink: 0 }}
            />
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <Skeleton variant="text" style={{ width: 48, height: 20 }} />
              <Skeleton variant="line" style={{ width: 80 }} />
            </div>
          </div>
        ))}
      </section>

      <section className="viv-skeleton-filters">
        <div className="viv-skeleton-filter-row">
          <Skeleton variant="pill" style={{ flex: 1, height: 36 }} />
          <Skeleton variant="pill" style={{ width: 192, height: 36 }} />
        </div>
        <div className="viv-skeleton-chips">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} variant="pill" style={{ width: 64, height: 28 }} />
          ))}
        </div>
      </section>

      <div className="viv-skeleton-list">
        <div className="viv-skeleton-head">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} variant="text" style={{ width: 48, height: 10 }} />
          ))}
        </div>
        {Array.from({ length: 8 }).map((_, i) => (
          <div
            key={i}
            className="stagger-in viv-skeleton-row"
            style={{ animationDelay: `${(i + 4) * 50}ms` }}
          >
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
    </div>
  );
}