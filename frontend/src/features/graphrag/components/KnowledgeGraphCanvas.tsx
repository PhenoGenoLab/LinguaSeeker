import { useI18n } from "@/lib/i18n";
import { Graph, type GraphData } from "@antv/g6";
import { theme } from "antd";
import { useEffect, useMemo, useRef } from "react";
import type { KnowledgeGraph } from "../types/graphRag";
import "../graphrag.css";

interface KnowledgeGraphCanvasProps {
  graph: KnowledgeGraph;
  height?: number;
  onNodeClick?: (nodeId: string) => void;
}

/** Visual style for each entity type: fill and border. */
interface NodeTheme {
  fill: string;
  stroke: string;
  size: number;
}

const NODE_THEMES: Record<string, NodeTheme> = {
  Gene: { fill: "#4763d0", stroke: "#3149a8", size: 20 },
  Variant: { fill: "#4a9d5b", stroke: "#3a7d48", size: 18 },
  Disease: { fill: "#e0a326", stroke: "#b8831a", size: 18 },
  Phenotype: { fill: "#d95555", stroke: "#b23f3f", size: 18 },
  // Evidence documents bridge gene→variant→disease; render them small and
  // muted so the biomedical entities stay visually dominant.
  EvidenceDoc: { fill: "#9aa7bd", stroke: "#75839c", size: 12 },
  Evidence: { fill: "#4aa3c4", stroke: "#3982a0", size: 14 },
  Document: { fill: "#3a9270", stroke: "#2d7359", size: 14 },
  ProcessingRun: { fill: "#e08641", stroke: "#bd6c2e", size: 14 },
};

const UNKNOWN_THEME: NodeTheme = {
  fill: "#8c8c8c",
  stroke: "#6b6b6b",
  size: 16,
};

/** Keep larger subgraphs visually compact without blowing up sparse graphs. */
interface GraphScale {
  nodeScale: number;
  labelFontSize: number;
  linkDistance: number;
  nodeSpacing: number;
  maxZoom: number;
}

function computeScale(nodeCount: number): GraphScale {
  // Below this threshold the graph is sparse and needs no shrinking.
  const smallThreshold = 8;
  // Beyond this the graph is dense; clamp to the smallest visual footprint.
  const largeThreshold = 80;

  let nodeScale = 1;
  if (nodeCount > smallThreshold) {
    const t = Math.min(
      1,
      (nodeCount - smallThreshold) / (largeThreshold - smallThreshold),
    );
    // Interpolate from full size (1) down to a compact 0.55.
    nodeScale = 1 - 0.45 * t;
  }

  return {
    nodeScale,
    labelFontSize: Math.round(13 * (0.75 + 0.25 * nodeScale)),
    linkDistance: Math.round(100 + 48 * nodeScale),
    nodeSpacing: Math.round(14 + 10 * nodeScale),
    maxZoom: nodeCount <= smallThreshold ? 1.2 : 1.6,
  };
}

/** Keep long labels from taking over the layout. */
function truncateLabel(text: string, max = 18): string {
  if (text.length <= max) return text;
  return `${text.slice(0, max - 1)}…`;
}

/**
 * Map an edge's `evidence_count` property to a stroke width.
 *
 * Uses a logarithmic scale so a single piece of evidence still reads as a
 * visible line, while edges backed by hundreds of papers stay distinguishable
 * from the rest without dominating the canvas.
 */
const MIN_EDGE_WIDTH = 1;
const MAX_EDGE_WIDTH = 6;

function evidenceToEdgeWidth(evidenceCount: number | null | undefined): number {
  if (!evidenceCount || evidenceCount <= 0) return MIN_EDGE_WIDTH;
  // log10(1) = 0 → MIN; log10(1000) = 3 → MAX. Linear interpolation between.
  const logScale = Math.log10(evidenceCount);
  const ratio = Math.max(0, Math.min(1, logScale / 3));
  return MIN_EDGE_WIDTH + (MAX_EDGE_WIDTH - MIN_EDGE_WIDTH) * ratio;
}

/**
 * Convert a backend rel_type + edge properties into a human-readable label.
 *
 * The backend now distinguishes ClinGen's `ASSOC_DEFINITIVE`/`ASSOC_LIMITED`
 * from dosage-sensitivity relationships and from the literature bridge's
 * gene→variant→disease edges, so the visualization can show the real
 * relationship instead of collapsing everything to "associated with".
 */
function formatEdgeLabel(relType: string, properties: Record<string, unknown> | undefined): string {
  const props = properties ?? {};
  const sourceDb = String(props.source_db ?? '').trim();
  const evidenceLevel = String(props.evidence_level ?? '').trim();
  const evidenceCount = Number(props.evidence_count ?? 0);
  

  if (relType === 'ASSOCIATED_WITH' || relType.startsWith('ASSOC_')) {
    const level = evidenceLevel || relType.replace(/^ASSOC_/, '').toLowerCase().replace(/_/g, ' ');
    return sourceDb ? `${level} (${sourceDb})` : level || 'associated with';
  }
  if (relType === 'HAS_DOSAGE_SENSITIVITY' || relType.startsWith('DOSAGE_')) {
    const level = evidenceLevel || relType.replace(/^DOSAGE_/, '').toLowerCase().replace(/_/g, ' ');
    return `dosage: ${level}`.trim();
  }
  if (relType === 'HAS_REPORTED_VARIANT') {
    if (evidenceCount > 0) return `reported variant · ${evidenceCount} ${evidenceCount === 1 ? 'paper' : 'papers'}`;
    return 'reported variant';
  }
  if (relType === 'LITERATURE_VARIANT_DISEASE') {
    if (evidenceCount > 0) return `variant → disease · ${evidenceCount} ${evidenceCount === 1 ? 'paper' : 'papers'}`;
    return 'variant in disease';
  }
  if (relType === 'LITERATURE_GENE_DISEASE') {
    if (evidenceCount > 0) return `gene → disease · ${evidenceCount} ${evidenceCount === 1 ? 'paper' : 'papers'}`;
    return 'gene–disease (literature)';
  }
  // Fallback: pretty-print the raw rel_type.
  return relType.toLowerCase().replace(/_/g, ' ');
}

/**
 * Map an edge's rel_type + evidence level to a stroke color so users can read
 * the relationship strength at a glance. ClinGen evidence levels follow the
 * canonical gene–disease validity ladder; dosage levels use a separate scale.
 * Literature edges fall back to a neutral tone scaled by evidence_count.
 */
const EDGE_COLORS = {
  // ClinGen gene–disease association: stronger evidence → warmer color.
  assoc: {
    definitive: "#b8350f", // strong red
    strong: "#d96436",
    moderate: "#e5a142",
    limited: "#d3b850",
    disputed: "#7d8aa1",
    refuted: "#6c6c6c",
    no_known_disease_relationship: "#9aa7bd",
  } as Record<string, string>,
  // ClinGen dosage sensitivity (haploinsufficiency/triplosensitivity ladder).
  dosage: {
    "sufficient_evidence_for_haploinsufficiency": "#b8350f",
    "gene_associated_with_autosomal_recessive_phenotype": "#d96436",
    "emerging_evidence_for_haploinsufficiency": "#e5a142",
    "little_evidence_for_haploinsufficiency": "#d3b850",
    "no_evidence_for_haploinsufficiency": "#7d8aa1",
    "dosage_sensitivity_unlikely_for_haploinsufficiency": "#6c6c6c",
  } as Record<string, string>,
  // Literature-derived edges get a neutral steel-blue that deepens with count.
  literature: {
    low: "#9aa7bd", // < 5 papers
    mid: "#5a7fb0", // 5–49
    high: "#3149a8", // 50+
  } as const,
  fallback: "#a3aab8",
} as const;

function resolveEdgeColor(relType: string, properties: Record<string, unknown> | undefined): string {
  const props = properties ?? {};
  const level = String(props.evidence_level ?? '').toLowerCase().replace(/[\s/-]+/g, '_');
  const count = Number(props.evidence_count ?? 0);
  if (relType.startsWith('ASSOC_')) {
    return EDGE_COLORS.assoc[level] ?? EDGE_COLORS.assoc.limited ?? EDGE_COLORS.fallback;
  }
  if (relType.startsWith('DOSAGE_')) {
    return EDGE_COLORS.dosage[level] ?? EDGE_COLORS.dosage.no_evidence_for_haploinsufficiency ?? EDGE_COLORS.fallback;
  }
  if (
    relType === 'HAS_REPORTED_VARIANT' ||
    relType === 'LITERATURE_VARIANT_DISEASE' ||
    relType === 'LITERATURE_GENE_DISEASE'
  ) {
    if (count >= 50) return EDGE_COLORS.literature.high;
    if (count >= 5) return EDGE_COLORS.literature.mid;
    return EDGE_COLORS.literature.low;
  }
  return EDGE_COLORS.fallback;
}

function buildG6Data(graph: KnowledgeGraph, scale: GraphScale): GraphData {
  const nodes = graph.nodes.map((node) => {
    const type = node.labels.find((label) => label in NODE_THEMES) ?? "Unknown";
    const theme = NODE_THEMES[type] ?? UNKNOWN_THEME;
    const isEvidenceDoc = node.labels.includes("EvidenceDoc");
    // Evidence docs are identified by opaque UUIDs; show a compact marker
    // instead of the raw id so the bridge nodes don't dominate with noise.
    const fullLabel = isEvidenceDoc
      ? "evidence"
      : node.display_name || node.node_id;
    return {
      id: node.node_id,
      data: { ...node.properties, label: fullLabel, type },
      style: {
        fill: theme.fill,
        stroke: theme.stroke,
        lineWidth: 2,
        labelText: isEvidenceDoc ? "" : truncateLabel(fullLabel),
        labelFontSize: scale.labelFontSize,
        labelFontWeight: 600,
        labelPlacement: "bottom" as const,
        labelBackground: true,
        labelBackgroundStroke: theme.stroke,
        labelBackgroundLineWidth: 1,
        labelBackgroundRadius: 4,
        labelPadding: [2, 6],
        labelMaxWidth: 140,
      },
    };
  });

  // Collapse duplicate / bidirectional edges: the backend often returns both
  // A→B and B→A for the same relationship, which stacks lines and labels and
  // makes the graph look dense. Keep one edge per (unordered pair + rel_type).
  const seenEdges = new Set<string>();
  const edges: GraphData["edges"] = [];
  graph.edges.forEach((edge, index) => {
    const pairKey = [edge.source_id, edge.target_id]
      .sort()
      .concat(edge.rel_type)
      .join("::");
    if (seenEdges.has(pairKey)) return;
    seenEdges.add(pairKey);
    edges.push({
      id: `edge-${index}`,
      source: edge.source_id,
      target: edge.target_id,
      data: {
        label: edge.rel_type,
        ...edge.properties,
      },
      style: {
        // Color encodes the relationship's evidence strength so a ClinGen
        // "definitive" association reads as a warm red, while a literature
        // edge with one citation stays a neutral gray-blue.
        stroke: resolveEdgeColor(edge.rel_type, edge.properties as Record<string, unknown> | undefined),
        // Stroke width grows with `evidence_count` so a triple backed by
        // 100+ papers visibly outranks one backed by a single citation.
        lineWidth: evidenceToEdgeWidth(
          (edge.properties as Record<string, unknown> | undefined)?.evidence_count as number | undefined,
        ),
        endArrow: true,
        endArrowSize: 7,
        labelText: formatEdgeLabel(edge.rel_type, edge.properties as Record<string, unknown> | undefined),
        labelOpacity: 0.85,
        labelFontSize: 10,
        labelBackground: true,
        labelBackgroundRadius: 3,
        labelPadding: [1, 4],
        labelAutoRotate: true,
      },
    });
  });

  return { nodes, edges };
}

/** Human-friendly legend labels for entity types. */
const TYPE_LABELS: Record<string, string> = {
  EvidenceDoc: "Evidence",
};

/** Distinct entity types present in the graph, for the legend. */
function usedTypes(graph: KnowledgeGraph): string[] {
  const seen = new Set<string>();
  for (const node of graph.nodes) {
    const key = node.labels.find((label) => label in NODE_THEMES);
    if (key) seen.add(key);
  }
  return Array.from(seen);
}

export function KnowledgeGraphCanvas({
  graph,
  height,
  onNodeClick,
}: KnowledgeGraphCanvasProps) {
  const { t } = useI18n();
  const { token } = theme.useToken();
  const { colorBgContainer, colorText, colorTextSecondary, fontFamily } = token;
  const containerRef = useRef<HTMLDivElement>(null);
  const legendTypes = useMemo(() => usedTypes(graph), [graph]);
  const legendEdges = useMemo(() => {
    const seen = new Map<string, { relType: string; color: string; label: string }>();
    for (const edge of graph.edges) {
      if (seen.has(edge.rel_type)) continue;
      const props = edge.properties as Record<string, unknown> | undefined;
      seen.set(edge.rel_type, {
        relType: edge.rel_type,
        color: resolveEdgeColor(edge.rel_type, props),
        label: formatEdgeLabel(edge.rel_type, props),
      });
    }
    return Array.from(seen.values());
  }, [graph]);

  useEffect(() => {
    const viewport = containerRef.current;
    if (!viewport) return;

    // Each render owns its mount so an in-flight layout cannot paint into the next graph.
    const container = document.createElement("div");
    container.className = "knowledge-graph-renderer";
    viewport.append(container);

    const scale = computeScale(graph.nodes.length);
    const spacingFactor = Math.max(0.72, Math.min(1, viewport.clientWidth / 560));
    let destroyed = false;
    let rendered = false;

    const g6 = new Graph({
      container,
      data: buildG6Data(graph, scale),
      layout: {
        type: "force",
        preLayout: true,
        animation: false,
        linkDistance: scale.linkDistance * spacingFactor,
        nodeStrength: 80,
        preventOverlap: true,
        nodeSpacing: scale.nodeSpacing * spacingFactor,
        collideStrength: 2,
      },
      node: {
        type: "circle",
        style: {
          // The force engine writes collision size (including spacing) into
          // node data. Keep the visible marker tied to the entity type.
          size: ({ data }) => Math.round((NODE_THEMES[String(data?.type)] ?? UNKNOWN_THEME).size * scale.nodeScale),
          labelFill: colorText,
          labelBackgroundFill: colorBgContainer,
          labelFontFamily: fontFamily,
        },
        state: {
          active: { lineWidth: 4 },
          inactive: { fillOpacity: 0.35, labelOpacity: 0.35 },
        },
      },
      edge: {
        style: {
          labelFill: colorTextSecondary,
          labelBackgroundFill: colorBgContainer,
          labelFontFamily: fontFamily,
        },
        state: {
          active: {
            stroke: colorTextSecondary,
            lineWidth: 4,
            labelOpacity: 1,
            labelFontSize: 12,
          },
          inactive: { strokeOpacity: 0.25, labelOpacity: 0 },
        },
      },
      behaviors: [
        "drag-canvas",
        "zoom-canvas",
        "drag-element",
        { type: "hover-activate", degree: 1 },
      ],
      // Fit the full layout in both axes; the upper bound prevents oversized
      // isolated nodes while the lower bound accommodates dense subgraphs.
      autoFit: { type: "view", animation: false },
      zoomRange: [0.04, scale.maxZoom],
      padding: 20,
    });

    if (onNodeClick) {
      g6.on("node:click", (event: unknown) => {
        const nodeEvent = event as { target: { id: string } };
        onNodeClick(nodeEvent.target.id);
      });
    }

    const resize = new ResizeObserver(() => {
      const { clientWidth: width, clientHeight: height } = viewport;
      const [currentWidth, currentHeight] = g6.getSize();
      if (!width || !height || (width === currentWidth && height === currentHeight)) return;
      g6.setSize(width, height);
      void g6.fitView(undefined, false);
    });

    void g6.render().then(
      () => {
        rendered = true;
        if (destroyed) g6.destroy();
        else resize.observe(viewport);
      },
      () => {
        g6.destroy();
      },
    );

    return () => {
      destroyed = true;
      resize.disconnect();
      container.remove();
      if (rendered) g6.destroy();
    };
  }, [graph, onNodeClick, colorBgContainer, colorText, colorTextSecondary, fontFamily]);

  return (
    <div className="knowledge-graph">
      <div className="knowledge-graph-viewport" ref={containerRef} style={{ height }} />
      {(legendTypes.length > 0 || legendEdges.length > 0) && (
        <div className="ls-toolbar knowledge-graph-legend">
          {legendTypes.length > 0 && (
            <div className="knowledge-graph-legend-group" role="group" aria-label={t("graphRag.legendNodes")}>
              <p aria-hidden="true">{t("graphRag.legendNodes")}</p>
              <ul className="knowledge-graph-legend-items" role="list">
                {legendTypes.map((type) => (
                  <li key={type}>
                    <span
                      className="knowledge-graph-node-swatch"
                      aria-hidden="true"
                      style={{ backgroundColor: NODE_THEMES[type].fill, borderColor: NODE_THEMES[type].stroke }}
                    />
                    {TYPE_LABELS[type] ?? type}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {legendEdges.length > 0 && (
            <div className="knowledge-graph-legend-group" role="group" aria-label={t("graphRag.legendEdges")}>
              <p aria-hidden="true">{t("graphRag.legendEdges")}</p>
              <ul className="knowledge-graph-legend-items" role="list">
                {legendEdges.map((edge) => (
                  <li key={edge.relType} title={edge.relType}>
                    <span className="knowledge-graph-edge-swatch" aria-hidden="true" style={{ backgroundColor: edge.color }} />
                    <span>{edge.label}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
