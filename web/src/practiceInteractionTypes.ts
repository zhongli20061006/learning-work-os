export interface PracticeChoice { id: string; label: string }
export interface PracticeFile { id: string; path: string; language: string; starter_text: string }
export interface PracticeInteractionStep {
  id: string;
  kind: "choice_prediction" | "step_lab" | "code_task";
  prompt: string;
  choices: PracticeChoice[];
  file_ids: string[];
}
export interface PracticeWorkspaceState {
  active_step_id: string;
  responses: Record<string, string | string[]>;
  files: Record<string, string>;
}
export interface PracticeWorkspaceSnapshot { revision: number; state: PracticeWorkspaceState }
export interface PracticeStepCheck { id: string; passed: boolean; message: string; step_id: string; workspace_revision: number }
export interface PracticeFileChange { file_id: string; before_hash: string; before_text: string; text: string }
export interface PracticeEditProposal {
  id: string;
  status: "proposed" | "accepted" | "rejected";
  base_workspace_revision: number;
  changes: PracticeFileChange[];
}
export interface PracticeInteraction {
  schema_version: 1;
  definition: { steps: PracticeInteractionStep[]; files: PracticeFile[] };
  proposals: PracticeEditProposal[];
  checks: PracticeStepCheck[];
}
