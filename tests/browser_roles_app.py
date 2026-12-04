"""Role fixture app, only for browser regression tests."""
from pathlib import Path
import json
from docagent.api import create_app
from docagent.provider import ProviderError
from docagent.roles import RoleProjection
from tests.test_roles import RoleModel


class BrowserRoleModel(RoleModel):
    def structured(self, messages, schema):
        data = json.loads(messages[-1]['content'])
        if schema is RoleProjection and data['profil_confirme']['tasks'] == '__provider_unavailable__':
            raise ProviderError('Test provider unavailable.', 'quota', True)
        return super().structured(messages, schema)


app=create_app(llm=BrowserRoleModel(),database=Path('work/browser-roles.sqlite3'),corpus_path=Path('knowledge/future-fiction.json'))
