from datetime import datetime, timezone
import os
import re
from fastapi import FastAPI, HTTPException, UploadFile, File, Request, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from langsmith import tracing_context
import config
from docagent.models import AnalysisRequest, Decision, ChatRequest
from docagent.provider import LLM, ProviderError
from docagent.analysis import create_analysis_graph
from docagent.chat import create_chat_graph
from docagent.store import Store, ConflictError, ReviewError
from docagent.demo import SAMPLE
from utils.document_loader import extract_text
from docagent.museum import Museum, MuseumChatRequest, MemoryRequest, QuizAnswer, exhibit_card
from docagent.roles import ExtractRequest, ProjectionRequest, extract_profile, project_role
from docagent.role_fallback import role_fallback
from docagent.future_language import LanguageRequest, RevisionRequest, render_future, paired_reply


def create_app(llm=None, database=None, search_engine=None, corpus_path=None):
    app = FastAPI(title='DocAgent', version='0.5.2', description='Open Space : archives nationales et parler 2046 radical.')
    model = llm or LLM()
    store = Store(database or config.DATABASE)
    analysis_graph = create_analysis_graph(model)
    chat_graph = create_chat_graph(model)
    museum = Museum(model, corpus_path or config.MUSEUM_ARCHIVE, search_engine)

    @app.exception_handler(ProviderError)
    async def provider_error(request, exc):
        return JSONResponse(status_code=503, content={'detail': str(exc),
            'code': exc.code, 'retryable': exc.retryable})

    @app.middleware('http')
    async def response_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        if request.url.path not in ('/docs', '/redoc'):
            response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/api/health')
    def health():
        revision = os.getenv('RENDER_GIT_COMMIT', '')
        return {'status': 'ok', 'provider': model.provider, 'demo': model.provider == 'demo',
                'model_configured': bool(config.LLM_MODEL and config.API_KEY),
                'web_configured': bool(config.TAVILY_API_KEY), 'version': app.version,
                'revision': revision if re.fullmatch(r'[0-9a-fA-F]{40}', revision) else None}

    @app.get('/api/sample')
    def sample():
        return SAMPLE

    @app.post('/api/import')
    async def import_document(file: UploadFile = File(...)):
        try:
            content = await file.read(config.MAX_UPLOAD + 1)
            text = extract_text(file.filename, content)
            return {'title': file.filename, 'text': text}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        finally:
            await file.close()

    @app.post('/api/analyses', status_code=201)
    def analyze(request: AnalysisRequest):
        with tracing_context(enabled=False):
            document = analysis_graph.invoke({'request': request})['result']
        document['provider'] = model.provider
        document['created_at'] = datetime.now(timezone.utc).isoformat()
        return store.save(document)

    def get(identifier):
        try:
            return store.get(identifier)
        except KeyError:
            raise HTTPException(404, 'Analyse introuvable.') from None

    @app.get('/api/analyses/{identifier}')
    def read_analysis(identifier: str):
        return get(identifier)

    @app.patch('/api/analyses/{identifier}/issues/{issue_id}')
    def decide(identifier: str, issue_id: str, decision: Decision):
        try:
            return store.decide(identifier, issue_id, decision)
        except KeyError:
            raise HTTPException(404, 'Analyse ou intervention introuvable.') from None
        except ConflictError as exc:
            raise HTTPException(409, str(exc)) from None
        except ReviewError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get('/api/analyses/{identifier}/export')
    def export(identifier: str, format: str = 'txt'):
        document = get(identifier)
        if format == 'json':
            return JSONResponse(document, headers={'Content-Disposition': 'attachment; filename="docagent-revision.json"'})
        if format not in ('txt', 'md'):
            raise HTTPException(422, 'Formats acceptés : txt, md, json.')
        text = document['current']
        if document.get('museum'):
            info = exhibit_card(document)
            text = (info['notice'] + '\n' + document['title'] + '\n' +
                str(info['year']) + ' · ' + info['theme'] + '\n\n' + text +
                '\n\nQuestions encore ouvertes : ' + str(len(info['unresolved_questions'])))
        if format == 'md':
            text = '# ' + document['title'] + '\n\n' + text
        return Response(text, media_type='text/plain; charset=utf-8',
            headers={'Content-Disposition': f'attachment; filename="docagent-document.{format}"'})

    @app.post('/api/chat')
    def chat(request: ChatRequest):
        if request.messages[-1].role != 'user':
            raise HTTPException(422, 'Le dernier message doit provenir de l’utilisateur.')
        with tracing_context(enabled=False):
            result = chat_graph.invoke({'messages': [m.model_dump() for m in request.messages],
                'requested_route': request.route, 'references': [r.model_dump() for r in request.references]})
        answer = result['messages'][-1]
        return {**answer, **render_future(model, answer['content'])}


    @app.get('/api/museum/exhibits')
    def exhibits(year: int = Query(default=2046, ge=2006, le=2046),
                 start_year: int = Query(default=2006, ge=2006, le=2046)):
        if start_year > year:
            raise HTTPException(422, 'Le début de la période doit précéder ou égaler sa fin.')
        eligible,contexts,native=museum.temporal_entries(start_year,year)
        native_ids={e.id for e in native}
        return {'title': museum.corpus.title, 'notice': museum.corpus.notice,
            'entries': [e.public() for e in native],
            'context_entries':[e.public() for e in eligible if e.id not in native_ids], 'year_contexts':contexts,
            'start_year': start_year, 'end_year': year, 'historical_cutoff': 2026}

    def entry(identifier):
        try:
            return museum.entry(identifier)
        except KeyError:
            raise HTTPException(404, 'Pièce du musée introuvable.') from None

    @app.get('/api/museum/exhibits/{identifier}')
    def read_exhibit(identifier: str,context_year: int | None = Query(default=None,ge=2006,le=2046)):
        item = entry(identifier)
        context=museum.timeline_context(identifier,context_year) if context_year is not None else None
        if context_year is not None and context is None:
            raise HTTPException(422,'Cette archive ne propose pas de contexte pour cette année.')
        return {**item.public(), 'archive': item.reference(), 'kind': item.kind,'timeline_context':context}

    @app.post('/api/museum/exhibits/{identifier}/answer')
    def answer_quiz(identifier: str, answer: QuizAnswer):
        entry(identifier)
        try:
            return museum.quiz_answer(identifier, answer.choice_id)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.post('/api/museum/chat')
    def museum_chat(request: MuseumChatRequest):
        try:
            with tracing_context(enabled=False):
                result = museum.graph.invoke({'request': request})['result']
                return paired_reply(model, result)
        except KeyError:
            raise HTTPException(422, 'Cette archive est indisponible à l’époque choisie.') from None

    @app.post('/api/museum/memories', status_code=201)
    def restore_memory(request: MemoryRequest):
        selected = entry(request.exhibit_id)
        try:
            review_request = museum.memory_request(request)
        except KeyError:
            raise HTTPException(422, 'Cette pièce n’existe pas encore à votre escale.') from None
        with tracing_context(enabled=False):
            document = analysis_graph.invoke({'request': review_request})['result']
        # An alternative future is not an error relative to the team's scenario.
        if request.perspective == 'alternative':
            document['issues'] = [i for i in document['issues'] if not (
                i['kind'] == 'contradiction' and any(e['source_id'] != 'document' for e in i['evidence']))]
        document['provider'] = model.provider
        document['created_at'] = datetime.now(timezone.utc).isoformat()
        document['museum'] = {'exhibit_id': selected.id, 'year': request.context_year or selected.year,
            'theme': selected.theme, 'kind': selected.kind, 'perspective': request.perspective,
            'visit_year': request.year, 'start_year': request.start_year,'source_year':selected.year,
            'timeline_context':museum.timeline_context(selected.id,request.context_year) if request.context_year is not None else None}
        document['trace'].insert(0, 'Archiviste · pièces du musée retrouvées')
        return store.save(document)

    @app.get('/api/museum/cards')
    def collection():
        return {'cards': [exhibit_card(d) for d in store.list_museum()]}

    @app.post('/api/roles/extract')
    def extract_cv(request: ExtractRequest):
        with tracing_context(enabled=False):
            return extract_profile(model, request)

    @app.post('/api/roles/project')
    def project(request: ProjectionRequest):
        try:
            with tracing_context(enabled=False):
                try:
                    result = project_role(model, museum, request)
                except ProviderError:
                    return role_fallback(request.profile.role)
                return {**result, **render_future(model, result['projection']['outlook'])}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.post('/api/language/2046')
    def future_language(request: LanguageRequest):
        return {'content': request.text, **render_future(model, request.text)}

    @app.post('/api/analyses/{identifier}/future-language')
    def future_document(identifier: str, request: RevisionRequest):
        document = get(identifier)
        if document['revision'] != request.revision:
            raise HTTPException(409, 'Le texte a changé. Rechargez la révision avant de générer sa version 2046.')
        if len(document['current']) > 5000:
            raise HTTPException(422, 'La version 2046 est limitée à 5 000 caractères. Utilisez un passage plus court.')
        result = render_future(model, document['current'])
        if get(identifier)['revision'] != request.revision:
            raise HTTPException(409, 'Le texte a changé pendant la génération. Relancez la version 2046.')
        return {'revision': request.revision, 'content': document['current'], **result}

    @app.get('/api/museum/cards/{identifier}')
    def card(identifier: str, download: bool = False):
        try:
            result = exhibit_card(get(identifier))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        headers = {'Content-Disposition': 'attachment; filename="fiche-musee.json"'} if download else {}
        return JSONResponse(result, headers=headers)

    @app.get('/review')
    def review():
        return FileResponse(config.ROOT / 'ui' / 'index.html')

    @app.get('/')
    def index():
        return FileResponse(config.ROOT / 'ui' / 'museum.html')

    app.mount('/static', StaticFiles(directory=config.ROOT / 'ui'), name='static')
    return app
