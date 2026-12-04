"""National-corpus fixture: deterministic answers, no external API."""
from pathlib import Path
from docagent.api import create_app
from docagent.museum import GuideReply
from docagent.future_language import DialectText
from tests.test_museum import MuseumModel, Search
import json

class Model(MuseumModel):
    def structured(self,messages,schema):
        data=json.loads(messages[-1]['content'])
        if schema is GuideReply:
            return GuideReply(content='En 2022, la fusion a atteint un gain énergétique au niveau de la cible. Une application commerciale vers 2046 reste possible, sans garantie.',
                citations=[{'source_id':s['source_id'],'quote':s['quote'][:180]} for s in data['passages'][:2]])
        if schema is DialectText:
            return DialectText(text='2022 : la fusion passe un cap de labo, gain d’énergie à la cible. Et 2046 ? Commercial en hypo-mode, pas garanti. Exploit expérimental, oui ; promesse gravée, nope.',
                glossary=[{'term':'hypo-mode','meaning':'Hypothèse, pas une certitude.'}])
        return super().structured(messages,schema)

app=create_app(llm=Model(),database=Path('work/browser-national.sqlite3'),search_engine=Search())
