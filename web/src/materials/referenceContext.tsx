import {useEffect, useState, type ReactNode} from "react";
import {ApiError, request} from "../api";
import type {SourceReference} from "../types";
import {humanError} from "../ui";
import {ReferenceChips} from "./ReferenceChips";

export interface ReferencePlanItem {key: string; origins?: string[]; reference: SourceReference; reason?: string}
export interface ReferencePlan {
  session_id: string; policy_revision: number; references_revision: number; composer_revision: number;
  plan_token: string; requires_confirmation: boolean;
  included: ReferencePlanItem[]; proposed_omissions: ReferencePlanItem[];
  unavailable: ReferencePlanItem[]; suppressed: ReferencePlanItem[];
  budget: {max_references: number; max_quote_chars: number; quote_chars: number; total_count: number};
}
export interface ReferenceSelection {reference_plan_token?: string; selected_reference_keys?: string[]; reference_policy_revision: number}
export const referenceContextApi = {
  preview: (sessionId: string) => request<ReferencePlan>(`/sessions/${encodeURIComponent(sessionId)}/reference-context`),
  policy: (sessionId: string, suppressed_keys: string[], expected_revision: number, request_id: string) =>
    request<{revision: number}>(`/sessions/${encodeURIComponent(sessionId)}/reference-policy`, "PUT", {suppressed_keys, expected_revision, request_id}),
};
export async function prepareReferenceSelection(sessionId: string, selected?: ReferenceSelection): Promise<ReferenceSelection> {
  const plan = await referenceContextApi.preview(sessionId);
  if (!plan.requires_confirmation) return {reference_policy_revision: plan.policy_revision};
  if (selected?.reference_plan_token !== plan.plan_token || !selected.selected_reference_keys)
    throw new ApiError("请先在引用预览中确认本次发送的资料与预算。", "REFERENCE_CONFIRMATION_REQUIRED", 409);
  return {reference_plan_token: plan.plan_token, selected_reference_keys: selected.selected_reference_keys,
    reference_policy_revision: plan.policy_revision};
}
const referenceReason = (reason?: string) => ({reference_count: "超过引用条数上限", quote_budget: "引用文字超限",
  gateway_budget: "上下文预算不足", REFERENCE_CHANGED: "原件或解析版本已改变", MATERIAL_CHANGED: "原件内容已改变",
  REFERENCE_UNAVAILABLE: "原位置或解析结果不可用", CONTENT_LIFECYCLE_CLOSED: "原资料已关闭",
  CONTEXT_UNAVAILABLE: "当前资料范围已不可用"}[reason || ""] || "来源无法核验，请重新选择");
export function ReferenceContext({sessionId, spaceId, refreshKey, disabled, onSelection, onConfirmationRequired, draftReferences, compact}: {
  sessionId: string; spaceId?: string; refreshKey?: unknown; disabled?: boolean; onSelection: (selection: ReferenceSelection | undefined) => void;
  onConfirmationRequired?: (required: boolean) => void;
  draftReferences?: ReactNode;
  compact?: boolean;
}) {
  const [plan, setPlan] = useState<ReferencePlan>();
  const [selected, setSelected] = useState<string[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState("");
  const [counter, setCounter] = useState(0);
  const [saving, setSaving] = useState(false);
  const [expanded, setExpanded] = useState(false);
  useEffect(() => {
    let alive = true; onSelection(undefined); setPlan(undefined); setError(""); setConfirmed(false);
    referenceContextApi.preview(sessionId).then(next => {
      if (!alive) return;
      setPlan(next); const keys = next.included.map(item => item.key); setSelected(keys);
      onConfirmationRequired?.(next.requires_confirmation);
      if (next.requires_confirmation) setExpanded(true);
      else onSelection({reference_policy_revision: next.policy_revision});
    }).catch(failure => {if (alive) setError(humanError(failure));});
    return () => {alive = false;};
  }, [sessionId, refreshKey, counter]);
  const changePolicy = async (key: string, remove: boolean) => {
    if (!plan || disabled || saving) return;
    setSaving(true); setError("");
    try {
      await referenceContextApi.policy(sessionId, remove ? [...plan.suppressed.map(item => item.key), key]
        : plan.suppressed.map(item => item.key).filter(item => item !== key), plan.policy_revision, crypto.randomUUID());
      setCounter(value => value + 1);
    } catch (failure) {setError(humanError(failure));} finally {setSaving(false);}
  };
  if (!plan) return error ? <p role="alert">引用预览失败：{error}</p> : <p className="fine-print">正在核对本轮引用…</p>;
  const candidates = [...plan.included, ...plan.proposed_omissions];
  return <details className={`reference-context${compact ? " reference-context-compact" : ""}`}
    open={expanded} onToggle={event => setExpanded(event.currentTarget.open)}>
    <summary>本轮资料引用{compact ? `（${candidates.length} 项）` : ` · ${candidates.length} 项`}{plan.requires_confirmation ? " · 需要确认引用" : ""}</summary>
    <div className="reference-context-body">
    {draftReferences && <div className="reference-draft">{draftReferences}</div>}
    <p className="fine-print">同一讨论继承有效引用；最多 {plan.budget.max_references} 项 / {plan.budget.max_quote_chars} 字。移除只影响此轮后续发送。</p>
    {candidates.map(item => <div key={item.key}>
      {plan.requires_confirmation && <label><input type="checkbox" checked={selected.includes(item.key)} disabled={disabled || saving}
        onChange={event => {setConfirmed(false); onSelection(undefined); setSelected(keys => event.target.checked ? [...keys, item.key] : keys.filter(key => key !== item.key));}} />纳入本次发送</label>}
      <ReferenceChips references={[item.reference]} spaceId={spaceId} />
      <small>{item.origins?.includes("inherited") ? "来自本轮已发送引用" : "当前引用"}{item.reason ? ` · ${referenceReason(item.reason)}` : ""}</small>
      <button type="button" disabled={disabled || saving} onClick={() => void changePolicy(item.key, true)}>停止继承此引用</button>
    </div>)}
    {plan.suppressed.map(item => <p key={item.key}>{item.reference.material_title} · 已停止继承 <button type="button" disabled={disabled || saving} onClick={() => void changePolicy(item.key, false)}>恢复继承</button></p>)}
    {plan.unavailable.map(item => <p key={item.key}>{item.reference.material_title || "原资料"} · 不可用：{referenceReason(item.reason)}</p>)}
    {plan.requires_confirmation && <button type="button" disabled={disabled || saving || confirmed} onClick={() => {
      const chars = candidates.filter(item => selected.includes(item.key)).reduce((total, item) => total +
        (item.reference.quote_fragments || [item.reference]).reduce((sum, part) => sum + (part.quote?.length || 0), 0), 0);
      if (selected.length > plan.budget.max_references || chars > plan.budget.max_quote_chars) {setError("所选引用仍超出预算，请继续移除后确认。"); return;}
      setError(""); setConfirmed(true); onSelection({reference_plan_token: plan.plan_token, selected_reference_keys: selected, reference_policy_revision: plan.policy_revision});
    }}>{confirmed ? "已确认所选引用" : "确认所选引用并允许发送"}</button>}
    {error && <p role="alert">{error}</p>}
    </div>
  </details>;
}
