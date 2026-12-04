"""Read server configuration without exposing credentials to the browser."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / '.env')
_provider = os.getenv('LLM_PROVIDER', 'demo').lower()
# A misplaced API key must never be reflected by /api/health or the UI.
PROVIDER = _provider if _provider in ('demo', 'groq', 'gemini', 'grok', 'compatible') else 'unconfigured'
LLM_MODEL = os.getenv('LLM_MODEL', '')
ENDPOINTS = {
    'gemini': 'https://generativelanguage.googleapis.com/v1beta/openai',
    'groq': 'https://api.groq.com/openai/v1',
    'grok': 'https://api.x.ai/v1',
}
BASE_URL = os.getenv('LLM_BASE_URL', ENDPOINTS.get(PROVIDER, ''))
API_KEY = os.getenv('LLM_API_KEY') or os.getenv({
    'gemini': 'GOOGLE_API_KEY', 'groq': 'GROQ_API_KEY', 'grok': 'XAI_API_KEY'
}.get(PROVIDER, 'LLM_API_KEY'), '')
TAVILY_API_KEY = os.getenv('TAVILY_API_KEY', '')
DATABASE = Path(os.getenv('DOCAGENT_DATABASE', str(ROOT / 'data' / 'docagent.sqlite3')))
MAX_TEXT = 30000
MAX_UPLOAD = 5 * 1024 * 1024

MUSEUM_ARCHIVE = Path(os.getenv('MUSEUM_ARCHIVE', str(ROOT / 'knowledge' / 'exploits_humanite_2006_2046.md')))
