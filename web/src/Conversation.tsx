import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { ConversationContext, Mode } from "./types";
import { Badge, Field, Modal, Panel, time } from "./ui";
import type { WorkspaceProps } from "./ui";
import { Markdown } from "./Markdown";
import { useTutorMessages } from "./useTutorMessages";

export function contextMatches(
  actual: ConversationContext | undefined,
  expected: ConversationContext,
) {
  if (expected.kind === "learning_node")
    return (
      actual?.kind === "learning_node" &&
      actual.roadmap_id === expected.roadmap_id &&
      actual.node_id === expected.node_id
    );
  return !actual?.kind;
}

export function ConversationView({
  overview,
  action,
  busy,
  openRun,
  refresh: refreshOverview,
  mode,
  conversationId,
  selectConversation,
  context = {},
  contextTitle,
}: WorkspaceProps & {
  mode: Mode;
  conversationId: string;
  selectConversation: (id: string) => void;
  context?: ConversationContext;
  contextTitle?: string;
}) {
  const conversations = overview.conversations.filter(
    (item) => item.mode === mode && contextMatches(item.context, context),
  );
  const active =
    conversations.find((item) => item.id === conversationId) ||
    conversations[0];
  const [content, setContent] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newConversation, setNewConversation] = useState(false);
  const [sending, setSending] = useState(false);
  const sendingRef = useRef(false);
  const messagesRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const tutor = useTutorMessages(active?.id, refreshOverview);
  const node = context.kind === "learning_node";
  const label = mode === "work" ? "工作助手" : node ? "AI 导师" : "项目导师";
  useEffect(() => {
    setContent("");
    stickToBottom.current = true;
  }, [active?.id]);
  useEffect(() => {
    if (stickToBottom.current && messagesRef.current)
      messagesRef.current.scrollTop = messagesRef.current.scrollHeight;
  }, [tutor.messages, tutor.text]);
  const send = async () => {
    if (sendingRef.current || tutor.pending || busy || !content.trim()) return;
    sendingRef.current = true;
    setSending(true);
    const question = content.trim();
    try {
      let target = active;
      if (!target) {
        const created = await action(() =>
          api.conversation(
            overview.project.id,
            contextTitle
              ? `${contextTitle} · 导师讨论`.slice(0, 200)
              : question.slice(0, 24),
            mode,
            context,
          ),
        );
        if (!created) return;
        target = created;
        selectConversation(target.id);
      }
      const result = await action(() => api.send(target.id, question));
      if (result) {
        setContent("");
        tutor.refresh();
      }
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  };
  return (
    <Panel className="conversation-panel">
      <div className="panel-heading">
        <div>
          <h2>{label}</h2>
          <p className="fine-print">
            {contextTitle
              ? `当前节点：${contextTitle}`
              : mode === "work"
                ? "结合项目目标讨论方案与验收"
                : "结合项目目标与已确认记忆讨论"}
          </p>
        </div>
        <button
          disabled={sending}
          onClick={() => {
            setNewTitle(
              contextTitle ? `${contextTitle} · 新讨论`.slice(0, 200) : "",
            );
            setNewConversation(true);
          }}
        >
          新讨论
        </button>
      </div>
      {conversations.length > 0 && (
        <div className="conversation-history">
          <Field label={node ? "节点讨论记录" : "项目讨论记录"}>
            <select
              value={active?.id || ""}
              onChange={(event) => selectConversation(event.target.value)}
              disabled={sending}
            >
              {conversations.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title}
                </option>
              ))}
            </select>
          </Field>
        </div>
      )}
      {tutor.error && (
        <p role="alert" className="error-text conversation-error">
          {tutor.error}
        </p>
      )}
      <div
        className="messages"
        aria-label="导师消息"
        ref={messagesRef}
        onScroll={() => {
          const el = messagesRef.current;
          if (el)
            stickToBottom.current =
              el.scrollHeight - el.scrollTop - el.clientHeight < 80;
        }}
      >
        {tutor.loading && !tutor.messages.length ? (
          <p className="muted" role="status">
            正在读取讨论…
          </p>
        ) : tutor.messages.length ? (
          tutor.messages.map((message) => (
            <article
              className={`message message-${message.role}`}
              key={message.id}
            >
              <div className="message-meta">
                <strong>{message.role === "user" ? "你" : label}</strong>
                <span>{time(message.created_at)}</span>
                {message.run_id && (
                  <button
                    className="small-text"
                    onClick={() => openRun(message.run_id!)}
                  >
                    运行详情
                  </button>
                )}
              </div>
              <div className="message-body">
                {message.role === "assistant" ? (
                  <Markdown>{message.content}</Markdown>
                ) : (
                  message.content
                )}
              </div>
            </article>
          ))
        ) : (
          <div className="conversation-empty">
            <div className="eyebrow">
              {node ? "一起理解当前节点" : "从当前项目开始"}
            </div>
            <h3>
              {contextTitle
                ? `从「${contextTitle}」开始。`
                : mode === "work"
                  ? "把希望交付的结果说清楚。"
                  : "你想先理解什么？"}
            </h3>
            <p>
              {node
                ? "导师会结合节点目标、学习笔记和已确认记忆回应。"
                : "项目目标、历史讨论和已确认记忆会作为上下文。"}
            </p>
            {mode === "learning" && (
              <div className="tutor-suggestions">
                {[
                  "从一个简单例子开始讲解",
                  "我卡住了，给我一个提示",
                  "帮我检验是否理解了",
                ].map((question) => (
                  <button key={question} onClick={() => setContent(question)}>
                    {question}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        {tutor.pending && (
          <article className="message message-assistant message-stream">
            <div className="message-meta">
              <strong>{label}</strong>
              <Badge status={tutor.pending.status} />
            </div>
            {tutor.text ? (
              <Markdown>{tutor.text}</Markdown>
            ) : (
              <p className="muted" role="status">
                {tutor.pending.status === "queued"
                  ? "已排队，等待导师回应…"
                  : "正在结合当前上下文思考…"}
              </p>
            )}
          </article>
        )}
      </div>
      <div className="conversation-status" aria-live="polite">
        {tutor.streamError && (
          <p className="error-text">
            实时连接已断开，正在刷新运行状态。
            <button className="small-text" onClick={tutor.reconnect}>
              重新连接
            </button>
          </p>
        )}
        {tutor.run?.error && !tutor.pending && (
          <p className="error-text">{tutor.run.error}</p>
        )}
        {tutor.run?.status === "cancelled" && (
          <p className="muted">这次回应已取消，讨论记录已保留。</p>
        )}
        {tutor.pending && (
          <button
            className="small-text"
            disabled={busy || tutor.pending.cancel_requested}
            onClick={() =>
              void action(() => api.cancel(tutor.pending!.id)).then(
                tutor.refresh,
              )
            }
          >
            {tutor.pending.cancel_requested ? "正在停止…" : "停止回应"}
          </button>
        )}
      </div>
      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        <label className="sr-only" htmlFor="chat-content">
          对话消息
        </label>
        <textarea
          id="chat-content"
          value={content}
          onChange={(event) => setContent(event.target.value)}
          placeholder={
            node
              ? "关于这个节点，你哪里还不理解？也可以直接输入 ?"
              : mode === "learning"
                ? "写下问题，或粘贴需要解释的代码…"
                : "描述目标、限制和希望验收的结果…"
          }
          rows={3}
          required
          disabled={sending}
        />
        <div className="composer-footer">
          <span>
            {node ? "当前节点上下文已绑定" : "当前项目上下文已绑定"} · DeepSeek
          </span>
          <button
            className="primary"
            disabled={busy || sending || !!tutor.pending || !content.trim()}
          >
            {sending ? "发送中…" : tutor.pending ? "正在回应…" : "发送消息"}
          </button>
        </div>
      </form>
      {newConversation && (
        <Modal title="新建讨论" close={() => setNewConversation(false)}>
          <form
            onSubmit={async (event) => {
              event.preventDefault();
              const created = await action(() =>
                api.conversation(
                  overview.project.id,
                  newTitle.trim(),
                  mode,
                  context,
                ),
              );
              if (created) {
                selectConversation(created.id);
                setNewConversation(false);
              }
            }}
          >
            <Field label="讨论标题">
              <input
                autoFocus
                required
                maxLength={200}
                value={newTitle}
                onChange={(event) => setNewTitle(event.target.value)}
              />
            </Field>
            <div className="form-actions">
              <button className="primary" disabled={busy || !newTitle.trim()}>
                创建讨论
              </button>
            </div>
          </form>
        </Modal>
      )}
    </Panel>
  );
}
