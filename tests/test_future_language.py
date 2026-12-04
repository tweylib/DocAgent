import json
import pytest
from fastapi.testclient import TestClient
from docagent.api import create_app
from docagent.future_language import DialectText, render_future, validate_variant, substantial_rewrite, style_reference, lexicon
from docagent.provider import LLM, ProviderError
from tests.test_review import create_sample


class LanguageModel:
    provider='test'
    def __init__(self,text=None,error=False,glossary=None):
        self.text=text; self.error=error; self.calls=[]; self.glossary=glossary or []
    def structured(self,messages,schema):
        self.calls.append(messages)
        assert schema is DialectText
        if self.error:
            raise ProviderError('Indisponible',code='timeout',retryable=True)
        return DialectText(text=self.text,glossary=self.glossary)


@pytest.mark.parametrize('original,changed',[
    ('En 2046, il reste 3 ateliers.','En 2047, il reste 3 ateliers.'),
    ('Le rôle pourrait évoluer.','Le rôle évolue.'),
    ('Les équipes ne disparaissent pas.','Les co-équipes disparaissent.'),
    ('Les équipes pourraient vérifier les résultats et documenter leurs choix avant de publier une mise à jour.','Les équipes pourraient vérifier.'),
])
def test_variant_rejects_changed_numbers_certainty_negation_or_summary(original,changed):
    assert not validate_variant(original,changed)


def test_source_identifiers_are_not_counted_as_numeric_facts():
    assert validate_variant('En 2022, gain à la cible (national-energie-h09).',
        '2022 : gain côté cible, cap de labo !')
    assert validate_variant('En 2022, gain à la cible. Cette expérience de 2022 est une étape.',
        '2022 : gain côté cible, cap expérimental !')


def test_style_reference_keeps_coding_slang_out_of_regulatory_conditions():
    reference=style_reference('La fusion dépend de progrès techniques et réglementaires.',lexicon())
    assert 'co-code' not in {term['term'] for term in reference['terms']}
    assert 'proto-boum' not in {term['term'] for term in reference['terms']}
    assert validate_variant('Une application possible.','Hypo‑mode activé, ça se tente.')


def test_second_register_preserves_clear_answer_and_explains_inventions(tmp_path):
    original='En 2046, les équipes pourraient consulter les archives.'
    model=LanguageModel('2046, hypo-mode : les co‑équipes pourraient se lancer en archive-surf, côté mémos‑vivants.',
        glossary=[{'term':'archive-surf','meaning':'Consultation d’archives dans cette fiction.'},
                  {'term':'mot-absent','meaning':'Ne doit pas être publié.'}])
    client=TestClient(create_app(llm=model,database=tmp_path/'pair.db'))
    data=client.post('/api/language/2046',json={'text':original}).json()
    assert data['content']==original and data['future_method']=='model'
    assert {'co-équipe','mémo-vivant','archive-surf'} <= {term['term'] for term in data['future_glossary']}
    assert 'mot-absent' not in {term['term'] for term in data['future_glossary']}
    assert data['future_references'] and 'fiction' in data['future_notice'].lower()


@pytest.mark.parametrize('model',[LanguageModel(error=True),LanguageModel('En 2050, tout a disparu.')])
def test_failed_variant_does_not_masquerade_as_radical_rewrite(model):
    data=render_future(model,'En 2046, les équipes pourraient consulter les archives.')
    assert data['future_method']=='unavailable' and not data['future_content']
    assert data['future_warning']
    assert len(model.calls)<=2


def test_few_word_substitution_is_rejected_and_repair_is_bounded():
    original='En 2046, les équipes pourraient consulter les archives pour comprendre les évolutions de leur métier.'
    shallow=original.replace('équipes','co-équipes')
    assert not substantial_rewrite(original,shallow)
    model=LanguageModel(shallow)
    data=render_future(model,original)
    assert data['future_method']=='unavailable' and len(model.calls)==2


def test_radical_style_repair_can_succeed():
    original='En 2046, les équipes pourraient consulter les archives.'
    class Model(LanguageModel):
        def structured(self,messages,schema):
            self.calls.append(messages)
            return DialectText(text=original if len(self.calls)==1 else '2046, hypo-mode : archive-surf possible pour la team. Les mémos-vivants, ça pourrait se consulter ensemble.')
    model=Model()
    assert render_future(model,original)['future_method']=='model'
    assert len(model.calls)==2


def test_quota_is_explicit_and_not_retried_by_language_layer():
    class Quota(LanguageModel):
        def structured(self,messages,schema):
            self.calls.append(messages)
            raise ProviderError('Quota API atteint.','quota',True)
    model=Quota()
    result=render_future(model,'En 2046, le métier pourrait évoluer.')
    assert result['future_error_code']=='quota' and 'Quota' in result['future_warning']
    assert len(model.calls)==1 and result['future_content']==''


def test_document_variant_uses_approved_revision_without_mutating_it(tmp_path):
    model=LLM(); model.provider='demo'
    client=TestClient(create_app(llm=model,database=tmp_path/'language.db'))
    document=create_sample(client)
    url='/api/analyses/'+document['id']
    data=client.post(url+'/future-language',json={'revision':document['revision']})
    assert data.status_code==200 and data.json()['content']==document['current']
    assert client.get(url).json()==document
    assert client.post(url+'/future-language',json={'revision':document['revision']+1}).status_code==409
    assert client.post('/api/language/2046',json={'text':'x'*5001}).status_code==422
