"""Real API/state regression for bounded interactive practice, without a model."""
import json

import pytest
from test_contextual_learning import context_client as context_client
from test_node_practice import node_context


def config():
    return {"schema_version": 1, "definition": {"steps": [
        {"id": "predict", "kind": "choice_prediction", "prompt": "预测输出", "choices": [
            {"id": "a", "label": "5"}, {"id": "b", "label": "6"}]},
        {"id": "edit", "kind": "code_task", "prompt": "改为输出6", "file_ids": ["main"]}],
        "files": [{"id": "main", "path": "hello.cpp", "language": "cpp", "starter_text": "int main(){return 5;}"}]},
        "grading": {"predict": {"answer": "a"}, "edit": {"required_fragments": ["return 6"]}}}


async def make(client, configuration=None):
    project, space, version, node = await node_context(client)
    response = await client.post(f"/spaces/{space['id']}/practices", json={"type": "quiz", "title": "预测并修改",
        "instructions": "动手验证理解", "node_id": node['node_id'], "node_revision_id": node['node_revision_id'],
        "interaction_config": configuration or config()})
    assert response.status_code == 201, response.text
    return response.json(), space


async def test_interaction_get_is_readonly_and_private_grading_never_public(context_client):
    practice, _ = await make(context_client)
    detail = await context_client.get(f"/practices/{practice['id']}/interaction")
    assert detail.status_code == 200, detail.text
    assert "grading" not in json.dumps(detail.json())
    one = (await context_client.get(f"/practices/{practice['id']}/workspace")).json()
    two = (await context_client.get(f"/practices/{practice['id']}/workspace")).json()
    assert one == two and one['revision'] == 0
    assert one['state']['files']['main'] == 'int main(){return 5;}'
    assert 'grading' not in json.dumps(practice)


async def test_workspace_cas_and_step_check_idempotency(context_client):
    practice, _ = await make(context_client)
    base = f"/practices/{practice['id']}"
    initial = (await context_client.get(base + '/workspace')).json()
    state = initial['state']
    state['responses']['predict'] = 'a'
    saved = await context_client.put(base + '/workspace', json={'expected_revision': 0, 'state': state})
    assert saved.status_code == 200, saved.text
    assert saved.json()['revision'] == 1
    assert (await context_client.put(base + '/workspace', json={'expected_revision': 0, 'state': state})).status_code == 409
    body = {'expected_revision': 1, 'step_id': 'predict', 'response': 'a', 'request_id': 'check-once'}
    checked = await context_client.post(base + '/interaction/check', json=body)
    assert checked.status_code == 200, checked.text
    assert checked.json()['passed'] is True
    assert (await context_client.post(base + '/interaction/check', json=body)).json() == checked.json()
    body['response'] = 'b'
    assert (await context_client.post(base + '/interaction/check', json=body)).status_code == 409


@pytest.mark.parametrize('path', ['../private', 'C:/secret', '/absolute', 'a/../b', '\\\\host\\share'])
async def test_internal_file_labels_reject_traversal(context_client, path):
    _, space, _, _ = await node_context(context_client)
    bad = config()
    bad['definition']['files'][0]['path'] = path
    response = await context_client.post(f"/spaces/{space['id']}/practices", json={
        'type': 'quiz', 'title': 'bad', 'instructions': 'bad', 'interaction_config': bad})
    assert response.status_code == 422


async def test_unknown_files_steps_and_stale_assist_refused_without_run(context_client):
    practice, _ = await make(context_client)
    base = f"/practices/{practice['id']}"
    state = (await context_client.get(base+'/workspace')).json()['state']
    state['files']['outside'] = 'PRIVATE'
    assert (await context_client.put(base+'/workspace', json={'expected_revision': 0, 'state': state})).status_code == 422
    assist = await context_client.post(base+'/assist', json={'expected_revision': 5, 'step_id': 'edit',
        'action': 'hint', 'file_id': 'main', 'selected_text': '', 'question': '', 'request_id': 'stale'})
    assert assist.status_code == 409


async def test_assist_has_no_private_grading_and_edit_accept_is_atomic_idempotent(context_client, tmp_path):
    from test_node_practice import execute
    from test_practice_conversation import start_practice

    practice, space = await make(context_client)
    discussion = await start_practice(context_client, practice, space)
    base = f"/practices/{practice['id']}"
    state = (await context_client.get(base+'/workspace')).json()['state']
    saved = (await context_client.put(base+'/workspace', json={'expected_revision': 0, 'state': state})).json()
    run = await context_client.post(base+'/assist', json={'expected_revision': saved['revision'], 'step_id': 'edit',
        'action': 'suggest_change', 'file_id': 'main', 'selected_text': 'return 5', 'question': '帮我修改', 'request_id': 'suggest',
        'session_id': discussion['session']['id'], 'expected_session_revision': discussion['session']['revision'],
        'expected_activity_revision': discussion['revision']})
    assert run.status_code == 201, run.text
    requests = []
    completed = await execute(context_client, tmp_path, run.json()['id'], {'message': '建议供你检查，尚未执行。',
        'changes': [{'file_id': 'main', 'text': 'int main(){return 6;}'}]}, requests)
    assert completed.status == 'succeeded', completed.error
    assert 'grading' not in json.dumps(requests[0]['input'])
    assert 'required_fragments' not in json.dumps(requests[0]['input'])
    proposal = (await context_client.get(base+'/interaction')).json()['proposals'][0]
    assert proposal['status'] == 'proposed'
    assert (await context_client.get(base+'/workspace')).json() == saved
    decision = {'expected_revision': 1, 'decision': 'accept', 'request_id': 'accept-once'}
    result = await context_client.post(base+f"/edit-proposals/{proposal['id']}/decision", json=decision)
    assert result.status_code == 200, result.text
    assert result.json()['state']['files']['main'] == 'int main(){return 6;}'
    assert result.json()['revision'] == 2
    assert (await context_client.post(base+f"/edit-proposals/{proposal['id']}/decision", json=decision)).json() == result.json()
    public_run = (await context_client.get('/runs/'+run.json()['id'])).json()
    assert 'grading' not in json.dumps(public_run)


async def test_late_proposal_cannot_overwrite_newer_files(context_client, tmp_path):
    from test_node_practice import execute
    from test_practice_conversation import start_practice

    practice, space = await make(context_client)
    discussion = await start_practice(context_client, practice, space)
    base = f"/practices/{practice['id']}"
    state = (await context_client.get(base+'/workspace')).json()['state']
    run = (await context_client.post(base+'/assist', json={'expected_revision': 0, 'step_id': 'edit',
        'action': 'suggest_change', 'file_id': 'main', 'request_id': 'old',
        'session_id': discussion['session']['id'], 'expected_session_revision': discussion['session']['revision'],
        'expected_activity_revision': discussion['revision']})).json()
    state['files']['main'] = 'int main(){return 7;}'
    saved = (await context_client.put(base+'/workspace', json={'expected_revision': 0, 'state': state})).json()
    completed = await execute(context_client, tmp_path, run['id'], {'message': '原草稿建议',
        'changes': [{'file_id': 'main', 'text': 'int main(){return 6;}'}]}, [])
    assert completed.status == 'succeeded', completed.error
    proposal = (await context_client.get(base+'/interaction')).json()['proposals'][0]
    rejected = await context_client.post(base+f"/edit-proposals/{proposal['id']}/decision", json={
        'expected_revision': 1, 'decision': 'accept', 'request_id': 'late'})
    assert rejected.status_code == 409
    assert (await context_client.get(base+'/workspace')).json() == saved


async def test_generation_saves_private_definition_without_answer_egress(context_client, tmp_path):
    from test_node_practice import execute, generation_body
    _, space, version, node = await node_context(context_client)
    run = await context_client.post(f"/nodes/{node['node_id']}/practices/generate", json={
        **generation_body(space, version, node), 'interaction': True})
    assert run.status_code == 201, run.text
    output = {'type': 'coding', 'title': '多步练习', 'instructions': '先预测再修改', 'difficulty': 1, 'interaction_config': config()}
    completed = await execute(context_client, tmp_path, run.json()['id'], output, [])
    assert completed.status == 'succeeded', completed.error
    assert 'grading' not in json.dumps(completed.result)
    practice = (await context_client.get('/practices/'+completed.result['practice_id'])).json()
    assert practice['interaction_config'] == {'schema_version': 1}
    assert 'grading' not in json.dumps(practice)


async def test_interactive_review_retry_keeps_original_revision_and_public_definition(context_client):
    from src.models import ContextSnapshot, ExecutionRun, PracticeAttempt
    practice, _ = await make(context_client)
    base = f"/practices/{practice['id']}"
    state = (await context_client.get(base+'/workspace')).json()['state']
    state['responses']['predict'] = 'a'
    await context_client.put(base+'/workspace', json={'expected_revision': 0, 'state': state})
    body = {'mode': 'interactive_review', 'submission': {'workspace_revision': 1}, 'request_id': 'review-once'}
    first = await context_client.post(base+'/attempts', json=body)
    assert first.status_code == 201, first.text
    async with context_client.context_db.session() as db:
        run = await db.get(ExecutionRun, first.json()['run']['id'])
        snap = await db.get(ContextSnapshot, run.context_snapshot_id)
        assert snap.resolved_context['practice']['interaction']['steps'][0]['choices'][0]['label'] == '5'
        assert 'grading' not in json.dumps(snap.resolved_context)
        attempt = await db.get(PracticeAttempt, first.json()['attempt']['id'])
        assert attempt.submission['workspace_revision'] == 1
    state['files']['main'] = 'newer edit'
    await context_client.put(base+'/workspace', json={'expected_revision': 1, 'state': state})
    repeated = await context_client.post(base+'/attempts', json=body)
    assert repeated.status_code == 201, repeated.text
    assert repeated.json()['run']['id'] == first.json()['run']['id']


async def test_prediction_rejects_uncheckable_array_answer(context_client):
    _, space, _, _ = await node_context(context_client)
    invalid = config()
    invalid['grading']['predict']['answer'] = ['a']
    response = await context_client.post(f"/spaces/{space['id']}/practices", json={
        'type': 'quiz', 'title': '单选', 'instructions': '预测', 'interaction_config': invalid})
    assert response.status_code == 422


async def test_valid_full_size_workspace_can_be_submitted_for_review(context_client):
    large = config()
    large['definition']['files'] = [{'id': f'f{i}', 'path': f'f{i}.cpp', 'language': 'cpp', 'starter_text': 'x'*25000} for i in range(4)]
    large['definition']['steps'][1]['file_ids'] = [f'f{i}' for i in range(4)]
    practice, _ = await make(context_client, large)
    response = await context_client.post(f"/practices/{practice['id']}/attempts", json={
        'mode': 'interactive_review', 'submission': {'workspace_revision': 0}, 'request_id': 'full-size'})
    assert response.status_code == 201, response.text
    assert sum(map(len, response.json()['attempt']['submission']['state']['files'].values())) == 100000


async def test_assist_empty_question_uses_action_fallback_for_memory_retrieval(context_client, monkeypatch):
    from test_practice_conversation import start_practice

    from src.memory import retrieval

    practice, space = await make(context_client)
    discussion = await start_practice(context_client, practice, space)
    queries: list[str] = []
    original_retrieve = retrieval.retrieve

    async def spy_retrieve(session, data_dir, query, **kwargs):
        queries.append(query)
        return await original_retrieve(session, data_dir, query, **kwargs)

    monkeypatch.setattr(retrieval, 'retrieve', spy_retrieve)
    response = await context_client.post(f"/practices/{practice['id']}/assist", json={
        'expected_revision': 0, 'step_id': 'edit', 'action': 'hint', 'file_id': 'main',
        'selected_text': '', 'question': '   ', 'request_id': 'empty-hint-fallback',
        'session_id': discussion['session']['id'], 'expected_session_revision': discussion['session']['revision'],
        'expected_activity_revision': discussion['revision']})
    assert response.status_code == 201, response.text
    assert queries == ['请给我提示']
    assert response.json()['message']['content'] == '请给我提示'
