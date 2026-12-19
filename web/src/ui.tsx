import type { ReactNode } from "react";
import { cloneElement, isValidElement, useEffect, useRef } from "react";
import type { Overview, Run, RuntimeStatus } from "./types";
import {ApiError} from "./api";
export type Action = <T>(
  operation: () => Promise<T>,
  success?: string,
) => Promise<T | undefined>;
export interface WorkspaceProps {
  overview: Overview;
  action: Action;
  busy: boolean;
  openRun: (run: Run | string) => void;
  runtime?: RuntimeStatus;
  executionEnabled: boolean;
  networkExecutionEnabled?: boolean;
  refresh?: () => Promise<void>;
}
export function Breadcrumbs({
  items,
  back,
}: {
  items: { label: string; action?: () => void; ariaLabel?: string }[];
  back?: { label: string; action: () => void };
}) {
  return (
    <div className="workspace-navigation">
      {back && (
        <button
          className="back-button"
          onClick={back.action}
          aria-label="返回上一级"
        >
          <span aria-hidden="true">←</span>
          {back.label}
        </button>
      )}
      <nav aria-label="面包屑">
        <ol className="breadcrumbs">
          {items.map((item, index) => (
            <li key={index}>
              {index > 0 && (
                <span className="breadcrumb-separator" aria-hidden="true">
                  /
                </span>
              )}
              {index < items.length - 1 && item.action ? (
                <button onClick={item.action} aria-label={item.ariaLabel}>
                  {item.label}
                </button>
              ) : (
                <span aria-current="page">{item.label}</span>
              )}
            </li>
          ))}
        </ol>
      </nav>
    </div>
  );
}
export const statusText: Record<string, string> = {
  draft: "草稿",
  pending: "待确认",
  confirmed: "已确认",
  rejected: "已拒绝",
  queued: "排队中",
  running: "运行中",
  awaiting_approval: "等待审批",
  awaiting_review: "等待验收",
  succeeded: "已完成",
  failed: "失败",
  cancelled: "已取消",
  interrupted: "已中断",
  todo: "待执行",
  done: "已验收",
  not_started: "未开始",
  in_progress: "学习中",
  mastered: "已掌握",
  needs_review: "需要复习",
  completed: "已完成",
  learning: "学习",
  exploration: "探索",
  prototype: "原型",
  work: "工作",
  personal: "个人",
  project: "项目",
  conversation: "对话",
};
export function Badge({ status }: { status: string }) {
  return (
    <span className={`badge badge-${status}`}>
      {statusText[status] || status}
    </span>
  );
}
export function Empty({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty-mark" aria-hidden="true">
        ＋
      </div>
      <h3>{title}</h3>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}
export function Field({
  label,
  children,
  hint,
}: {
  label: string;
  children: ReactNode;
  hint?: string;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      {isValidElement<{ "aria-label"?: string }>(children) &&
      ["input", "textarea", "select"].includes(String(children.type))
        ? cloneElement(children, {
            "aria-label": children.props["aria-label"] || label,
          })
        : children}
      {hint && <small>{hint}</small>}
    </label>
  );
}
export function PageIntro({
  eyebrow,
  title,
  children,
  actions,
}: {
  eyebrow: string;
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="page-intro">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        {children && <p>{children}</p>}
      </div>
      {actions && <div className="intro-actions">{actions}</div>}
    </div>
  );
}
export function Panel({
  title,
  children,
  actions,
  className = "",
}: {
  title?: string;
  children: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      {title && (
        <div className="panel-heading">
          <h2>{title}</h2>
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}
export function useDialog(close: () => void) {
  const ref = useRef<HTMLElement>(null);
  const closeRef = useRef(close);
  closeRef.current = close;
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const frame = requestAnimationFrame(() =>
      (
        ref.current?.querySelector<HTMLElement>(
          "input, textarea, select, button",
        ) || ref.current
      )?.focus(),
    );
    const keydown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        closeRef.current();
        return;
      }
      if (event.key !== "Tab" || !ref.current) return;
      const focusable = [
        ...ref.current.querySelectorAll<HTMLElement>(
          'button:not(:disabled),input:not(:disabled),textarea:not(:disabled),select:not(:disabled),a[href],summary,[tabindex="0"]',
        ),
      ].filter((element) => element.offsetParent !== null);
      const first = focusable[0];
      const last = focusable.at(-1);
      if (!first) {
        event.preventDefault();
        return;
      }
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", keydown);
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener("keydown", keydown);
      const canFocus = (element: HTMLElement | null) =>
        Boolean(
          element &&
            element !== document.body &&
            element.isConnected &&
            !element.closest("[hidden]") &&
            element.getClientRects().length > 0,
        );
      if (canFocus(previous)) {
        previous?.focus();
      } else {
        const fallback = document.querySelector<HTMLElement>(
          '[aria-controls="learning-workspace-practice-entry"]:not(:disabled), main button:not(:disabled)',
        );
        if (canFocus(fallback)) fallback?.focus();
      }
    };
  }, []);
  return ref;
}
export function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  const ref = useDialog(close);
  return (
    <div
      className="modal-backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <section
        ref={ref}
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
      >
        <div className="panel-heading">
          <h2>{title}</h2>
          <button
            className="icon-button"
            onClick={close}
            aria-label="关闭对话框"
          >
            ×
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}
export function time(value?: string) {
  return value
    ? new Date(value).toLocaleString("zh-CN", {
        month: "numeric",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "";
}
export function humanError(error: unknown) {
  if (error instanceof ApiError && error.status === 409) {
    if (error.code === "REFERENCE_SET_CHANGED") return "本轮资料引用已更新，请同步最新引用后重发。";
    if (error.code === "REFERENCE_CONFIRMATION_REQUIRED") return "请核对本轮资料引用与预算，确认后再发送。";
  }
  return error instanceof Error ? error.message : "操作失败，请稍后重试。";
}
export function formatResult(value: unknown): string {
  if (typeof value === "string") return value;
  if (value === null || value === undefined) return "";
  return JSON.stringify(value, null, 2);
}
export function Icon({ name }: { name: string }) {
  const shapes: Record<string, ReactNode> = {
    learning: (
      <>
        <path d="M3 5h7c1 0 2 1 2 2v13c0-1-1-2-2-2H3z" />
        <path d="M21 5h-7c-1 0-2 1-2 2v13c0-1 1-2 2-2h7z" />
      </>
    ),
    work: (
      <>
        <rect x="3" y="7" width="18" height="14" rx="2" />
        <path d="M8 7V3h8v4M3 13h18M10 13v3h4v-3" />
      </>
    ),
    projects: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="3" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="7" height="7" rx="1" />
        <rect x="14" y="14" width="7" height="7" rx="1" />
      </>
    ),
    explore: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="m16 8-3 5-5 3 3-5z" />
      </>
    ),
    settings: (
      <>
        <path d="M4 6h16M4 12h16M4 18h16" />
        <rect x="8" y="3" width="4" height="6" rx="1" />
        <rect x="15" y="9" width="4" height="6" rx="1" />
        <rect x="6" y="15" width="4" height="6" rx="1" />
      </>
    ),
  };
  return (
    <svg
      width="19"
      height="19"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {shapes[name] || shapes.projects}
    </svg>
  );
}
