import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

const source = new URL("../src/learningMapLayout.ts", import.meta.url);
test("map layout module is present", () => assert.ok(existsSync(source), "bounded map layout is not implemented"));
const layout = existsSync(source)
  ? await import(`data:text/javascript;base64,${Buffer.from(ts.transpileModule(readFileSync(source, "utf8"), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText).toString("base64")}`)
  : null;
const node = (id, position = 0) => ({ node_id: id, node_revision_id: `revision-${id}`, title: id, objective: "", knowledge_points: [], competency_version: 1, position, mastery: { level: "unknown", revision: 0, scope: "general" } });
const edge = (source, target, kind) => ({ source_node_id: source, target_node_id: target, kind });

test("real containment branches remain grouped and prerequisite directions remain intact", () => {
  assert.ok(layout);
  const nodes = [node("root"), node("a", 1), node("b", 2), node("isolated", 3)];
  const edges = [edge("root", "a", "contains"), edge("root", "b", "contains"), edge("a", "b", "prerequisite")];
  const result = layout.layoutLearningMap(nodes, edges);
  assert.equal(result.nodes.length, 4);
  assert.equal(result.edges.length, 3);
  assert.equal(result.groups.length, 1);
  assert.deepEqual(new Set(result.groups[0].nodeIds), new Set(["root", "a", "b"]));
  assert.deepEqual(result.edges.find(e => e.kind === "prerequisite").source_node_id, "a");
  assert.ok(result.nodes.find(n => n.node.node_id === "b").x > result.nodes.find(n => n.node.node_id === "a").x);
  assert.equal(result.nodes.find(n => n.node.node_id === "isolated").isolated, true);
});

test("unconnected maps never invent edges, and stable IDs give deterministic geometry", () => {
  assert.ok(layout);
  const nodes = Array.from({ length: 40 }, (_, i) => node(`n${i}`, i));
  const first = layout.layoutLearningMap(nodes, []);
  const second = layout.layoutLearningMap([...nodes].reverse(), []);
  assert.equal(first.edges.length, 0);
  assert.equal(first.groups.length, 0);
  assert.equal(first.nodes.filter(n => n.isolated).length, 40);
  assert.deepEqual(first, second);
  for (let i = 0; i < first.nodes.length; i++) for (let j = i + 1; j < first.nodes.length; j++) {
    const a = first.nodes[i], b = first.nodes[j];
    assert.ok(a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y, `overlap ${a.node.node_id}/${b.node.node_id}`);
  }
});

test("200 nodes and 500 edges are bounded; oversized, cyclic and foreign-node inputs fail explicitly", () => {
  assert.ok(layout);
  const nodes = Array.from({ length: 200 }, (_, i) => node(`n${i}`, i));
  const edges = [];
  for (let i = 0; i < 200 && edges.length < 500; i++) for (let j = i + 1; j < Math.min(i + 4, 200) && edges.length < 500; j++) edges.push(edge(`n${i}`, `n${j}`, "prerequisite"));
  assert.equal(layout.layoutLearningMap(nodes, edges).edges.length, 500);
  assert.throws(() => layout.layoutLearningMap([...nodes, node("overflow")], []), /200/);
  assert.throws(() => layout.layoutLearningMap(nodes, [...edges, edge("n0", "n199", "contains")]), /500/);
  assert.throws(() => layout.layoutLearningMap([node("a")], [edge("a", "other", "contains")]), /节点/);
  assert.throws(() => layout.layoutLearningMap([node("a"), node("b")], [edge("a", "b", "prerequisite"), edge("b", "a", "prerequisite")]), /循环/);
});

test("containment and prerequisite DAGs are independent, matching the existing API contract", () => {
  assert.ok(layout);
  const result = layout.layoutLearningMap([node("a"), node("b")], [edge("a", "b", "contains"), edge("b", "a", "prerequisite")]);
  assert.equal(result.edges.length, 2);
  assert.equal(result.groups.length, 1);
  assert.ok(result.nodes.find(n => n.node.node_id === "a").x > result.nodes.find(n => n.node.node_id === "b").x);
});
