import { useEffect, useState } from "react";
import { api } from "./api";
import { ConversationView } from "./Conversation";
import { Markdown } from "./Markdown";
import type { NodeContext, Roadmap, RoadmapNode } from "./types";
import { Badge, Field, Panel } from "./ui";
import type { WorkspaceProps } from "./ui";

export function LearningNode(
  props: WorkspaceProps & {
    roadmap: Roadmap;
    node: RoadmapNode;
    openExercise: (id: string, origin?: NodeContext) => void;
    conversationId: string;
    selectConversation: (id: string) => void;
  },
) {
  const { overview, roadmap, node, busy, action, openExercise } = props;
  const context: NodeContext = {
    kind: "learning_node",
    roadmap_id: roadmap.id,
    node_id: node.id,
  };
  const state = overview.learning_states.find(
    (item) => item.node_id === node.id,
  );
  const [status, setStatus] = useState(state?.status || "not_started");
  const [notes, setNotes] = useState(state?.notes || "");
  useEffect(() => {
    setStatus(state?.status || "not_started");
    setNotes(state?.notes || "");
  }, [state?.status, state?.notes]);
  const exercises = overview.exercises.filter(
    (item) => item.node_id === node.id,
  );
  return (
    <div className="learning-node-layout">
      <Panel title="当前节点目标" className="node-goal">
        <div className="card-meta">
          <Badge status={state?.status || "not_started"} />
          <span>
            {overview.project.active_roadmap_id === roadmap.id
              ? "当前路线"
              : "历史路线"}{" "}
            · 版本 {roadmap.version}
          </span>
        </div>
        <Markdown>
          {node.description || "从导师讲解开始，在练习中检验自己的理解。"}
        </Markdown>
        <p className="fine-print">{roadmap.title}</p>
      </Panel>
      <ConversationView
        {...props}
        mode="learning"
        context={context}
        contextTitle={node.title}
      />
      <Panel title="学习状态与笔记" className="node-progress">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void action(
              () =>
                api.learningState(overview.project.id, node.id, status, notes),
              "学习状态已保存",
            );
          }}
        >
          <Field label={`${node.title}的学习状态`}>
            <select
              value={status}
              onChange={(event) => setStatus(event.target.value)}
            >
              <option value="not_started">未开始</option>
              <option value="in_progress">学习中</option>
              <option value="mastered">已掌握</option>
              <option value="needs_review">需要复习</option>
              <option value="completed">已完成</option>
            </select>
          </Field>
          <Field label={`${node.title}的学习笔记`}>
            <textarea
              rows={4}
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              placeholder="你理解了什么？哪里还不确定？"
            />
          </Field>
          <button disabled={busy}>保存状态</button>
        </form>
        <p className="fine-print">
          这里保存你记录的状态，练习通过不会自动标记为已掌握。
        </p>
      </Panel>
      <Panel title="在练习中应用" className="node-practice">
        {exercises.length ? (
          <div className="record-list">
            {exercises.map((exercise) => (
              <button
                className="record-button"
                key={exercise.id}
                onClick={() => openExercise(exercise.id, context)}
              >
                <span>{exercise.title}</span>
                <span aria-hidden="true">↗</span>
              </button>
            ))}
          </div>
        ) : (
          <>
            <p className="muted">
              当前节点还没有关联练习。先让导师给出一个小问题，或创建练习来检验理解。
            </p>
            <button onClick={() => openExercise("", context)}>
              创建节点练习
            </button>
          </>
        )}
      </Panel>
    </div>
  );
}
