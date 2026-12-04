from langgraph.graph import StateGraph, START, END
from agents.router import RouterState, create_router_agent
from agents.direct_agent import create_direct_llm_agent
from agents.chromadb_agent import create_chromadb_agent
from agents.web_search_agent import create_web_search_agent


def create_chat_graph(llm, vectorstore=None):
    graph = StateGraph(RouterState)
    graph.add_node('router', create_router_agent(llm))
    graph.add_node('direct_llm', create_direct_llm_agent(llm))
    graph.add_node('vectorstore_rag', create_chromadb_agent(llm, vectorstore))
    graph.add_node('web_search', create_web_search_agent(llm))
    graph.add_edge(START, 'router')
    graph.add_conditional_edges('router', lambda state: state.get('next_module'),
        {'direct_llm': 'direct_llm', 'vectorstore_rag': 'vectorstore_rag', 'web_search': 'web_search', None: END})
    for name in ('direct_llm', 'vectorstore_rag', 'web_search'):
        graph.add_edge(name, END)
    return graph.compile()
