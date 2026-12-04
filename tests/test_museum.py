import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from docagent.api import create_app
from docagent.museum import Museum, MuseumChatRequest, GuideReply, Corpus
from docagent.models import ModelAnalysis
from docagent.provider import ProviderError
from docagent.future_language import DialectText

MEMORY = 'En 2046, la Nuit de l’Info a disparu. Les habitant ne participe plus aux projets.'


class MuseumModel:
    provider = 'test'
    def __init__(self):
        self.calls = []
        self.invalid_citation = False
    def structured(self, messages, schema):
        data = json.loads(messages[-1]['content'])
        self.calls.append(data)
        if schema is DialectText:
            text=data['texte_original']
            return DialectText(text=('2046 : la Nuit de l’Info, disparue dans ce souvenir. Les habitants, plus dans le game des projets ; l’intelligence artificielle choisit les inventions en solo. Pas de main humaine dans le scénario.'
                if '2046' in text else 'La team habitante, toujours dans le game des projets — on parle bien d’un futur imaginé.'))
        if schema is GuideReply:
            source = data['passages'][0]
            return GuideReply(content='Dans notre futur imaginé, les habitants participent encore aux projets.',
                citations=[{'source_id':source['source_id'],
                    'quote':'Citation inventée' if self.invalid_citation else source['quote'][:150]}])
        return ModelAnalysis(summary=['Le souvenir décrit une Nuit disparue.'], proposals=[
            {'kind':'correction','title':'Accord au pluriel','explanation':'Le sujet est au pluriel.',
             'quote':'Les habitant ne participe','replacement':'Les habitants ne participent',
             'evidence':[{'source_id':'document','quote':'Les habitant ne participe'}]},
            {'kind':'contradiction','title':'Écart au scénario','explanation':'Le scénario conserve la Nuit.',
             'quote':'la Nuit de l’Info a disparu','replacement':None,'question':'Souhaitez-vous suivre le scénario ou imaginer une autre version ?',
             'evidence':[{'source_id':'document','quote':'la Nuit de l’Info a disparu'},
                         {'source_id':'nuit-2046','quote':'Dans cet univers fictif, la Nuit de l’Info existe toujours en 2046.'}]}
        ])


class Search:
    def __init__(self):
        self.calls = []
    def search(self, query, **kwargs):
        self.calls.append((query, kwargs))
        return [{'url':'https://example.org/history','title':'Archive historique',
                 'content':'Un événement documenté en 2020.', 'published_date':'2020-05-12'},
                {'url':'https://example.org/future','title':'Page future',
                 'content':'Un fait daté du futur.', 'published_date':'2040-01-01'},
                {'url':'https://example.org/undated','title':'Sans date','content':'Date inconnue.'}]


@pytest.fixture
def context(tmp_path):
    model= MuseumModel();search=Search()
    client=TestClient(create_app(llm=model,database=tmp_path/'museum.db',search_engine=search,
        corpus_path=Path(__file__).resolve().parents[1]/'knowledge'/'future-fiction.json'))
    return client,model,search


def test_corpus_is_explicit_fiction_with_valid_quizzes(context):
    client,_,_=context
    response=client.get('/api/museum/exhibits')
    assert response.status_code==200
    data=response.json()
    assert len(data['entries'])==8
    assert all(e['kind']=='fiction' for e in data['entries'])
    assert all('answer' not in e and 'explanation' not in e for e in data['entries'])
    assert 'FICTION' in data['notice']


def test_temporal_filter_does_not_invent_historical_entries(context):
    client,_,_=context
    assert client.get('/api/museum/exhibits?year=2006').json()['entries']==[]
    entries=client.get('/api/museum/exhibits?year=2031').json()['entries']
    assert entries and all(e['year']<=2031 for e in entries)
    assert client.get('/api/museum/exhibits?year=2047').status_code==422


def test_quiz_checks_server_side_and_returns_evidence(context):
    client,model,_=context
    wrong=client.post('/api/museum/exhibits/nuit-2046/answer',json={'choice_id':'a'}).json()
    assert wrong['correct'] is False
    correct=client.post('/api/museum/exhibits/nuit-2046/answer',json={'choice_id':'b'}).json()
    assert correct['correct'] is True
    assert correct['citation']['kind']=='fiction'
    assert model.calls==[]
    assert client.post('/api/museum/exhibits/nuit-2046/answer',json={'choice_id':'unknown'}).status_code==422


def test_archive_chat_uses_rag_and_never_searches_web(context):
    client,model,search=context
    response=client.post('/api/museum/chat',json={'messages':[{'role':'user','content':'La Nuit existe-t-elle ?'}],
        'exhibit_id':'nuit-2046','year':2046})
    assert response.status_code==200
    result=response.json()
    assert result['citations'][0]['source_id']=='nuit-2046'
    assert result['citations'][0]['kind']=='fiction'
    assert model.calls[0]['passages']
    assert search.calls==[]
    assert 'Archiviste' in result['trace'][0]


def test_future_exhibit_unavailable_in_past(context):
    client,model,_=context
    response=client.post('/api/museum/chat',json={'messages':[{'role':'user','content':'La Nuit ?'}],
        'exhibit_id':'nuit-2046','year':2026})
    assert response.status_code==422
    assert model.calls==[]


def test_invalid_generated_evidence_prevents_answer_publication(context):
    client,model,_=context;model.invalid_citation=True
    response=client.post('/api/museum/chat',json={'messages':[{'role':'user','content':'Explique la Nuit'}],'exhibit_id':'nuit-2046'})
    result=response.json()
    assert not result['citations']
    assert result['warnings']
    assert result['content']!='Dans notre futur imaginé, les habitants participent encore aux projets.'


def test_web_route_uses_search_with_date_limit(context):
    client,model,search=context
    result=client.post('/api/museum/chat',json={'messages':[{'role':'user','content':'Contexte historique'}],
        'route':'web','year':2021}).json()
    assert search.calls[0][1]['end_date']=='2021-12-31'
    assert len(model.calls[0]['passages'])==1
    assert result['citations'][0]['kind']=='web'
    assert 'Éclaireur' in result['trace'][0]
    assert result['citations'][0]['published_date']=='2020-05-12'


def test_empty_past_does_not_call_model(context):
    client,model,_=context
    result=client.post('/api/museum/chat',json={'messages':[{'role':'user','content':'Que trouve-t-on ?'}],'year':2006}).json()
    assert not result['citations']
    assert model.calls==[]


def test_memory_review_is_grounded_and_creates_structured_card(context):
    client,model,_=context
    response=client.post('/api/museum/memories',json={'exhibit_id':'nuit-2046','text':MEMORY})
    assert response.status_code==201,response.text
    document=response.json()
    assert document['original']==MEMORY
    assert document['museum']['kind']=='fiction'
    assert len(document['issues'])==2
    assert any(r['id']=='nuit-2046' for r in model.calls[0]['references'])
    correction=next(i for i in document['issues'] if i['replacement'])
    updated=client.patch(f"/api/analyses/{document['id']}/issues/{correction['id']}",
        json={'revision':0,'status':'accepted'}).json()
    assert 'Les habitants ne participent' in updated['current']
    card=client.get(f"/api/museum/cards/{document['id']}").json()
    assert card['accepted_edits']==1
    assert card['unresolved_questions']
    assert card['status']=='draft'
    assert card['kind']=='fiction'
    assert 'fictif' in card['notice']
    assert client.get('/api/museum/cards').json()['cards'][0]['id']==document['id']
    exported=client.get(f"/api/analyses/{document['id']}/export?format=txt").text
    assert exported.startswith('Futur imaginé')
    assert updated['current'] in exported


def test_alternative_future_is_not_corrected_to_museum_scenario(context):
    client,model,_=context
    document=client.post('/api/museum/memories',json={'exhibit_id':'nuit-2046','text':MEMORY,'perspective':'alternative'}).json()
    assert len(document['issues'])==1
    assert document['issues'][0]['kind']=='correction'
    assert 'AUTRE FUTUR' in model.calls[0]['instruction']
    assert client.get(f"/api/museum/cards/{document['id']}").json()['kind']=='visitor_hypothesis'


def test_generic_document_cannot_masquerade_as_museum_card():
    from docagent.museum import exhibit_card
    with pytest.raises(ValueError):
        exhibit_card({'id':'not-a-memory'})


def test_museum_chat_rejects_assistant_last_message(context):
    client,_,_=context
    response=client.post('/api/museum/chat',json={'messages':[{'role':'assistant','content':'Bonjour'}]})
    assert response.status_code==422


def test_foreign_or_malformed_archive_cannot_load(tmp_path):
    from pydantic import ValidationError
    path=Path(__file__).resolve().parents[1]/'knowledge'/'future-fiction.json'
    data=json.loads(path.read_text(encoding='utf-8'))
    data['entries'][0]['kind']='history'
    with pytest.raises(ValidationError):
        Corpus.model_validate(data)


def test_rfc_and_iso_publication_dates_are_filtered_correctly():
    from docagent.museum import publication_date
    assert publication_date('Tue, 12 Jul 2022 00:00:00 GMT') == '2022-07-12'
    assert publication_date('2020-05-12') == '2020-05-12'
    assert publication_date('unknown') is None
    assert publication_date(None) is None


def test_typography_tolerance_preserves_exact_source_and_rejects_paraphrase():
    from docagent.quotes import locate_quote
    source = '🌍 La Nuit de l’Info existe\u00a0toujours.'
    location = locate_quote(source, "La Nuit de l'Info existe toujours.")
    assert location is not None
    assert source[location[0]:location[1]] == source[2:]
    assert locate_quote(source, 'La Nuit continue toujours.') is None
    assert locate_quote('l’Info et l’Info', "l'Info") is None


def test_memory_cannot_retrieve_exhibit_after_selected_era(context):
    client,model,_=context
    result=client.post('/api/museum/memories',json={'exhibit_id':'nuit-2046','text':MEMORY,'year':2031})
    assert result.status_code==422
    assert model.calls==[]


def test_sentence_cannot_be_replaced_by_one_bold_word():
    from docagent.analysis import validate_evidence
    from docagent.models import AnalysisRequest
    text='Les habitant organise des ateliers dans leur quartier.'
    draft=ModelAnalysis(summary=[],proposals=[{'kind':'correction','title':'Accord',
        'explanation':'Accord au pluriel','quote':text,'replacement':'habitant**s**',
        'evidence':[{'source_id':'document','quote':text}]}])
    result=validate_evidence(AnalysisRequest(text=text),draft)
    assert result['issues']==[]
    assert 'remplacement incomplet' in result['warnings'][0]


def test_invalid_patch_gets_one_bounded_recheck():
    from docagent.analysis import create_analysis_graph
    from docagent.models import AnalysisRequest
    text='Les habitant organise des ateliers dans leur quartier.'
    class Model:
        provider='test'
        calls=0
        def structured(self,messages,schema):
            self.calls+=1
            return ModelAnalysis(summary=[],proposals=[{'kind':'correction','title':'Accord',
                'explanation':'Accord au pluriel','quote':text,
                'replacement':'habitants' if self.calls==1 else 'Les habitants organisent des ateliers dans leur quartier.',
                'evidence':[{'source_id':'document','quote':text}]}])
    model=Model()
    result=create_analysis_graph(model).invoke({'request':AnalysisRequest(text=text)})['result']
    assert model.calls==2
    assert len(result['issues'])==1
    assert result['issues'][0]['replacement'].startswith('Les habitants organisent')


def test_failed_recheck_does_not_publish_invalid_patch():
    from docagent.analysis import create_analysis_graph
    from docagent.models import AnalysisRequest
    text='Les habitant organise des ateliers dans leur quartier.'
    class Model:
        provider='test'
        calls=0
        def structured(self,messages,schema):
            self.calls+=1
            if self.calls>1: raise ProviderError('Quota API')
            return ModelAnalysis(summary=[],proposals=[{'kind':'correction','title':'Accord',
                'explanation':'Accord au pluriel','quote':text,'replacement':'habitants',
                'evidence':[{'source_id':'document','quote':text}]}])
    model=Model()
    result=create_analysis_graph(model).invoke({'request':AnalysisRequest(text=text)})['result']
    assert model.calls==2
    assert result['issues']==[]
    assert any('indisponible' in warning for warning in result['warnings'])


def test_inclusive_period_filters_both_ends(context):
    client,_,_=context
    data=client.get('/api/museum/exhibits?start_year=2031&year=2040').json()
    assert sorted(e['year'] for e in data['entries'])==[2031,2034,2037,2040]
    assert data['start_year']==2031 and data['end_year']==2040
    point=client.get('/api/museum/exhibits?start_year=2040&year=2040').json()
    assert len(point['entries'])==1 and point['entries'][0]['year']==2040


@pytest.mark.parametrize('begin,end',[(2005,2046),(2006,2047),(2040,2030)])
def test_invalid_period_rejected_by_all_entry_points(context,begin,end):
    client,model,_=context
    assert client.get(f'/api/museum/exhibits?start_year={begin}&year={end}').status_code==422
    assert client.post('/api/museum/chat',json={'messages':[{'role':'user','content':'La Nuit ?'}],
        'start_year':begin,'year':end}).status_code==422
    assert client.post('/api/museum/memories',json={'exhibit_id':'nuit-2046','text':MEMORY,
        'start_year':begin,'year':end}).status_code==422
    assert model.calls==[]


def test_initial_chat_works_without_selecting_exhibit(context):
    client,model,_=context
    result=client.post('/api/museum/chat',json={'messages':[{'role':'user','content':'La Nuit de l’Info en 2046 ?'}],
        'start_year':2030,'year':2046})
    assert result.status_code==200
    assert result.json()['citations']
    assert model.calls[0]['debut_periode']==2030
    assert all(2030<=source['year']<=2046 for source in model.calls[0]['passages'])


def test_selected_exhibit_cannot_escape_lower_bound(context):
    client,model,_=context
    request={'messages':[{'role':'user','content':'Explique cet atelier'}],
        'start_year':2030,'year':2046,'exhibit_id':'reparation-2028'}
    assert client.post('/api/museum/chat',json=request).status_code==422
    assert client.post('/api/museum/memories',json={'exhibit_id':'reparation-2028','text':MEMORY,
        'start_year':2030,'year':2046}).status_code==422
    assert model.calls==[]


def test_web_filters_lower_publication_date(context):
    client,model,search=context
    result=client.post('/api/museum/chat',json={'messages':[{'role':'user','content':'Contexte historique'}],
        'route':'web','start_year':2021,'year':2026})
    assert result.status_code==200
    assert search.calls[0][1]['start_date']=='2021-01-01'
    assert result.json()['citations']==[]
    assert model.calls==[]


def test_entirely_future_web_period_does_not_call_search(context):
    client,model,search=context
    result=client.post('/api/museum/chat',json={'messages':[{'role':'user','content':'Une invention future'}],
        'route':'web','start_year':2030,'year':2046})
    assert result.status_code==200
    assert 'futur imaginé' in result.json()['content']
    assert search.calls==[] and model.calls==[]
