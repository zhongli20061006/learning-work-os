import pytest
from sqlalchemy import select

from src.models import ContentLifecycle, ExecutionRun, Message, Session, SessionDraft

pytest_plugins = ["test_lifecycle"]


async def fixture_session(client):
    project = (await client.post('/projects', json={'title': 'F3 lifecycle'})).json()
    space = (await client.get(f"/projects/{project['id']}/spaces")).json()[0]
    theme = (await client.post(f"/spaces/{space['id']}/sessions", json={'title': 'Original'})).json()['session']
    await client.put(f"/sessions/{theme['id']}/drafts/message_composer/default", json={'content': 'keep draft', 'expected_revision': 0})
    return project, space, theme


async def transition(client, theme, target, *, revision=1, session_revision=1, digest=None):
    if digest is None:
        preview = await client.get(f"/sessions/{theme['id']}/lifecycle-impact", params={'operation': 'request_delete' if target == 'redacted' else 'archive'})
        assert preview.status_code == 200, preview.text
        digest = preview.json()['dependency_digest']
    return await client.post(f"/content-lifecycle/session/{theme['id']}", json={
        'state': target, 'expected_revision': revision, 'expected_session_revision': session_revision,
        'dependency_digest': digest,
    })


async def test_f3_archive_active_session_atomically_and_restore_paused_with_draft(lifecycle_client):
    _, space, theme = await fixture_session(lifecycle_client)
    response = await transition(lifecycle_client, theme, 'archived')
    assert response.status_code == 200, response.text
    assert response.json()['state'] == 'archived'
    assert response.json()['session_status'] == 'paused'
    archived = (await lifecycle_client.get(f"/sessions/{theme['id']}")).json()['session']
    assert archived['revision'] == 2
    assert archived['lifecycle_state'] == 'archived'
    assert archived['lifecycle_revision'] == 1
    listed = (await lifecycle_client.get(f"/spaces/{space['id']}/sessions")).json()
    assert listed[0]['lifecycle_state'] == 'archived'
    denied = await lifecycle_client.post(f"/sessions/{theme['id']}/resume", json={'expected_revision': 2})
    assert denied.status_code == 409
    restored = await transition(lifecycle_client, theme, 'active', revision=1, session_revision=2)
    assert restored.status_code == 200, restored.text
    assert restored.json()['session_status'] == 'paused'
    draft = (await lifecycle_client.get(f"/sessions/{theme['id']}/drafts/message_composer/default")).json()
    assert draft['content'] == 'keep draft'


@pytest.mark.parametrize('status', ['queued', 'running', 'awaiting_approval', 'awaiting_review'])
async def test_f3_busy_archive_keeps_active_state_and_draft(lifecycle_client, status):
    project, _, theme = await fixture_session(lifecycle_client)
    async with lifecycle_client.lifecycle_db.session() as db:
        db.add(ExecutionRun(project_id=project['id'], session_id=theme['id'], kind='chat', status=status, input_data={}))
        await db.commit()
    response = await transition(lifecycle_client, theme, 'archived')
    assert response.status_code == 409, response.text
    async with lifecycle_client.lifecycle_db.session() as db:
        assert (await db.get(Session, theme['id'])).status == 'active'
        assert (await db.get(Session, theme['id'])).revision == 1
        assert await db.scalar(select(ContentLifecycle)) is None


async def test_f3_stale_preview_and_revisions_do_not_mutate_session(lifecycle_client):
    _, _, theme = await fixture_session(lifecycle_client)
    preview = (await lifecycle_client.get(f"/sessions/{theme['id']}/lifecycle-impact")).json()
    renamed = await lifecycle_client.patch(f"/sessions/{theme['id']}", json={'title': 'Renamed', 'expected_revision': 1})
    assert renamed.status_code == 200, renamed.text
    stale = await transition(lifecycle_client, theme, 'archived', digest=preview['dependency_digest'], session_revision=2)
    assert stale.status_code == 409
    assert stale.json()['error']['code'] == 'PREVIEW_STALE'
    bad_revision = await transition(lifecycle_client, theme, 'archived', session_revision=1)
    assert bad_revision.status_code == 409
    assert (await lifecycle_client.get(f"/sessions/{theme['id']}")).json()['session']['status'] == 'active'


async def test_f3_completed_session_can_rename_archive_restore_without_reactivation(lifecycle_client):
    _, _, theme = await fixture_session(lifecycle_client)
    await lifecycle_client.patch(f"/sessions/{theme['id']}", json={'status': 'completed', 'expected_revision': 1})
    renamed = await lifecycle_client.patch(f"/sessions/{theme['id']}", json={'title': 'Finished discussion', 'expected_revision': 2})
    assert renamed.status_code == 200, renamed.text
    archived = await transition(lifecycle_client, theme, 'archived', session_revision=3)
    assert archived.status_code == 200, archived.text
    rename_archived = await lifecycle_client.patch(f"/sessions/{theme['id']}", json={'title': 'Archived finished', 'expected_revision': 4})
    assert rename_archived.status_code == 200, rename_archived.text
    restored = await transition(lifecycle_client, theme, 'active', session_revision=5)
    assert restored.status_code == 200, restored.text
    assert restored.json()['session_status'] == 'completed'
    assert (await lifecycle_client.post(f"/sessions/{theme['id']}/resume", json={'expected_revision': 6})).status_code == 409


async def test_f3_redaction_keeps_rows_and_draft_and_is_not_reversible(lifecycle_client):
    _, _, theme = await fixture_session(lifecycle_client)
    archived = await transition(lifecycle_client, theme, 'archived')
    assert archived.status_code == 200, archived.text
    deleted = await transition(lifecycle_client, theme, 'redacted', session_revision=2)
    assert deleted.status_code == 200, deleted.text
    assert (await lifecycle_client.get(f"/sessions/{theme['id']}")).status_code == 410
    assert (await lifecycle_client.get(f"/sessions/{theme['id']}/messages")).status_code == 410
    state = await lifecycle_client.get(f"/sessions/{theme['id']}/lifecycle")
    assert state.status_code == 200 and state.json()['state'] == 'redacted'
    assert (await transition(lifecycle_client, theme, 'active', revision=2, session_revision=3)).status_code == 409
    async with lifecycle_client.lifecycle_db.session() as db:
        assert await db.get(Session, theme['id']) is not None
        assert (await db.scalar(select(SessionDraft))).content == 'keep draft'
        assert list(await db.scalars(select(Message))) == []


@pytest.mark.parametrize('indirect', [False, True])
async def test_f3_unreviewed_source_artifact_blocks_archive(lifecycle_client, indirect):
    from src.models import Artifact

    project, space, theme = await fixture_session(lifecycle_client)
    async with lifecycle_client.lifecycle_db.session() as db:
        run = ExecutionRun(project_id=project['id'], session_id=theme['id'], kind='chat', status='succeeded', input_data={})
        db.add(run)
        await db.flush()
        db.add(Artifact(project_id=project['id'], origin_space_id=space['id'],
                        session_id=None if indirect else theme['id'], source_run_id=run.id if indirect else None,
                        title='Not accepted', kind='note', status='draft', visibility='run_only', creator_kind='agent'))
        await db.commit()
    response = await transition(lifecycle_client, theme, 'archived')
    assert response.status_code == 409, response.text
    assert response.json()['error']['code'] == 'LIFECYCLE_BUSY'


async def test_f3_task_run_protects_proposal_source_session(lifecycle_client):
    from src.models import Proposal, Task

    project, space, theme = await fixture_session(lifecycle_client)
    async with lifecycle_client.lifecycle_db.session() as db:
        proposal = Proposal(project_id=project['id'], space_id=space['id'], session_id=theme['id'],
                            title='Source proposal', goal='Keep origin', acceptance_criteria='Review')
        db.add(proposal)
        await db.flush()
        task = Task(project_id=project['id'], workspace_id=project['workspace_id'], space_id=space['id'],
                    proposal_id=proposal.id, creation_kind='proposal', origin='proposal',
                    title='Task', instructions='Protect source', acceptance_criteria='Review')
        db.add(task)
        await db.flush()
        db.add(ExecutionRun(project_id=project['id'], task_id=task.id, kind='coding', status='running', input_data={}))
        await db.commit()
    response = await transition(lifecycle_client, theme, 'archived')
    assert response.status_code == 409, response.text
    assert response.json()['error']['code'] == 'LIFECYCLE_BUSY'
    assert (await lifecycle_client.get(f"/sessions/{theme['id']}")).json()['session']['status'] == 'active'


async def test_f3_legacy_active_noop_is_invalid_without_ledger(lifecycle_client):
    project, _, theme = await fixture_session(lifecycle_client)
    preview = (await lifecycle_client.get(f"/projects/{project['id']}/lifecycle-impact")).json()
    response = await lifecycle_client.post(f"/content-lifecycle/session/{theme['id']}", json={
        'state': 'active', 'expected_revision': 1, 'dependency_digest': preview['dependency_digest'],
    })
    assert response.status_code == 409, response.text


@pytest.mark.parametrize('kind,status,creator,artifact_kind', [
    ('chat', 'succeeded', 'agent', 'answer'),
    ('coding', 'succeeded', 'agent', 'answer'),
    ('chat', 'running', 'agent', 'answer'),
    ('chat', 'succeeded', 'user', 'answer'),
    ('chat', 'succeeded', 'agent', 'note'),
])
async def test_f3_completed_chat_answer_is_history_not_unreviewed_delivery(lifecycle_client, kind, status, creator, artifact_kind):
    from src.models import Artifact
    from src.runtime.domain_handlers import _save_artifact

    project, space, theme = await fixture_session(lifecycle_client)
    async with lifecycle_client.lifecycle_db.session() as db:
        run = ExecutionRun(project_id=project['id'], session_id=theme['id'], kind=kind, status=status, input_data={})
        db.add(run)
        await db.flush()
        artifact = await _save_artifact(db, run, artifact_kind, 'Automatic response snapshot', 'Synthetic answer')
        artifact.creator_kind = creator
        await db.commit()
        artifact_id = artifact.id
    response = await transition(lifecycle_client, theme, 'archived')
    expected = 200 if (kind, status, creator, artifact_kind) == ('chat', 'succeeded', 'agent', 'answer') else 409
    assert response.status_code == expected, response.text
    async with lifecycle_client.lifecycle_db.session() as db:
        assert (await db.get(Artifact, artifact_id)).status == 'draft'


@pytest.mark.parametrize('root_kind', ['project', 'space'])
async def test_f3_organization_archive_ignores_retained_chat_answer_snapshot(lifecycle_client, root_kind):
    from src.runtime.domain_handlers import _save_artifact

    project, space, theme = await fixture_session(lifecycle_client)
    await lifecycle_client.patch(f"/sessions/{theme['id']}", json={'status': 'paused', 'expected_revision': 1})
    async with lifecycle_client.lifecycle_db.session() as db:
        run = ExecutionRun(project_id=project['id'], session_id=theme['id'], kind='chat', status='succeeded', input_data={})
        db.add(run)
        await db.flush()
        await _save_artifact(db, run, 'answer', 'Conversation answer', 'Synthetic answer')
        await db.commit()
    identifier = project['id'] if root_kind == 'project' else space['id']
    preview = (await lifecycle_client.get(f"/{root_kind}s/{identifier}/lifecycle-impact", params={'operation': 'archive'})).json()
    assert not preview['blockers'], preview['blockers']
    response = await lifecycle_client.post(f"/{root_kind}s/{identifier}/lifecycle", json={
        'state': 'archived', 'expected_lifecycle_revision': 1, 'dependency_digest': preview['dependency_digest'],
    })
    assert response.status_code == 200, response.text
