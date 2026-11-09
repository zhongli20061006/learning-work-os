"""B5-D: real SQLite/material verification, inherited references and confirmed plans."""

import json

import pytest
from sqlalchemy import func, select
from test_b2_materials import make_project
from test_b3_references import _parsed_pdf, _pdf_reference, _reading_session

from src.errors import AppError
from src.materials.reference_context import (
    ReferencePolicyPut,
    preview_reference_context,
    resolve_reference_context,
    set_reference_policy,
)
from src.materials.references import SourceReferenceInput, verify_source_references
from src.models import ContextSnapshot, ExecutionRun, Message, Session, SessionDraft
from src.models.session_references import SessionReferenceState


async def seed_message(client, theme_id, references, *, seq=1):
    async with client.b2_db.session() as db:
        theme = await db.get(Session, theme_id)
        verified = await verify_source_references(
            db, project_id=theme.project_id, space_id=theme.space_id,
            references=[SourceReferenceInput.model_validate(item) for item in references],
            data_dir=client.b2_data_dir,
        )
        snapshot = ContextSnapshot(project_id=theme.project_id, space_id=theme.space_id,
                                   session_id=theme.id, scope="session",
                                   resolved_context={"source_references": verified})
        db.add(snapshot)
        await db.flush()
        db.add(Message(session_id=theme.id, seq=seq, context_snapshot_id=snapshot.id,
                       role="user", content="历史提问"))
        await db.commit()


async def test_inherits_only_same_session_and_groups_verified_fragments(b2_client):
    _project, space, _ = await make_project(b2_client, "B5 inheritance")
    parsed = await _parsed_pdf(b2_client, space["id"])
    theme = await _reading_session(b2_client, space["id"])
    other = await _reading_session(b2_client, space["id"])
    await seed_message(b2_client, theme["id"], [_pdf_reference(parsed, quote="Alpha")])
    async with b2_client.b2_db.session() as db:
        item = await db.get(Session, theme["id"])
        preview = await preview_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                                 explicit_references=[_pdf_reference(parsed, quote="page text")])
        assert len(preview["included"]) == 1
        entry = preview["included"][0]
        assert entry["origins"] == ["inherited", "explicit"]
        assert [part["quote"] for part in entry["reference"]["quote_fragments"]] == ["Alpha", "page text"]
        assert all(part["text_verified"] for part in entry["reference"]["quote_fragments"])
        assert "Alpha page text" != entry["reference"]["quote"]
        resolved = await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                                  explicit_references=[_pdf_reference(parsed, quote="page text")])
        assert resolved.source_references == [entry["reference"]]
        isolated = await preview_reference_context(db, await db.get(Session, other["id"]),
                                                  data_dir=b2_client.b2_data_dir)
        assert isolated["included"] == []
        assert await db.scalar(select(func.count()).select_from(SessionReferenceState)) == 0


async def test_policy_cas_restore_idempotency_and_no_draft_side_effect(b2_client):
    _project, space, _ = await make_project(b2_client, "B5 policy")
    parsed = await _parsed_pdf(b2_client, space["id"])
    theme = await _reading_session(b2_client, space["id"])
    await seed_message(b2_client, theme["id"], [_pdf_reference(parsed)])
    async with b2_client.b2_db.session() as db:
        item = await db.get(Session, theme["id"])
        before = await preview_reference_context(db, item, data_dir=b2_client.b2_data_dir)
        key = before["included"][0]["key"]
        payload = ReferencePolicyPut(suppressed_keys=[key], expected_revision=0, request_id="remove")
        removed = await set_reference_policy(db, item, payload, data_dir=b2_client.b2_data_dir)
        await db.commit()
        assert removed["revision"] == 1
        preview = await preview_reference_context(db, item, data_dir=b2_client.b2_data_dir)
        assert preview["included"] == [] and len(preview["suppressed"]) == 1
        with pytest.raises(AppError, match="changed") as conflict:
            await set_reference_policy(db, item, ReferencePolicyPut(
                suppressed_keys=[], expected_revision=0, request_id="stale"), data_dir=b2_client.b2_data_dir)
        assert conflict.value.code == "REFERENCE_POLICY_CONFLICT"
        restored = await set_reference_policy(db, item, ReferencePolicyPut(
            suppressed_keys=[], expected_revision=1, request_id="restore"), data_dir=b2_client.b2_data_dir)
        await db.commit()
        assert restored["revision"] == 2
        assert await set_reference_policy(db, item, payload, data_dir=b2_client.b2_data_dir) == removed
        assert (await preview_reference_context(db, item, data_dir=b2_client.b2_data_dir))["policy_revision"] == 2
        assert await db.scalar(select(func.count()).select_from(SessionDraft)) == 0
        with pytest.raises(AppError) as changed_id:
            await set_reference_policy(db, item, ReferencePolicyPut(
                suppressed_keys=[], expected_revision=0, request_id="remove"), data_dir=b2_client.b2_data_dir)
        assert changed_id.value.code == "IDEMPOTENCY_CONFLICT"
        with pytest.raises(AppError) as foreign_key:
            await set_reference_policy(db, item, ReferencePolicyPut(
                suppressed_keys=["foreign-key"], expected_revision=2, request_id="foreign"),
                data_dir=b2_client.b2_data_dir)
        assert foreign_key.value.code == "REFERENCE_KEY_INVALID"


async def test_over_limit_requires_selection_and_token_tracks_drafts(b2_client):
    _project, space, _ = await make_project(b2_client, "B5 overflow")
    theme = await _reading_session(b2_client, space["id"])
    for number in range(5):
        parsed = await _parsed_pdf(b2_client, space["id"], f"overflow-{number}")
        await seed_message(b2_client, theme["id"], [
            _pdf_reference(parsed), _pdf_reference(parsed, page=2, quote="Beta")], seq=number + 1)
    async with b2_client.b2_db.session() as db:
        item = await db.get(Session, theme["id"])
        preview = await preview_reference_context(db, item, data_dir=b2_client.b2_data_dir)
        assert preview["requires_confirmation"]
        assert len(preview["included"]) == 8 and len(preview["proposed_omissions"]) == 2
        with pytest.raises(AppError) as missing:
            await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir)
        assert missing.value.code == "REFERENCE_CONFIRMATION_REQUIRED"
        chosen = [entry["key"] for entry in preview["included"][:3]]
        resolved = await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                                  plan_token=preview["plan_token"], selected_keys=chosen)
        assert len(resolved.source_references) == 3
        assert len(resolved.reference_plan["excluded"]) == 7
        db.add(SessionDraft(session_id=item.id, kind="message_composer", target_id="default",
                            content="new draft", revision=1))
        await db.flush()
        with pytest.raises(AppError) as stale:
            await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                            plan_token=preview["plan_token"], selected_keys=chosen)
        assert stale.value.code == "REFERENCE_SET_CHANGED"
        assert await db.scalar(select(func.count()).select_from(ExecutionRun).where(
            ExecutionRun.session_id == item.id)) == 0


async def test_unavailable_source_has_no_quote_and_invalidates_old_plan(b2_client):
    from src.models import MaterialDocument

    _project, space, _ = await make_project(b2_client, "B5 source change")
    parsed = await _parsed_pdf(b2_client, space["id"])
    theme = await _reading_session(b2_client, space["id"])
    await seed_message(b2_client, theme["id"], [_pdf_reference(parsed)])
    async with b2_client.b2_db.session() as db:
        item = await db.get(Session, theme["id"])
        before = await preview_reference_context(db, item, data_dir=b2_client.b2_data_dir)
        document = await db.get(MaterialDocument, parsed["material"]["id"])
        document.source_sha256 = "f" * 64
        await db.flush()
        after = await preview_reference_context(db, item, data_dir=b2_client.b2_data_dir)
        assert after["included"] == []
        assert after["requires_confirmation"], "Unavailable sources cannot silently disappear from a new request"
        assert len(after["unavailable"]) == 1
        assert after["unavailable"][0]["reference"]["quote"] == ""
        assert after["unavailable"][0]["reference"]["source_text"] is None
        assert "Alpha page text" not in json.dumps(after["unavailable"])
        with pytest.raises(AppError) as stale:
            await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                            plan_token=before["plan_token"])
        assert stale.value.code == "REFERENCE_SET_CHANGED"


async def test_reference_byte_budget_needs_explicit_confirmation(b2_client):
    _project, space, _ = await make_project(b2_client, "B5 exact budget")
    parsed = await _parsed_pdf(b2_client, space["id"])
    theme = await _reading_session(b2_client, space["id"])
    await seed_message(b2_client, theme["id"], [_pdf_reference(parsed)])
    async with b2_client.b2_db.session() as db:
        item = await db.get(Session, theme["id"])
        preview = await preview_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                                 reference_budget_bytes=1)
        assert preview["requires_confirmation"]
        assert preview["proposed_omissions"][0]["reason"] == "gateway_budget"
        resolved = await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                                  reference_budget_bytes=1,
                                                  plan_token=preview["plan_token"], selected_keys=[])
        assert resolved.source_references == []
        with pytest.raises(AppError) as changed:
            await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                            reference_budget_bytes=2,
                                            plan_token=preview["plan_token"], selected_keys=[])
        assert changed.value.code == "REFERENCE_SET_CHANGED"


async def test_policy_revision_is_independent_from_session_and_draft_versions(b2_client):
    _project, space, _ = await make_project(b2_client, "B5 policy send CAS")
    parsed = await _parsed_pdf(b2_client, space["id"])
    theme = await _reading_session(b2_client, space["id"])
    await seed_message(b2_client, theme["id"], [_pdf_reference(parsed)])
    async with b2_client.b2_db.session() as db:
        item = await db.get(Session, theme["id"])
        before = await preview_reference_context(db, item, data_dir=b2_client.b2_data_dir)
        await set_reference_policy(db, item, ReferencePolicyPut(
            expected_revision=0, request_id="suppress", suppressed_keys=[before["included"][0]["key"]]),
            data_dir=b2_client.b2_data_dir)
        assert item.revision == theme["revision"]
        with pytest.raises(AppError) as stale:
            await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                            expected_policy_revision=0)
        assert stale.value.code == "REFERENCE_SET_CHANGED"


async def test_worker_rechecks_every_fragment_and_signature_covers_all_fragments(b2_client):
    from copy import deepcopy

    from src.materials.references import reference_signature, revalidate_frozen_source_references

    _project, space, _ = await make_project(b2_client, "B5 frozen fragments")
    parsed = await _parsed_pdf(b2_client, space["id"])
    theme = await _reading_session(b2_client, space["id"])
    await seed_message(b2_client, theme["id"], [_pdf_reference(parsed, quote="Alpha")])
    async with b2_client.b2_db.session() as db:
        item = await db.get(Session, theme["id"])
        resolution = await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                                     explicit_references=[_pdf_reference(parsed, quote="page")])
        await revalidate_frozen_source_references(db, project_id=item.project_id, space_id=item.space_id,
                                                 references=resolution.source_references,
                                                 data_dir=b2_client.b2_data_dir)
        changed = deepcopy(resolution.source_references)
        changed[0]["quote_fragments"][1]["quote"] = "never recorded on original page"
        assert reference_signature(changed) != reference_signature(resolution.source_references)
        with pytest.raises(AppError) as rejected:
            await revalidate_frozen_source_references(db, project_id=item.project_id, space_id=item.space_id,
                                                     references=changed, data_dir=b2_client.b2_data_dir)
        assert rejected.value.code == "REFERENCE_CHANGED"


async def test_same_locator_fragments_keep_total_quote_limit_without_clipping(b2_client):
    _project, space, _ = await make_project(b2_client, "B5 fragment budget")
    parsed = await _parsed_pdf(b2_client, space["id"])
    theme = await _reading_session(b2_client, space["id"])
    fragments = [_pdf_reference(parsed, quote="x" * 4000 + str(index)) for index in range(5)]
    # Each historical send was individually within the original quote budget.
    for index, reference in enumerate(fragments):
        await seed_message(b2_client, theme["id"], [reference], seq=index + 1)
    async with b2_client.b2_db.session() as db:
        item = await db.get(Session, theme["id"])
        preview = await preview_reference_context(db, item, data_dir=b2_client.b2_data_dir)
        assert preview["included"] == [] and preview["requires_confirmation"]
        omitted = preview["proposed_omissions"][0]
        assert omitted["reason"] == "quote_budget"
        assert [part["quote"] for part in omitted["reference"]["quote_fragments"]] == [
            reference["quote"] for reference in fragments]
        with pytest.raises(AppError) as too_large:
            await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                            plan_token=preview["plan_token"], selected_keys=[omitted["key"]])
        assert too_large.value.code == "REFERENCE_CONFIRMATION_REQUIRED"
        empty = await resolve_reference_context(db, item, data_dir=b2_client.b2_data_dir,
                                                plan_token=preview["plan_token"], selected_keys=[])
        assert empty.source_references == []
