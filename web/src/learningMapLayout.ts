import type { GraphEdge, GraphNode } from "./domainTypes";

export interface MapNode {
  node: GraphNode;
  x: number;
  y: number;
  width: number;
  height: number;
  isolated: boolean;
}
export interface MapGroup {
  id: string;
  title: string;
  nodeIds: string[];
  x: number;
  y: number;
  width: number;
  height: number;
}
export interface MapEdge extends GraphEdge { path: string }
export interface LearningMapLayout {
  nodes: MapNode[];
  edges: MapEdge[];
  groups: MapGroup[];
  width: number;
  height: number;
}

const NODE_WIDTH = 212;
const NODE_HEIGHT = 88;
const COLUMN_STEP = 282;
const ROW_STEP = 126;
const PADDING = 32;
const compareId = (a: string, b: string) => a < b ? -1 : a > b ? 1 : 0;

/** Pure, bounded projection of immutable server relationships. No inferred edges. */
export function layoutLearningMap(inputNodes: GraphNode[], inputEdges: GraphEdge[]): LearningMapLayout {
  if (inputNodes.length > 200) throw new Error("地图超过 200 个节点，请使用列表浏览。");
  if (inputEdges.length > 500) throw new Error("地图超过 500 条关系，请使用列表浏览。");
  const nodes = [...inputNodes].sort((a, b) => (a.position - b.position) || compareId(a.node_id, b.node_id));
  const byId = new Map(nodes.map(node => [node.node_id, node]));
  if (byId.size !== nodes.length) throw new Error("地图存在重复节点，无法呈现关系。");
  const edges = [...inputEdges].sort((a, b) => compareId(`${a.source_node_id}/${a.target_node_id}/${a.kind}`, `${b.source_node_id}/${b.target_node_id}/${b.kind}`));
  const related = new Set<string>();
  const parents = new Map(nodes.map(node => [node.node_id, node.node_id]));
  const root = (id: string): string => {
    let current = id;
    while (parents.get(current) !== current) current = parents.get(current)!;
    return current;
  };
  for (const edge of edges) {
    if (!byId.has(edge.source_node_id) || !byId.has(edge.target_node_id)) throw new Error("地图关系引用了当前版本以外的节点。");
    if (edge.kind !== "contains" && edge.kind !== "prerequisite") throw new Error("地图包含未知关系类型。");
    related.add(edge.source_node_id); related.add(edge.target_node_id);
    if (edge.kind === "contains") parents.set(root(edge.target_node_id), root(edge.source_node_id));
  }
  // These are separate DAGs in the existing API. A containment direction may
  // legitimately oppose a prerequisite, so their union is not a validation rule.
  const kindRanks = (kind: GraphEdge["kind"]) => {
    const incoming = new Map(nodes.map(node => [node.node_id, 0]));
    const outgoing = new Map(nodes.map(node => [node.node_id, [] as string[]]));
    for (const edge of edges.filter(edge => edge.kind === kind)) {
      incoming.set(edge.target_node_id, incoming.get(edge.target_node_id)! + 1);
      outgoing.get(edge.source_node_id)!.push(edge.target_node_id);
    }
    const ranks = new Map(nodes.map(node => [node.node_id, 0]));
    const queue = nodes.filter(node => incoming.get(node.node_id) === 0).map(node => node.node_id);
    for (let i = 0; i < queue.length; i++) {
      const id = queue[i];
      for (const next of outgoing.get(id)!) {
        ranks.set(next, Math.max(ranks.get(next)!, ranks.get(id)! + 1));
        incoming.set(next, incoming.get(next)! - 1);
        if (incoming.get(next) === 0) queue.push(next);
      }
    }
    if (queue.length !== nodes.length) throw new Error("地图关系存在循环，无法进行有向布局。");
    return ranks;
  };
  const containsRanks = kindRanks("contains");
  const prerequisiteRanks = kindRanks("prerequisite");
  const ranks = edges.some(edge => edge.kind === "prerequisite") ? prerequisiteRanks : containsRanks;
  const components = new Map<string, GraphNode[]>();
  for (const node of nodes) {
    const key = root(node.node_id);
    components.set(key, [...(components.get(key) || []), node]);
  }
  const blocks = [...components.values()].filter(items => items.length > 1);
  const ungrouped = [...components.values()].filter(items => items.length === 1).flat();
  if (ungrouped.length) blocks.push(ungrouped);
  const positioned: MapNode[] = [];
  const groups: MapGroup[] = [];
  let cursorY = PADDING;
  let width = 420;
  for (const block of blocks) {
    const isGroup = block.length > 1 && root(block[0].node_id) === root(block[1].node_id);
    const minimumRank = Math.min(...block.map(node => ranks.get(node.node_id)!));
    const hasLevels = block.some(node => ranks.get(node.node_id)! !== minimumRank);
    const rows = new Map<number, number>();
    let blockWidth = 0, blockHeight = 0;
    for (let i = 0; i < block.length; i++) {
      const node = block[i];
      const column = hasLevels ? ranks.get(node.node_id)! - minimumRank : i % 4;
      const row = hasLevels ? (rows.get(column) || 0) : Math.floor(i / 4);
      rows.set(column, row + 1);
      const x = PADDING * 2 + column * COLUMN_STEP;
      const y = cursorY + (isGroup ? 48 : 16) + row * ROW_STEP;
      positioned.push({ node, x, y, width: NODE_WIDTH, height: NODE_HEIGHT, isolated: !related.has(node.node_id) });
      blockWidth = Math.max(blockWidth, x + NODE_WIDTH);
      blockHeight = Math.max(blockHeight, y + NODE_HEIGHT - cursorY);
    }
    if (isGroup) {
      const contained = new Set(edges.filter(edge => edge.kind === "contains").map(edge => edge.target_node_id));
      const headings = block.filter(node => !contained.has(node.node_id));
      groups.push({ id: root(block[0].node_id), title: headings.map(node => node.title).join(" / ") || "包含分组", nodeIds: block.map(node => node.node_id), x: PADDING, y: cursorY, width: blockWidth, height: blockHeight + 24 });
    }
    width = Math.max(width, blockWidth + PADDING * 2);
    cursorY += blockHeight + 56;
  }
  const positions = new Map(positioned.map(node => [node.node.node_id, node]));
  const renderedEdges = edges.map(edge => {
    const source = positions.get(edge.source_node_id)!, target = positions.get(edge.target_node_id)!;
    const forward = target.x > source.x;
    const sx = source.x + source.width, sy = source.y + source.height / 2;
    const tx = forward ? target.x : target.x + target.width / 2;
    const ty = forward ? target.y + target.height / 2 : target.y;
    const bend = forward ? Math.max(30, (tx - sx) / 2) : 42;
    return { ...edge, path: forward ? `M ${sx} ${sy} C ${sx + bend} ${sy}, ${tx - bend} ${ty}, ${tx} ${ty}` : `M ${sx} ${sy} C ${sx + bend} ${sy}, ${tx} ${ty - bend}, ${tx} ${ty}` };
  });
  return { nodes: positioned, edges: renderedEdges, groups, width, height: Math.max(240, cursorY) };
}
