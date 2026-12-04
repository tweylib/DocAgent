import json
from pathlib import Path
from types import SimpleNamespace
import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from docagent.api import create_app
from docagent.analysis import validate_evidence
from docagent.demo import SAMPLE
from docagent.models import AnalysisRequest, ModelAnalysis, Decision, normalize_messages
from docagent.provider import LLM, ProviderError
from docagent.store import Store, ConflictError, render
from docagent.chat import create_chat_graph
from agents.chromadb_agent import create_chromadb_agent
from agents.web_search_agent import create_web_search_agent, TavilySearchWrapper
from utils.document_loader import extract_text


class FakeLLM:
    provider = 'test'
    def __init__(self, answer='Une réponse française.'):
        self.answer = answer
        self.calls = []
    def complete(self, messages, **kwargs):
        self.calls.append(messages)
        return self.answer


@pytest.fixture
def client(tmp_path):
    model = LLM()
    model.provider = 'demo'
    with TestClient(create_app(model, tmp_path / 'test.sqlite3')) as client:
        yield client


def create_sample(client):
    response = client.post('/api/analyses', json=SAMPLE)
    assert response.status_code == 201, response.text
    return response.json()


def propose(quote='Les faute', replacement='Les fautes', evidence=None):
    return {'kind': 'correction', 'title': 'Accord', 'explanation': 'Accord au pluriel.',
        'quote': quote, 'replacement': replacement,
        'evidence': evidence or [{'source_id': 'document', 'quote': quote}]}


def test_legacy_messages_are_normalized():
    obj = SimpleNamespace(type='human', content='Bonjour')
    answer = SimpleNamespace(content='Réponse')
    assert normalize_messages([obj, {'role': 'ai', 'content': answer}]) == [
        {'role': 'user', 'content': 'Bonjour'}, {'role': 'assistant', 'content': 'Réponse'}]


def test_direct_graph_reads_role_and_serializes_string():
    llm = FakeLLM()
    graph = create_chat_graph(llm)
    result = graph.invoke({'messages': [{'role': 'human', 'content': 'Corrige ceci'}], 'requested_route': 'direct_llm'})
    assert result['messages'][-1]['content'] == llm.answer
    assert llm.calls[0][-1]['content'] == 'Corrige ceci'
    json.dumps(result)


def test_auto_router_falls_back_on_invalid_route():
    result = create_chat_graph(FakeLLM('bad route')).invoke({'messages': [{'role': 'user', 'content': 'Bonjour'}]})
    assert result['messages'][-1]['source'] == 'direct_llm'


def test_rag_preserves_french_evidence():
    llm = FakeLLM()
    state = {'messages': [{'role': 'user', 'content': 'Quand a lieu la reunion ?'}],
             'references': [{'id': 'notes', 'title': 'Notes', 'text': 'La réunion aura lieu le mardi.'}]}
    result = create_chat_graph(llm).invoke(state)
    assert result['messages'][-1]['source'] == 'vectorstore_rag'
    assert result['messages'][-1]['citations'][0]['quote'] == state['references'][0]['text']
    assert 'réunion' in llm.calls[0][-1]['content']


def test_rag_empty_does_not_invent_answer():
    llm = FakeLLM()
    result = create_chromadb_agent(llm)({'messages': [{'role': 'user', 'content': 'Mars'}]})
    assert 'pas trouvé' in result['messages'][-1]['content']
    assert llm.calls == []


def test_chroma_injection_supported():
    class VectorStore:
        def similarity_search(self, query, k):
            return [SimpleNamespace(page_content='Passage cité', metadata={'source':'notes.pdf'})]
    result = create_chromadb_agent(FakeLLM(), VectorStore())({'messages':[{'role':'user','content':'Question'}]})
    assert result['messages'][-1]['citations'][0]['source_id'] == 'notes.pdf'


def test_web_returns_sources_and_empty_search_does_not_call_llm():
    class Search:
        def search(self, query): return []
    llm = FakeLLM()
    result = create_web_search_agent(llm, Search())({'messages':[{'role':'user','content':'Recherche'}]})
    assert not result['messages'][-1]['citations']
    assert llm.calls == []


def test_missing_web_key_is_explicit():
    with pytest.raises(ProviderError, match='TAVILY_API_KEY'):
        TavilySearchWrapper(api_key='').search('question')


def test_evidence_not_found_is_filtered():
    request = AnalysisRequest(text='Les faute sont ici.')
    draft = ModelAnalysis(summary=[], proposals=[propose(evidence=[{'source_id':'document','quote':'Fausse citation'}])])
    result = validate_evidence(request, draft)
    assert result['issues'] == []
    assert len(result['warnings']) == 1


def test_ambiguous_anchor_is_filtered():
    request = AnalysisRequest(text='Les faute. Les faute.')
    result = validate_evidence(request, ModelAnalysis(summary=[], proposals=[propose()]))
    assert not result['issues']


def test_unknown_source_filtered():
    request = AnalysisRequest(text='Les faute sont ici.')
    draft = ModelAnalysis(summary=[], proposals=[propose(evidence=[{'source_id':'unknown','quote':'Les faute'}])])
    assert not validate_evidence(request, draft)['issues']


def test_uncertainty_cannot_generate_replacement():
    data = propose()
    data.update(kind='contradiction', question='Quelle date ?')
    with pytest.raises(ValidationError):
        ModelAnalysis(summary=[], proposals=[data])


def test_repeated_accept_reject_and_undo_preserve_original(client):
    doc = create_sample(client)
    original = doc['original']
    issue = doc['issues'][0]
    url = f"/api/analyses/{doc['id']}/issues/{issue['id']}"
    for revision, status in enumerate(['accepted', 'rejected', 'pending', 'accepted']):
        response = client.patch(url, json={'revision':revision, 'status':status})
        assert response.status_code == 200
        current = response.json()
        assert current['original'] == original
        expected = original.replace(issue['quote'], issue['replacement']) if status == 'accepted' else original
        assert current['current'] == expected
    export = client.get(f"/api/analyses/{doc['id']}/export")
    assert export.text == current['current']


def test_stale_revision_is_rejected(client):
    doc = create_sample(client); issue = doc['issues'][0]
    url = f"/api/analyses/{doc['id']}/issues/{issue['id']}"
    assert client.patch(url, json={'revision':0,'status':'accepted'}).status_code == 200
    assert client.patch(url, json={'revision':0,'status':'rejected'}).status_code == 409
    assert client.get(f"/api/analyses/{doc['id']}").json()['revision'] == 1


def test_uncertainty_cannot_be_accepted(client):
    doc = create_sample(client)
    issue = next(i for i in doc['issues'] if i['kind']=='contradiction')
    url = f"/api/analyses/{doc['id']}/issues/{issue['id']}"
    assert client.patch(url,json={'revision':0,'status':'accepted'}).status_code == 422


def test_overlap_conflict_rolls_back_database(tmp_path):
    request = AnalysisRequest(text='Les faute sont ici.')
    draft = ModelAnalysis(summary=[], proposals=[propose(), propose('Les faute sont', 'Les fautes sont')])
    doc = validate_evidence(request, draft)
    store = Store(tmp_path / 'review.db'); store.save(doc)
    store.decide(doc['id'], doc['issues'][0]['id'], Decision(revision=0,status='accepted'))
    with pytest.raises(ConflictError):
        store.decide(doc['id'], doc['issues'][1]['id'], Decision(revision=1,status='accepted'))
    loaded = store.get(doc['id'])
    assert loaded['revision'] == 1
    assert loaded['issues'][1]['status'] == 'pending'


def test_non_bmp_offsets():
    request = AnalysisRequest(text='🌍 Les faute sont ici.')
    doc = validate_evidence(request, ModelAnalysis(summary=[], proposals=[propose()]))
    doc['issues'][0]['status'] = 'accepted'
    assert render(doc) == '🌍 Les fautes sont ici.'


def test_text_import_and_invalid_files(client):
    response = client.post('/api/import',files={'file':('notes.txt','Bonjour les habitants.'.encode('utf-8'),'text/plain')})
    assert response.status_code == 200
    assert response.json()['text'] == 'Bonjour les habitants.'
    assert client.post('/api/import',files={'file':('notes.exe',b'not allowed')}).status_code == 422
    assert client.post('/api/import',files={'file':('notes.pdf',b'broken pdf')}).status_code == 422


def test_text_pdf_import():
    from io import BytesIO
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject
    writer = PdfWriter(); page = writer.add_blank_page(width=400,height=400)
    font = DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
    stream = DecodedStreamObject(); stream.set_data(b'BT /F1 12 Tf 20 200 Td (Bonjour les habitants.) Tj ET')
    page[NameObject('/Contents')]=writer._add_object(stream)
    output=BytesIO();writer.write(output)
    assert 'Bonjour les habitants.' in extract_text('notes.pdf',output.getvalue())


def test_demo_does_not_pretend_to_analyze_custom_text(client):
    response=client.post('/api/analyses',json={'text':'Un document personnel à examiner.'})
    assert response.status_code==503
    assert 'Démo guidée' in response.json()['detail']


def test_json_export_roundtrip_and_missing_analysis(client):
    doc=create_sample(client)
    assert client.get(f"/api/analyses/{doc['id']}/export?format=json").json()==doc
    assert client.get('/api/analyses/unknown').status_code==404
    assert client.get(f"/api/analyses/{doc['id']}/export?format=exe").status_code==422


def test_provider_request_and_string_response(monkeypatch):
    import config
    monkeypatch.setattr(config,'PROVIDER','groq');monkeypatch.setattr(config,'API_KEY','test-key')
    monkeypatch.setattr(config,'LLM_MODEL','account-model');monkeypatch.setattr(config,'BASE_URL','https://provider.test/v1')
    real_client=httpx.Client
    def handler(request):
        data=json.loads(request.content)
        assert data['model']=='account-model'
        assert request.headers['Authorization']=='Bearer test-key'
        return httpx.Response(200,json={'choices':[{'message':{'content':'Réponse française'}}]})
    monkeypatch.setattr(httpx,'Client',lambda **kwargs:real_client(transport=httpx.MockTransport(handler)))
    assert LLM().complete([{'role':'user','content':'Bonjour'}])=='Réponse française'


def test_provider_does_not_expose_error_body(monkeypatch):
    import config
    monkeypatch.setattr(config,'PROVIDER','groq');monkeypatch.setattr(config,'API_KEY','private-key')
    monkeypatch.setattr(config,'LLM_MODEL','model');monkeypatch.setattr(config,'BASE_URL','https://provider.test')
    real_client=httpx.Client
    monkeypatch.setattr(httpx,'Client',lambda **kwargs:real_client(transport=httpx.MockTransport(lambda r:httpx.Response(429,text='private-key'))))
    with pytest.raises(ProviderError,match='Quota API') as error:
        LLM().complete([])
    assert 'private-key' not in str(error.value)


def test_invalid_json_does_not_create_analysis(tmp_path):
    class InvalidLLM(FakeLLM):
        structured = LLM.structured
    client=TestClient(create_app(InvalidLLM('not json'),tmp_path/'test.db'))
    assert client.post('/api/analyses',json=SAMPLE).status_code==503


def test_valid_live_shape_runs_through_same_workflow(tmp_path):
    class Model(FakeLLM):
        structured=LLM.structured
    draft=ModelAnalysis(summary=['Un exemple.'],proposals=[propose()])
    client=TestClient(create_app(Model(draft.model_dump_json()),tmp_path/'test.db'))
    response=client.post('/api/analyses',json={'text':'Les faute sont ici.'})
    assert response.status_code==201
    doc=response.json()
    assert doc['provider']=='test'
    assert doc['issues'][0]['start']==0
    assert doc['current']==doc['original']


def test_review_escapes_content_in_browser_and_has_no_inline_script(client):
    response=client.get('/')
    assert response.status_code==200
    assert '<html lang="fr">' in response.text
    assert "script-src 'self'" in response.headers['content-security-policy']
    assert '<script>' not in response.text
    assert client.get('/api/health').json()['demo'] is True


@pytest.mark.parametrize('revision,expected', [('a' * 40, 'a' * 40), ('private-not-a-revision', None)])
def test_health_identifies_deployed_version_without_exposing_arbitrary_environment(client, monkeypatch, revision, expected):
    monkeypatch.setenv('RENDER_GIT_COMMIT', revision)
    health = client.get('/api/health').json()
    assert health['version'] == client.app.version == '0.5.1'
    assert health['revision'] == expected
    assert 'private-not-a-revision' not in json.dumps(health)


def test_reformulation_cannot_change_numeric_facts():
    request = AnalysisRequest(text='Nous avons 30 participant.')
    draft = ModelAnalysis(summary=[], proposals=[propose('30 participant', '40 participants')])
    result = validate_evidence(request, draft)
    assert not result['issues']
    assert 'nombres' in result['warnings'][0]


def test_references_cannot_shadow_original_or_duplicate_ids():
    reference = {'id':'document','title':'Source','text':'Un autre texte.'}
    with pytest.raises(ValidationError):
        AnalysisRequest(text='Un document valide.', references=[reference])
    reference['id'] = 'source'
    with pytest.raises(ValidationError):
        AnalysisRequest(text='Un document valide.', references=[reference, reference])


def test_multiple_edits_use_original_offsets(client):
    doc = create_sample(client)
    for issue in [i for i in doc['issues'] if i['replacement'] is not None]:
        response = client.patch(f"/api/analyses/{doc['id']}/issues/{issue['id']}",
            json={'revision':doc['revision'],'status':'accepted'})
        assert response.status_code == 200
        doc = response.json()
    assert 'Les inscriptions sont ouvertes' in doc['current']
    assert 'Les participants recevront' in doc['current']
    assert doc['original'] == SAMPLE['text']
