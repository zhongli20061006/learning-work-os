import { useEffect, useRef, useState } from "react";
import type { Compartment, EditorState } from "@codemirror/state";
import type { EditorView } from "@codemirror/view";
import type { PracticeFile } from "./practiceInteractionTypes";

export interface PracticeCodeEditorProps {
  files: PracticeFile[];
  values: Record<string, string>;
  activeFileId: string;
  onActiveFileChange: (fileId: string) => void;
  onChange: (fileId: string, text: string) => void;
  onSelection: (fileId: string, text: string) => void;
  visibleFileIds?: string[];
  readOnly?: boolean;
}

/** One live view, one cached EditorState (including undo) per file. */
export function PracticeCodeEditor(props: PracticeCodeEditorProps) {
  const host = useRef<HTMLDivElement>(null);
  const live = useRef<EditorView | null>(null);
  const states = useRef(new Map<string, EditorState>());
  const editability = useRef<Compartment | null>(null);
  const currentFile = useRef("");
  const latest = useRef(props); latest.current = props;
  const commands = useRef<{ undo: (view: EditorView) => boolean; redo: (view: EditorView) => boolean } | null>(null);
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);
  const file = props.files.find(item => item.id === props.activeFileId);

  useEffect(() => {
    let active = true;
    setError("");
    void (async () => {
      const [stateModule, viewModule, commandModule, languageModule, {tags}] = await Promise.all([import("@codemirror/state"), import("@codemirror/view"), import("@codemirror/commands"), import("@codemirror/language"), import("@lezer/highlight")]);
      const fileInfo = latest.current.files.find(item => item.id === props.activeFileId);
      if (!fileInfo) return;
      const language = fileInfo.language === "cpp" ? (await import("@codemirror/lang-cpp")).cpp() : fileInfo.language === "python" ? (await import("@codemirror/lang-python")).python() : [];
      if (!active || !host.current) return;
      if (!editability.current) editability.current = new stateModule.Compartment();
      if (live.current && currentFile.current) states.current.set(currentFile.current, live.current.state);
      let state = states.current.get(fileInfo.id);
      if (!state) state = stateModule.EditorState.create({
        doc: latest.current.values[fileInfo.id] ?? fileInfo.starter_text,
        extensions: [
          commandModule.history(),
          viewModule.keymap.of([...commandModule.defaultKeymap, ...commandModule.historyKeymap]),
          viewModule.lineNumbers(), viewModule.highlightActiveLine(),
          viewModule.EditorView.lineWrapping,
          languageModule.syntaxHighlighting(languageModule.HighlightStyle.define([
            {tag: [tags.keyword, tags.operatorKeyword, tags.typeName], color: "var(--code-keyword)"},
            {tag: [tags.string, tags.regexp], color: "var(--code-string)"},
            {tag: [tags.number, tags.bool, tags.null], color: "var(--code-number)"},
            {tag: tags.comment, color: "var(--muted)", fontStyle: "italic"},
            {tag: tags.invalid, color: "var(--danger)"},
          ])), language,
          editability.current.of([stateModule.EditorState.readOnly.of(Boolean(latest.current.readOnly)), viewModule.EditorView.editable.of(!latest.current.readOnly)]),
          stateModule.EditorState.changeFilter.of(transaction => transaction.newDoc.length <= 32000),
          viewModule.EditorView.contentAttributes.of({ "aria-label": fileInfo.path, role: "textbox", "aria-multiline": "true", spellcheck: "false" }),
          viewModule.EditorView.updateListener.of(update => {
            const id = currentFile.current;
            if (update.docChanged) latest.current.onChange(id, update.state.doc.toString());
            if (update.selectionSet || update.docChanged) {
              const range = update.state.selection.main;
              latest.current.onSelection(id, update.state.sliceDoc(range.from, range.to));
            }
          }),
          viewModule.EditorView.theme({
            "&": {fontSize: "13px", height: "100%", color: "var(--code-text)", backgroundColor: "var(--code-bg)"},
            ".cm-scroller": {fontFamily: "var(--mono)", overflow: "auto"},
            ".cm-content": {minHeight: "100%", caretColor: "var(--code-text)"},
            ".cm-gutters": {backgroundColor: "var(--code-bg)", color: "var(--muted)", border: "none"},
            ".cm-activeLine": {backgroundColor: "var(--surface-selected)"},
            ".cm-cursor": {borderLeftColor: "var(--code-text)"},
            ".cm-content ::selection, .cm-content::selection": {backgroundColor: "var(--selection)"},
            "&.cm-focused": {outline: "2px solid var(--focus)"},
          }),
        ],
      });
      currentFile.current = fileInfo.id;
      if (live.current) live.current.setState(state);
      else live.current = new viewModule.EditorView({ state, parent: host.current });
      live.current.dispatch({ effects: editability.current.reconfigure([stateModule.EditorState.readOnly.of(Boolean(latest.current.readOnly)), viewModule.EditorView.editable.of(!latest.current.readOnly)]) });
      commands.current = { undo: commandModule.undo, redo: commandModule.redo };
      const value = latest.current.values[fileInfo.id] ?? fileInfo.starter_text;
      if (live.current.state.doc.toString() !== value) live.current.dispatch({ changes: { from: 0, to: live.current.state.doc.length, insert: value } });
      latest.current.onSelection(fileInfo.id, "");
      setLoaded(true);
    })().catch(() => { if (active) setError("编辑器加载失败，请重新打开此练习；已保存内容仍保留在服务器。"); });
    return () => { active = false; };
  }, [props.activeFileId, props.readOnly]);
  useEffect(() => {
    const view = live.current;
    if (!view || !file || currentFile.current !== file.id) return;
    const value = props.values[file.id] ?? file.starter_text;
    if (view.state.doc.toString() !== value) view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: value } });
  }, [props.values, file]);
  useEffect(() => () => { live.current?.destroy(); live.current = null; }, []);

  return <section className="practice-code-editor" aria-label="练习文件编辑器">
    <div className="practice-file-tabs" role="group" aria-label="练习文件">{props.files.filter(item => !props.visibleFileIds || props.visibleFileIds.includes(item.id)).map(item => <button type="button" key={item.id} aria-pressed={item.id === props.activeFileId} onClick={() => props.onActiveFileChange(item.id)}>{item.path}</button>)}</div>
    <div className="practice-editor-actions"><span>{file?.language === "cpp" ? "C++" : file?.language === "python" ? "Python" : "纯文本"} · 练习内部文件</span><button type="button" disabled={props.readOnly || !loaded} onClick={() => { if (live.current) commands.current?.undo(live.current); }} aria-label="撤销编辑">撤销</button><button type="button" disabled={props.readOnly || !loaded} onClick={() => { if (live.current) commands.current?.redo(live.current); }} aria-label="重做编辑">重做</button></div>
    <div ref={host} className="practice-editor-host" />
    {!loaded && !error && <p role="status">正在加载编辑器…</p>}
    {error && <p role="alert">{error}</p>}
    <p className="fine-print">单文件最多 32,000 字符。编辑不会运行代码，也不会修改项目原文件。Tab 可离开编辑器。</p>
  </section>;
}
