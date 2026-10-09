import { useCallback, useEffect, useRef, useState } from "react";
import { api, streamRun } from "./api";
import type { Message, Run } from "./types";
import { humanError } from "./ui";

const completed = new Set(["succeeded", "failed", "cancelled", "interrupted"]);
export function useTutorMessages(
  conversationId?: string,
  onComplete?: () => Promise<void>,
) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [run, setRun] = useState<Run>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [streamError, setStreamError] = useState("");
  const [text, setText] = useState("");
  const [version, setVersion] = useState(0);
  const [reconnect, setReconnect] = useState(0);
  const stream = useRef({ runId: "", cursor: 0, text: "" });
  const previousRun = useRef<Run | undefined>(undefined);
  const refresh = useCallback(() => setVersion((value) => value + 1), []);
  useEffect(() => {
    setMessages([]);
    setRun(undefined);
    setError("");
    setStreamError("");
    setText("");
    stream.current = { runId: "", cursor: 0, text: "" };
    previousRun.current = undefined;
  }, [conversationId]);
  useEffect(() => {
    if (!conversationId) {
      setLoading(false);
      return;
    }
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    setLoading(true);
    const load = async () => {
      try {
        let items = await api.messages(conversationId);
        const lastUser = [...items]
          .reverse()
          .find((item) => item.role === "user" && item.run_id);
        const current = lastUser?.run_id
          ? await api.run(lastUser.run_id)
          : undefined;
        if (current && completed.has(current.status))
          items = await api.messages(conversationId);
        if (!active) return;
        setMessages(items);
        setRun(current);
        setError("");
        const before = previousRun.current;
        previousRun.current = current;
        if (
          current &&
          completed.has(current.status) &&
          before?.id === current.id &&
          !completed.has(before.status)
        )
          await onComplete?.();
        if (current && !completed.has(current.status))
          timer = setTimeout(load, 1500);
      } catch (failure) {
        if (!active) return;
        setError(humanError(failure));
        timer = setTimeout(load, 3000);
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [conversationId, version, onComplete]);
  const visibleRun =
    run?.input_data.conversation_id === conversationId ? run : undefined;
  const pending =
    visibleRun && !completed.has(visibleRun.status) ? visibleRun : undefined;
  const pendingId = pending?.id;
  useEffect(() => {
    if (!pendingId) {
      setStreamError("");
      return;
    }
    const controller = new AbortController();
    if (stream.current.runId !== pendingId) {
      stream.current = { runId: pendingId, cursor: 0, text: "" };
      setText("");
    }
    setStreamError("");
    let finished = false;
    streamRun(pendingId, stream.current.cursor, controller.signal, (event) => {
      if (controller.signal.aborted || event.seq <= stream.current.cursor)
        return;
      stream.current.cursor = event.seq;
      if (
        event.type === "text_delta" &&
        typeof event.payload.text === "string"
      ) {
        stream.current.text += event.payload.text;
        setText(stream.current.text);
      }
      if (completed.has(event.type)) {
        finished = true;
        refresh();
      }
    })
      .then(() => {
        if (!controller.signal.aborted && !finished)
          setStreamError("实时回应连接提前结束。");
      })
      .catch((failure) => {
        if (!controller.signal.aborted) setStreamError(humanError(failure));
      });
    return () => controller.abort();
  }, [pendingId, reconnect, refresh]);
  return {
    messages: messages.filter(
      (item) => item.conversation_id === conversationId,
    ),
    loading,
    error,
    streamError,
    run: visibleRun,
    pending,
    text: stream.current.runId === pending?.id ? text : "",
    refresh,
    reconnect: () => setReconnect((value) => value + 1),
  };
}
