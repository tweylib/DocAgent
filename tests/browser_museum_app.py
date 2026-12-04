"""Only used by browser regression tests; never imported by production."""
from pathlib import Path
from docagent.api import create_app
from tests.test_museum import MuseumModel, Search

app = create_app(llm=MuseumModel(), database=Path('work/browser-museum.sqlite3'), search_engine=Search(),corpus_path=Path('knowledge/future-fiction.json'))
