"""Node Practice freezes its objective, saves review evidence, and never assumes Python."""

import json

import httpx
import pytest
from sqlalchemy import func, select
from test_contextual_learning import context_client as context_client

from src.model_gateway.service import Gateway
from src.models import (
    Assessment,
    ContextSnapshot,
    ExecutionRun,
    MasteryProposal,
    MasteryState,
    Practice,
    PracticeAttempt,
    PracticeCodingConfig,
    Project,
    Space,
    UsageRecord,
)
from src.runtime.worker import Worker


async def node_context(client):
    project = (await client.post('/projects', json={'title': 'C++基础', 'goal': '学习C++编译环境'})).json()
    spaces = (await client.get(f"/projects/{project['id']}/spaces")).json()
    space = next(value for value in spaces if 'learning' in value['capabilities'])
    graph = (await client.get(f"/spaces/{space['id']}/graph")).json()['graph']
    draft = (await client.post(f"/graphs/{graph['id']}/versions", json={
        'nodes': [{'client_key': 'compiler', 'title': '搭建编译环境', 'objective': '安装C++编译器并解释编译过程',
                   'knowledge_points': ['编译器', '编辑器']}], 'edges': [],
    })).json()
    version = (await client.post(f"/graph-versions/{draft['id']}/decision", json={
        'decision': 'confirm', 'expected_active_version_id': None,
    })).json()
    return project, space, version, version['nodes'][0]


def generation_body(space, version, node, request_id='generate-one'):
    return {'space_id': space['id'], 'graph_version_id': version['id'],
            'node_revision_id': node['node_revision_id'], 'request_id': request_id}


async def generate(client, context, request_id='generate-one'):
    _project, space, version, node = context
    return await client.post(f"/nodes/{node['node_id']}/practices/generate",
                             json=generation_body(space, version, node, request_id))


async def execute(client, tmp_path, run_id, output, requests):
    def response(request):
        requests.append(json.loads(request.content))
        content = output if isinstance(output, str) else json.dumps(output)
        result = {'id': 'provider-practice', 'status': 'completed',
                  'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': content}]}],
                  'usage': {'input_tokens': 20, 'output_tokens': 20}}
        return httpx.Response(200, json=result)

    gateway = Gateway(client.context_db, api_key='test', transport=httpx.MockTransport(response))
    worker = Worker(client.context_db, data_dir=tmp_path, gateway=gateway)
    assert await worker.claim() == run_id
    await worker.execute(run_id)
    async with client.context_db.session() as session:
        return await session.get(ExecutionRun, run_id)


QUESTION = {'type': 'coding', 'title': '编译第一个C++程序',
            'instructions': '说明安装过程并给出编译命令，不要求执行。', 'difficulty': 1}
REVIEW = {'summary': '编译过程解释基本正确', 'strengths': ['正确区分编辑器与编译器'],
          'improvements': ['补充版本检查命令'], 'next_steps': ['尝试解释链接步骤'],
          'limitations': '仅评阅提交文本，没有执行代码或验证本机安装。'}


async def test_node_generation_freezes_goal_without_memory_or_python_config(context_client, tmp_path):
    context = await node_context(context_client)
    project, space, _version, node = context
    candidate = (await context_client.post(f"/projects/{project['id']}/memory-candidates", json={"request_id": "candidate-78",
        'layer': 'project', 'content': 'PRIVATE_MEMORY_NEVER_SEND',
    })).json()
    await context_client.post(f"/memory-candidates/{candidate['id']}/decision", json={'decision': 'confirm', 'expected_revision': 1, 'request_id': 'confirm'})
    response = await generate(context_client, context)
    assert response.status_code == 201, response.text
    async with context_client.context_db.session() as session:
        snapshot = await session.get(ContextSnapshot, response.json()['context_snapshot_id'])
        assert not snapshot.resolved_context.get('confirmed_memory')
        (await session.get(Project, project['id'])).goal = 'CHANGED_PROJECT_GOAL'
        await session.commit()
    requests = []
    run = await execute(context_client, tmp_path, response.json()['id'], QUESTION, requests)
    assert run.status == 'succeeded', run.error
    serialized = json.dumps(requests, ensure_ascii=False)
    assert node['objective'] in serialized
    assert 'PRIVATE_MEMORY_NEVER_SEND' not in serialized and 'CHANGED_PROJECT_GOAL' not in serialized
    assert 'focused Python exercise' not in serialized
    practice = (await context_client.get(f"/practices/{run.result['practice_id']}")).json()
    assert practice['coding_config'] is None
    assert practice['node_revision_id'] == node['node_revision_id'] and practice['space_id'] == space['id']
    assert practice['node_focus'] == {'kind': 'node', 'graph_version_id': context[2]['id'],
        'node_id': node['node_id'], 'node_revision_id': node['node_revision_id']}


async def test_request_id_is_idempotent_but_cannot_change_context(context_client):
    context = await node_context(context_client)
    first = await generate(context_client, context)
    assert first.status_code == 201, first.text
    second = await generate(context_client, context)
    assert first.json()['id'] == second.json()['id']
    other = await node_context(context_client)
    project, space, version, node = context
    changed = await context_client.post(f"/nodes/{node['node_id']}/practices/generate", json={
        **generation_body(space, version, node), 'graph_version_id': other[2]['id'],
    })
    assert changed.status_code in {404, 409}, changed.text
    async with context_client.context_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(ExecutionRun).where(
            ExecutionRun.project_id == project['id'])) == 1
        assert await session.scalar(select(func.count()).select_from(ContextSnapshot)) == 1


@pytest.mark.parametrize('case', ['foreign_space', 'foreign_node', 'draft', 'archived_space'])
async def test_generation_rejects_invalid_context_without_run(context_client, case):
    context = await node_context(context_client)
    project, space, version, node = context
    body = generation_body(space, version, node)
    if case in {'foreign_space', 'foreign_node'}:
        other = await node_context(context_client)
        body['space_id' if case == 'foreign_space' else 'node_revision_id'] = (
            other[1]['id'] if case == 'foreign_space' else other[3]['node_revision_id'])
    else:
        async with context_client.context_db.session() as session:
            if case == 'draft':
                from src.models import LearningGraphVersion
                (await session.get(LearningGraphVersion, version['id'])).status = 'draft'
            else:
                (await session.get(Space, space['id'])).status = 'archived'
            await session.commit()
    response = await context_client.post(f"/nodes/{node['node_id']}/practices/generate", json=body)
    assert response.status_code in {404, 409}, response.text
    async with context_client.context_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(ExecutionRun)) == 0


async def test_ai_review_saves_attempt_assessment_without_execution_or_mastery(context_client, tmp_path):
    context = await node_context(context_client)
    generated = await generate(context_client, context)
    assert generated.status_code == 201, generated.text
    requests = []
    generation = await execute(context_client, tmp_path, generated.json()['id'], QUESTION, requests)
    practice_id = generation.result['practice_id']
    body = {'mode': 'ai_review', 'request_id': 'answer-one', 'submission': {'text': '安装g++，用g++ main.cpp编译。'}}
    created = await context_client.post(f'/practices/{practice_id}/attempts', json=body)
    assert created.status_code == 201, created.text
    duplicate = await context_client.post(f'/practices/{practice_id}/attempts', json=body)
    assert duplicate.json()['attempt']['id'] == created.json()['attempt']['id']
    changed = await context_client.post(f'/practices/{practice_id}/attempts', json={
        **body, 'submission': {'text': 'Different answer'},
    })
    assert changed.status_code == 409
    reviewed = await execute(context_client, tmp_path, created.json()['run']['id'], REVIEW, requests)
    assert reviewed.status == 'succeeded', reviewed.error
    assert requests[-1].get('text') == {'format': {'type': 'json_object'}}
    assert requests[0].get('text') == {'format': {'type': 'json_object'}}
    rows = (await context_client.get(f'/practices/{practice_id}/attempts')).json()
    assert rows[0]['assessment']['findings'] == REVIEW
    assert rows[0]['assessment']['confirmed_by_user'] is False
    assert rows[0]['exit_code'] is None
    async with context_client.context_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(MasteryState)) == 0
        assert await session.scalar(select(func.count()).select_from(MasteryProposal)) == 0
        assert await session.scalar(select(func.count()).select_from(UsageRecord)) == 2


async def test_python_tests_requires_actual_config_before_queue(context_client):
    project, space, _version, node = await node_context(context_client)
    async with context_client.context_db.session() as session:
        practice = Practice(project_id=project['id'], space_id=space['id'], title='C++题目',
                            instructions='Explain compilation', type='coding', node_id=node['node_id'],
                            node_revision_id=node['node_revision_id'])
        session.add(practice)
        await session.commit()
        practice_id = practice.id
    response = await context_client.post(f'/practices/{practice_id}/attempts', json={
        'submission': {'language': 'python', 'code': 'print(1)'},
    })
    assert response.status_code == 422, response.text
    async with context_client.context_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(ExecutionRun)) == 0
        assert await session.scalar(select(func.count()).select_from(PracticeAttempt)) == 0
        assert await session.scalar(select(func.count()).select_from(PracticeCodingConfig)) == 0


@pytest.mark.parametrize('invalid_output', [
    '{"summary":"Use "return" to explain the result","strengths":[]}',
    {'summary': 'missing required review fields'},
    ' ',
])
async def test_failed_review_retry_preserves_attempt_and_creates_new_evidence(context_client, tmp_path, invalid_output):
    context = await node_context(context_client)
    requested = await generate(context_client, context)
    assert requested.status_code == 201, requested.text
    requests = []
    generated = await execute(context_client, tmp_path, requested.json()['id'], QUESTION, requests)
    practice_id = generated.result['practice_id']
    body = {'mode': 'ai_review', 'request_id': 'review-fails', 'submission': {'text': 'My answer'}}
    first = (await context_client.post(f'/practices/{practice_id}/attempts', json=body)).json()
    failed = await execute(context_client, tmp_path, first['run']['id'], invalid_output, requests)
    assert failed.status == 'failed'
    assert '本次未生成点评' in failed.error
    assert len(requests) == 2, 'A failed review must not silently make a second provider call'
    second = (await context_client.post(f'/practices/{practice_id}/attempts', json={
        **body, 'request_id': 'review-retry',
    })).json()
    succeeded = await execute(context_client, tmp_path, second['run']['id'], REVIEW, requests)
    assert succeeded.status == 'succeeded', succeeded.error
    rows = (await context_client.get(f'/practices/{practice_id}/attempts')).json()
    assert [row['status'] for row in rows] == ['failed', 'succeeded']
    assert rows[0]['assessment'] is None and rows[1]['assessment']
    async with context_client.context_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(Assessment)) == 1


async def test_review_uses_original_target_after_map_and_project_change(context_client, tmp_path):
    context = await node_context(context_client)
    project, space, version, node = context
    requested = await generate(context_client, context)
    assert requested.status_code == 201, requested.text
    requests = []
    generated = await execute(context_client, tmp_path, requested.json()['id'], QUESTION, requests)
    graph = (await context_client.get(f"/spaces/{space['id']}/graph")).json()['graph']
    replacement = (await context_client.post(f"/graphs/{graph['id']}/versions", json={
        'base_version_id': version['id'], 'nodes': [{'client_key': 'other', 'title': '新目标',
            'objective': 'LATEST_NODE_MUST_NOT_BE_USED'}], 'edges': [],
    })).json()
    changed = await context_client.post(f"/graph-versions/{replacement['id']}/decision", json={
        'decision': 'confirm', 'expected_active_version_id': version['id'],
    })
    assert changed.status_code == 200, changed.text
    candidate = (await context_client.post(f"/projects/{project['id']}/memory-candidates", json={"request_id": "candidate-230",
        'layer': 'project', 'content': 'PRIVATE_REVIEW_MEMORY',
    })).json()
    await context_client.post(f"/memory-candidates/{candidate['id']}/decision", json={'decision': 'confirm', 'expected_revision': 1, 'request_id': 'confirm'})
    async with context_client.context_db.session() as session:
        (await session.get(Project, project['id'])).goal = 'LATEST_PROJECT_MUST_NOT_BE_USED'
        # Defend against old snapshots that already stored unrelated memory.
        source_snapshot = await session.get(ContextSnapshot, generated.context_snapshot_id)
        source_snapshot.resolved_context = {**source_snapshot.resolved_context,
            'confirmed_memory': [{'content': 'FROZEN_PRIVATE_MEMORY'}]}
        await session.commit()
    created = await context_client.post(f"/practices/{generated.result['practice_id']}/attempts", json={
        'mode': 'ai_review', 'request_id': 'frozen-review', 'submission': {'text': '解释编译过程'},
    })
    assert created.status_code == 201, created.text
    reviewed = await execute(context_client, tmp_path, created.json()['run']['id'], REVIEW, requests)
    assert reviewed.status == 'succeeded', reviewed.error
    text = json.dumps(requests[-1], ensure_ascii=False)
    assert node['objective'] in text
    for forbidden in ('LATEST_NODE_MUST_NOT_BE_USED', 'LATEST_PROJECT_MUST_NOT_BE_USED',
                      'PRIVATE_REVIEW_MEMORY', 'FROZEN_PRIVATE_MEMORY'):
        assert forbidden not in text
    # A historical confirmed objective is still a valid explicit generation target.
    historical = await generate(context_client, context, 'historical-target')
    assert historical.status_code == 201, historical.text


async def test_legacy_practice_review_uses_only_saved_question_and_hides_private_answer(context_client, tmp_path):
    project, space, _version, _node = await node_context(context_client)
    practice = (await context_client.post(f"/spaces/{space['id']}/practices", json={
        'title': 'Existing Python', 'instructions': 'Explain return values',
        'coding_config': {'language': 'python', 'starter_code': '',
                          'solution': 'PRIVATE_REFERENCE_ANSWER', 'test_code': 'PRIVATE_TEST_SOURCE'},
    })).json()
    created = await context_client.post(f"/practices/{practice['id']}/attempts", json={
        'mode': 'ai_review', 'request_id': 'legacy-review', 'submission': {'text': 'A function returns a value.'},
    })
    assert created.status_code == 201, created.text
    requests = []
    reviewed = await execute(context_client, tmp_path, created.json()['run']['id'], REVIEW, requests)
    assert reviewed.status == 'succeeded', reviewed.error
    text = json.dumps(requests, ensure_ascii=False)
    for forbidden in ('PRIVATE_REFERENCE_ANSWER', 'PRIVATE_TEST_SOURCE', '安装C++编译器'):
        assert forbidden not in text
    assert 'Explain return values' in text
    async with context_client.context_db.session() as session:
        assessment = await session.get(Assessment, reviewed.result['assessment_id'])
        assert assessment.node_id is None and assessment.node_revision_id is None


async def test_attempt_evidence_resolves_practice_ownership_and_revision(context_client):
    from types import SimpleNamespace

    from src.runtime.domain_handlers import model_input

    project, space, version, node = await node_context(context_client)
    practice = (await context_client.post(f"/spaces/{space['id']}/practices", json={
        'title': 'Python legacy evidence', 'instructions': 'Explain a value',
        'node_id': node['node_id'], 'node_revision_id': node['node_revision_id'],
        'coding_config': {'language': 'python', 'starter_code': '', 'solution': '', 'test_code': ''},
    })).json()
    created = (await context_client.post(f"/practices/{practice['id']}/attempts", json={
        'submission': {'language': 'python', 'code': 'print(1)'},
    })).json()
    async with context_client.context_db.session() as session:
        (await session.get(PracticeAttempt, created['attempt']['id'])).status = 'succeeded'
        (await session.get(ExecutionRun, created['run']['id'])).status = 'succeeded'
        await session.commit()
    theme = (await context_client.post(f"/spaces/{space['id']}/sessions", json={'title': 'Assess this node',
        'focus': {'kind': 'node', 'node_id': node['node_id'], 'node_revision_id': node['node_revision_id'],
                  'graph_version_id': version['id']}})).json()['session']
    assessed = await context_client.post(f"/nodes/{node['node_id']}/assessments", json={
        'session_id': theme['id'], 'node_revision_id': node['node_revision_id'],
        'attempt_ids': [created['attempt']['id']],
    })
    assert assessed.status_code == 201, assessed.text
    async with context_client.context_db.session() as session:
        run = await session.get(ExecutionRun, assessed.json()['id'])
    payload = await model_input(SimpleNamespace(db=context_client.context_db), run)
    assert 'print(1)' in json.dumps(payload)
    async with context_client.context_db.session() as session:
        original = await session.get(Practice, practice['id'])
        original.node_revision_id = None
        await session.commit()
    rejected = await context_client.post(f"/nodes/{node['node_id']}/assessments", json={
        'session_id': theme['id'], 'node_revision_id': node['node_revision_id'],
        'attempt_ids': [created['attempt']['id']],
    })
    assert rejected.status_code == 422, rejected.text


async def test_review_rejects_hidden_source_and_archived_space_before_model_call(context_client, tmp_path):
    from src.models import ContentLifecycle

    project, space, _version, _node = await node_context(context_client)
    theme = (await context_client.post(f"/spaces/{space['id']}/sessions", json={'title': 'Old discussion'})).json()['session']
    practice = (await context_client.post(f"/spaces/{space['id']}/practices", json={
        'title': 'Legacy question', 'instructions': 'Explain a value', 'coding_config': {},
    })).json()
    created = await context_client.post(f"/practices/{practice['id']}/attempts", json={
        'mode': 'ai_review', 'request_id': 'closed-origin', 'session_id': theme['id'],
        'submission': {'text': 'My answer'},
    })
    assert created.status_code == 201, created.text
    async with context_client.context_db.session() as session:
        session.add(ContentLifecycle(kind='session', content_id=theme['id'], state='redacted', dependency_digest='0' * 64))
        await session.commit()
    requests = []
    failed = await execute(context_client, tmp_path, created.json()['run']['id'], REVIEW, requests)
    assert failed.status == 'failed' and not requests
    hidden = await context_client.get(f"/practices/{practice['id']}/attempts")
    assert hidden.status_code == 200, hidden.text
    assert hidden.json() == []
    async with context_client.context_db.session() as session:
        (await session.get(Space, space['id'])).status = 'archived'
        await session.commit()
    blocked = await context_client.post(f"/practices/{practice['id']}/attempts", json={
        'mode': 'ai_review', 'request_id': 'archived-space', 'submission': {'text': 'My answer'},
    })
    assert blocked.status_code == 409, blocked.text


async def test_ai_review_rejects_cross_space_session_without_allocating_attempt(context_client):
    project, space, _version, _node = await node_context(context_client)
    practice = (await context_client.post(f"/spaces/{space['id']}/practices", json={
        'title': 'Question', 'instructions': 'Explain a value', 'coding_config': {},
    })).json()
    other_space = (await context_client.post(f"/projects/{project['id']}/spaces", json={
        'name': 'Another learning context', 'capabilities': ['learning'],
    })).json()
    theme = (await context_client.post(f"/spaces/{other_space['id']}/sessions", json={'title': 'Other context'})).json()['session']
    response = await context_client.post(f"/practices/{practice['id']}/attempts", json={
        'mode': 'ai_review', 'request_id': 'foreign-context', 'session_id': theme['id'],
        'submission': {'text': 'My answer'},
    })
    assert response.status_code == 404, response.text
    async with context_client.context_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(PracticeAttempt)) == 0
        assert await session.scalar(select(func.count()).select_from(ExecutionRun)) == 0


async def test_attempt_evidence_rejects_forged_run_link(context_client):
    from src.errors import AppError
    from src.practices.service import require_attempt_access

    project, space, _version, _node = await node_context(context_client)
    practice = (await context_client.post(f"/spaces/{space['id']}/practices", json={
        'title': 'Question', 'instructions': 'Explain a value', 'coding_config': {},
    })).json()
    created = (await context_client.post(f"/practices/{practice['id']}/attempts", json={
        'mode': 'ai_review', 'request_id': 'legit', 'submission': {'text': 'My answer'},
    })).json()
    async with context_client.context_db.session() as session:
        run = await session.get(ExecutionRun, created['run']['id'])
        run.input_data = {**run.input_data, 'attempt_id': 'another-attempt'}
        await session.commit()
        attempt = await session.get(PracticeAttempt, created['attempt']['id'])
        stored_practice = await session.get(Practice, practice['id'])
        with pytest.raises(AppError, match='unavailable'):
            await require_attempt_access(session, attempt, stored_practice, action='reference')
    listing = await context_client.get(f"/practices/{practice['id']}/attempts")
    assert listing.status_code == 404, listing.text


@pytest.mark.parametrize('hidden_source', ['attempt', 'assessment'])
async def test_attempt_history_filters_hidden_sources_and_preserves_visible_entries(context_client, hidden_source):
    project, space, _version, _node = await node_context(context_client)
    themes = []
    for title in ('Hidden source', 'Visible source'):
        created = await context_client.post(f"/spaces/{space['id']}/sessions", json={'title': title})
        assert created.status_code == 201, created.text
        themes.append(created.json()['session'])
    practice = (await context_client.post(f"/spaces/{space['id']}/practices", json={
        'title': 'Shared question', 'instructions': 'Explain a value', 'coding_config': {},
    })).json()
    created_attempts = []
    for index, marker in enumerate(('HIDDEN_HISTORY', 'VISIBLE_HISTORY')):
        theme_id = themes[index]['id'] if index or hidden_source == 'attempt' else None
        created = await context_client.post(f"/practices/{practice['id']}/attempts", json={
            'mode': 'ai_review', 'request_id': marker, 'session_id': theme_id,
            'submission': {'text': f'{marker}_SUBMISSION'},
        })
        assert created.status_code == 201, created.text
        created_attempts.append(created.json())
        async with context_client.context_db.session() as session:
            attempt = await session.get(PracticeAttempt, created.json()['attempt']['id'])
            run = await session.get(ExecutionRun, created.json()['run']['id'])
            attempt.status, run.status = 'succeeded', 'succeeded'
            attempt.stdout, attempt.stderr, attempt.exit_code = f'{marker}_OUTPUT', '', 0
            # Assessment retains its own source even when the Attempt has no Session.
            session.add(Assessment(project_id=project['id'], attempt_id=attempt.id,
                session_id=themes[index]['id'], context_snapshot_id=attempt.context_snapshot_id,
                source_run_id=run.id, kind='tutor_evaluation',
                findings={**REVIEW, 'summary': f'{marker}_FEEDBACK'}))
            await session.commit()
    before = await context_client.get(f"/practices/{practice['id']}/attempts")
    assert before.status_code == 200, before.text
    assert len(before.json()) == 2
    expected_visible = next(row for row in before.json() if row['id'] == created_attempts[1]['attempt']['id'])

    async def hide_body(theme):
        for target in ('archived', 'redacted'):
            state = (await context_client.get(f"/sessions/{theme['id']}/lifecycle")).json()
            preview = await context_client.get(f"/sessions/{theme['id']}/lifecycle-impact", params={
                'operation': 'request_delete' if target == 'redacted' else 'archive',
            })
            assert preview.status_code == 200, preview.text
            changed = await context_client.post(f"/content-lifecycle/session/{theme['id']}", json={
                'state': target, 'expected_revision': state['revision'],
                'expected_session_revision': state['session_revision'],
                'dependency_digest': preview.json()['dependency_digest'],
            })
            assert changed.status_code == 200, changed.text

    await hide_body(themes[0])
    mixed = await context_client.get(f"/practices/{practice['id']}/attempts")
    assert mixed.status_code == 200, mixed.text
    assert mixed.json() == [expected_visible]
    assert 'HIDDEN_HISTORY' not in mixed.text
    assert mixed.json()[0]['assessment']['findings']['summary'] == 'VISIBLE_HISTORY_FEEDBACK'
    await hide_body(themes[1])
    hidden = await context_client.get(f"/practices/{practice['id']}/attempts")
    assert hidden.status_code == 200, hidden.text
    assert hidden.json() == []
    async with context_client.context_db.session() as session:
        assert await session.scalar(select(func.count()).select_from(PracticeAttempt)) == 2
        assert await session.scalar(select(func.count()).select_from(Assessment)) == 2
        assert await session.scalar(select(func.count()).select_from(ExecutionRun)) == 2
        assert await session.scalar(select(func.count()).select_from(UsageRecord)) == 0


@pytest.mark.parametrize('foreign_project', [False, True])
async def test_attempt_history_rejects_foreign_session_instead_of_filtering(context_client, foreign_project):
    from src.models import ContentLifecycle

    project, space, _version, _node = await node_context(context_client)
    practice = (await context_client.post(f"/spaces/{space['id']}/practices", json={
        'title': 'Question', 'instructions': 'Explain a value', 'coding_config': {},
    })).json()
    created = await context_client.post(f"/practices/{practice['id']}/attempts", json={
        'mode': 'ai_review', 'request_id': 'owned-attempt', 'submission': {'text': 'OWNED_ANSWER'},
    })
    assert created.status_code == 201, created.text
    other_project = (await context_client.post('/projects', json={'title': 'Other project'})).json() if foreign_project else project
    other_space = (await context_client.post(f"/projects/{other_project['id']}/spaces", json={
        'name': 'Other Space', 'capabilities': ['learning'],
    })).json()
    foreign_theme = (await context_client.post(f"/spaces/{other_space['id']}/sessions", json={
        'title': 'Foreign source',
    })).json()['session']
    async with context_client.context_db.session() as session:
        attempt = await session.get(PracticeAttempt, created.json()['attempt']['id'])
        attempt.session_id = foreign_theme['id']
        session.add(ContentLifecycle(kind='session', content_id=foreign_theme['id'], state='redacted',
                                     dependency_digest='0' * 64))
        await session.commit()
    listing = await context_client.get(f"/practices/{practice['id']}/attempts")
    assert listing.status_code == 404, listing.text
    assert listing.json()['error']['code'] == 'CONTEXT_UNAVAILABLE'
    assert 'OWNED_ANSWER' not in listing.text


async def test_node_practice_generate_retries_once_after_max_output_tokens_and_repairs_latex(context_client, tmp_path):
    from src.models import RunEvent

    context = await node_context(context_client)
    _project, space, version, node = context
    requested = await context_client.post(f"/nodes/{node['node_id']}/practices/generate", json={
        **generation_body(space, version, node, request_id='latex-retry'),
        'interaction': True,
    })
    assert requested.status_code == 201, requested.text
    run_id = requested.json()['id']
    requests = []
    # Attempt 2 intentionally uses single-backslash LaTeX commands inside a fenced JSON object.
    latex_payload = (
        '```json\n'
        '{"type":"quiz","title":"向量与线性组合练习",'
        '"instructions":"结合 $\\vec{u}_1$ 与 $\\vec{u}_2$ 理解线性组合。", '
        '"difficulty":2,'
        '"interaction_config":{"schema_version":1,"definition":{"steps":['
        '{"id":"s1","kind":"choice_prediction","prompt":"若 $\\vec{v} = 2\\vec{u}_1 + \\frac{1}{2}\\vec{u}_2$，向量 $\\begin{bmatrix}2 \\\\ 1\\end{bmatrix}$ 属于哪种组合？",'
        '"choices":[{"id":"a","label":"线性组合 $\\vec{a} \\cdot \\vec{b}$"},{"id":"b","label":"非线性变换"}]}'
        '],"files":[]},"grading":{"s1":{"answer":"a"}}}}\n'
        '```'
    ).replace('\\\\', '\\')

    def response(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return httpx.Response(200, json={
                'id': 'provider-truncated',
                'status': 'incomplete',
                'incomplete_details': {'reason': 'max_output_tokens'},
                'output': [
                    {'type': 'reasoning', 'summary': [{'type': 'summary_text', 'text': 'long reasoning'}]},
                    {'type': 'message', 'content': [{'type': 'output_text', 'text': '{"type":"quiz","title":"truncated'}]},
                ],
                'usage': {'input_tokens': 700, 'output_tokens': 4096},
            })
        return httpx.Response(200, json={
            'id': 'provider-retry-ok',
            'status': 'completed',
            'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': latex_payload}]}],
            'usage': {'input_tokens': 750, 'output_tokens': 420},
        })

    gateway = Gateway(context_client.context_db, api_key='test', transport=httpx.MockTransport(response))
    worker = Worker(context_client.context_db, data_dir=tmp_path, gateway=gateway)
    assert await worker.claim() == run_id
    await worker.execute(run_id)
    async with context_client.context_db.session() as session:
        run = await session.get(ExecutionRun, run_id)
        events = list(await session.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)))
    assert run.status == 'succeeded', run.error
    assert len(requests) == 2
    assert all(req.get('text') == {'format': {'type': 'json_object'}} for req in requests)
    event_types = [ev.type for ev in events]
    assert 'model_incomplete' in event_types
    assert 'model_retry' in event_types
    practice = (await context_client.get(f"/practices/{run.result['practice_id']}")).json()
    assert '\\vec{u}_1' in practice['instructions']
    interaction = (await context_client.get(f"/practices/{run.result['practice_id']}/interaction")).json()
    step = interaction['definition']['steps'][0]
    assert '\\frac{1}{2}' in step['prompt']
    assert '\\begin{bmatrix}' in step['prompt']
    assert '\\cdot' in step['choices'][0]['label']


@pytest.mark.parametrize('failure_mode', ['max_output_tokens', 'content_filter', 'schema_invalid'])
async def test_node_practice_generate_surfaces_real_failure_in_error_and_events(context_client, tmp_path, failure_mode):
    from src.models import RunEvent

    context = await node_context(context_client)
    requested = await generate(context_client, context, request_id=f'fail-{failure_mode}')
    assert requested.status_code == 201, requested.text
    run_id = requested.json()['id']
    requests = []

    def response(request):
        requests.append(json.loads(request.content))
        if failure_mode == 'max_output_tokens':
            return httpx.Response(200, json={
                'id': f'resp-trunc-{len(requests)}',
                'status': 'incomplete',
                'incomplete_details': {'reason': 'max_output_tokens'},
                'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': '{"title":"cut'}]}],
                'usage': {'input_tokens': 500, 'output_tokens': 4096},
            })
        if failure_mode == 'content_filter':
            return httpx.Response(200, json={
                'id': 'resp-filter',
                'status': 'incomplete',
                'incomplete_details': {'reason': 'content_filter'},
                'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': ''}]}],
                'usage': {'input_tokens': 100, 'output_tokens': 10},
            })
        return httpx.Response(200, json={
            'id': f'resp-schema-{len(requests)}',
            'status': 'completed',
            'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': '{"type":"quiz","title":"缺题干"}'}]}],
            'usage': {'input_tokens': 100, 'output_tokens': 30},
        })

    gateway = Gateway(context_client.context_db, api_key='test', transport=httpx.MockTransport(response))
    worker = Worker(context_client.context_db, data_dir=tmp_path, gateway=gateway)
    assert await worker.claim() == run_id
    await worker.execute(run_id)
    async with context_client.context_db.session() as session:
        run = await session.get(ExecutionRun, run_id)
        events = list(await session.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)))
    assert run.status == 'failed'
    assert run.error != 'Practice generation or review did not complete.'
    event_types = [ev.type for ev in events]
    if failure_mode == 'max_output_tokens':
        assert len(requests) == 2
        assert 'max_output_tokens' in run.error
        assert 'model_incomplete' in event_types and 'model_retry' in event_types
    elif failure_mode == 'content_filter':
        assert len(requests) == 1
        assert 'content_filter' in run.error
        assert 'model_incomplete' in event_types
    else:
        assert len(requests) == 2
        assert 'instructions' in run.error
        assert 'model_output_invalid' in event_types and 'model_retry' in event_types


async def test_node_practice_generate_surfaces_provider_timeout_without_swallowing(context_client, tmp_path):
    from src.models import RunEvent

    context = await node_context(context_client)
    requested = await generate(context_client, context, request_id='fail-timeout')
    assert requested.status_code == 201, requested.text
    run_id = requested.json()['id']

    def fail_timeout(request):
        raise httpx.ReadTimeout('provider read timed out after 180s')

    gateway = Gateway(context_client.context_db, api_key='test', transport=httpx.MockTransport(fail_timeout))
    worker = Worker(context_client.context_db, data_dir=tmp_path, gateway=gateway)
    assert await worker.claim() == run_id
    await worker.execute(run_id)
    async with context_client.context_db.session() as session:
        run = await session.get(ExecutionRun, run_id)
        events = list(await session.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)))
    assert run.status == 'failed'
    assert run.error != 'Practice generation or review did not complete.'
    assert any(ev.type == 'model_call_failed' for ev in events)
