import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { createPortal } from "react-dom";
import type { SessionMessage } from "./domainTypes";

interface Turn {
  id: string;
  prompt: string;
  ordinal: number;
}

interface Bucket {
  turns: Turn[];
  firstOrdinal: number;
  lastOrdinal: number;
}

function promptLabel(value: string) {
  const normalized = value.replace(/\s+/g, " ").trim();
  return normalized.length > 180 ? `${normalized.slice(0, 180)}…` : normalized;
}

export function ConversationTimeline({
  messages,
  scrollRef,
}: {
  messages: SessionMessage[];
  scrollRef: RefObject<HTMLDivElement | null>;
}) {
  const turns = useMemo(
    () => messages
      .filter((message) => message.role === "user")
      .map((message, index) => ({id: message.id, prompt: message.content, ordinal: index + 1})),
    [messages],
  );
  const buckets = useMemo<Bucket[]>(() => {
    const limit = 40;
    const size = Math.max(1, Math.ceil(turns.length / limit));
    const result: Bucket[] = [];
    for (let offset = 0; offset < turns.length; offset += size) {
      const group = turns.slice(offset, offset + size);
      result.push({turns: group, firstOrdinal: group[0].ordinal, lastOrdinal: group[group.length - 1].ordinal});
    }
    return result;
  }, [turns]);
  const [activeId, setActiveId] = useState("");
  const [hoveredIndex, setHoveredIndex] = useState<number | null>(null);
  const [expandedIndex, setExpandedIndex] = useState<number | null>(null);
  const [floating, setFloating] = useState({left: 40, top: 80});
  const choicesRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (expandedIndex !== null) choicesRef.current?.querySelector("button")?.focus();
  }, [expandedIndex]);
  const frame = useRef(0);
  useEffect(() => {
    const root = scrollRef.current;
    if (!root) return;
    const update = () => {
      cancelAnimationFrame(frame.current);
      frame.current = requestAnimationFrame(() => {
        const rootRect = root.getBoundingClientRect();
        const anchors = Array.from(root.querySelectorAll<HTMLElement>("[data-message-id]"))
          .filter((element) => element.dataset.role === "user");
        const anchor = anchors.find((element) => element.getBoundingClientRect().bottom >= rootRect.top + 12);
        setActiveId(anchor?.dataset.messageId || anchors.at(-1)?.dataset.messageId || "");
      });
    };
    update();
    root.addEventListener("scroll", update, {passive: true});
    const observer = new ResizeObserver(update);
    observer.observe(root);
    return () => {
      root.removeEventListener("scroll", update);
      observer.disconnect();
      cancelAnimationFrame(frame.current);
    };
  }, [scrollRef, turns.map((turn) => turn.id).join("|")]);

  const scrollToId = (messageId: string) => {
    const root = scrollRef.current;
    if (!root) return;
    const target = Array.from(root.querySelectorAll<HTMLElement>("[data-message-id]"))
      .find((element) => element.dataset.messageId === messageId);
    if (!target) return;
    const offset = target.getBoundingClientRect().top - root.getBoundingClientRect().top;
    root.scrollTo({top: root.scrollTop + offset - 12, behavior: "smooth"});
    setActiveId(messageId);
    setExpandedIndex(null);
  };

  const returnToLatest = () => {
    if (scrollRef.current) scrollRef.current.scrollTo({top: scrollRef.current.scrollHeight, behavior: "smooth"});
  };

  if (!turns.length) return <div className="conversation-timeline empty" aria-hidden="true" />;
  return (
    <nav className="conversation-timeline" aria-label="对话时间轴" onMouseLeave={() => setHoveredIndex(null)}>
      <div className="conversation-timeline-ticks" onScroll={() => {setHoveredIndex(null); setExpandedIndex(null);}}>
        {buckets.map((bucket, index) => {
          const ids = bucket.turns.map((turn) => turn.id);
          const active = ids.includes(activeId);
          const prompt = bucket.turns.length === 1
            ? promptLabel(bucket.turns[0].prompt)
            : `第 ${bucket.firstOrdinal}–${bucket.lastOrdinal} 轮，共 ${bucket.turns.length} 轮`;
          return (
            <div
              className={`conversation-timeline-item ${active ? "active" : ""} ${hoveredIndex === index ? "hovered" : ""}`}
              key={bucket.turns[0].id}
              onMouseEnter={event => {
                const rect = event.currentTarget.getBoundingClientRect();
                setFloating({left: Math.max(8, Math.min(rect.right + 8, window.innerWidth - 290)), top: Math.max(8, Math.min(rect.top, window.innerHeight - 250))});
                setHoveredIndex(index);
              }}
            >
              <button
                type="button"
                className="conversation-timeline-tick"
                aria-label={bucket.turns.length === 1
                  ? `第 ${bucket.firstOrdinal} 轮：${prompt}`
                  : `${prompt}，点击选择具体问题`}
                aria-current={active ? "location" : undefined}
                aria-expanded={bucket.turns.length > 1 ? expandedIndex === index : undefined}
                onFocus={event => {
                  const rect = event.currentTarget.getBoundingClientRect();
                  setFloating({left: Math.max(8, Math.min(rect.right + 8, window.innerWidth - 290)), top: Math.max(8, Math.min(rect.top, window.innerHeight - 250))});
                  setHoveredIndex(index);
                }}
                onBlur={() => setHoveredIndex(null)}
                onClick={() => bucket.turns.length === 1
                  ? scrollToId(bucket.turns[0].id)
                  : setExpandedIndex(expandedIndex === index ? null : index)}
              />
              {hoveredIndex === index && expandedIndex !== index && createPortal(
                <div className="conversation-timeline-preview timeline-floating" style={floating} role="tooltip">
                  {bucket.turns.length === 1
                    ? bucket.turns[0].prompt
                    : <>
                      <strong>{prompt}</strong>
                      <ul>
                        {bucket.turns.map((turn) => (
                          <li key={turn.id}><b>第 {turn.ordinal} 轮：</b>{promptLabel(turn.prompt)}</li>
                        ))}
                      </ul>
                    </>}
                </div>, document.body
              )}
              {expandedIndex === index && bucket.turns.length > 1 && createPortal(
                <div ref={choicesRef} className="conversation-timeline-choices timeline-floating" style={floating} aria-label={`${prompt}的问题`}
                  onKeyDown={event => {if (event.key === "Escape") {event.preventDefault(); setExpandedIndex(null);}}}>
                  {bucket.turns.map((turn) => (
                    <button type="button" key={turn.id} onClick={() => scrollToId(turn.id)}>
                      <strong>第 {turn.ordinal} 轮</strong>
                      <span>{promptLabel(turn.prompt)}</span>
                    </button>
                  ))}
                </div>, document.body
              )}
            </div>
          );
        })}
      </div>
      <button
        type="button"
        className="conversation-timeline-latest"
        aria-label="回到最新对话"
        title="回到最新对话"
        onClick={returnToLatest}
      >
        ↓
      </button>
    </nav>
  );
}
