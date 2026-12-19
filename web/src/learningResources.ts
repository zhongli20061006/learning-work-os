export interface LearningResourceTarget {
  externalUrl: string;
  embedUrl?: string;
  kind: "document" | "bilibili";
  reason?: string;
}

/** Only public, credential-free HTTP(S) URLs enter a frame or an external link. */
export function learningResourceTarget(raw: string, applicationOrigin = window.location.origin): LearningResourceTarget | undefined {
  let url: URL;
  try { url = new URL(raw); } catch { return; }
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) return;
  // A resource can never navigate into the application/control API, even on its other local port.
  const hostname = url.hostname.toLowerCase();
  const localHost = hostname === "localhost" || hostname === "[::1]" || /^127\./.test(hostname) || hostname === "0.0.0.0";
  const sameApplication = url.origin === applicationOrigin;
  if (sameApplication || localHost) return {externalUrl: url.href, kind: "document", reason: "本应用与本机控制页面不能作为学习资料内嵌。"};
  if (hostname === "www.bilibili.com" || hostname === "bilibili.com" || hostname === "player.bilibili.com") {
    const bvid = hostname === "player.bilibili.com"
      ? url.searchParams.get("bvid") : url.pathname.match(/^\/video\/(BV[a-zA-Z0-9]{10})(?:\/|$)/)?.[1];
    if (!bvid || !/^BV[a-zA-Z0-9]{10}$/.test(bvid)) {
      return {externalUrl: url.href, kind: "document", reason: "此链接不是受支持的 B 站公开视频地址，请外部打开。"};
    }
    const player = new URL("https://player.bilibili.com/player.html");
    player.searchParams.set("bvid", bvid);
    player.searchParams.set("autoplay", "0");
    const part = url.searchParams.get("p");
    const seconds = url.searchParams.get("t") ?? url.searchParams.get("start_progress");
    if (part && /^\d+$/.test(part) && Number(part) >= 1 && Number(part) <= 10000) player.searchParams.set("p", String(Number(part)));
    if (seconds && /^\d+(?:\.\d+)?$/.test(seconds) && Number(seconds) <= 864000) player.searchParams.set("t", String(Math.floor(Number(seconds))));
    return {externalUrl: url.href, embedUrl: player.href, kind: "bilibili"};
  }
  if (hostname === "b23.tv") return {externalUrl: url.href, kind: "document", reason: "短链接请在外部打开，再保存完整公开视频地址。"};
  return {externalUrl: url.href, embedUrl: url.href, kind: "document"};
}
