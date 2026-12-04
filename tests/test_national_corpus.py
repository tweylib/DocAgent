from collections import Counter
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from docagent.api import create_app
from docagent.museum import Museum
from docagent.national_corpus import read_national_corpus
from tests.test_museum import MuseumModel, Search

ROOT=Path(__file__).resolve().parents[1]
CORPUS=ROOT/'knowledge'/'exploits_humanite_2006_2046.md'


def test_complete_national_corpus_retains_periods_and_status():
    museum=Museum(MuseumModel(),CORPUS,Search())
    assert len(museum.entries)==75
    assert Counter(e.kind for e in museum.entries.values())=={'history':50,'fiction':25}
    assert set(Counter(e.domain for e in museum.entries.values()).values())=={15}
    assert all(e.provenance==CORPUS.name for e in museum.entries.values())
    assert all((e.year_end or e.year)<=2026 for e in museum.entries.values() if e.kind=='history')
    entry=museum.entry('national-tech-h01')
    assert entry.date_label=='2006–2010' and entry.overlaps(2008,2008)


def test_rag_can_retrieve_historical_and_speculative_fusion():
    museum=Museum(MuseumModel(),CORPUS,Search())
    passages=museum.passages('fusion commerciale 2046 gain cible 2022')
    assert any(p['kind']=='history' and p['year']==2022 for p in passages)
    assert any(p['source_id']=='national-energie-f05' for p in passages)
    assert all(p['provenance']==CORPUS.name for p in passages)
    assert all(p['kind']=='history' for p in museum.passages('fusion 2022',year=2026))
    assert all(p['kind']=='fiction' for p in museum.passages('fusion',start_year=2030))


def test_correction_is_visible_and_false_original_not_sent_to_model():
    museum=Museum(MuseumModel(),CORPUS,Search())
    entry=museum.entry('national-tech-h05')
    assert 'SpaceX' in entry.editorial_note and entry.source_urls
    assert 'démonstration par Blue Origin, puis' not in entry.reference()['text']
    assert 'démonstration par Blue Origin' in CORPUS.read_text(encoding='utf-8')


def test_api_serves_national_corpus_and_no_invented_quiz(tmp_path):
    client=TestClient(create_app(llm=MuseumModel(),database=tmp_path/'national.db',corpus_path=CORPUS))
    assert len(client.get('/api/museum/exhibits').json()['entries'])==75
    assert len(client.get('/api/museum/exhibits?year=2026').json()['entries'])==50
    assert len(client.get('/api/museum/exhibits?start_year=2027').json()['entries'])==25
    detail=client.get('/api/museum/exhibits/national-energie-f05').json()
    assert detail['question'] is None and 'garantie' in detail['archive']['text']
    assert client.post('/api/museum/exhibits/national-energie-f05/answer',json={'choice_id':'a'}).status_code==422


def test_incomplete_markdown_fails_explicitly(tmp_path):
    path=tmp_path/'broken.md';path.write_text('# 1. Technologies\n',encoding='utf-8')
    with pytest.raises(ValueError,match='incomplet'):
        read_national_corpus(path)
