import type { PracticeInteractionStep } from "./practiceInteractionTypes";

export function PracticeStep({ step, response, onChange, readOnly = false }: {
  step: PracticeInteractionStep;
  response: string | string[] | undefined;
  onChange: (response: string | string[]) => void;
  readOnly?: boolean;
}) {
  return <section className="practice-step" aria-label="当前练习步骤">
    <h3>{step.kind === "choice_prediction" ? "预测与选择" : step.kind === "step_lab" ? "分步排错与操作" : "代码补全与修改"}</h3>
    <p className="pre-wrap">{step.prompt}</p>
    {step.kind === "choice_prediction" && <fieldset disabled={readOnly}><legend>选择你的预测</legend>{step.choices.map(choice => <label className="practice-option" key={choice.id}><input type="radio" name={`step-${step.id}`} value={choice.id} checked={response === choice.id} onChange={() => onChange(choice.id)} /><span>{choice.label}</span></label>)}</fieldset>}
    {step.kind === "step_lab" && <fieldset disabled={readOnly}><legend>记录已完成的操作</legend>{step.choices.map(choice => <label className="practice-option" key={choice.id}><input type="checkbox" checked={Array.isArray(response) && response.includes(choice.id)} onChange={event => { const previous = Array.isArray(response) ? response : []; onChange(event.target.checked ? [...previous, choice.id] : previous.filter(id => id !== choice.id)); }} /><span>{choice.label}</span></label>)}</fieldset>}
    {step.kind === "code_task" && <p className="fine-print">在下方文件中修改代码。步骤检查来自题目规则；没有执行编译或运行程序。</p>}
  </section>;
}
