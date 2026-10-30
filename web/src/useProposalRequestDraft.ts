import { useEffect, useRef, useState } from "react";
import { domainApi } from "./domainApi";
import type { Session } from "./domainTypes";
import { humanError } from "./ui";

const target = "proposal_request";

/** One model-request composer target; the database owns the text and revision. */
export function useProposalRequestDraft(projectId: string, spaceId: string) {
  const preference = `learning-os-proposal-session:${projectId}:${spaceId}`;
  const remembered = () => {
    try { return localStorage.getItem(preference) || ""; } catch { return ""; }
  };
  const [ownerId, setOwnerId] = useState(remembered);
  const [owner, setOwner] = useState<Session>();
  const [content, setContent] = useState("");
  const [savedContent, setSavedContent] = useState("");
  const [loading, setLoading] = useState(() => Boolean(remembered()));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const revision = useRef(0);
  const loadedOwner = useRef("");
  const alive = useRef(true);
  const current = useRef({ownerId, content});
  current.current = {ownerId, content};
  const inFlight = useRef(false);

  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const remember = (id: string) => {
    try { id ? localStorage.setItem(preference, id) : localStorage.removeItem(preference); }
    catch { setError("目标可保存到会话，但浏览器无法记住所选会话；重开时请重新选择。"); }
  };

  useEffect(() => {
    if (!ownerId || loadedOwner.current === ownerId) return;
    let active = true;
    setLoading(true);
    setError("");
    void (async () => {
      try {
        const detail = await domainApi.session(ownerId);
        if (detail.session.project_id !== projectId || detail.session.space_id !== spaceId)
          throw new Error("草稿会话不属于当前工作空间，请重新选择。");
        const draft = await domainApi.draft(ownerId, "message_composer", target);
        if (!active) return;
        loadedOwner.current = ownerId;
        revision.current = draft.revision;
        setOwner(detail.session);
        setContent(draft.content);
        setSavedContent(draft.content);
      } catch (failure) {
        if (active) setError(`目标草稿读取失败：${humanError(failure)}`);
      } finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, [ownerId, projectId, spaceId, reloadKey]);

  const dirty = content !== savedContent;
  const writable = !owner || owner.status !== "completed";
  const choose = (id: string) => {
    if (loading || inFlight.current) return;
    if (dirty && !window.confirm("目标有未保存的修改，切换草稿会话会放弃这些修改。确定切换吗？")) return;
    loadedOwner.current = "";
    revision.current = 0;
    setOwner(undefined);
    setOwnerId(id);
    setContent("");
    setSavedContent("");
    setError("");
    setLoading(Boolean(id));
    setReloadKey(value => value + 1);
    remember(id);
  };

  const save = async (): Promise<Session | undefined> => {
    if (loading || inFlight.current || !writable || (!ownerId && !content.trim())) return;
    if (ownerId && loadedOwner.current !== ownerId) {
      setError("尚未读到草稿版本，请重新选择会话后保存。");
      return;
    }
    inFlight.current = true;
    setSaving(true);
    setError("");
    const requestedContent = current.current.content;
    let session = owner;
    try {
      if (!session) {
        const detail = await domainApi.createSession(spaceId, "方案起草");
        session = detail.session;
        // Keep the new identity even if PUT fails, so retry cannot duplicate it.
        loadedOwner.current = session.id;
        current.current.ownerId = session.id;
        revision.current = 0;
        if (!alive.current) return;
        setOwner(session);
        setOwnerId(session.id);
        remember(session.id);
      }
      const draft = await domainApi.saveDraft(session.id, "message_composer", target,
        requestedContent, revision.current);
      if (!alive.current || current.current.ownerId !== session.id) return;
      revision.current = draft.revision;
      // A delayed response may advance the revision, but never replace new typing.
      setSavedContent(draft.content);
      return session;
    } catch (failure) {
      if (alive.current) setError(`目标草稿保存失败：${humanError(failure)}；当前输入已保留。`);
    } finally {
      inFlight.current = false;
      if (alive.current) setSaving(false);
    }
  };

  useEffect(() => {
    if (!ownerId || loading || saving || !dirty || error || !writable) return;
    const timer = window.setTimeout(() => void save(), 750);
    return () => window.clearTimeout(timer);
  }, [ownerId, content, loading, saving, dirty, error, writable]);

  useEffect(() => {
    if (!dirty && !saving) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty, saving]);

  return { content, setContent, ownerId, owner, dirty, loading, saving, error, writable, choose, save };
}
