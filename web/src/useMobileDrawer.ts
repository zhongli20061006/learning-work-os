import {useCallback, useLayoutEffect, useRef, useState} from "react";
import type {PageRoute} from "./navigation";

const mobile = "(max-width: 640px)";

export function useMobileDrawer(route: PageRoute, suspended: boolean, exiting: boolean) {
  const [open, setOpen] = useState(false);
  const panel = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const previousRoute = useRef(route);
  const lastFocus = useRef<HTMLElement | null>(null);
  const destination = useRef<"toggle" | "main">("toggle");
  const wasOpen = useRef(false);

  const close = useCallback((target: "toggle" | "main" = "toggle") => {
    destination.current = target;
    setOpen(false);
  }, []);

  useLayoutEffect(() => {
    if (previousRoute.current !== route && open) close("main");
    previousRoute.current = route;
  }, [route, open, close]);

  useLayoutEffect(() => {
    if (!open || exiting) {
      if (wasOpen.current && !exiting) {
        const target = destination.current === "main" ? document.getElementById("main-content") : toggle.current;
        target?.focus();
      }
      wasOpen.current = false;
      lastFocus.current = null;
      return;
    }
    wasOpen.current = true;
    const query = window.matchMedia(mobile);
    const resize = () => {if (!query.matches) close("main");};
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    query.addEventListener("change", resize);
    resize();
    return () => {
      query.removeEventListener("change", resize);
      document.body.style.overflow = overflow;
    };
  }, [open, exiting, close]);

  useLayoutEffect(() => {
    const drawer = panel.current;
    if (!open || suspended || exiting || !drawer) return;
    const focusables = () => Array.from(drawer.querySelectorAll<HTMLElement>(
      'button:enabled,select:enabled,input:enabled,textarea:enabled,a[href],summary,[tabindex="0"]',
    )).filter(el => el.getClientRects().length && getComputedStyle(el).visibility === "visible");
    const focusInside = () => {
      const elements = focusables();
      const previous = lastFocus.current;
      (previous && elements.includes(previous) ? previous : elements[0])?.focus();
    };
    const remember = (event: FocusEvent) => {
      if (event.target instanceof HTMLElement) lastFocus.current = event.target;
    };
    const keydown = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing) return;
      if (event.key === "Escape") {
        event.preventDefault();
        close();
      } else if (event.key === "Tab") {
        const elements = focusables();
        const first = elements[0];
        const last = elements.at(-1);
        if (!drawer.contains(document.activeElement) || document.activeElement === (event.shiftKey ? first : last)) {
          event.preventDefault();
          (event.shiftKey ? last : first)?.focus();
        }
      }
    };
    // A pending Work history read disables its own button. Restore focus if it fails.
    const observer = new MutationObserver(() => {
      if (document.activeElement === document.body && !lastFocus.current?.matches(":disabled")) focusInside();
    });
    drawer.addEventListener("focusin", remember);
    document.addEventListener("keydown", keydown);
    observer.observe(drawer, {subtree: true, attributes: true, attributeFilter: ["disabled"]});
    focusInside();
    return () => {
      drawer.removeEventListener("focusin", remember);
      document.removeEventListener("keydown", keydown);
      observer.disconnect();
    };
  }, [open, suspended, exiting, close]);

  return {open, panel, toggle, show: () => setOpen(true), close};
}
