import {useCallback} from "react";

// A wrapping heading can move the target without resizing it.
export function useAvailableHeight() {
  return useCallback((element: HTMLElement | null) => {
    if (!element) return;
    let frame = 0;
    const viewport = window.visualViewport;
    const measure = () => {
      frame = 0;
      const bottom = (viewport?.height ?? innerHeight) + (viewport?.offsetTop ?? 0);
      const height = Math.max(0, Math.floor(bottom - element.getBoundingClientRect().top - 8)) + "px";
      if (element.style.getPropertyValue("--available-height") !== height)
        element.style.setProperty("--available-height", height);
    };
    const schedule = () => { if (!frame) frame = requestAnimationFrame(measure); };
    const resize = new ResizeObserver(schedule);
    const observeRows = () => {
      resize.disconnect();
      for (let row: Element | null = element; row && row !== document.body; row = row.parentElement) {
        if (row.parentElement) resize.observe(row.parentElement);
        for (let prev = row.previousElementSibling; prev; prev = prev.previousElementSibling) resize.observe(prev);
      }
    };
    const changes = new MutationObserver(() => {observeRows(); schedule();});
    for (let parent = element.parentElement; parent && parent !== document.body; parent = parent.parentElement)
      changes.observe(parent, {childList: true});
    measure();
    observeRows();
    window.addEventListener("resize", schedule);
    viewport?.addEventListener("resize", schedule);
    return () => {
      resize.disconnect();
      changes.disconnect();
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", schedule);
      viewport?.removeEventListener("resize", schedule);
    };
  }, []);
}
