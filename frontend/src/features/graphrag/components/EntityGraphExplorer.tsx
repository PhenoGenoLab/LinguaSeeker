import { WorkspaceState } from "@/components/ui/WorkspaceState";
import { useI18n } from "@/lib/i18n";
import { Form, Input } from "antd";
import { LoaderCircle, Search } from "lucide-react";
import { useCallback, useEffect, useId, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { useKnowledgeGraph } from "../hooks/useKnowledgeGraph";
import { DEMO_GRAPH_GENE } from "../services/demoGraph";
import { isKnowledgeGraphNoMatchError } from "../services/graphRag";
import { KnowledgeGraphCanvas } from "./KnowledgeGraphCanvas";
import { EntityDetailDrawer } from "./EntityDetailDrawer";
import type { GraphNode } from "../types/graphRag";

interface ExplorerFormValues {
  gene?: string;
  disease?: string;
  variant?: string;
  phenotype?: string;
}

interface ExplorerQuery {
  geneSymbol?: string;
  diseaseName?: string;
  variantHgvsP?: string;
  phenotype?: string;
}

/** Explore relations for a set of entities, starting with a labelled example. */
export function EntityGraphExplorer() {
  const { t } = useI18n();
  const graphTitleId = useId();
  const [form] = Form.useForm<ExplorerFormValues>();
  const [searchParams] = useSearchParams();
  const urlQuery = {
    geneSymbol: searchParams.get("gene") ?? undefined,
    diseaseName: searchParams.get("disease") ?? undefined,
    variantHgvsP: searchParams.get("variant") ?? undefined,
    phenotype: searchParams.get("phenotype") ?? undefined,
  };
  const hasUrlQuery = Boolean(
    urlQuery.geneSymbol ||
      urlQuery.diseaseName ||
      urlQuery.variantHgvsP ||
      urlQuery.phenotype,
  );
  const [query, setQuery] = useState<ExplorerQuery>(() =>
    hasUrlQuery ? urlQuery : { geneSymbol: DEMO_GRAPH_GENE },
  );
  const [isExample, setIsExample] = useState(!hasUrlQuery);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);

  // Seed the form + query from URL params so chat's "view in graph" deep-link
  // (e.g. /graphrag?gene=COL2A1) opens directly on the requested entity. This
  // overrides the default example graph.
  useEffect(() => {
    const gene = searchParams.get("gene") ?? undefined;
    const disease = searchParams.get("disease") ?? undefined;
    const variant = searchParams.get("variant") ?? undefined;
    const phenotype = searchParams.get("phenotype") ?? undefined;
    if (!gene && !disease && !variant && !phenotype) return;
    setIsExample(false);
    setSelectedNode(null);
    form.setFieldsValue({ gene, disease, variant, phenotype });
    setQuery({
      geneSymbol: gene,
      diseaseName: disease,
      variantHgvsP: variant,
      phenotype,
    });
  }, [searchParams, form]);

  const hasQuery = Boolean(
    query.geneSymbol || query.diseaseName || query.variantHgvsP || query.phenotype,
  );

  const { data, isDemo, isFetching, isPending, error, refetch } = useKnowledgeGraph({
    ...query,
    mode: "full",
    enabled: hasQuery,
  });

  const handleSubmit = (values: ExplorerFormValues) => {
    setIsExample(false);
    setSelectedNode(null);
    setQuery({
      geneSymbol: values.gene?.trim() || undefined,
      diseaseName: values.disease?.trim() || undefined,
      variantHgvsP: values.variant?.trim() || undefined,
      phenotype: values.phenotype?.trim() || undefined,
    });
  };

  const nodeCount = data?.nodes.length ?? 0;
  const edgeCount = data?.edges.length ?? 0;
  const hasGraph = nodeCount > 0;
  const noMatchError = isKnowledgeGraphNoMatchError(error);

  const graphNodes = data?.nodes;
  const handleNodeClick = useCallback(
    (nodeId: string) => {
      setSelectedNode(graphNodes?.find((n) => n.node_id === nodeId) ?? null);
    },
    [graphNodes],
  );

  let graphStatus: ReactNode = null;
  if (!hasQuery) {
    graphStatus = <WorkspaceState kind="empty" title={t("graphRag.exploreHint")} />;
  } else if (error && !noMatchError) {
    graphStatus = (
      <WorkspaceState
        kind="error"
        title={t("graphRag.error")}
        description={error.message}
        action={
          <button
            type="button"
            className="ls-pill ls-pill-outline"
            onClick={refetch}
            disabled={isFetching}
          >
            {t("workspace.retry")}
          </button>
        }
      />
    );
  } else if (!noMatchError && (isFetching || isPending) && (!hasGraph || isDemo)) {
    graphStatus = <WorkspaceState kind="loading" title={t("graphRag.exploreLoading")} />;
  } else if (!hasGraph || isDemo) {
    graphStatus = <WorkspaceState kind="empty" title={t("graphRag.exploreEmpty")} />;
  }

  return (
    <div className="page-stack graph-explorer">
      <Form
        className="ls-panel ls-panel--flush ls-toolbar graph-explorer-form"
        aria-label={t("graphRag.tabExplore")}
        form={form}
        layout="vertical"
        onFinish={handleSubmit}
      >
        <Form.Item
          className="graph-explorer-field"
          name="gene"
          label={<span className="ls-field-label">{t("graphRag.geneLabel")}</span>}
        >
          <Input placeholder={t("graphRag.genePlaceholder")} allowClear />
        </Form.Item>
        <Form.Item
          className="graph-explorer-field"
          name="disease"
          label={<span className="ls-field-label">{t("graphRag.diseaseLabel")}</span>}
        >
          <Input placeholder={t("graphRag.diseasePlaceholder")} allowClear />
        </Form.Item>
        <Form.Item
          className="graph-explorer-field"
          name="variant"
          label={<span className="ls-field-label">{t("graphRag.variantLabel")}</span>}
        >
          <Input placeholder={t("graphRag.variantPlaceholder")} allowClear />
        </Form.Item>
        <Form.Item
          className="graph-explorer-field"
          name="phenotype"
          label={<span className="ls-field-label">{t("graphRag.phenotypeLabel")}</span>}
        >
          <Input placeholder={t("graphRag.phenotypePlaceholder")} allowClear />
        </Form.Item>
        <button type="submit" className="ls-pill ls-pill-solid" disabled={isFetching}>
          {isFetching ? (
            <LoaderCircle size={18} strokeWidth={1.5} className="spin" aria-hidden="true" />
          ) : (
            <Search size={18} strokeWidth={1.5} aria-hidden="true" />
          )}
          {t("graphRag.exploreButton")}
        </button>
      </Form>

      {graphStatus}

      {hasQuery && data && hasGraph && (
        <section className="ls-panel ls-panel--flush graph-explorer-graph" aria-labelledby={graphTitleId}>
          <header className="ls-toolbar ls-toolbar--ruled">
            <div className="graph-explorer-heading">
              <div className="graph-explorer-title-row">
                <h2 className="ls-section-title" id={graphTitleId}>
                  {t("graphRag.graphTitle")}
                </h2>
                {isDemo && (
                  <span className="graph-explorer-demo">{t("graphRag.demoBadge")}</span>
                )}
              </div>
              {isDemo ? (
                <p className="ls-section-sub">{t("graphRag.demoHint")}</p>
              ) : isExample ? (
                <p className="ls-section-sub">{t("graphRag.exampleHint", { gene: DEMO_GRAPH_GENE })}</p>
              ) : null}
            </div>
            <p className="ls-section-sub graph-explorer-counts">
              {t("graphRag.exploreCounts", { nodes: nodeCount, edges: edgeCount })}
            </p>
          </header>
          <KnowledgeGraphCanvas graph={data} onNodeClick={handleNodeClick} />
        </section>
      )}

      <EntityDetailDrawer
        node={selectedNode}
        open={selectedNode !== null}
        onClose={() => setSelectedNode(null)}
      />
    </div>
  );
}
