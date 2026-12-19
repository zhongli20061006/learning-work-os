import { Markdown } from "./Markdown";
import type { PracticeInteractionStep } from "./practiceInteractionTypes";

export function PracticeStep({ step, response, onChange, readOnly = false, instructions, instructionsId, instructionsOpen }: {
  step: PracticeInteractionStep;
  response: string | string[] | undefined;
  onChange: (response: string | string[]) => void;
  readOnly?: boolean;
  instructions: string;
  instructionsId: string;
  instructionsOpen: boolean;
}) {
  return <section className="practice-step" aria-label="当前练习步骤">
    <div id={instructionsId} className="practice-step-description" hidden={!instructionsOpen}>
      {instructions && <Markdown>{instructions}</Markdown>}
      <Markdown>{step.prompt}</Markdown>
    </div>
    {step.kind === "choice_prediction" && <fieldset disabled={readOnly}><legend>选择你的预测</legend>{step.choices.map(choice => <label className="practice-option" key={choice.id}><input type="radio" name={`step-${step.id}`} value={choice.id} checked={response === choice.id} onChange={() => onChange(choice.id)} /><Markdown>{choice.label}</Markdown></label>)}</fieldset>}
    {step.kind === "step_lab" && <fieldset disabled={readOnly}><legend>记录已完成的操作</legend>{step.choices.map(choice => <label className="practice-option" key={choice.id}><input type="checkbox" checked={Array.isArray(response) && response.includes(choice.id)} onChange={event => { const previous = Array.isArray(response) ? response : []; onChange(event.target.checked ? [...previous, choice.id] : previous.filter(id => id !== choice.id)); }} /><Markdown>{choice.label}</Markdown></label>)}</fieldset>}
  </section>;
}
