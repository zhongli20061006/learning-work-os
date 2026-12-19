import {expect,test,type APIRequestContext} from "@playwright/test";
import {controlledApi} from "./helpers";
async function fixture(api: APIRequestContext) {
  const project = await (await api.post("/api/v1/projects", {data: {
    title: `B1-C 几何 ${Date.now()}`, goal: "验证默认工作台、辅助层与窄屏",
  }})).json();
  const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json() as {
    id: string; capabilities: string[];
  }[];
  const space = spaces.find(item => item.capabilities.includes("learning"))!;
  const graph = (await (await api.get(`/api/v1/spaces/${space.id}/graph`)).json()).graph as {id: string};
  const version = await (await api.post(`/api/v1/graphs/${graph.id}/versions`, {data: {
    nodes: [{client_key: "n", title: "布局与草稿", objective: "验证三组布局", knowledge_points: ["几何"]}], edges: [],
  }})).json() as {id: string; nodes: Array<{node_id: string; node_revision_id: string; title: string}>};
  expect((await api.post(`/api/v1/graph-versions/${version.id}/decision`, {data: {
    decision: "confirm", expected_active_version_id: null,
  }})).ok()).toBeTruthy();
  const node = version.nodes[0];
  const session = (await (await api.post(`/api/v1/spaces/${space.id}/sessions`, {data: {
    title: "布局节点讨论", focus: {
      kind: "node", graph_version_id: version.id, node_id: node.node_id,
      node_revision_id: node.node_revision_id,
    },
  }})).json()).session as {id: string};
  const url = `/?${new URLSearchParams({view: "learning", project: project.id, space: space.id,
    tab: "map", version: version.id, node: node.node_id, session: session.id})}#access=${encodeURIComponent(process.env.PLAYWRIGHT_CONTROL_CAPABILITY!)}`;
  return {project, version, node, session, url};
}

function textPdf(...pages: string[]): Buffer {
  const escape = (value: string) => value.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)");
  const bodies = new Map<number, Buffer>();
  bodies.set(1, Buffer.from("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"));
  bodies.set(3, Buffer.from("3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"));
  const kids: string[] = [];
  let next = 4;
  for (const text of pages) {
    const pageId = next;
    const contentId = next + 1;
    next += 2;
    kids.push(`${pageId} 0 R`);
    const stream = Buffer.from(`BT /F1 18 Tf 72 720 Td (${escape(text)}) Tj ET`, "latin1");
    bodies.set(pageId, Buffer.from(
      `${pageId} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] ` +
      `/Resources << /Font << /F1 3 0 R >> >> /Contents ${contentId} 0 R >>\nendobj\n`));
    bodies.set(contentId, Buffer.concat([
      Buffer.from(`${contentId} 0 obj\n<< /Length ${stream.length} >>\nstream\n`), stream,
      Buffer.from("\nendstream\nendobj\n"),
    ]));
  }
  bodies.set(2, Buffer.from(`2 0 obj\n<< /Type /Pages /Kids [${kids.join(" ")}] /Count ${kids.length} >>\nendobj\n`));
  const chunks: Buffer[] = [Buffer.from("%PDF-1.4\n")];
  const offsets = new Map<number, number>();
  let size = chunks[0].length;
  for (const id of [...bodies.keys()].sort((left, right) => left - right)) {
    offsets.set(id, size);
    const body = bodies.get(id)!;
    chunks.push(body);
    size += body.length;
  }
  const total = Math.max(...bodies.keys()) + 1;
  let xref = `xref\n0 ${total}\n0000000000 65535 f \n`;
  for (let id = 1; id < total; id += 1) xref += `${String(offsets.get(id) ?? 0).padStart(10, "0")} 00000 n \n`;
  chunks.push(Buffer.from(`${xref}trailer\n<< /Size ${total} /Root 1 0 R >>\nstartxref\n${size}\n%%EOF\n`));
  return Buffer.concat(chunks);
}


test("节点阅读整改：真实PDF填充、适宽、专注恢复且空练习不分栏", async ({page}) => {
  const api=await controlledApi(); const f=await fixture(api);
  // The target space belongs to the confirmed node, not the project ID.
  const params=new URL(f.url,"http://localhost").searchParams; const space=params.get("space")!;
  const response=await api.post(`/api/v1/spaces/${space}/materials/uploads`, {multipart:{
    kind:"file",request_id:crypto.randomUUID(),name:"layout.pdf",paths:JSON.stringify(["layout.pdf"]),
    files:{name:"layout.pdf",mimeType:"application/pdf",buffer:textPdf("First page", "Second page")},
  }}); expect(response.ok()).toBeTruthy();
  await api.put(`/api/v1/sessions/${f.session.id}/drafts/message_composer/default`, {data:{content:"保留原Tutor问题",expected_revision:0}});
  await page.setViewportSize({width:1440,height:900}); await page.goto(f.url);
  const workspace=page.getByRole("region",{name:"节点学习工作台",exact:true}); await expect(workspace).toBeVisible();
  const reader=workspace.locator(".pdf-reader"); await expect(reader).toBeVisible();
  await expect(reader.locator("canvas")).toHaveAttribute("height",/^[1-9][0-9]+$/);
  await expect(workspace.locator(".learning-workspace-practice")).toBeHidden();
  const before=await (await api.get(`/api/v1/sessions/${f.session.id}/drafts/message_composer/default`)).json();
  const writes:string[]=[]; page.on("request",req=>{if(req.url().includes("/api/v1/")&&!['GET','HEAD','OPTIONS'].includes(req.method()))writes.push(req.method());});
  const assertFit=async()=>{await expect.poll(async()=>reader.locator(".pdf-reader-page").evaluate(el=>{
    const canvas=el.querySelector('canvas')!;return canvas.getBoundingClientRect().width-el.clientWidth;
  })).toBeLessThanOrEqual(2);};
  await assertFit();
  expect((await reader.locator(".pdf-reader-page").boundingBox())!.height).toBeGreaterThan(400);
  await reader.getByRole("button",{name:"下一页",exact:true}).click(); await expect(reader.getByText(/第 2 \/ 2 页/)).toBeVisible();
  await workspace.getByRole("button",{name:"专注阅读",exact:true}).click();
  await expect(workspace.locator(".learning-workspace-ai")).toBeHidden(); await assertFit();
  await workspace.getByRole("button",{name:"退出专注阅读",exact:true}).click();
  await expect(workspace.locator(".learning-workspace-ai")).toBeVisible();
  await expect(reader.getByText(/第 2 \/ 2 页/)).toBeVisible();
  await workspace.getByText("布局",{exact:true}).click();
  await workspace.getByRole("button",{name:"仅看学习区域",exact:true}).click();
  await workspace.getByRole("button",{name:"布局",exact:true}).click();
  await workspace.getByRole("button",{name:"恢复默认",exact:true}).click();
  await expect(workspace.locator(".learning-workspace-ai")).toBeVisible(); await assertFit();
  await expect(page.getByLabel("给当前导师留言",{exact:true})).toHaveValue("保留原Tutor问题");
  await page.setViewportSize({width:390,height:844}); await assertFit();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
  expect(writes).toEqual([]);
  const after=await (await api.get(`/api/v1/sessions/${f.session.id}/drafts/message_composer/default`)).json();
  expect(after).toEqual(before);
  await api.dispose();
});
