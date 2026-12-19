import {useCallback, useEffect, useRef, useState} from "react";
import {ApiError} from "../api";
import type {Session} from "../domainTypes";
import {humanError} from "../ui";
import {activityApi, type ActivityMode, type ActivityState, type ActivityTarget} from "./activityApi";

/** GET is deliberately the only effect. Lifecycle and pointer writes require a click. */
export function useLearningActivity(spaceId: string, target: ActivityTarget, requestedSessionId?: string) {
  const key = JSON.stringify(target);
  const [state, setState] = useState<ActivityState>();
  const [selected, setSelected] = useState<Session>();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const epoch = useRef(0);
  const inFlight = useRef(false);
  const pending = useRef<{key: string; id: string; revision: number; target: ActivityTarget; session?: Session} | undefined>(undefined);
  const targetRef = useRef(target); targetRef.current = state?.activity?.canonical_target || target;
  const refreshing = useRef<AbortController | undefined>(undefined);
  const refresh = useCallback(async (poll = false) => {
    if (poll && (refreshing.current || inFlight.current)) return;
    refreshing.current?.abort();
    const ticket = epoch.current;
    const controller = new AbortController();
    refreshing.current = controller;
    const deadline = window.setTimeout(() => controller.abort(), 10000);
    try {
      const next = await activityApi.current(spaceId, targetRef.current, controller.signal);
      if (ticket !== epoch.current || controller.signal.aborted) return;
      setState(next);
      setSelected(previous => previous ? next.history.find(item => item.id === previous.id) || previous : next.session || undefined);
      return next;
    } finally {
      window.clearTimeout(deadline);
      if (refreshing.current === controller) refreshing.current = undefined;
    }
  }, [spaceId, key]);
  useEffect(() => {
    const ticket = ++epoch.current;
    const controller = new AbortController();
    setLoading(true); setError(""); setState(undefined); setSelected(undefined); pending.current = undefined;
    activityApi.current(spaceId, target, controller.signal).then(next => {
      if (ticket !== epoch.current) return;
      const exact = requestedSessionId ? next.history.find(item => item.id === requestedSessionId) : next.session || undefined;
      setState(next); setSelected(exact);
      if (requestedSessionId && !exact) setError("指定讨论不属于此活动或已不可读取。");
    }).catch(failure => {if (!controller.signal.aborted) setError(humanError(failure));})
      .finally(() => {if (ticket === epoch.current) setLoading(false);});
    return () => {controller.abort(); refreshing.current?.abort(); refreshing.current = undefined; epoch.current++;};
  }, [spaceId, key, requestedSessionId]);
  const act = async (mode: ActivityMode, session?: Session) => {
    if (!state || loading || inFlight.current) return;
    const operationKey = JSON.stringify({mode, session: session?.id});
    if (pending.current && pending.current.key !== operationKey) {setError("上次讨论操作结果未确认，请使用相同操作确认结果。"); return;}
    const ticket = epoch.current;
    refreshing.current?.abort(); refreshing.current = undefined;
    inFlight.current = true; setBusy(true); setError("");
    const operation = pending.current || {key: operationKey, id: crypto.randomUUID(), revision: state.revision,
      target: state.activity?.canonical_target || target, session};
    pending.current = operation;
    try {
      const next = await activityApi.act(spaceId, operation.target, mode, operation.revision, operation.id, operation.session);
      if (ticket !== epoch.current) return;
      pending.current = undefined; setState(next); setSelected(next.session || undefined);
      return next;
    } catch (failure) {
      if (ticket === epoch.current) {
        if (failure instanceof ApiError && failure.status < 500) {pending.current = undefined; await refresh().catch(() => undefined);}
        setError(humanError(failure));
      }
    } finally {inFlight.current = false; if (ticket === epoch.current) setBusy(false);}
  };
  const canSend = Boolean(state && state.legal_actions.includes("send") && selected && selected.id === state.current_session_id && selected.status === "active" &&
    selected.lifecycle_state !== "archived" && selected.lifecycle_state !== "redacted");
  const applySelection = (next: ActivityState) => {
    ++epoch.current;
    setState(next); setSelected(next.session || undefined); setError("");
  };
  return {state, selected, setSelected, loading, busy, error, act, refresh, canSend, applySelection,
    hasPendingAction: Boolean(pending.current)};
}
