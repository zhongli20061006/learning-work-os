import { useEffect, useState } from "react";
import { api } from "./api";
import type { Annotation, FileContent, MaterialFile } from "./types";
import { Empty, Field, Panel, formatResult, humanError, time } from "./ui";
import type { WorkspaceProps } from "./ui";

export function Materials({ overview, action, busy, openRun }: WorkspaceProps) {
  const [path, setPath] = useState("");
  const [materialId, setMaterialId] = useState("");
  const material =
    overview.materials.find((item) => item.id === materialId) ||
    overview.materials[0];
  const [files, setFiles] = useState<MaterialFile[]>([]);
  const [selectedFile, setSelectedFile] = useState("");
  const [file, setFile] = useState<FileContent>();
  const [annotations, setAnnotations] = useState<Annotation[]>([]);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState("");
  const [startLine, setStartLine] = useState(1);
  const [endLine, setEndLine] = useState(1);
  const [note, setNote] = useState("");
  const [question, setQuestion] = useState(
    "这段代码的作用是什么？请结合文件与行号解释。",
  );
  const [filter, setFilter] = useState("");
  useEffect(() => {
    setSelectedFile("");
    setFile(undefined);
    setFiles([]);
    setAnnotations([]);
    if (!material) return;
    let active = true;
    setReading(true);
    setError("");
    Promise.all([api.files(material.id), api.annotations(material.id)])
      .then(([items, notes]) => {
        if (active) {
          setFiles(items);
          setAnnotations(notes);
          setSelectedFile(items[0]?.path || "");
        }
      })
      .catch((failure) => {
        if (active) setError(humanError(failure));
      })
      .finally(() => {
        if (active) setReading(false);
      });
    return () => {
      active = false;
    };
  }, [material?.id]);
  useEffect(() => {
    setFile(undefined);
    setStartLine(1);
    setEndLine(1);
    if (!material || !selectedFile) return;
    let active = true;
    setReading(true);
    setError("");
    api
      .file(material.id, selectedFile)
      .then((data) => {
        if (active) setFile(data);
      })
      .catch((failure) => {
        if (active) setError(humanError(failure));
      })
      .finally(() => {
        if (active) setReading(false);
      });
    return () => {
      active = false;
    };
  }, [material?.id, selectedFile]);
  const lines = file?.content.split("\n") || [];
  const maxLine = Math.max(lines.length, 1);
  const selectedAnnotations = annotations.filter(
    (item) => item.path === selectedFile,
  );
  const cite = `${selectedFile}:L${startLine}${endLine !== startLine ? `–L${endLine}` : ""}`;
  const validSelection =
    startLine >= 1 && endLine >= startLine && endLine <= maxLine;
  return (
    <>
      <Panel title="导入本地项目">
        <p className="muted">
          输入本机目录的绝对路径。系统保存可阅读的源码快照，并过滤密钥、依赖和构建文件。
        </p>
        <form
          className="inline-form"
          onSubmit={async (event) => {
            event.preventDefault();
            const imported = await action(
              () => api.importMaterial(overview.project.id, path.trim()),
              "项目快照已导入",
            );
            if (imported) {
              setMaterialId(imported.id);
              setPath("");
            }
          }}
        >
          <Field label="本地项目目录">
            <input
              required
              value={path}
              onChange={(event) => setPath(event.target.value)}
              placeholder="例如：E:\projects\python-tools"
            />
          </Field>
          <button className="primary" disabled={busy || !path.trim()}>
            {busy ? "导入中…" : "导入目录"}
          </button>
        </form>
      </Panel>
      {overview.materials.length ? (
        <>
          <div className="section-toolbar">
            <Field label="阅读材料">
              <select
                value={material?.id || ""}
                onChange={(event) => setMaterialId(event.target.value)}
              >
                {overview.materials.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.title}
                  </option>
                ))}
              </select>
            </Field>
            <span className="fine-print">
              来源：{material?.source_path} · {time(material?.created_at)}
            </span>
          </div>
          {material && (
            <details className="analysis-panel">
              <summary>项目结构与静态分析</summary>
              <div className="analysis-copy">
                <p>
                  以下内容来自导入快照的静态分析。动态调用与运行结果请通过实际执行确认。
                </p>
                <pre>{formatResult(material.analysis)}</pre>
              </div>
            </details>
          )}
          {error && (
            <p className="error-text" role="alert">
              {error}
            </p>
          )}
          <div className="reader-layout">
            <aside className="file-browser">
              <label className="sr-only" htmlFor="file-filter">
                筛选文件
              </label>
              <input
                id="file-filter"
                value={filter}
                onChange={(event) => setFilter(event.target.value)}
                placeholder="筛选文件…"
              />
              <div className="file-count">{files.length} 个文件</div>
              <nav aria-label="材料文件">
                {files
                  .filter((item) =>
                    item.path.toLowerCase().includes(filter.toLowerCase()),
                  )
                  .map((item) => (
                    <button
                      key={item.path}
                      className={selectedFile === item.path ? "active" : ""}
                      onClick={() => setSelectedFile(item.path)}
                      title={item.path}
                    >
                      <span>{item.path}</span>
                      {item.language && <small>{item.language}</small>}
                    </button>
                  ))}
              </nav>
              {!files.length && !reading && (
                <p className="muted">未找到可阅读文件。</p>
              )}
            </aside>
            <div className="file-content">
              <div className="file-heading">
                <strong>{selectedFile || "选择一个文件"}</strong>
                <div className="file-actions">
                  <span>{file?.language || "快照"}</span>
                  {file && material && (
                    <button
                      className="small-text"
                      disabled={busy}
                      onClick={async () => {
                        const run = await action(() =>
                          api.generateExercise(
                            material.id,
                            selectedFile,
                            "围绕当前文件中的 Python 函数生成可测试练习",
                          ),
                        );
                        if (run) openRun(run);
                      }}
                    >
                      从当前文件生成练习
                    </button>
                  )}
                </div>
              </div>
              {reading ? (
                <div className="loading" role="status">
                  正在读取快照…
                </div>
              ) : file ? (
                <div className="source-code" aria-label="源码及行号">
                  {lines.map((line, index) => (
                    <div
                      key={index}
                      className={`code-line ${index + 1 >= startLine && index + 1 <= endLine ? "selected" : ""}`}
                    >
                      <button
                        aria-label={`选择第 ${index + 1} 行`}
                        onClick={(event) => {
                          if (event.shiftKey) {
                            setStartLine(Math.min(startLine, index + 1));
                            setEndLine(Math.max(startLine, index + 1));
                          } else {
                            setStartLine(index + 1);
                            setEndLine(index + 1);
                          }
                        }}
                      >
                        {index + 1}
                      </button>
                      <code>{line || " "}</code>
                    </div>
                  ))}
                </div>
              ) : (
                <Empty title="选择左侧文件">
                  查看源代码快照，点击行号选中引用。
                </Empty>
              )}
            </div>
          </div>
          {file && material && (
            <div className="two-column">
              <Panel title="引用与标注">
                <p className="citation">
                  <code>{cite}</code>
                </p>
                <div className="form-grid">
                  <Field label="起始行">
                    <input
                      type="number"
                      min={1}
                      max={maxLine}
                      value={startLine}
                      onChange={(event) =>
                        setStartLine(Number(event.target.value))
                      }
                    />
                  </Field>
                  <Field label="结束行">
                    <input
                      type="number"
                      min={startLine}
                      max={maxLine}
                      value={endLine}
                      onChange={(event) =>
                        setEndLine(Number(event.target.value))
                      }
                    />
                  </Field>
                </div>
                <p className="fine-print">
                  点击行号选一行；按住 Shift 点击另一行可选取范围。
                </p>
                <form
                  onSubmit={async (event) => {
                    event.preventDefault();
                    const annotation = await action(
                      () =>
                        api.annotate(material.id, {
                          path: selectedFile,
                          start_line: startLine,
                          end_line: endLine,
                          note: note.trim(),
                        }),
                      "标注已保存",
                    );
                    if (annotation) {
                      setAnnotations((previous) => [...previous, annotation]);
                      setNote("");
                    }
                  }}
                >
                  <Field label="标注内容">
                    <textarea
                      required
                      rows={3}
                      value={note}
                      onChange={(event) => setNote(event.target.value)}
                      placeholder="记录理解、疑问或下一步验证…"
                    />
                  </Field>
                  <button disabled={busy || !note.trim() || !validSelection}>
                    保存标注
                  </button>
                </form>
                <div className="annotation-list">
                  {selectedAnnotations.map((annotation) => (
                    <article key={annotation.id}>
                      <button
                        className="small-text"
                        onClick={() => {
                          setStartLine(annotation.start_line);
                          setEndLine(annotation.end_line);
                        }}
                      >
                        {annotation.path}:L{annotation.start_line}–L
                        {annotation.end_line}
                      </button>
                      <p>{annotation.note}</p>
                    </article>
                  ))}
                </div>
              </Panel>
              <Panel title="解释选中代码">
                <p className="muted">
                  结合快照与行号提出具体问题，解释结果保留来源引用。
                </p>
                <form
                  onSubmit={async (event) => {
                    event.preventDefault();
                    const run = await action(() =>
                      api.explain(material.id, {
                        path: selectedFile,
                        start_line: startLine,
                        end_line: endLine,
                        question: question.trim(),
                      }),
                    );
                    if (run) openRun(run);
                  }}
                >
                  <Field label="代码解释问题">
                    <textarea
                      rows={5}
                      required
                      value={question}
                      onChange={(event) => setQuestion(event.target.value)}
                    />
                  </Field>
                  <button
                    className="primary"
                    disabled={busy || !question.trim() || !validSelection}
                  >
                    请求解释
                  </button>
                </form>
                <p className="fine-print">
                  使用 DeepSeek；执行和费用记录可在运行详情中查看。
                </p>
                {file.analysis && (
                  <details>
                    <summary>当前文件静态分析</summary>
                    <pre>{formatResult(file.analysis)}</pre>
                  </details>
                )}
              </Panel>
            </div>
          )}
        </>
      ) : (
        <Empty title="从你熟悉的代码开始">
          导入一个本地目录，阅读结构、记录行号标注，再把疑问转成练习或方案。
        </Empty>
      )}
    </>
  );
}
