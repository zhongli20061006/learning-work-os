import { useEffect, useState } from "react";
import { domainApi } from "./domainApi";
import type {
  Assessment,
  Session,
  SharedContentDetail,
  SharedContentItem,
  SharedContentKind,
  Space,
} from "./domainTypes";
import type { Project } from "./types";
import { Markdown } from "./Markdown";
import { Field, Modal, Panel, humanError, time } from "./ui";
import type { Action } from "./ui";

const labels: Record<SharedContentKind, string> = {
  material: "材料",
  session: "Session",
  evidence: "证据",
  artifact: "成果",
};
const kinds = Object.keys(labels) as SharedContentKind[];
export type OpenOriginSession = (
  projectId: string,
  spaceId: string,
  sessionId: string,
  intent: "view" | "continue",
) => Promise<void>;

export function SharedContentPanel({
  project,
  space,
  refreshKey,
  action,
  busy,
  onChanged,
  onFormSettled,
  openOrigin,
}: {
  project: Project;
  space?: Space;
  refreshKey: number;
  action: Action;
  busy: boolean;
  onChanged: () => void;
  onFormSettled: (form: HTMLFormElement) => void;
  openOrigin: OpenOriginSession;
}) {
  const [kind, setKind] = useState<SharedContentKind>("material");
  const [candidates, setCandidates] = useState<SharedContentItem[]>([]);
  const [items, setItems] = useState<SharedContentItem[]>([]);
  const [candidateId, setCandidateId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [detail, setDetail] = useState<SharedContentDetail>();
  const [fileContent, setFileContent] = useState<{
    materialId: string;
    path: string;
    content: string;
  }>();
  const [dialogBusy, setDialogBusy] = useState(false);
  const [dialogError, setDialogError] = useState("");
  const target = space ? { space_id: space.id } : { project_id: project.id };
  const targetLabel = space
    ? `${project.title} / ${space.name}`
    : project.title;

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError("");
    setCandidates([]);
    setCandidateId("");
    setItems([]);
    Promise.all([
      domainApi.sharedCandidates(kind),
      space
        ? domainApi.spaceOverview(space.id)
        : domainApi.overview(project.id),
    ])
      .then(([available, overview]) => {
        if (!alive) return;
        setCandidates(available);
        setItems(
          kinds.flatMap((itemKind) => overview[`${itemKind}_items`] || []),
        );
      })
      .catch((failure) => {
        if (alive) setError(humanError(failure));
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [kind, project.id, space?.id, refreshKey]);

  const open = async (item: SharedContentItem) => {
    setDialogError("");
    setFileContent(undefined);
    try {
      setDetail(await domainApi.sharedContent(item.kind, item.content.id));
    } catch (failure) {
      setError(humanError(failure));
    }
  };
  const close = () => {
    setDetail(undefined);
    setFileContent(undefined);
    setDialogError("");
  };
  const remove = async (associationId: string) => {
    if (!detail) return;
    setDialogBusy(true);
    setDialogError("");
    try {
      await domainApi.deleteContentAssociation(
        detail.kind,
        detail.content.id,
        associationId,
      );
      setDetail(await domainApi.sharedContent(detail.kind, detail.content.id));
      onChanged();
    } catch (failure) {
      setDialogError(humanError(failure));
    } finally {
      setDialogBusy(false);
    }
  };

  return (
    <Panel title="共享内容" className="project-structure-form-area">
      <p className="fine-print">
        关联同一份内容，保留来源和历史。移除关联不会删除原内容；承载保留内容的来源项目暂时禁止删除。
      </p>
      {error && (
        <div className="alert error" role="alert">
          {error}
        </div>
      )}
      <form
        className="domain-inline-form"
        onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          if (!candidateId || loading) return;
          const result = await action(
            () => domainApi.createContentAssociation(kind, candidateId, target),
            "内容已关联",
          );
          if (result) {
            onFormSettled(form);
            onChanged();
          }
        }}
      >
        <Field label="共享内容类型">
          <select
            value={kind}
            onChange={(event) =>
              setKind(event.target.value as SharedContentKind)
            }
          >
            {kinds.map((value) => (
              <option value={value} key={value}>
                {labels[value]}
              </option>
            ))}
          </select>
        </Field>
        <Field label="要关联的内容">
          <select
            value={candidateId}
            disabled={loading}
            onChange={(event) => setCandidateId(event.target.value)}
          >
            <option value="">选择现有内容</option>
            {candidates.map((item) => (
              <option key={item.content.id} value={item.content.id}>
                {item.title} · 来源 {item.origin.project_title}
                {item.origin.space_title ? ` / ${item.origin.space_title}` : ""}
              </option>
            ))}
          </select>
        </Field>
        <button
          className="primary"
          disabled={
            busy || loading || !candidateId || space?.status === "archived"
          }
        >
          {space ? "关联到当前 Space" : "关联到当前项目"}
        </button>
      </form>
      {loading ? (
        <p role="status">正在读取共享内容…</p>
      ) : (
        <div className="association-list">
          {kinds.map((itemKind) => (
            <div key={itemKind}>
              <h3>{labels[itemKind]}</h3>
              {items
                .filter((item) => item.kind === itemKind)
                .map((item) => (
                  <div className="association-row" key={item.content.id}>
                    <span>
                      {item.title}
                      <small>
                        来源：{item.origin.project_title}
                        {item.origin.space_title
                          ? ` / ${item.origin.space_title}`
                          : ""}
                      </small>
                    </span>
                    <button
                      aria-label={`查看共享${labels[itemKind] === "Session" ? " Session" : labels[itemKind]} ${item.title}`}
                      onClick={() => void open(item)}
                    >
                      只读查看
                    </button>
                  </div>
                ))}
              {!items.some((item) => item.kind === itemKind) && (
                <p className="muted">暂无关联{labels[itemKind]}</p>
              )}
            </div>
          ))}
        </div>
      )}
      {detail && (
        <Modal title={`${labels[detail.kind]}：${detail.title}`} close={close}>
          <p className="eyebrow">
            {detail.kind === "session" ? "共享 Session 只读" : "共享内容只读"}
          </p>
          <dl className="structure-details">
            <div>
              <dt>来源 Origin</dt>
              <dd>
                {detail.origin.project_title}
                {detail.origin.space_title
                  ? ` / ${detail.origin.space_title}`
                  : ""}
              </dd>
            </div>
            <div>
              <dt>当前浏览 Context</dt>
              <dd>{targetLabel}</dd>
            </div>
            <div>
              <dt>内容 ID</dt>
              <dd>
                <code>{detail.content.id}</code>
              </dd>
            </div>
          </dl>
          {dialogError && (
            <div className="alert error" role="alert">
              {dialogError}
            </div>
          )}
          {detail.kind === "material" && (
            <>
              <div className="row-actions">
                {(detail.files || []).map((file) => (
                  <button
                    key={file.path}
                    aria-label={`只读文件 ${file.path}`}
                    disabled={dialogBusy}
                    onClick={async () => {
                      setDialogBusy(true);
                      setDialogError("");
                      try {
                        const content = await domainApi.sharedMaterialFile(
                          detail.content.id,
                          file.path,
                        );
                        setFileContent({
                          ...content,
                          materialId: detail.content.id,
                        });
                      } catch (failure) {
                        setDialogError(humanError(failure));
                      } finally {
                        setDialogBusy(false);
                      }
                    }}
                  >
                    {file.path}
                  </button>
                ))}
              </div>
              {fileContent?.materialId === detail.content.id && (
                <div>
                  <strong>{fileContent.path}</strong>
                  <pre>{fileContent.content}</pre>
                </div>
              )}
            </>
          )}
          {detail.kind === "session" && (
            <>
              <p className="fine-print">
                这里只读取原消息与上下文，不恢复
                Session、不发送消息。继续讨论须明确回到来源 Space。
              </p>
              {detail.origin.space_id &&
                (detail.content as Session).status !== "completed" && (
                  <button
                    disabled={dialogBusy}
                    onClick={async () => {
                      setDialogBusy(true);
                      setDialogError("");
                      try {
                        await openOrigin(
                          detail.origin.project_id,
                          detail.origin.space_id!,
                          detail.content.id,
                          "continue",
                        );
                        close();
                      } catch (failure) {
                        setDialogError(humanError(failure));
                      } finally {
                        setDialogBusy(false);
                      }
                    }}
                  >
                    返回来源 Space 继续
                  </button>
                )}
              {(detail.messages || []).map((message) => (
                <article className="session-message" key={message.id}>
                  <div className="message-meta">
                    #{message.seq} · {message.role} · {time(message.created_at)}
                  </div>
                  <Markdown>{message.content}</Markdown>
                  {message.context_snapshot && (
                    <details>
                      <summary>原消息上下文</summary>
                      <pre>
                        {JSON.stringify(message.context_snapshot, null, 2)}
                      </pre>
                    </details>
                  )}
                </article>
              ))}
              {!detail.messages?.length && (
                <p className="muted">此 Session 暂无历史消息。</p>
              )}
              <details>
                <summary>历史上下文快照</summary>
                <pre>{JSON.stringify(detail.snapshots || [], null, 2)}</pre>
              </details>
              <details>
                <summary>历史证据</summary>
                <pre>{JSON.stringify(detail.evidence || [], null, 2)}</pre>
              </details>
              <details>
                <summary>已验收成果</summary>
                {(detail.artifacts || []).map((artifact) => (
                  <article key={artifact.id}>
                    <h3>{artifact.title}</h3>
                    <Markdown>
                      {artifact.current_version?.content || "暂无文本内容"}
                    </Markdown>
                  </article>
                ))}
              </details>
            </>
          )}
          {detail.kind === "evidence" && (
            <>
              <p>
                {(detail.content as Assessment).confirmed_by_user
                  ? "用户已确认"
                  : "证据许可已撤销"}
              </p>
              <pre>
                {JSON.stringify(
                  (detail.content as Assessment).findings,
                  null,
                  2,
                )}
              </pre>
            </>
          )}
          {detail.kind === "artifact" &&
            (detail.versions || []).map((version) => (
              <article key={version.id}>
                <h3>
                  版本 {version.version}
                  {detail.current_version?.id === version.id
                    ? " · 当前版本"
                    : ""}
                </h3>
                <p className="fine-print">Hash：{version.content_hash}</p>
                <Markdown>
                  {version.content ||
                    "此成果是文件记录，当前页面不提供应用或执行。"}
                </Markdown>
              </article>
            ))}
          <h3>关联位置</h3>
          {detail.associations.map((association) => {
            const label = `${association.project_title}${association.space_title ? ` / ${association.space_title}` : ""}`;
            return (
              <div className="association-row" key={association.id}>
                <span>{label}</span>
                <button
                  disabled={dialogBusy}
                  aria-label={`移除内容关联 ${label}`}
                  onClick={() => void remove(association.id)}
                >
                  移除关联
                </button>
              </div>
            );
          })}
          {!detail.associations.length && (
            <p className="muted">暂无关联；原内容仍然保留。</p>
          )}
        </Modal>
      )}
    </Panel>
  );
}
