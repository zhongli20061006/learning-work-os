import {expect, test} from "@playwright/test";
import {openApp} from "./helpers";

test("默认暖纸基底与兼容色一致", async ({page}) => {
  await openApp(page);
  await expect(page.locator(":root")).toHaveCSS("background-color", "rgb(250, 249, 246)");
  const tokens = await page.evaluate(() => {
    const css = getComputedStyle(document.documentElement);
    return ["--green", "--panel", "--ink", "--surface-2"].map(key => css.getPropertyValue(key).trim().toUpperCase());
  });
  expect(tokens).toEqual(["#16614F", "#FFFFFF", "#1F201E", "#F2F1EC"]);
});
