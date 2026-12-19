import {expect,test} from "@playwright/test";
test("Word跨文段和表格单元选区保留块身份与真实原文",async({page})=>{
  await page.goto("/tests/docx-selection-harness.html");
  const reader=page.getByLabel("Word 连续正文",{exact:true});
  await expect(reader.getByRole("heading",{name:"文档标题",exact:true})).toBeVisible();
  await expect(reader.getByRole("button",{name:"引用选文",exact:true})).toBeDisabled();
  await reader.locator("article").evaluate(article=>{
    const first=article.querySelector('[data-block-id="2"] [data-source-text]')!.firstChild!;
    const last=article.querySelector('[data-block-id="3"] td:last-child [data-source-text]')!.firstChild!;
    const range=document.createRange();range.setStart(first,0);range.setEnd(last,last.textContent!.length);
    const selection=window.getSelection()!;selection.removeAllRanges();selection.addRange(range);
    document.dispatchEvent(new Event("selectionchange"));
  });
  await reader.getByRole("button",{name:"引用选文",exact:true}).click();
  const selected=JSON.parse(await page.locator("#result").innerText());
  expect(selected.map((r:{locator:{block_id:number};quote:string})=>[r.locator.block_id,r.quote])).toEqual([
    [2,"第一段真实正文"],[3,"首格文字"],[3,"第二格文字"],
  ]);
  expect(selected.every((r:{parse_result_id:string})=>r.parse_result_id==="frozen-result")).toBeTruthy();
});
