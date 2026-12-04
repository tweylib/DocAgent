"""Launch with: python main.py. API documentation: /docs."""
import uvicorn
from docagent.api import create_app
from docagent.chat import create_chat_graph
from docagent.provider import LLM

app = create_app()


def initialize_system():
    return create_chat_graph(LLM())


if __name__ == '__main__':
    uvicorn.run('main:app', host='127.0.0.1', port=8000, reload=False)
