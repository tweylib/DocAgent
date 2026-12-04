from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
import config


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Message(StrictModel):
    role: Literal['user', 'assistant']
    content: str = Field(min_length=1, max_length=30000)


def normalize_messages(messages):
    """Accept legacy inputs at the boundary; use role/content internally."""
    result = []
    for message in messages:
        data = message if isinstance(message, dict) else {
            'role': getattr(message, 'type', ''), 'content': message.content
        }
        role = data.get('role') or data.get('type')
        role = {'human': 'user', 'ai': 'assistant'}.get(role, role)
        content = data.get('content', '')
        if not isinstance(content, str):
            content = getattr(content, 'content', '')
        result.append(Message(role=role, content=content).model_dump())
    return result


class Reference(StrictModel):
    id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,40}$')
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=15000)


class AnalysisRequest(StrictModel):
    title: str = Field(default='Document sans titre', min_length=1, max_length=200)
    text: str = Field(min_length=10, max_length=config.MAX_TEXT)
    instruction: str = Field(default='Corrige le français et relève les incohérences sans inventer de faits.', max_length=2000)
    references: list[Reference] = Field(default_factory=list, max_length=5)

    @model_validator(mode='after')
    def unique_sources(self):
        ids = [r.id for r in self.references]
        if 'document' in ids or len(ids) != len(set(ids)):
            raise ValueError('Identifiants de référence uniques requis ; document est réservé.')
        if not self.text.strip():
            raise ValueError('Le document ne peut pas être vide.')
        return self


class Evidence(StrictModel):
    source_id: str = Field(description='document ou identifiant exact de la référence')
    quote: str = Field(min_length=1, max_length=3000)


class Proposal(StrictModel):
    kind: Literal['correction', 'clarity', 'contradiction', 'missing']
    title: str = Field(min_length=1, max_length=180)
    explanation: str = Field(min_length=1, max_length=1500)
    quote: str = Field(min_length=1, max_length=3000)
    replacement: str | None = Field(default=None, max_length=5000,
        description='Texte brut qui remplace INTÉGRALEMENT quote, sans gras ni commentaire. Si quote est une phrase, rendre la phrase entière corrigée.')
    question: str | None = Field(default=None, max_length=1000)
    evidence: list[Evidence] = Field(min_length=1, max_length=8)

    @model_validator(mode='after')
    def check_action(self):
        if self.kind in ('contradiction', 'missing') and (self.replacement is not None or not self.question):
            raise ValueError('Une incertitude exige une question et aucun remplacement.')
        if self.kind in ('correction', 'clarity') and (self.replacement is None or self.replacement == self.quote):
            raise ValueError('Une correction exige un remplacement différent du texte initial.')
        return self


class ModelAnalysis(StrictModel):
    summary: list[str] = Field(max_length=8)
    proposals: list[Proposal] = Field(max_length=20)


class Decision(StrictModel):
    revision: int = Field(ge=0)
    status: Literal['accepted', 'rejected', 'pending']


class ChatRequest(StrictModel):
    messages: list[Message] = Field(min_length=1, max_length=30)
    route: Literal['auto', 'direct_llm', 'vectorstore_rag', 'web_search'] = 'auto'
    references: list[Reference] = Field(default_factory=list, max_length=5)
