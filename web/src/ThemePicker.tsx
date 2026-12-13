import {applyTheme, themes, useTheme, type Theme} from "./uiPreferences";
import "./themePicker.css";

const labels: Record<Theme, string> = {paper: "书卷暖纸", "tech-light": "轻科技蓝", "tech-dark": "深色极客"};

export function ThemePicker({compact = false}: {compact?: boolean}) {
  const current = useTheme();
  return <div role="group" aria-label={compact ? "快捷切换主题" : "外观主题"}
    className={compact ? "theme-picker compact" : "theme-picker"}>
    {themes.map(theme => <button key={theme} type="button" title={labels[theme]} aria-label={labels[theme]}
      onPointerDown={event => {
        // A pointer click normally clears a native PDF selection before the theme changes.
        if (window.getSelection()?.anchorNode?.parentElement?.closest(".pdf-reader .textLayer")) {
          event.preventDefault();
          event.currentTarget.focus({preventScroll: true});
        }
      }}
      aria-pressed={current === theme} onClick={() => applyTheme(theme)}>
      <span className="theme-sample" data-sample={theme} aria-hidden="true">
        <span><i/><i/></span>
      </span>
      {!compact && <span>{labels[theme]}{current === theme && <small>当前</small>}</span>}
    </button>)}
  </div>;
}
