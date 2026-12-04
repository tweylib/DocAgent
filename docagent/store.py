"""Persist immutable originals and revision-checked decisions atomically."""
import json
import sqlite3
from contextlib import contextmanager


class ReviewError(ValueError):
    pass


class ConflictError(ReviewError):
    pass


def render(document):
    text = document['original']
    accepted = sorted((i for i in document['issues'] if i['status'] == 'accepted'),
                      key=lambda i: i['start'])
    for previous, following in zip(accepted, accepted[1:]):
        if previous['end'] > following['start']:
            raise ConflictError('Ces modifications se chevauchent. Annulez la première avant de valider la seconde.')
    for issue in reversed(accepted):
        if issue['replacement'] is None:
            raise ReviewError('Une question ne peut pas être appliquée au texte.')
        text = text[:issue['start']] + issue['replacement'] + text[issue['end']:]
    return text


class Store:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS analyses (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def save(self, document):
        with self.connect() as db:
            db.execute('INSERT INTO analyses VALUES (?, ?)', (document['id'], json.dumps(document, ensure_ascii=False)))
        return document

    def get(self, identifier):
        with self.connect() as db:
            row = db.execute('SELECT payload FROM analyses WHERE id=?', (identifier,)).fetchone()
        if not row:
            raise KeyError(identifier)
        return json.loads(row[0])

    def decide(self, identifier, issue_id, decision):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT payload FROM analyses WHERE id=?', (identifier,)).fetchone()
            if not row:
                raise KeyError(identifier)
            document = json.loads(row[0])
            if document['revision'] != decision.revision:
                raise ConflictError('Ce document a changé dans un autre onglet. Rechargez son état.')
            issue = next((i for i in document['issues'] if i['id'] == issue_id), None)
            if issue is None:
                raise KeyError(issue_id)
            if decision.status == 'accepted' and issue['replacement'] is None:
                raise ReviewError('Cette incertitude exige une clarification : aucune correction automatique disponible.')
            issue['status'] = decision.status
            document['current'] = render(document)
            document['revision'] += 1
            db.execute('UPDATE analyses SET payload=? WHERE id=?', (json.dumps(document, ensure_ascii=False), identifier))
            return document

    def list_museum(self):
        with self.connect() as db:
            rows = db.execute('SELECT payload FROM analyses ORDER BY rowid DESC LIMIT 200').fetchall()
        return [document for row in rows if (document := json.loads(row[0])).get('museum')]
