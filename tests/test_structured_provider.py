import json

import httpx
import pytest

import config
from docagent.provider import LLM, ProviderError
from docagent.roles import RoleProjection, ExtractedProfile


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(config, 'PROVIDER', 'groq')
    monkeypatch.setattr(config, 'LLM_MODEL', 'openai/gpt-oss-20b')
    monkeypatch.setattr(config, 'API_KEY', 'test-key')
    monkeypatch.setattr(config, 'BASE_URL', 'https://provider.test/v1')
    real_client = httpx.Client

    def install(handler):
        monkeypatch.setattr(httpx, 'Client', lambda **kwargs:
            real_client(transport=httpx.MockTransport(handler)))

    return install


def projection():
    return {
        'title': 'Développer en 2040',
        'outlook': 'Dans ce scénario fictif, les outils pourraient évoluer et la vérification resterait utile.',
        'changes': ['Des outils pourraient assister la rédaction.', 'La vérification pourrait évoluer.'],
        'human_strengths': ['Comprendre les besoins.'],
        'actions': [
            {'skill': 'Tests', 'why': 'Vérifier les résultats.', 'first_step': 'Écrire un test simple.'},
            {'skill': 'Conception', 'why': 'Comprendre les besoins.', 'first_step': 'Décrire un besoin concret.'}],
        'assumptions': ['Les outils restent disponibles.', 'Le métier continue à évoluer.'],
        'uncertainty': 'Ce scénario ne prédit pas une trajectoire individuelle.',
        'playful_note': 'Le café garde son rôle de soutien.'}


def answer(data):
    return httpx.Response(200, json={'choices': [{'message': {
        'content': json.dumps(data)}, 'finish_reason': 'stop'}]})


@pytest.mark.parametrize('model', ['openai/gpt-oss-20b', 'openai/gpt-oss-120b'])
def test_projection_requests_strict_structure_and_validates_original_bounds(provider, monkeypatch, model):
    monkeypatch.setattr(config, 'LLM_MODEL', model)
    original_schema = RoleProjection.model_json_schema()
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        response_format = payload['response_format']
        assert response_format['type'] == 'json_schema'
        assert response_format['json_schema']['strict'] is True
        wire = response_format['json_schema']['schema']
        assert set(wire['required']) == set(wire['properties'])
        assert wire['additionalProperties'] is False
        changes = wire['properties']['changes']
        # Groq can reject content bounds after generation; Pydantic still enforces them.
        assert 'minItems' not in changes
        assert 'minItems' in changes['description']
        assert wire['$defs']['SkillAction']['additionalProperties'] is False
        assert set(wire['$defs']['SkillAction']['required']) == {'skill', 'why', 'first_step'}
        return answer(projection())

    provider(handler)
    assert LLM().structured([{'role': 'user', 'content': 'Un profil fictif.'}], RoleProjection).actions
    assert len(calls) == 1
    assert RoleProjection.model_json_schema() == original_schema
    assert original_schema['properties']['changes']['minItems'] == 2


def test_extraction_requires_default_fields_but_keeps_nullable_role(provider):
    def handler(request):
        wire = json.loads(request.content)['response_format']['json_schema']['schema']
        assert set(wire['required']) == {'role', 'skills', 'interests', 'missing'}
        assert {'type': 'null'} in wire['properties']['role']['anyOf']
        assert 'default' not in wire['properties']['role']
        return answer({'role': None, 'skills': [], 'interests': [], 'missing': []})

    provider(handler)
    assert LLM().structured([], ExtractedProfile).role is None


@pytest.mark.parametrize('provider_name,model', [
    ('groq', 'other-model'), ('gemini', 'gemini-model'), ('compatible', 'custom-model')])
def test_other_models_keep_json_object_mode(provider, monkeypatch, provider_name, model):
    monkeypatch.setattr(config, 'PROVIDER', provider_name)
    monkeypatch.setattr(config, 'LLM_MODEL', model)

    def handler(request):
        payload = json.loads(request.content)
        assert payload['response_format'] == {'type': 'json_object'}
        assert 'reasoning_effort' not in payload
        return answer(projection())

    provider(handler)
    assert LLM().structured([], RoleProjection).actions


def test_one_change_is_repaired_once_without_logging_generated_text(provider, caplog):
    calls = []
    invalid = projection()
    invalid['changes'] = ['private-source-fragment']

    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        if len(calls) == 1:
            return answer(invalid)
        repair = payload['messages'][-3:-1]
        assert repair[0]['role'] == 'assistant'
        assert json.loads(repair[0]['content']) == invalid
        assert 'changes' in repair[1]['content']
        assert 'min_length' in repair[1]['content']
        assert 'private-source-fragment' not in repair[1]['content']
        return answer(projection())

    provider(handler)
    assert len(LLM().structured([], RoleProjection).changes) == 2
    assert len(calls) == 2
    assert 'private-source-fragment' not in caplog.text


def test_persistently_invalid_projection_is_rejected_after_one_repair(provider):
    calls = []
    invalid = projection()
    invalid['changes'] = ['Un seul changement.']

    def handler(request):
        calls.append(request)
        return answer(invalid)

    provider(handler)
    with pytest.raises(ProviderError) as caught:
        LLM().structured([], RoleProjection)
    assert caught.value.code == 'invalid_schema'
    assert len(calls) == 2


@pytest.mark.parametrize('during_repair', [False, True])
def test_quota_is_not_retried_or_hidden_by_schema_repair(provider, during_repair):
    calls = []

    def handler(request):
        calls.append(request)
        if during_repair and len(calls) == 1:
            invalid = projection()
            invalid['changes'] = []
            return answer(invalid)
        return httpx.Response(429, text='private-provider-body')

    provider(handler)
    with pytest.raises(ProviderError) as caught:
        LLM().structured([], RoleProjection)
    assert caught.value.code == 'quota'
    assert 'private-provider-body' not in str(caught.value)
    assert len(calls) == (2 if during_repair else 1)


@pytest.mark.parametrize('error', [
    {'code': 'json_validate_failed', 'message': 'private-CV-text', 'failed_generation': 'private-CV-text'},
    {'message': 'Generated JSON does not match the expected schema. private-CV-text'},
    {'message': 'Failed to generate JSON. private-CV-text'},
    {'param': 'response_format.json_schema.schema', 'message': 'private-CV-text'}])
def test_groq_generation_400_uses_one_validated_json_fallback(provider, error, caplog):
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        if len(calls) == 1:
            assert payload['response_format']['type'] == 'json_schema'
            return httpx.Response(400, json={'error': error})
        assert payload['response_format'] == {'type': 'json_object'}
        assert 'Schéma de validation' in payload['messages'][-1]['content']
        assert 'private-CV-text' not in json.dumps(payload, ensure_ascii=False)
        return answer(projection())

    provider(handler)
    assert LLM().structured([], RoleProjection).changes
    assert len(calls) == 2
    assert 'category=invalid_schema' in caplog.text
    assert 'private-CV-text' not in caplog.text


def test_json_fallback_still_rejects_incomplete_projection_without_third_call(provider):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(400, json={'error': {'code': 'json_validate_failed'}})
        invalid = projection()
        invalid['changes'] = ['Un seul changement.']
        return answer(invalid)

    provider(handler)
    with pytest.raises(ProviderError) as caught:
        LLM().structured([], RoleProjection)
    assert caught.value.code == 'invalid_schema'
    assert len(calls) == 2


@pytest.mark.parametrize('first_is_http_error', [False, True])
def test_http_failure_and_pydantic_failure_share_one_repair_budget(provider, first_is_http_error):
    calls = []

    def handler(request):
        calls.append(request)
        if not first_is_http_error and len(calls) == 1:
            invalid = projection()
            invalid['actions'] = []
            return answer(invalid)
        return httpx.Response(400, json={'error': {
            'code': 'json_validate_failed', 'failed_generation': 'private-CV-text'}})

    provider(handler)
    with pytest.raises(ProviderError) as caught:
        LLM().structured([], RoleProjection)
    assert caught.value.code == 'invalid_schema'
    assert 'modèle configuré' not in str(caught.value)
    assert 'private-CV-text' not in str(caught.value)
    assert len(calls) == 2


def test_quota_on_json_fallback_stops_immediately(provider):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(400, json={'error': {'code': 'json_validate_failed'}})
        return httpx.Response(429, text='private-provider-body')

    provider(handler)
    with pytest.raises(ProviderError) as caught:
        LLM().structured([], RoleProjection)
    assert caught.value.code == 'quota'
    assert len(calls) == 2


@pytest.mark.parametrize('body', [
    {'error': {'code': 'unrelated_error', 'param': 'model', 'message': 'private-CV-text'}},
    {'error': 'private-CV-text'}, {'error': ['private-CV-text']}, ['private-CV-text']])
def test_unrelated_400_is_not_retried_or_exposed(provider, body, caplog):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(400, json=body)

    provider(handler)
    with pytest.raises(ProviderError) as caught:
        LLM().structured([], RoleProjection)
    assert caught.value.code == 'http_error'
    assert len(calls) == 1
    assert 'private-CV-text' not in str(caught.value) + caplog.text


def test_non_json_400_is_not_retried_or_exposed(provider):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(400, text='private-provider-body')

    provider(handler)
    with pytest.raises(ProviderError) as caught:
        LLM().structured([], RoleProjection)
    assert caught.value.code == 'http_error'
    assert 'private-provider-body' not in str(caught.value)
    assert len(calls) == 1


@pytest.mark.parametrize('provider_name,structured', [('gemini', True), ('groq', False)])
def test_groq_schema_fallback_is_scoped_to_structured_groq_requests(provider, monkeypatch, provider_name, structured):
    monkeypatch.setattr(config, 'PROVIDER', provider_name)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(400, json={'error': {'code': 'json_validate_failed'}})

    provider(handler)
    with pytest.raises(ProviderError) as caught:
        if structured:
            LLM().structured([], RoleProjection)
        else:
            LLM().complete([])
    assert caught.value.code == 'http_error'
    assert len(calls) == 1


def test_context_size_error_is_actionable_and_not_retried(provider):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(400, json={'error': {
            'code': 'context_length_exceeded', 'message': 'private-CV-text'}})

    provider(handler)
    with pytest.raises(ProviderError) as caught:
        LLM().structured([], RoleProjection)
    assert caught.value.code == 'input_limit'
    assert 'Raccourcissez' in str(caught.value)
    assert 'private-CV-text' not in str(caught.value)
    assert len(calls) == 1
