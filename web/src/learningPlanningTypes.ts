import type { GraphVersion, Session } from "./domainTypes";

export type PlanningVersion = GraphVersion & { goal: string | null };
export interface PlanWorkspace {
  graph_id: string;
  session_id: string;
  candidate_version_id: string | null;
  base_active_version_id: string | null;
  revision: number;
}
export interface PlanningState {
  workspace: PlanWorkspace | null;
  session: Session | null;
  candidate: PlanningVersion | null;
  active_version: PlanningVersion | null;
  sessions: { session: Session; started_from_version_id: string | null }[];
}
export interface PlanNode {
  client_key: string;
  node_id: string | null;
  title: string;
  objective: string;
  knowledge_points: string[];
}
export interface PlanEdge {
  source_key: string;
  target_key: string;
  kind: "contains" | "prerequisite";
}
export interface PlanDraft {
  goal: string;
  nodes: PlanNode[];
  edges: PlanEdge[];
}
export interface PlanningGenerationOptions {
  record_in_discussion?: boolean;
  expected_draft_revision?: number;
}
export function versionToDraft(version: PlanningVersion | null): PlanDraft {
  return {
    goal: version?.goal ?? "",
    nodes: version?.nodes.map(node => ({ client_key: node.node_id, node_id: node.node_id,
      title: node.title, objective: node.objective, knowledge_points: [...node.knowledge_points] })) ?? [],
    edges: version?.edges.map(edge => ({ source_key: edge.source_node_id,
      target_key: edge.target_node_id, kind: edge.kind })) ?? [],
  };
}
