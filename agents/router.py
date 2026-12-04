"""Corrected shared state and constrained routing."""
from typing import TypedDict
from docagent.models import normalize_messages


class RouterState(TypedDict, total=False):
    messages: list[dict]
    next_module: str | None
    requested_route: str
    references: list[dict]


def create_router_agent(llm):
    def route_query(state):
        messages = normalize_messages(state.get('messages', []))
        if not messages or messages[-1]['role'] != 'user':
            return {'messages': messages, 'next_module': None}
        requested = state.get('requested_route', 'auto')
        if requested in ('direct_llm', 'vectorstore_rag', 'web_search'):
            return {'messages': messages, 'next_module': requested}
        # Supplied documents are the authoritative context by default.
        if state.get('references'):
            return {'messages': messages, 'next_module': 'vectorstore_rag'}
        decision = llm.complete([
            {'role': 'system', 'content': "Classe la dernière demande : direct_llm pour rédaction ou questions générales ; web_search seulement pour une recherche web explicitement demandée. Réponds uniquement par le nom."},
            {'role': 'user', 'content': messages[-1]['content']}
        ]).strip().lower()
        return {'messages': messages, 'next_module': decision if decision in ('direct_llm', 'web_search') else 'direct_llm'}
    return route_query
