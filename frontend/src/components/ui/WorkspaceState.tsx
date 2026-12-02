import type { ReactNode } from "react";
import { CircleAlert, Inbox, LoaderCircle } from "lucide-react";

interface WorkspaceStateProps {
  kind: "error" | "empty" | "loading";
  title: string;
  description?: ReactNode;
  action?: ReactNode;
}

export function WorkspaceState({ kind, title, description, action }: WorkspaceStateProps) {
  const Icon = kind === "error" ? CircleAlert : kind === "loading" ? LoaderCircle : Inbox;

  return (
    <div className={`ls-state ls-state--${kind}`} role={kind === "error" ? "alert" : "status"}>
      <Icon size={18} strokeWidth={1.5} aria-hidden="true" className={kind === "loading" ? "spin" : undefined} />
      <div className="ls-state-copy">
        <p className="ls-state-title">{title}</p>
        {description && <div className="ls-state-description">{description}</div>}
      </div>
      {action}
    </div>
  );
}
