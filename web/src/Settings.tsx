import { useEffect, useState } from "react";
import { api } from "./api";
import { ThemePicker } from "./ThemePicker";
import { HistoryCenter } from "./HistoryCenter";
import type { PageRoute } from "./navigation";
import type { RuntimeStatus, Settings, Usage } from "./types";
import {
  Empty,
  Field,
  PageIntro,
  Panel,
  formatResult,
  humanError,
  time,
} from "./ui";
import type { Action } from "./ui";

export function SettingsView({
  action,
  busy,
  onNavigate,
  onOpenRun,
  onFormSettled,
}: {
  action: Action;
  busy: boolean;
  onNavigate: (route: PageRoute) => void;
  onOpenRun: (runId: string) => void;
  onFormSettled?: () => void;
}) {
  const [activeSection, setActiveSection] = useState<"history" | "model" | "execution" | "preferences">("history");
  const [settings, setSettings] = useState<Settings>();
  const [usage, setUsage] = useState<Usage>();
  const [runtime, setRuntime] = useState<RuntimeStatus>();
  const [apiKey, setApiKey] = useState("");
  const [settingsError, setSettingsError] = useState("");
  const [usageError, setUsageError] = useState("");
  const [runtimeError, setRuntimeError] = useState("");
  const [settingsLoading, setSettingsLoading] = useState(true);
  const [usageLoading, setUsageLoading] = useState(true);
  const [runtimeLoading, setRuntimeLoading] = useState(true);
  const loadSettings = async () => {
    setSettingsLoading(true);
    setSettingsError("");
    try { setSettings(await api.settings()); }
    catch (failure) { setSettingsError(humanError(failure)); }
    finally { setSettingsLoading(false); }
  };
  const loadUsage = async () => {
    setUsageLoading(true);
    setUsageError("");
    try { setUsage(await api.usage()); }
    catch (failure) { setUsageError(humanError(failure)); }
    finally { setUsageLoading(false); }
  };
  const loadRuntime = async () => {
    setRuntimeLoading(true);
    setRuntimeError("");
    try { setRuntime(await api.runtime()); }
    catch (failure) { setRuntimeError(humanError(failure)); }
    finally { setRuntimeLoading(false); }
  };
  const load = () => { void loadSettings(); void loadUsage(); void loadRuntime(); };
  useEffect(() => {
    load();
  }, []);
  const configured =
    settings?.api_key_configured ||
    settings?.api_key_set ||
    settings?.has_api_key;
  return (
    <>
      <PageIntro
        eyebrow="SETTINGS / 设置与用量"
        title="设置与用量"
        actions={
          <button disabled={settingsLoading || usageLoading || runtimeLoading} onClick={load}>
            刷新当前状态
          </button>
        }
      >
        查看历史和用量，管理模型、执行环境与界面偏好。
      </PageIntro>
      <nav className="settings-tabs" role="tablist" aria-label="设置分类">
        {([
          ["history", "历史与运行记录"],
          ["model", "模型与 API"],
          ["execution", "执行环境"],
          ["preferences", "通用偏好"],
        ] as const).map(([section, label]) => (
          <button key={section} type="button" role="tab" aria-selected={activeSection === section}
            className={activeSection === section ? "active" : ""}
            onClick={() => setActiveSection(section)}>
            {label}
          </button>
        ))}
      </nav>
      <div className="settings-section" role="tabpanel">
      {activeSection === "history" && <HistoryCenter onNavigate={onNavigate} onOpenRun={onOpenRun} />}
      {activeSection === "model" && (
        <>
        {settingsError && <p className="error-text" role="alert">{settingsError}</p>}
        {settingsLoading && !settings ? (
        <div className="loading" role="status">
          正在读取设置…
        </div>
      ) : settings ? (
        <div className="settings-layout">
          <Panel title="DeepSeek · 自带 API Key">
            <p className="muted">
              ChatGPT 订阅不包含 DeepSeek API 额度。填入你自己的密钥后再启动 AI
              功能。
            </p>
            <form
              onSubmit={async (event) => {
                event.preventDefault();
                const data: Partial<Settings> & { api_key?: string } = {
                  model: settings.model,
                  daily_token_limit: settings.daily_token_limit,
                  run_token_limit: settings.run_token_limit,
                  max_output_tokens: settings.max_output_tokens,
                  daily_page_image_token_limit: settings.daily_page_image_token_limit,
                  daily_page_image_call_limit: settings.daily_page_image_call_limit,
                  input_price: settings.input_price,
                  cached_price: settings.cached_price,
                  output_price: settings.output_price,
                  price_date: settings.price_date || null,
                };
                if (apiKey.trim()) data.api_key = apiKey.trim();
                const result = await action(
                  () => api.saveSettings(data),
                  "设置已保存",
                );
                if (result) {
                  setSettings(result);
                  setApiKey("");
                  onFormSettled?.();
                  void loadUsage();
                }
              }}
            >
              <Field
                label="DeepSeek API Key"
                hint={
                  configured
                    ? "已配置；留空保留已有密钥。密钥不会在此页面显示。"
                    : "尚未配置密钥；手动编辑路线与方案仍可使用。"
                }
              >
                <input
                  type="password"
                  autoComplete="new-password"
                  value={apiKey}
                  onChange={(event) => setApiKey(event.target.value)}
                  placeholder={configured ? "留空保留已有密钥" : "输入 API Key"}
                />
              </Field>
              <Field
                label="模型名称"
                hint={
                  settings.vision_supported === false
                    ? "填写 DeepSeek 模型标识；当前模型未核实支持页面图片输入（支持视觉模型如 deepseek-flash）。"
                    : "填写 DeepSeek 当前支持的模型标识（deepseek-flash 已核实支持页面图片输入）。"
                }
              >
                <input
                  required
                  value={settings.model}
                  onChange={(event) =>
                    setSettings({ ...settings, model: event.target.value })
                  }
                />
              </Field>
              <div className="form-grid">
                {(
                  [
                    "daily_token_limit",
                    "run_token_limit",
                    "max_output_tokens",
                    "daily_page_image_token_limit",
                    "daily_page_image_call_limit",
                  ] as const
                ).map((key) => (
                  <Field
                    key={key}
                    label={
                      {
                        daily_token_limit: "每日 Token 上限",
                        run_token_limit: "单次 Token 上限",
                        max_output_tokens: "最大输出 Token",
                        daily_page_image_token_limit: "每日页面图片 Token 上限",
                        daily_page_image_call_limit: "每日页面图片次数上限",
                      }[key]
                    }
                  >
                    <input
                      type="number"
                      required
                      min={1}
                      step={1}
                      max={
                        key === "max_output_tokens"
                          ? 32768
                          : key === "daily_page_image_call_limit"
                            ? 10000
                            : key === "run_token_limit"
                              ? 100000000
                              : 1000000000
                      }
                      value={
                        settings[key] ??
                        (key === "daily_page_image_token_limit"
                          ? 1000000
                          : key === "daily_page_image_call_limit"
                            ? 300
                            : 0)
                      }
                      onChange={(event) =>
                        setSettings({
                          ...settings,
                          [key]: Number(event.target.value),
                        })
                      }
                    />
                  </Field>
                ))}
              </div>
              <h3 className="subheading">记录价格</h3>
              <p className="fine-print">
                每百万 Token
                单价；请使用与账单一致的货币单位。未填写的费用显示未知，价格不会自动推断。
              </p>
              <div className="form-grid">
                {(["input_price", "cached_price", "output_price"] as const).map(
                  (key) => (
                    <Field
                      key={key}
                      label={
                        {
                          input_price: "输入单价（未缓存）",
                          cached_price: "缓存输入单价",
                          output_price: "输出单价",
                        }[key]
                      }
                    >
                      <input
                        type="number"
                        min={0}
                        step="any"
                        value={settings[key] ?? ""}
                        onChange={(event) =>
                          setSettings({
                            ...settings,
                            [key]:
                              event.target.value === ""
                                ? null
                                : Number(event.target.value),
                          })
                        }
                        placeholder="未知"
                      />
                    </Field>
                  ),
                )}
                <Field label="价格生效日期">
                  <input
                    type="date"
                    value={settings.price_date || ""}
                    onChange={(event) =>
                      setSettings({
                        ...settings,
                        price_date: event.target.value || null,
                      })
                    }
                  />
                </Field>
              </div>
              {settings.max_output_tokens > settings.run_token_limit && (
                <p className="error-text">最大输出不能超过单次 Token 上限。</p>
              )}
              <div className="row-actions">
                <button
                  className="primary"
                  disabled={
                    busy ||
                    settings.max_output_tokens > settings.run_token_limit
                  }
                >
                  保存设置
                </button>
                {configured && settings.api_key_source !== "environment" && (
                  <button
                    className="quiet danger"
                    type="button"
                    disabled={busy}
                    onClick={async () => {
                      if (
                        !window.confirm(
                          "移除已保存的 DeepSeek API Key？AI 功能将暂停，项目记录保留。",
                        )
                      )
                        return;
                      const result = await action(
                        () => api.saveSettings({ api_key: "" }),
                        "API Key 已移除",
                      );
                      if (result) {
                        setSettings(result);
                        setApiKey("");
                        onFormSettled?.();
                      }
                    }}
                  >
                    移除已保存密钥
                  </button>
                )}
              </div>
              {settings.api_key_source === "environment" && (
                <p className="fine-print">
                  当前密钥来自服务环境变量；本页面保存的密钥不会替换环境配置。
                </p>
              )}
            </form>
          </Panel>
          <div className="stack">
            {usage && (
              <Panel title="今日预算">
                <span className="eyebrow">
                  {String(usage.budget.day || "Asia/Shanghai")}
                </span>
                <div className="budget-values">
                  <div>
                    <strong>
                      {Number(usage.budget.used_tokens || 0).toLocaleString()}
                    </strong>
                    <span>已使用 Token</span>
                  </div>
                  <div>
                    <strong>
                      {Number(
                        usage.budget.reserved_tokens || 0,
                      ).toLocaleString()}
                    </strong>
                    <span>预留 Token</span>
                  </div>
                </div>
                <p className="fine-print">
                  每日上限 {settings.daily_token_limit.toLocaleString()}
                  。尚未结算的调用保留预算；未知用量不会被当作零费用。
                </p>
              </Panel>
            )}
            {usage?.page_image_budget && (
              <Panel title="今日页面图片独立预算">
                <span className="eyebrow">
                  {String(usage.page_image_budget.day || "Asia/Shanghai")}
                </span>
                <div className="budget-values">
                  <div>
                    <strong>
                      {usage.page_image_budget.used_calls} / {usage.page_image_budget.call_limit}
                    </strong>
                    <span>已用次数（预留 {usage.page_image_budget.reserved_calls}）</span>
                  </div>
                  <div>
                    <strong>
                      {usage.page_image_budget.used_tokens.toLocaleString()}
                    </strong>
                    <span>已用图片 Token（预留 {usage.page_image_budget.reserved_tokens.toLocaleString()}）</span>
                  </div>
                </div>
                <p className="fine-print">
                  页面图片独立上限 {usage.page_image_budget.token_limit.toLocaleString()} tokens /{" "}
                  {usage.page_image_budget.call_limit} 次，不挤占普通文字对话额度。
                </p>
              </Panel>
            )}
          </div>
        </div>
      ) : (
        <Empty
          title="设置暂时无法读取"
          action={<button onClick={() => void loadSettings()}>重新读取</button>}
        >
          请确认本机服务已经启动。
        </Empty>
      )}
      {usageError && <p className="error-text" role="alert">用量读取失败：{usageError}</p>}
      {usageLoading && !usage && <div className="loading" role="status">正在读取用量…</div>}
      {usage && (
        <Panel title="调用用量与成本">
          <div className="usage-totals">
            {[
              { key: "input_tokens", label: "累计输入" },
              { key: "cached_tokens", label: "缓存输入" },
              { key: "output_tokens", label: "累计输出" },
              { key: "cost", label: "累计费用" },
            ].map((item) => (
              <div key={item.key}>
                <span>{item.label}</span>
                <strong>
                  {usage.totals[item.key] === null ||
                  usage.totals[item.key] === undefined
                    ? "未知"
                    : Number(usage.totals[item.key]).toLocaleString("zh-CN", {
                        maximumFractionDigits: 6,
                      })}
                </strong>
              </div>
            ))}
          </div>
          {usage.records.length ? (
            <div className="table-scroll" role="region" aria-label="模型用量明细" tabIndex={0}>
              <table>
                <caption className="sr-only">实际模型调用记录</caption>
                <thead>
                  <tr>
                    <th>时间 / 模型</th>
                    <th>用途</th>
                    <th>状态</th>
                    <th>输入</th>
                    <th>输出</th>
                    <th>费用</th>
                    <th>价格日期</th>
                  </tr>
                </thead>
                <tbody>
                  {usage.records.map((record) => (
                    <tr key={record.id}>
                      <td>
                        {time(record.created_at)}
                        <small>{record.model}</small>
                      </td>
                      <td>{record.purpose}</td>
                      <td>{record.status}</td>
                      <td>
                        {record.input_tokens.toLocaleString()}
                        <small>
                          缓存 {record.cached_tokens.toLocaleString()}
                        </small>
                      </td>
                      <td>{record.output_tokens.toLocaleString()}</td>
                      <td>
                        {record.cost === null
                          ? "未知"
                          : record.cost.toLocaleString("zh-CN", {
                              maximumFractionDigits: 6,
                            })}
                      </td>
                      <td>{record.price_date || "未设置"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">
              还没有模型调用记录。这里不会展示估造的费用。
            </p>
          )}
        </Panel>
      )}
        </>
      )}
      {activeSection === "execution" && (
        <>
          {runtimeError && <p className="error-text" role="alert">{runtimeError}</p>}
          {runtimeLoading && !runtime ? (
            <div className="loading" role="status">正在读取执行环境…</div>
          ) : runtime ? (
            <Panel title="本机执行环境">
              <p className="muted">Python 练习和 Work 执行使用现有 Codex 原生沙箱；检测通过后才允许执行。</p>
              <RuntimeSummary runtime={runtime} />
              <details>
                <summary>查看环境详情</summary>
                <pre>{formatResult(runtime)}</pre>
              </details>
              <button disabled={busy} onClick={async () => {
                const result = await action(() => api.probe(), "环境检测已完成");
                if (result) setRuntime(result);
              }}>检测 Codex 与原生沙箱</button>
            </Panel>
          ) : (
            <Empty title="执行环境暂时无法读取" action={<button onClick={() => void loadRuntime()}>重新读取</button>}>
              请确认本机服务已经启动。历史记录与模型设置仍可独立使用。
            </Empty>
          )}
        </>
      )}
      {activeSection === "preferences" && (
        <Panel title="通用偏好">
          <h3>外观主题</h3>
          <p>选择后立即生效，偏好保存在当前浏览器。</p>
          <ThemePicker />
        </Panel>
      )}
      </div>
    </>
  );
}
function RuntimeSummary({ runtime }: { runtime: RuntimeStatus }) {
  const verified =
    runtime.sandbox_ready === true ||
    runtime.execution_enabled === true ||
    runtime.ready === true;
  const networkVerified =
    runtime.network_execution_enabled === true ||
    runtime.network_ready === true;
  const reason =
    typeof runtime.error === "string"
      ? runtime.error
      : typeof runtime.reason === "string"
        ? runtime.reason
        : runtime.probe &&
            typeof runtime.probe === "object" &&
            "error" in runtime.probe
          ? String(runtime.probe.error || "")
          : "";
  return (
    <div className={`runtime-summary ${verified ? "verified" : ""}`}>
      <strong>{verified ? "原生沙箱检测已通过" : "执行环境尚未验证"}</strong>
      {verified && (
        <p>
          普通练习可运行；
          {networkVerified ? "联网任务可运行。" : "联网任务尚未通过检测。"}
        </p>
      )}
      <p>{reason || "查看环境详情，了解 Codex 可用性和沙箱检测结果。"}</p>
    </div>
  );
}
