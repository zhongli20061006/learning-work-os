"""Plan Session-local references without writing, and freeze only an approved set.

The caller owns the project lock, Session/action authorization and transaction.
Policy writes flush, never commit; preview/resolve do not create state or Runs.
Material bytes, locators and fragments are always checked by references.py.
"""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from src.errors import AppError
from src.materials.references import (
    MAX_REFERENCES,
    MAX_TOTAL_QUOTE_CHARS,
    SourceReferenceInput,
    canonical_reference_key,
    snapshot_source_references,
    verify_reference_fragments,
)
from src.models import ContextSnapshot, Message, SessionDraft
from src.models.session_references import SessionReferencePolicyReceipt, SessionReferenceState

REFERENCES_TARGET = "default.source_references.v1"


class ReferencePolicyPut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    suppressed_keys: list[str] = Field(max_length=10_000)
    expected_revision: int = Field(ge=0)
    request_id: str = Field(min_length=1, max_length=100)


@dataclass(frozen=True)
class ReferenceResolution:
    source_references: list[dict]
    reference_plan: dict


def _encoded(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _digest(value) -> str:
    return hashlib.sha256(_encoded(value)).hexdigest()


def _reference_dict(value) -> dict:
    return value.model_dump() if isinstance(value, SourceReferenceInput) else dict(value)


def _redacted(value: dict) -> dict:
    """Unavailable/suppressed projections never expose controlled source text."""
    return {key: deepcopy(value.get(key)) for key in (
        "kind", "material_id", "material_title", "source_sha256", "parse_result_id", "locator",
    )} | {"quote": "", "source_text": None, "text_verified": False}


async def _state(session, session_id):
    return await session.scalar(select(SessionReferenceState).where(SessionReferenceState.session_id == session_id))


async def _collect(session, theme, explicit_references):
    history = list((await session.execute(select(Message, ContextSnapshot).join(
        ContextSnapshot, ContextSnapshot.id == Message.context_snapshot_id,
    ).where(
        Message.session_id == theme.id, Message.role == "user",
        ContextSnapshot.session_id == theme.id, ContextSnapshot.project_id == theme.project_id,
    ).order_by(Message.seq, Message.id))).all())
    entries = []
    for message, snapshot in history:
        values = snapshot_source_references(snapshot.resolved_context)
        if isinstance(values, list):
            entries.extend((value if isinstance(value, dict) else {}, "inherited") for value in values)
    drafts = list(await session.scalars(select(SessionDraft).where(
        SessionDraft.session_id == theme.id, SessionDraft.kind == "message_composer",
        SessionDraft.target_id.in_(["default", REFERENCES_TARGET]),
    )))
    references_row = next((row for row in drafts if row.target_id == REFERENCES_TARGET), None)
    composer = next((row for row in drafts if row.target_id == "default"), None)
    if references_row:
        try:
            values = json.loads(references_row.content)
        except (ValueError, TypeError):
            values = None
        if not isinstance(values, list):
            raise AppError("REFERENCE_SET_CHANGED", "The reference draft is invalid; reload it.", 409)
        entries.extend((value if isinstance(value, dict) else {}, "draft") for value in values)
    entries.extend((_reference_dict(value), "explicit") for value in explicit_references or [])
    return entries, references_row, composer


async def preview_reference_context(session, theme, *, data_dir: Path,
                                    explicit_references=None, reference_budget_bytes: int | None = None) -> dict:
    """Return complete arrays; clients may paginate without losing any omission.

    reference_budget_bytes is the caller's Gateway-derived available payload
    budget. The caller also preflights the complete final payload before enqueue.
    """
    if reference_budget_bytes is not None and reference_budget_bytes < 0:
        raise AppError("INPUT_INVALID", "Reference payload budget cannot be negative.", 422)
    state = await _state(session, theme.id)
    suppressed_keys = set(state.suppressed_keys if state else [])
    entries, reference_draft, composer = await _collect(session, theme, explicit_references)
    grouped: dict[str, dict] = {}
    suppressed: dict[str, dict] = {}
    malformed = []
    for value, origin in entries:
        try:
            key = canonical_reference_key(value)
        except (TypeError, ValueError, ValidationError, KeyError):
            malformed.append({"key": _digest(_redacted(value)), "reason": "REFERENCE_UNAVAILABLE",
                              "origins": [origin], "reference": _redacted(value)})
            continue
        if origin == "inherited" and key in suppressed_keys:
            suppressed[key] = {"key": key, "reason": "user_suppressed", "origins": [origin],
                               "reference": _redacted(value)}
            continue
        group = grouped.setdefault(key, {"values": [], "origins": []})
        group["values"].append(value)
        if origin not in group["origins"]:
            group["origins"].append(origin)
    candidates, unavailable = [], list(malformed)
    for key, group in grouped.items():
        try:
            reference = await verify_reference_fragments(
                session, project_id=theme.project_id, space_id=theme.space_id,
                references=group["values"], data_dir=data_dir,
            )
        except (AppError, ValidationError, TypeError, ValueError, KeyError) as error:
            unavailable.append({"key": key, "reason": error.code if isinstance(error, AppError)
                                else "REFERENCE_UNAVAILABLE", "origins": group["origins"],
                                "reference": _redacted(group["values"][0])})
            continue
        candidates.append({"key": key, "origins": group["origins"], "reference": reference})
    included, omissions = [], []
    quote_chars = 0
    for entry in candidates:
        ref = entry["reference"]
        size = sum(len(part["quote"]) for part in ref.get("quote_fragments") or [ref])
        if len(included) >= MAX_REFERENCES:
            reason = "reference_count"
        elif quote_chars + size > MAX_TOTAL_QUOTE_CHARS:
            reason = "quote_budget"
        elif (reference_budget_bytes is not None and len(_encoded(
                [item["reference"] for item in included] + [ref])) > reference_budget_bytes):
            reason = "gateway_budget"
        else:
            included.append(entry)
            quote_chars += size
            continue
        omissions.append({**entry, "reason": reason})
    # Origins do not change identity: sending the persisted draft explicitly must
    # produce the same token as its read-only GET preview.
    signature = {
        "version": 1, "session_id": theme.id, "session_revision": theme.revision,
        "policy_revision": state.revision if state else 0,
        "suppressed_keys": sorted(suppressed_keys),
        "references_revision": reference_draft.revision if reference_draft else 0,
        "composer_revision": composer.revision if composer else 0,
        "composer_hash": _digest(composer.content if composer else ""),
        "references": [{"key": item["key"], "reference": item["reference"]} for item in candidates],
        "unavailable": [{"key": item["key"], "reason": item["reason"]} for item in unavailable],
        "reference_budget_bytes": reference_budget_bytes,
    }
    return {
        "session_id": theme.id, "policy_revision": signature["policy_revision"],
        "references_revision": signature["references_revision"],
        "composer_revision": signature["composer_revision"], "plan_token": _digest(signature),
        "requires_confirmation": bool(omissions or unavailable), "included": included,
        "proposed_omissions": omissions, "unavailable": unavailable,
        "suppressed": list(suppressed.values()),
        "counts": {"available": len(candidates), "included": len(included),
                   "proposed_omissions": len(omissions), "unavailable": len(unavailable),
                   "suppressed": len(suppressed)},
        "budget": {"max_references": MAX_REFERENCES, "max_quote_chars": MAX_TOTAL_QUOTE_CHARS,
                   "quote_chars": quote_chars, "total_count": len(candidates),
                   "reference_budget_bytes": reference_budget_bytes,
                   "included_bytes": len(_encoded([item["reference"] for item in included]))},
    }


async def set_reference_policy(session, theme, payload: ReferencePolicyPut, *, data_dir: Path) -> dict:
    """Write one CAS policy+receipt atomically; callers commit under project lock."""
    signature = _digest({"suppressed_keys": sorted(set(payload.suppressed_keys)),
                         "expected_revision": payload.expected_revision})
    receipt = await session.scalar(select(SessionReferencePolicyReceipt).where(
        SessionReferencePolicyReceipt.session_id == theme.id,
        SessionReferencePolicyReceipt.request_id == payload.request_id,
    ))
    if receipt:
        if receipt.signature != signature:
            raise AppError("IDEMPOTENCY_CONFLICT", "This policy request ID already has a different payload.", 409)
        return deepcopy(receipt.result)
    state = await _state(session, theme.id)
    if payload.expected_revision != (state.revision if state else 0):
        raise AppError("REFERENCE_POLICY_CONFLICT", "The reference policy changed in another view.", 409)
    entries, _reference_draft, _composer = await _collect(session, theme, None)
    known = set(state.suppressed_keys if state else [])
    for value, _origin in entries:
        try:
            known.add(canonical_reference_key(value))
        except (TypeError, ValueError, ValidationError, KeyError):
            continue
    keys = sorted(set(payload.suppressed_keys))
    if any(key not in known for key in keys):
        raise AppError("REFERENCE_KEY_INVALID", "A source key does not belong to this Session.", 422)
    if state is None:
        state = SessionReferenceState(session_id=theme.id, suppressed_keys=keys, revision=1)
        session.add(state)
    else:
        state.suppressed_keys = keys
        state.revision += 1
    result = {"session_id": theme.id, "revision": state.revision, "suppressed_keys": keys}
    session.add(SessionReferencePolicyReceipt(session_id=theme.id, request_id=payload.request_id,
                                             signature=signature, result=deepcopy(result)))
    await session.flush()
    return result


async def resolve_reference_context(session, theme, *, data_dir: Path, explicit_references=None,
                                    plan_token: str | None = None, selected_keys: list[str] | None = None,
                                    expected_policy_revision: int | None = None,
                                    reference_budget_bytes: int | None = None) -> ReferenceResolution:
    preview = await preview_reference_context(
        session, theme, data_dir=data_dir, explicit_references=explicit_references,
        reference_budget_bytes=reference_budget_bytes,
    )
    if plan_token is not None and plan_token != preview["plan_token"]:
        raise AppError("REFERENCE_SET_CHANGED", "The reference set changed; review the current plan.", 409)
    if expected_policy_revision is not None and expected_policy_revision != preview["policy_revision"]:
        raise AppError("REFERENCE_SET_CHANGED", "The reference policy changed; review the current plan.", 409)
    if preview["requires_confirmation"] and (plan_token is None or selected_keys is None):
        raise AppError("REFERENCE_CONFIRMATION_REQUIRED", "Review the full reference plan and choose sources.", 409)
    if selected_keys is not None and plan_token is None:
        raise AppError("REFERENCE_CONFIRMATION_REQUIRED", "A reference selection requires its current plan token.", 409)
    candidates = [*preview["included"], *preview["proposed_omissions"]]
    by_key = {item["key"]: item for item in candidates}
    selected = set(selected_keys) if selected_keys is not None else set(by_key)
    if len(selected) != len(selected_keys or selected) or selected - by_key.keys():
        raise AppError("REFERENCE_SET_CHANGED", "The selected reference keys are no longer available.", 409)
    chosen = [item["reference"] for item in candidates if item["key"] in selected]
    chars = sum(len(part["quote"]) for ref in chosen for part in ref.get("quote_fragments") or [ref])
    if (len(chosen) > MAX_REFERENCES or chars > MAX_TOTAL_QUOTE_CHARS or
            (reference_budget_bytes is not None and chosen and len(_encoded(chosen)) > reference_budget_bytes)):
        raise AppError("REFERENCE_CONFIRMATION_REQUIRED", "The selected references still exceed the allowed budget.", 409)
    return ReferenceResolution(deepcopy(chosen), {
        "version": 1, "plan_token": preview["plan_token"], "policy_revision": preview["policy_revision"],
        "references_revision": preview["references_revision"],
        "included_keys": [item["key"] for item in candidates if item["key"] in selected],
        "excluded": [{"key": item["key"], "reason": "user_omitted"} for item in candidates
                     if item["key"] not in selected],
        "unavailable": [{"key": item["key"], "reason": item["reason"]} for item in preview["unavailable"]],
        "suppressed": [{"key": item["key"], "reason": item["reason"]} for item in preview["suppressed"]],
        "confirmed": selected_keys is not None, "budget": preview["budget"],
    })
