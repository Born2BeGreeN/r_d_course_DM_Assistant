from contextlib import contextmanager
import json
import sqlite3
import time
import uuid

from hw3.note_authorization import PolicyError, verify_authorization
from hw3.note_contracts import VERSION, validate


class NoteStore:
    def __init__(self, database):
        self.database = database
        with self.connection() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript('''
                CREATE TABLE IF NOT EXISTS hw3_notes (
                    campaign TEXT NOT NULL, note_id TEXT NOT NULL, principal TEXT NOT NULL,
                    title TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(campaign, note_id));
                CREATE TABLE IF NOT EXISTS hw3_receipts (
                    campaign TEXT NOT NULL, operation_id TEXT NOT NULL, principal TEXT NOT NULL,
                    payload_hash TEXT NOT NULL, receipt TEXT NOT NULL,
                    PRIMARY KEY(campaign, operation_id));
                CREATE TABLE IF NOT EXISTS hw3_approvals (
                    campaign TEXT NOT NULL, operation_id TEXT NOT NULL, principal TEXT NOT NULL,
                    state TEXT NOT NULL, revision INTEGER NOT NULL,
                    payload_hash TEXT NOT NULL, expires_at INTEGER NOT NULL,
                    PRIMARY KEY(campaign, operation_id));
                CREATE TABLE IF NOT EXISTS hw3_events (
                    sequence INTEGER PRIMARY KEY, event TEXT NOT NULL,
                    operation_id TEXT, attempt_id TEXT, outcome TEXT NOT NULL);
            ''')

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.database, timeout=5, isolation_level=None)
        db.execute('PRAGMA synchronous=FULL')
        try:
            yield db
        finally:
            if db.in_transaction:
                db.rollback()
            db.close()

    @staticmethod
    def event(db, event, operation_id, attempt_id, outcome):
        db.execute('INSERT INTO hw3_events(event,operation_id,attempt_id,outcome) VALUES(?,?,?,?)',
                   (event, operation_id, attempt_id, outcome))

    def grant(self, campaign, operation_id, principal, status):
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT principal FROM hw3_approvals WHERE campaign=? AND operation_id=?',
                                  (campaign, operation_id)).fetchone()
            if existing and existing[0] != principal:
                raise PolicyError('ACCESS_DENIED')
            db.execute('''INSERT INTO hw3_approvals VALUES(?,?,?,?,?,?,?)
                       ON CONFLICT(campaign,operation_id) DO UPDATE SET
                       state=excluded.state, revision=excluded.revision,
                       payload_hash=excluded.payload_hash, expires_at=excluded.expires_at''',
                       (campaign, operation_id, principal, status['state'], status['revision'],
                        status['payload_sha256'], status['expires_at']))
            self.event(db, 'approval', operation_id, None, 'approved')
            db.commit()

    def revoke(self, campaign, operation_id, principal):
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("UPDATE hw3_approvals SET state='revoked' WHERE campaign=? AND operation_id=? AND principal=?",
                       (campaign, operation_id, principal))
            self.event(db, 'approval', operation_id, None, 'revoked')
            db.commit()

    @staticmethod
    def approval(db, campaign, principal, operation_id):
        row = db.execute('''SELECT state,revision,payload_hash,expires_at FROM hw3_approvals
                         WHERE campaign=? AND principal=? AND operation_id=?''',
                         (campaign, principal, operation_id)).fetchone()
        return dict(zip(('state', 'revision', 'payload_sha256', 'expires_at'), row)) if row else None

    def read(self, arguments, campaign):
        validate('get_session_note', 'input', arguments)
        if arguments['campaign'] != campaign:
            raise PolicyError('ACCESS_DENIED')
        with self.connection() as db:
            row = db.execute('SELECT title,body FROM hw3_notes WHERE campaign=? AND note_id=?',
                             (campaign, arguments['note_id'])).fetchone()
        if row is None:
            raise PolicyError('NOT_FOUND')
        return validate('get_session_note', 'output', {
            'contract_version': VERSION, 'status': 'ok', 'campaign': campaign,
            'note_id': arguments['note_id'], 'title': row[0], 'body': row[1]})

    def create(self, envelope, *, principal, campaign, key):
        validate('save_session_note', 'input', envelope.payload.as_dict())
        if envelope.payload.campaign != campaign:
            raise PolicyError('ACCESS_DENIED')
        attempt = uuid.uuid4().hex
        op = envelope.operation_id
        with self.connection() as db:
            self.event(db, 'attempt', op, attempt, 'started')
            try:
                db.execute('BEGIN IMMEDIATE')
                claims = verify_authorization(
                    envelope, key=key, principal=principal, now=int(time.time()),
                    status_lookup=lambda actor, operation: self.approval(db, campaign, actor, operation))
                previous = db.execute('''SELECT principal,payload_hash,receipt FROM hw3_receipts
                                         WHERE campaign=? AND operation_id=?''', (campaign, op)).fetchone()
                if previous:
                    if previous[0] != principal:
                        raise PolicyError('ACCESS_DENIED')
                    if previous[1] != claims['payload_sha256']:
                        raise PolicyError('OPERATION_CONFLICT')
                    result = validate('save_session_note', 'output', json.loads(previous[2]))
                    self.event(db, 'attempt_result', op, attempt, 'replayed')
                    db.commit()
                    return result
                note_id = uuid.uuid4().hex
                result = validate('save_session_note', 'output', {
                    'contract_version': VERSION, 'status': 'committed', 'operation_id': op,
                    'principal': principal, 'campaign': campaign, 'payload_sha256': claims['payload_sha256'],
                    'note_id': note_id, 'committed_at': int(time.time())})
                db.execute('INSERT INTO hw3_notes VALUES(?,?,?,?,?)',
                           (campaign, note_id, principal, envelope.payload.title, envelope.payload.body))
                db.execute('INSERT INTO hw3_receipts VALUES(?,?,?,?,?)',
                           (campaign, op, principal, claims['payload_sha256'], json.dumps(result)))
                self.event(db, 'committed_write', op, attempt, 'committed')
                self.event(db, 'attempt_result', op, attempt, 'committed')
                db.commit()
                return result
            except Exception as error:
                db.rollback()
                outcome = str(error) if isinstance(error, PolicyError) else 'STORAGE_UNAVAILABLE'
                self.event(db, 'attempt_result', op, attempt, outcome)
                raise
