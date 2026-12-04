from pathlib import Path
from fastapi.testclient import TestClient
from docagent.api import create_app
from docagent.museum import Museum, MemoryRequest
from tests.test_museum import MuseumModel, Search

CORPUS=Path(__file__).resolve().parents[1]/'knowledge'/'exploits_humanite_2006_2046.md'


def museum():
    return Museum(MuseumModel(),CORPUS,Search())


def test_neighbouring_context_preserves_original_horizon_and_uncertainty():
    archive=museum();original=archive.entries['national-sante-f05']
    before=original.model_dump()
    context=archive.timeline_context(original.id,2045)
    assert context['phase']=='leadup' and context['source_year']==2046
    assert context['source_date']=='Vers 2046'
    assert 'pourrait commencer à se dessiner' in context['summary']
    assert original.summary in context['summary'] and 'incertain' in context['summary']
    assert original.model_dump()==before


def test_exact_years_take_priority_and_context_does_not_spread_recursively():
    archive=museum();_,contexts,_=archive.temporal_entries()
    assert 2030 not in contexts and 2046 not in contexts
    assert len(contexts[2031])==5 and all(c['phase']=='followup' for c in contexts[2031])
    assert {c['phase'] for c in contexts[2034]}=={'leadup','followup'}
    assert {c['source_year'] for c in contexts[2034]}=={2033,2035}
    assert 2044 not in contexts and all(2026<year<=2046 for year in contexts)
    fixed=Museum(MuseumModel(),CORPUS.with_name('future-fiction.json'),Search())
    assert fixed.temporal_entries()[1]=={}


def test_narrow_period_can_open_a_neighbouring_source_without_redating_it(tmp_path):
    client=TestClient(create_app(llm=MuseumModel(),database=tmp_path/'context.db',corpus_path=CORPUS))
    result=client.get('/api/museum/exhibits?start_year=2045&year=2045').json()
    assert result['entries']==[] and len(result['context_entries'])==5
    assert all(e['year']==2046 for e in result['context_entries'])
    assert len(result['year_contexts']['2045'])==5
    detail=client.get('/api/museum/exhibits/national-sante-f05?context_year=2045').json()
    assert detail['year']==2046 and detail['timeline_context']['year']==2045
    assert 'PÉRIODE : Vers 2046' in detail['archive']['text']
    assert 'En 2045' not in detail['archive']['text']
    assert client.get('/api/museum/exhibits/national-sante-f05?context_year=2044').status_code==422
    assert client.get('/api/museum/exhibits/national-sante-f05?context_year=2046').status_code==422
    assert client.get('/api/museum/exhibits/national-sante-f05?context_year=2047').status_code==422


def test_rag_cites_original_text_with_separate_interpretation_metadata():
    archive=museum()
    sources=archive.passages('vieillissement',year=2045,start_year=2045,
        selected='national-sante-f05',context_year=2045)
    first=sources[0]
    assert first['year']==2046 and first['timeline_contexts'][0]['year']==2045
    assert 'En 2045' not in first['quote'] and 'incertain' in first['quote']
    assert archive.passages('vieillissement',year=2026,start_year=2026)==[]


def test_context_reaches_chat_and_requires_valid_period(tmp_path):
    model=MuseumModel()
    client=TestClient(create_app(llm=model,database=tmp_path/'chat.db',corpus_path=CORPUS))
    body={'messages':[{'role':'user','content':'Quel amorçage est possible ?'}],
        'start_year':2045,'year':2045,'exhibit_id':'national-sante-f05','context_year':2045}
    response=client.post('/api/museum/chat',json=body)
    assert response.status_code==200,response.text
    assert model.calls[0]['annee_de_contexte']==2045
    assert response.json()['citations'][0]['timeline_contexts'][0]['year']==2045
    assert client.post('/api/museum/chat',json={**body,'context_year':2044}).status_code==422
    assert client.post('/api/museum/chat',json={**body,'context_year':None,'exhibit_id':'national-sante-f04'}).status_code==422


def test_review_receives_hypothetical_context_and_original_reference():
    archive=museum();context=archive.timeline_context('national-sante-f05',2045)
    request=MemoryRequest(exhibit_id='national-sante-f05',start_year=2045,year=2045,
        context_year=2045,text=context['summary'])
    review=archive.memory_request(request)
    assert 'contexte éditorial hypothétique' in review.instruction
    assert '2045' in review.instruction and 'Vers 2046' in review.references[0].text
