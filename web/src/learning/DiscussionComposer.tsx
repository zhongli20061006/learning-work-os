import {useLayoutEffect, useRef, type Ref, type TextareaHTMLAttributes} from "react";

export function DiscussionTextarea({inputRef, onEnter, onKeyDown, value, ...props}: TextareaHTMLAttributes<HTMLTextAreaElement> & {
  inputRef?: Ref<HTMLTextAreaElement>;
  onEnter?: () => void;
}) {
  const textarea = useRef<HTMLTextAreaElement | null>(null);
  const fit = () => {
    const element = textarea.current;
    if (!element?.clientWidth) return;
    element.style.height = "auto";
    element.style.height = `${Math.min(160, element.scrollHeight)}px`;
    element.style.overflowY = element.scrollHeight > element.clientHeight ? "auto" : "hidden";
  };
  useLayoutEffect(fit, [value]);
  useLayoutEffect(() => {
    const element = textarea.current;
    if (!element) return;
    let width = element.clientWidth;
    const observer = new ResizeObserver(() => {
      if (element.clientWidth === width) return;
      width = element.clientWidth;
      fit();
    });
    observer.observe(element, {box: "border-box"});
    return () => observer.disconnect();
  }, []);
  return <textarea {...props} value={value} rows={1} ref={element => {
    textarea.current = element;
    if (typeof inputRef === "function") inputRef(element);
    else if (inputRef) inputRef.current = element;
  }} onKeyDown={event => {
    onKeyDown?.(event);
    if (!onEnter || event.defaultPrevented || event.key !== "Enter" || event.shiftKey ||
        event.nativeEvent.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    onEnter();
  }} />;
}
