import { expect, test } from "@playwright/test";
import { controlledApi, openApp } from "./helpers";

test("F3 Project and Space expose preview-confirm lifecycle without physical DELETE", async ({ page }) => {
  const api = await controlledApi();
  try {
    const project = await (await api.post('/api/v1/projects', { data: { title: 'F3 管理项目', goal: 'Lifecycle fixture' } })).json();
    const deletes: string[] = [];
    page.on('request', request => { if (request.method() === 'DELETE') deletes.push(request.url()); });
    await openApp(page);
    await page.getByRole('button', { name: '项目', exact: true }).click();
    const card = page.getByRole('main').locator('.panel').filter({ has: page.getByRole('heading', { name: 'F3 管理项目', exact: true }) });
    await card.getByRole('button', { name: '管理项目', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: '管理项目' });
    await dialog.getByLabel('名称').fill('F3 已重命名项目');
    await dialog.getByRole('button', { name: '保存名称', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'F3 已重命名项目', exact: true })).toBeVisible();
    await dialog.getByRole('button', { name: '归档', exact: true }).click();
    await expect(dialog.getByText('影响范围', { exact: true })).toBeVisible();
    await dialog.getByRole('button', { name: '确认归档', exact: true }).click();
    await expect(dialog.getByText('已归档', { exact: true })).toBeVisible();
    await dialog.getByRole('button', { name: '标记删除', exact: true }).click();
    await dialog.getByLabel('我已了解影响并确认').check();
    await dialog.getByRole('button', { name: '确认标记删除', exact: true }).click();
    await expect(dialog.getByText('已标记删除', { exact: true })).toBeVisible();
    const saved = await (await api.get(`/api/v1/projects/${project.id}`)).json();
    expect(saved.lifecycle_state).toBe('deleted_pending');
    expect(deletes).toEqual([]);
  } finally { await api.dispose(); }
});

test("F3 history manages Session archive, restore and body hiding while preserving drafts", async ({ page }) => {
  const api = await controlledApi();
  try {
    const project = await (await api.post('/api/v1/projects', { data: { title: 'F3 会话项目' } })).json();
    const spaces = await (await api.get(`/api/v1/projects/${project.id}/spaces`)).json();
    const created = await (await api.post(`/api/v1/spaces/${spaces[0].id}/sessions`, { data: { title: 'F3 待管理会话' } })).json();
    const theme = created.session;
    await api.put(`/api/v1/sessions/${theme.id}/drafts/message_composer/default`, { data: { content: 'F3 必须保留的草稿', expected_revision: 0 } });
    await openApp(page);
    await page.getByRole('button', { name: '设置与用量', exact: true }).click();
    await page.getByLabel('搜索标题、目标或来源').fill('F3 待管理会话');
    await page.getByRole('button', { name: '搜索', exact: true }).click();
    await page.getByRole('button', { name: /F3 待管理会话/ }).click();
    await page.getByRole('button', { name: '管理会话', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: '管理会话' });
    await dialog.getByLabel('名称').fill('F3 可恢复会话');
    await dialog.getByRole('button', { name: '保存名称', exact: true }).click();
    await dialog.getByRole('button', { name: '归档', exact: true }).click();
    await dialog.getByRole('button', { name: '确认归档', exact: true }).click();
    await expect(dialog.getByText('已归档', { exact: true })).toBeVisible();
    let detail = await (await api.get(`/api/v1/sessions/${theme.id}`)).json();
    expect(detail.session.status).toBe('paused');
    await dialog.getByRole('button', { name: '恢复', exact: true }).click();
    await dialog.getByRole('button', { name: '确认恢复', exact: true }).click();
    detail = await (await api.get(`/api/v1/sessions/${theme.id}`)).json();
    expect(detail.session.status).toBe('paused');
    expect(detail.drafts[0].content).toBe('F3 必须保留的草稿');
    await dialog.getByRole('button', { name: '归档', exact: true }).click();
    await dialog.getByRole('button', { name: '确认归档', exact: true }).click();
    await dialog.getByRole('button', { name: '删除', exact: true }).click();
    await dialog.getByLabel('我已了解影响并确认').check();
    await dialog.getByRole('button', { name: '确认删除', exact: true }).click();
    await expect(dialog.getByText('正文已隐藏', { exact: true })).toBeVisible();
    expect((await api.get(`/api/v1/sessions/${theme.id}`)).status()).toBe(410);
  } finally { await api.dispose(); }
});

test("F3 Space supports naming and recoverable archive; Project preview blocks active Sessions", async ({ page }) => {
  const api = await controlledApi();
  try {
    const project = await (await api.post('/api/v1/projects', { data: { title: 'F3 空间管理项目' } })).json();
    const space = await (await api.post(`/api/v1/projects/${project.id}/spaces`, { data: { name: 'F3 管理空间', preset: 'custom', capabilities: [] } })).json();
    await openApp(page);
    await page.getByRole('button', { name: '项目', exact: true }).click();
    await page.getByRole('main').locator('.panel').filter({has: page.getByRole('heading', {name: 'F3 空间管理项目', exact: true})})
      .getByRole('button', {name: '查看结构', exact: true}).click();
    await page.getByRole('main').locator('.space-card').filter({has: page.getByRole('heading', {name: 'F3 管理空间', exact: true})})
      .getByRole('button', {name: '管理 Space', exact: true}).click();
    const dialog = page.getByRole('dialog', {name: '管理Space'});
    await dialog.getByLabel('名称').fill('F3 命名后的空间');
    await dialog.getByRole('button', {name: '保存名称', exact: true}).click();
    await dialog.getByRole('button', {name: '归档', exact: true}).click();
    await dialog.getByRole('button', {name: '确认归档', exact: true}).click();
    await expect(dialog.getByText('已归档', {exact: true})).toBeVisible();
    await dialog.getByRole('button', {name: '恢复', exact: true}).click();
    await dialog.getByRole('button', {name: '确认恢复', exact: true}).click();
    await expect(dialog.getByText('可用', {exact: true})).toBeVisible();
    await dialog.getByRole('button', {name: '关闭', exact: true}).click();
    expect((await (await api.get(`/api/v1/spaces/${space.id}`)).json()).name).toBe('F3 命名后的空间');
    expect((await api.post(`/api/v1/spaces/${space.id}/sessions`, {data: {title: 'F3 活动会话保护'}})).status()).toBe(201);
    await page.getByRole('main').getByRole('button', {name: '管理项目', exact: true}).first().click();
    const projectDialog = page.getByRole('dialog', {name: '管理项目'});
    await projectDialog.getByRole('button', {name: '归档', exact: true}).click();
    await expect(projectDialog.getByRole('button', {name: '确认归档', exact: true})).toBeDisabled();
    await expect(projectDialog.getByRole('alert')).toContainText('Session is still active');
  } finally { await api.dispose(); }
});
