import { useParams } from "react-router-dom";
import { PipelineStatusView } from "@/features/pipeline";

export function PipelineRunPage() {
  const { runId } = useParams<{ runId: string }>();
  return (
    <div className="page-stack">
      <PipelineStatusView runId={runId!} />
    </div>
  );
}
