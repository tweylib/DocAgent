import json
import pytest
from fastapi.testclient import TestClient

from docagent.api import create_app
from docagent.future_language import DialectText
from docagent.provider import ProviderError
from docagent.role_fallback import role_fallback, GENERAL_MESSAGE
from tests.test_roles import RoleModel, payload


@pytest.mark.parametrize('role,phrase', [
    ('DÉVELOPPEUSE WEB', 'développement logiciel'),
    ('Ingénieur logiciel', 'développement logiciel'),
    ('Software engineer', 'développement logiciel'),
    ('Data scientist', 'métiers de la donnée'),
    ('Analyste de données', 'métiers de la donnée'),
    ('Enseignante', 'pédagogiques'),
    ('Graphiste', 'création'),
    ('Infirmière', 'relation humaine'),
])
def test_message_is_selected_from_confirmed_role(role, phrase):
    result = role_fallback(role)
    assert result['kind'] == 'role_fallback'
    assert result['role'] == role
    assert phrase in result['content']
    assert 'prédéfini' in result['notice']
    assert 'uniquement du métier' in result['notice']


@pytest.mark.parametrize('role', ['Électricien', 'Métier inconnu', 'Candidature'])
def test_unknown_roles_use_a_general_message_without_substring_matches(role):
    assert role_fallback(role)['content'] == GENERAL_MESSAGE


class UnavailableModel:
    provider = 'test'

    def __init__(self, code):
        self.calls = 0
        self.code = code

    def structured(self, messages, schema):
        self.calls += 1
        raise ProviderError('private-provider-body', self.code, True)


@pytest.mark.parametrize('code', ['quota', 'invalid_schema', 'http_error', 'timeout',
    'connection', 'authentication', 'configuration', 'model_unavailable', 'demo_mode'])
def test_provider_failure_returns_role_message_without_another_model_call(tmp_path, code):
    model = UnavailableModel(code)
    client = TestClient(create_app(llm=model, database=tmp_path/'fallback.sqlite3'))
    response = client.post('/api/roles/project', json=payload())
    assert response.status_code == 200
    data = response.json()
    assert data == role_fallback('Ingénieur logiciel')
    assert model.calls == 1  # No future-language or fallback generation call.
    assert set(data) == {'kind', 'role', 'content', 'notice'}
    assert 'private-provider-body' not in response.text
    assert client.get('/api/museum/cards').json()['cards'] == []


def test_fallback_ignores_year_skills_interests_tasks_and_ai_attitude(tmp_path):
    model = UnavailableModel('quota')
    client = TestClient(create_app(llm=model, database=tmp_path/'fallback.sqlite3'))
    first = client.post('/api/roles/project', json=payload()).json()
    changed = payload(2046)
    changed['profile'].update(skills=['private-skill'], interests=['private-interest'],
        tasks='private-task', ai_attitude='curious')
    second = client.post('/api/roles/project', json=changed).json()
    assert first == second
    assert 'private-' not in json.dumps(second)


@pytest.mark.parametrize('invalid', ['consent', 'year', 'role'])
def test_fallback_does_not_bypass_request_validation(tmp_path, invalid):
    model = UnavailableModel('quota')
    client = TestClient(create_app(llm=model, database=tmp_path/'fallback.sqlite3'))
    data = payload()
    if invalid == 'consent':
        data['consent'] = False
    elif invalid == 'year':
        data['year'] = 2047
    else:
        data['profile']['role'] = '   '
    assert client.post('/api/roles/project', json=data).status_code == 422
    assert model.calls == 0


def test_extraction_failure_is_not_presented_as_a_guessed_role(tmp_path):
    model = UnavailableModel('quota')
    client = TestClient(create_app(llm=model, database=tmp_path/'fallback.sqlite3'))
    response = client.post('/api/roles/extract', json={'text':'Un CV fictif pour vérifier le comportement.', 'consent':True})
    assert response.status_code == 503
    assert response.json()['code'] == 'quota'
    assert 'kind' not in response.json()


def test_future_language_failure_keeps_successful_projection(tmp_path):
    class FutureUnavailable(RoleModel):
        def structured(self, messages, schema):
            if schema is DialectText:
                raise ProviderError('private-provider-body', 'quota', True)
            return super().structured(messages, schema)

    client = TestClient(create_app(llm=FutureUnavailable(), database=tmp_path/'roles.sqlite3'))
    data = client.post('/api/roles/project', json=payload()).json()
    assert data['kind'] == 'role_scenario'
    assert data['projection']['outlook']
    assert data['future_error_code'] == 'quota'


def test_internal_programming_errors_are_not_hidden_as_a_model_fallback(tmp_path):
    class BrokenModel:
        provider = 'test'

        def structured(self, messages, schema):
            raise RuntimeError('internal failure')

    client = TestClient(create_app(llm=BrokenModel(), database=tmp_path/'roles.sqlite3'), raise_server_exceptions=False)
    assert client.post('/api/roles/project', json=payload()).status_code == 500
