"""Role fixture app, only for browser regression tests."""
from pathlib import Path
from docagent.api import create_app
from tests.test_roles import RoleModel
app=create_app(llm=RoleModel(),database=Path('work/browser-roles.sqlite3'),corpus_path=Path('knowledge/future-fiction.json'))
