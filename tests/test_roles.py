import json
from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient
from docagent.api import create_app
from docagent.provider import LLM, ProviderError
from docagent.roles import ExtractedProfile, RoleProjection, redact_contacts
from docagent.future_language import DialectText

CV='Ingénieur logiciel\nPython, tests automatisés, architecture.\nIntérêts : accessibilité.\nContact : test@example.org +33 6 12 34 56 78'
PROJECTION={
    'title':'Ingénierie logicielle en 2040 : concevoir et vérifier',
    'outlook':'Dans ce scénario exploratoire, le métier continue avec davantage de vérification, de conception et de contrôle des outils. Le profil conserve une expertise utile.',
    'changes':['Des assistants peuvent proposer des ébauches de code.','La vérification des résultats devient une tâche importante.'],
    'human_strengths':['Comprendre le besoin et expliquer les arbitrages.'],
    'actions':[{'skill':'Vérification','why':'Garder la maîtrise des résultats proposés.','first_step':'Comparer un résultat automatique à un test écrit à la main.'},
               {'skill':'Architecture','why':'Relier les choix techniques aux besoins.','first_step':'Documenter les choix d’un petit projet.'}],
    'assumptions':['Les outils restent présents dans ce scénario.','Le métier évolue sans disparition certaine.'],
    'uncertainty':'Cette projection ne mesure pas la probabilité d’un emploi ou la trajectoire personnelle.',
    'playful_note':'Le point-virgule reste discret, votre jugement beaucoup moins.'
}


class RoleModel:
    provider='test'
    def __init__(self):
        self.calls=[]
        self.invent=False
    def structured(self,messages,schema):
        data=json.loads(messages[-1]['content']);self.calls.append(data)
        if schema is DialectText:
            return DialectText(text='Mode futur-brouillon : le taf continue. Concevoir, vérifier, garder la main sur les outils : voilà où le rôle met le turbo. L’expertise du profil ? Toujours dans le game, pas mise au placard.')
        if schema is ExtractedProfile:
            return ExtractedProfile(role={'value':'Ingénieur logiciel','quote':'Ingénieur logiciel'},
                skills=[{'value':'Python','quote':'Python, tests automatisés, architecture.'},
                    {'value':'Télépathie' if self.invent else 'architecture','quote':'Python, tests automatisés, architecture.'}],
                interests=[{'value':'accessibilité','quote':'Intérêts : accessibilité.'}],
                missing=['Quel est votre âge ?'])
        return RoleProjection.model_validate(PROJECTION)


@pytest.fixture
def context(tmp_path):
    model=RoleModel()
    client=TestClient(create_app(llm=model,database=tmp_path/'roles.db'))
    return client,model


def test_contact_redaction_does_not_remove_years():
    text=redact_contacts(CV+' Expérience : 2020-2026.')
    assert 'test@example.org' not in text
    assert '6 12 34 56 78' not in text
    assert '2020-2026' in text


def test_extract_is_explicit_and_quote_grounded(context):
    client,model=context
    response=client.post('/api/roles/extract',json={'text':CV,'consent':True})
    assert response.status_code==200
    data=response.json()
    assert data['role']['value']=='Ingénieur logiciel'
    assert len(data['skills'])==2
    assert '@' not in model.calls[0]['cv']
    assert '6 12 34 56 78' not in model.calls[0]['cv']
    assert 'âge' not in ' '.join(data['missing'])
    assert client.get('/api/museum/cards').json()['cards']==[]


def test_inferred_skill_not_in_evidence_is_removed(context):
    client,model=context;model.invent=True
    result=client.post('/api/roles/extract',json={'text':CV,'consent':True}).json()
    assert [s['value'] for s in result['skills']]==['Python']
    assert result['warnings']


@pytest.mark.parametrize('consent',[False,None])
def test_cv_processing_requires_consent(context,consent):
    client,model=context
    assert client.post('/api/roles/extract',json={'text':CV,'consent':consent}).status_code==422
    assert model.calls==[]


def payload(year=2040):
    return {'year':year,'consent':True,'profile':{'role':'Ingénieur logiciel',
        'skills':['Python'],'interests':[],'ai_attitude':'prefer_without','tasks':'Concevoir et tester.'}}


def test_role_projection_is_ephemeral_and_role_focused(context):
    client,model=context
    response=client.post('/api/roles/project',json=payload())
    assert response.status_code==200,response.text
    data=response.json()
    assert data['kind']=='role_scenario'
    assert data['profile_basis']['ai_attitude']=='prefer_without'
    assert data['year']==2040
    assert data['projection']['actions']
    assert 'probabilité' in data['notice']
    assert 'cv' not in model.calls[0]
    assert 'Ni CV' in data['storage']
    assert client.get('/api/museum/cards').json()['cards']==[]


@pytest.mark.parametrize('year',[2026,2047])
def test_projection_year_bounds(context,year):
    client,model=context
    assert client.post('/api/roles/project',json=payload(year)).status_code==422
    assert not model.calls


def test_invalid_profile_and_missing_confirmation(context):
    client,model=context
    data=payload();data['profile']['skills']=['x'*181]
    assert client.post('/api/roles/project',json=data).status_code==422
    data=payload();data['consent']=False
    assert client.post('/api/roles/project',json=data).status_code==422
    data=payload();data['profile']['role']='   '
    assert client.post('/api/roles/project',json=data).status_code==422
    assert not model.calls


@pytest.fixture
def provider(monkeypatch):
    import config
    monkeypatch.setattr(config,'PROVIDER','groq');monkeypatch.setattr(config,'LLM_MODEL','openai/gpt-oss-120b')
    monkeypatch.setattr(config,'API_KEY','secret-test-key');monkeypatch.setattr(config,'BASE_URL','https://provider.test/v1')
    real=httpx.Client
    def install(handler):
        monkeypatch.setattr(httpx,'Client',lambda **kwargs:real(transport=httpx.MockTransport(handler)))
    return install


def test_transient_connection_is_retried_once(provider):
    calls=[]
    def handler(request):
        calls.append(request)
        if len(calls)==1:raise httpx.ConnectError('secret-test-key',request=request)
        return httpx.Response(200,json={'choices':[{'message':{'content':'Bonjour'},'finish_reason':'stop'}]})
    provider(handler)
    assert LLM().complete([])=='Bonjour'
    assert len(calls)==2


def test_persistent_connection_error_is_specific_and_redacted(provider):
    calls=[]
    def handler(request):
        calls.append(request);raise httpx.ConnectError('secret-test-key',request=request)
    provider(handler)
    with pytest.raises(ProviderError) as caught: LLM().complete([])
    assert caught.value.code=='connection'
    assert 'secret' not in str(caught.value)
    assert len(calls)==2


def test_empty_reasoning_only_response_is_not_used_as_answer(provider):
    calls=[]
    def handler(request):
        data=json.loads(request.content);calls.append(data)
        if len(calls)==1:
            return httpx.Response(200,json={'choices':[{'message':{'content':None,'reasoning':'hidden'},'finish_reason':'length'}]})
        return httpx.Response(200,json={'choices':[{'message':{'content':'Réponse finale'},'finish_reason':'stop'}]})
    provider(handler)
    assert LLM().complete([])=='Réponse finale'
    assert calls[1]['max_completion_tokens']==8192
    assert calls[0]['reasoning_effort']=='low'
    assert calls[0]['include_reasoning'] is False


@pytest.mark.parametrize('body,code',[
    ({'choices':[]},'invalid_response'),
    ({'choices':[{'message':{'content':None},'finish_reason':'stop'}]},'empty_response'),
    ({'choices':[{'message':{'content':'incomplet'},'finish_reason':'length'}]},'output_limit')])
def test_provider_failure_categories(provider,body,code):
    provider(lambda request:httpx.Response(200,json=body))
    with pytest.raises(ProviderError) as caught:LLM().complete([])
    assert caught.value.code==code


def test_timeout_error_is_identified(provider):
    provider(lambda request:(_ for _ in ()).throw(httpx.ReadTimeout('private payload',request=request)))
    with pytest.raises(ProviderError) as caught:LLM().complete([])
    assert caught.value.code=='timeout'
    assert 'private' not in str(caught.value)
