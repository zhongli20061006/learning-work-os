import type { SourceReference } from "../types";
import {useState} from "react";
import {SourceReferencePreview} from "./SourceReferencePreview";
import { describeReference } from "./references";
import "./readers.css";

/** Composer chips for references that are already verified and frozen in the draft. */
export function ReferenceChips({references, onRemove, disabled, spaceId}: {
  references: SourceReference[];
  onRemove?: (index: number) => void;
  disabled?: boolean;
  spaceId?: string;
}) {
  const [preview, setPreview] = useState<SourceReference>();
  if (!references.length) return null;
  return <><ul className="source-chips" aria-label="已引用资料">
    {references.map((reference, index) => <li key={`${reference.material_id}-${String(index)}`}>
      <span>
        <strong>{reference.material_title}</strong>
        <small>{describeReference(reference)}{reference.hidden ? " · 来源已关闭" : reference.text_verified ? " · 原文已核对" : reference.kind === "image_region" ? " · 仅位置" : " · 未核对文字"}</small>
      </span>
      {!reference.hidden && <button type="button" onClick={() => setPreview(reference)}>定位原文</button>}
      {onRemove && <button type="button" disabled={disabled} onClick={() => onRemove(index)}>移除引用</button>}
    </li>)}
  </ul>{preview && <SourceReferencePreview reference={preview} spaceId={spaceId} onClose={() => setPreview(undefined)} />}</>;
}
