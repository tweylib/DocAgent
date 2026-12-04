from docagent.models import normalize_messages


def create_direct_llm_agent(llm):
    def respond(state):
        messages = normalize_messages(state['messages'])
        answer = llm.complete([{'role': 'system', 'content':
            "Réponds en français. Aide à rédiger, structurer et simplifier. Signale les incertitudes. Ne prétends pas avoir consulté de sources."}, *messages])
        return {'messages': [*messages, {'role': 'assistant', 'content': answer,
            'source': 'direct_llm', 'citations': []}]}
    return respond
