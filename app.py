"""Lead Intelligence Pro V3 — Local Industrial B2B Geospatial & Async Research Server."""
from __future__ import annotations

import logging

import argparse
import asyncio
import base64
import csv
import datetime
import io
import inspect
import json
import math
import os
import queue
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import weakref
import webbrowser
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import parse_qs, urlsplit

import catalog
import engine
try:
    import commercial_buyer_engine
except ImportError:  # pragma: no cover
    commercial_buyer_engine = None  # type: ignore[assignment]
try:
    import tender_signal_engine
except ImportError:  # pragma: no cover
    tender_signal_engine = None  # type: ignore[assignment]
try:
    import industrial_engine
except ImportError:  # pragma: no cover
    industrial_engine = None  # type: ignore[assignment]
import keyword_harvester
try:
    import tier0_enterprise as _tier0_ent
except ImportError:  # pragma: no cover
    _tier0_ent = None  # type: ignore[assignment]
try:
    import orjson as _orjson
except ImportError:  # pragma: no cover
    _orjson = None  # type: ignore[assignment]
from engine import (
    AsyncCrawlSession,
    Fetcher,
    ScanError,
    async_crawl,
    crawl,
    discover,
    domain_key,
    normalize,
    now,
)
from export_xlsx import generate as generate_xlsx, generate_csv
try:
    import apex_v8_engine as _apex_v8
except ImportError:  # pragma: no cover
    _apex_v8 = None  # type: ignore[assignment]

def _load_or_create_persistent_token(data_dir: Path) -> str:
    env_tok = os.environ.get('LEAD_SESSION_TOKEN', '').strip()
    if len(env_tok) >= 24:
        return env_tok
    tok_file = data_dir / '.session_token'
    try:
        if tok_file.is_file():
            saved = tok_file.read_text(encoding='utf-8').strip()
            if len(saved) >= 24:
                return saved
        data_dir.mkdir(parents=True, exist_ok=True)
        fresh = secrets.token_urlsafe(32)
        tok_file.write_text(fresh, encoding='utf-8')
        try:
            os.chmod(tok_file, 0o600)
        except OSError:
            logging.getLogger(__name__).debug('chmod 600 skipped on session token')
        return fresh
    except OSError:
        return secrets.token_urlsafe(32)


ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('LEAD_DATA', str(ROOT / 'data'))).expanduser()
TOKEN = _load_or_create_persistent_token(DATA)

SCHEMA = '''
CREATE TABLE IF NOT EXISTS jobs(
 id INTEGER PRIMARY KEY, url TEXT NOT NULL, domain TEXT NOT NULL, sector TEXT NOT NULL,
 region TEXT NOT NULL, origin TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
 pages INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
 added TEXT NOT NULL, updated TEXT NOT NULL, available REAL NOT NULL DEFAULT 0,
 UNIQUE(domain, sector, region));
CREATE TABLE IF NOT EXISTS contacts(
 id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
 email TEXT NOT NULL, source TEXT NOT NULL, mx TEXT NOT NULL,
 same_domain INTEGER NOT NULL, seen TEXT NOT NULL, UNIQUE(job_id, email));
CREATE TABLE IF NOT EXISTS job_phones(
 job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
 phone TEXT NOT NULL, PRIMARY KEY(job_id, phone));
CREATE TABLE IF NOT EXISTS job_meta(
 job_id INTEGER PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
 province TEXT NOT NULL DEFAULT '', district TEXT NOT NULL DEFAULT '',
 address TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS suppression(email TEXT PRIMARY KEY, added TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS config(key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT OR IGNORE INTO config VALUES('paused', '0');
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status, available, id);
CREATE INDEX IF NOT EXISTS jobs_domain_sec_reg ON jobs(domain, sector, region);
CREATE INDEX IF NOT EXISTS contacts_email ON contacts(email);
CREATE INDEX IF NOT EXISTS contacts_job ON contacts(job_id);
'''


class Store:
    def __init__(self, path: str | Path, pool_size: int = 24) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._conns_lock = threading.Lock()
        self._conns: list[sqlite3.Connection] = []
        self._pool: queue.LifoQueue[sqlite3.Connection] = queue.LifoQueue(maxsize=max(4, pool_size))
        self._finalizer = weakref.finalize(self, Store._cleanup_conns, self._conns, self._conns_lock)
        with self.db() as c:
            c.execute('PRAGMA journal_mode=WAL')
            c.execute('PRAGMA synchronous=NORMAL')
            c.executescript(SCHEMA)
            c.executescript(catalog.SCHEMA)
            if catalog.HAS_FTS5:
                p_cnt = c.execute('SELECT count(*) FROM places').fetchone()[0]
                if p_cnt > 0:
                    f_cnt = c.execute('SELECT count(*) FROM places_fts').fetchone()[0]
                    if f_cnt == 0:
                        c.execute("INSERT INTO places_fts(places_fts) VALUES('rebuild')")

    def _new_conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=30.0, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA busy_timeout=30000')
        c.execute('PRAGMA synchronous=NORMAL')
        c.execute('PRAGMA temp_store=MEMORY')
        c.execute('PRAGMA cache_size=-16384')
        with self._conns_lock:
            self._conns.append(c)
        return c

    @staticmethod
    def _cleanup_conns(conns: list[sqlite3.Connection], lock: threading.Lock) -> None:
        with lock:
            items = list(conns)
            conns.clear()
        for c in items:
            try:
                c.close()
            except sqlite3.Error:
                logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    def close(self) -> None:
        self._local = threading.local()
        while True:
            try:
                self._pool.get_nowait()
            except queue.Empty:
                break
        Store._cleanup_conns(self._conns, self._conns_lock)

    @contextmanager
    def db(self) -> Iterator[sqlite3.Connection]:
        active: sqlite3.Connection | None = getattr(self._local, 'active_conn', None)
        if active is not None:
            yield active
            return
        try:
            c = self._pool.get_nowait()
        except queue.Empty:
            c = self._new_conn()
        self._local.active_conn = c
        try:
            with c:
                yield c
        finally:
            self._local.active_conn = None
            if c.in_transaction:
                c.rollback()
            try:
                self._pool.put_nowait(c)
            except queue.Full:
                with self._conns_lock:
                    if c in self._conns:
                        self._conns.remove(c)
                try:
                    c.close()
                except sqlite3.Error:
                    logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    def add(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        accepted = duplicates = 0
        rejected: list[dict[str, Any]] = []
        prepared: list[tuple[str, str, str, str, str, str, str]] = []
        stamp = now()
        for i, r in enumerate(rows):
            try:
                u = normalize(str(r.get('url', '')))
                sec = str(r.get('sector', '')).strip()[:200]
                reg = str(r.get('region', '')).strip()[:200]
                origin = str(r.get('origin', '')).strip()[:1000]
                if not sec or not reg or not origin:
                    raise ScanError('Sektör, bölge ve kaynak zorunlu')
                prepared.append((u, domain_key(u), sec, reg, origin, stamp, stamp))
            except (ScanError, AttributeError) as e:
                rejected.append({'row': i + 1, 'reason': str(e)})
        if prepared:
            with self.db() as c:
                c.execute('BEGIN IMMEDIATE')
                before = c.total_changes
                c.executemany(
                    'INSERT OR IGNORE INTO jobs(url,domain,sector,region,origin,added,updated) VALUES(?,?,?,?,?,?,?)',
                    prepared,
                )
                accepted = c.total_changes - before
                duplicates = len(prepared) - accepted
        return {'accepted': accepted, 'duplicates': duplicates, 'rejected': rejected}

    def recover(self) -> None:
        with self.db() as c:
            c.execute(
                "UPDATE jobs SET status='queued', attempts=max(0, attempts-1), available=0, "
                "error='Kesinti sonrası yeniden sıraya alındı' WHERE status='running'"
            )

    def paused(self) -> bool:
        with self.db() as c:
            return c.execute("SELECT value FROM config WHERE key='paused'").fetchone()[0] == '1'

    def pause(self, value: bool) -> None:
        with self.db() as c:
            c.execute("UPDATE config SET value=? WHERE key='paused'", ('1' if value else '0',))

    def claim(self) -> dict[str, Any] | None:
        batch = self.claim_batch(1)
        return batch[0] if batch else None

    def claim_batch(self, limit: int = 1) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 128))
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute("SELECT value FROM config WHERE key='paused'").fetchone()[0] == '1':
                return []
            rows = c.execute(
                "SELECT * FROM jobs WHERE status='queued' AND available<=? ORDER BY id LIMIT ?",
                (time.time(), limit),
            ).fetchall()
            if not rows:
                return []
            stamp = now()
            ids = [r['id'] for r in rows]
            placeholders = ','.join('?' for _ in ids)
            c.execute(
                f"UPDATE jobs SET status='running', attempts=attempts+1, updated=? WHERE id IN ({placeholders})",
                [stamp] + ids,
            )
            claimed: list[dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                d['attempts'] += 1
                claimed.append(d)
            return claimed

    def _apply_finish(self, c: sqlite3.Connection, job: dict[str, Any], result: dict[str, Any], stamp: str) -> None:
        jid = job['id']
        c.execute('DELETE FROM contacts WHERE job_id=?', (jid,))
        for r in result['contacts']:
            c.execute(
                'INSERT INTO contacts(job_id,email,source,mx,same_domain,seen) VALUES(?,?,?,?,?,?)',
                (jid, r['email'], r['source'], r['mx'], int(r['same_domain']), r['seen']),
            )
        c.execute('DELETE FROM job_phones WHERE job_id=?', (jid,))
        phones = result.get('phones', [])
        if phones:
            c.executemany('INSERT OR IGNORE INTO job_phones VALUES(?,?)', [(jid, v) for v in phones])
        meta_info = result.get('meta') or {}
        if meta_info.get('province') or meta_info.get('district') or meta_info.get('address'):
            c.execute(
                '''INSERT INTO job_meta(job_id, province, district, address) VALUES(?,?,?,?)
                   ON CONFLICT(job_id) DO UPDATE SET
                     province=excluded.province, district=excluded.district, address=excluded.address''',
                (
                    jid,
                    str(meta_info.get('province', ''))[:120],
                    str(meta_info.get('district', ''))[:120],
                    str(meta_info.get('address', ''))[:500],
                ),
            )
        status = 'done' if result['contacts'] or phones else 'empty'
        if result['warnings']:
            status = 'partial'
        c.execute(
            'UPDATE jobs SET title=?, status=?, pages=?, error=?, updated=? WHERE id=?',
            (result['title'], status, result['pages'], '; '.join(result['warnings'])[:1500], stamp, jid),
        )

    def finish(self, job: dict[str, Any], result: dict[str, Any]) -> None:
        with self.db() as c:
            self._apply_finish(c, job, result, now())

    def fail(self, job: dict[str, Any], error: Any, retry: bool = False, interrupted: bool = False) -> None:
        status = 'queued' if interrupted or (retry and job['attempts'] < 3) else 'failed'
        avail = (time.time() + (0 if interrupted else 20 * job['attempts'])) if status == 'queued' else 0
        with self.db() as c:
            c.execute(
                'UPDATE jobs SET status=?, error=?, updated=?, available=?, attempts=max(0, attempts-?) WHERE id=?',
                (status, str(error)[:1000], now(), avail, int(interrupted), job['id']),
            )

    def flush_outcomes(self, outcomes: list[tuple[str, dict[str, Any], Any, bool, bool]]) -> None:
        if not outcomes:
            return
        stamp = now()
        now_t = time.time()
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            for kind, job, payload, retry, interrupted in outcomes:
                if kind == 'ok':
                    self._apply_finish(c, job, payload, stamp)
                else:
                    status = 'queued' if interrupted or (retry and job['attempts'] < 3) else 'failed'
                    avail = (now_t + (0 if interrupted else 20 * job['attempts'])) if status == 'queued' else 0
                    c.execute(
                        'UPDATE jobs SET status=?, error=?, updated=?, available=?, attempts=max(0, attempts-?) WHERE id=?',
                        (status, str(payload)[:1000], stamp, avail, int(interrupted), job['id']),
                    )

    def retry(self, jid: int) -> int:
        with self.db() as c:
            return c.execute(
                "UPDATE jobs SET status='queued', attempts=0, available=0, updated=? "
                "WHERE id=? AND status IN ('failed','partial','empty','done')",
                (now(), jid),
            ).rowcount

    def retry_all_failed(self) -> int:
        with self.db() as c:
            return c.execute(
                "UPDATE jobs SET status='queued', attempts=0, available=0, updated=? WHERE status='failed'",
                (now(),),
            ).rowcount

    def delete(self, jid: int) -> int:
        with self.db() as c:
            return c.execute("DELETE FROM jobs WHERE id=? AND status!='running'", (jid,)).rowcount

    def suppress(self, email: str) -> None:
        email = email.strip().lower()
        if '@' not in email or len(email) > 254:
            raise ValueError('E-posta geçersiz')
        with self.db() as c:
            c.execute('INSERT OR IGNORE INTO suppression VALUES(?,?)', (email, now()))

    def status(self) -> dict[str, Any]:
        with self.db() as c:
            counts = {r[0]: r[1] for r in c.execute('SELECT status, count(*) FROM jobs GROUP BY status')}
            contacts = c.execute(
                'SELECT count(DISTINCT email) FROM contacts WHERE email NOT IN (SELECT email FROM suppression)'
            ).fetchone()[0]
            verified = c.execute(
                "SELECT count(DISTINCT email) FROM contacts "
                "WHERE mx='mx' AND same_domain=1 AND email NOT IN (SELECT email FROM suppression)"
            ).fetchone()[0]
            phones = c.execute('SELECT count(DISTINCT phone) FROM job_phones').fetchone()[0]
            paused = c.execute("SELECT value FROM config WHERE key='paused'").fetchone()[0] == '1'
            return {
                'counts': counts,
                'contacts': contacts,
                'strong': verified,
                'phones': phones,
                'paused': paused,
            }

    def listing(self, q: str = '', status: str = '', limit: int = 100, offset: int = 0) -> dict[str, Any]:
        where = ' WHERE (j.domain LIKE ? OR j.title LIKE ? OR j.sector LIKE ? OR j.region LIKE ?)'
        params: list[Any] = ['%' + q + '%'] * 4
        if status:
            where += ' AND j.status=?'
            params.append(status)
        with self.db() as c:
            total = c.execute('SELECT count(*) FROM jobs j' + where, params).fetchone()[0]
            rows = [
                dict(x)
                for x in c.execute(
                    '''SELECT j.*,
                              (SELECT count(*) FROM contacts t WHERE t.job_id=j.id AND t.email NOT IN (SELECT email FROM suppression)) AS emails,
                              (SELECT count(*) FROM job_phones tp WHERE tp.job_id=j.id) AS phones
                       FROM jobs j'''
                    + where
                    + ' ORDER BY j.id DESC LIMIT ? OFFSET ?',
                    params + [limit, offset],
                )
            ]
            return {'rows': rows, 'total': total}

    def details(self, jid: int) -> list[dict[str, Any]]:
        with self.db() as c:
            return [
                dict(x)
                for x in c.execute(
                    'SELECT * FROM contacts WHERE job_id=? AND email NOT IN (SELECT email FROM suppression) '
                    'ORDER BY same_domain DESC, email',
                    (jid,),
                )
            ]

    def job_phones(self, jid: int) -> list[str]:
        with self.db() as c:
            return [r[0] for r in c.execute('SELECT phone FROM job_phones WHERE job_id=? ORDER BY phone', (jid,))]

    def export(self) -> bytes:
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow([
            'Firma sayfa başlığı', 'Web sitesi', 'Sektör (kullanıcı etiketi)', 'Bölge (kullanıcı etiketi)',
            'Kurumsal e-posta', 'E-posta kaynak URL', 'MX durumu', 'Aynı alan',
            'Son görülme (UTC)', 'Giriş kaynağı', 'Tarama durumu',
        ])

        def safe(x: Any) -> str:
            s = str(x if x is not None else '')
            if s.lstrip().startswith(('=', '+', '-', '@')) or s.startswith(('\r', '\n', '\t')):
                return "'" + s
            return s

        with self.db() as c:
            for r in c.execute(
                '''SELECT j.title, j.url, j.sector, j.region, t.email, t.source, t.mx, t.same_domain,
                          t.seen, j.origin, j.status
                   FROM contacts t JOIN jobs j ON j.id = t.job_id
                   WHERE t.email NOT IN (SELECT email FROM suppression)
                     AND t.id = (
                       SELECT t2.id FROM contacts t2
                       WHERE t2.email = t.email
                       ORDER BY t2.same_domain DESC, (t2.mx='mx') DESC, t2.seen DESC, t2.id ASC LIMIT 1
                     )
                   ORDER BY j.sector, j.domain, t.email'''
            ):
                writer.writerow([safe(x) for x in r])
        return ('\ufeff' + out.getvalue()).encode('utf-8')

    def backup(self, dest: str | Path) -> None:
        with self.db() as c:
            target = sqlite3.connect(dest)
            try:
                c.backup(target)
            finally:
                target.close()


class Workers:
    """Hybrid industrial worker engine: HTTP/2 asyncio loop in production, thread-pool for sync fixtures."""

    def __init__(self, store: Store, fetch: Any, workers: int = 64) -> None:
        self.store = store
        self.fetch = fetch
        self.workers = max(1, min(workers, 256))
        self.stop = threading.Event()
        self._use_async = bool(getattr(fetch, 'supports_async', False))
        self._thread: threading.Thread | None = None
        self.pool: ThreadPoolExecutor | None = (
            None if self._use_async else ThreadPoolExecutor(max_workers=self.workers)
        )

    def start(self) -> None:
        self.store.recover()
        if self._use_async:
            self._thread = threading.Thread(target=self._run_async_driver, name='AsyncCrawler', daemon=True)
            self._thread.start()
        elif self.pool is not None:
            for _ in range(self.workers):
                self.pool.submit(self._run_sync_worker)

    def _run_sync_worker(self) -> None:
        while not self.stop.is_set():
            try:
                job = self.store.claim()
            except sqlite3.Error:
                self.stop.wait(0.5)
                continue
            if not job:
                self.stop.wait(0.08)
                continue
            try:
                res = crawl(self.fetch, job['url'], stop=self.stop.is_set)
                self.store.finish(job, res)
            except ScanError as e:
                self.store.fail(job, e, e.retry, self.stop.is_set())
            except Exception as e:
                self.store.fail(job, 'İşlem hatası: ' + type(e).__name__, True)

    def _run_async_driver(self) -> None:
        try:
            import uvloop  # type: ignore[import-not-found]
            asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
        except ImportError:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
        asyncio.run(self._async_supervisor())

    async def _async_supervisor(self) -> None:
        delay = getattr(self.fetch, 'default_delay', 0.35)
        out_buf: list[tuple[str, dict[str, Any], Any, bool, bool]] = []
        active: set[asyncio.Task[None]] = set()
        batch_size = max(4, min(32, self.workers // 2))

        async def flush() -> None:
            if not out_buf:
                return
            items = list(out_buf)
            out_buf.clear()
            await asyncio.to_thread(self.store.flush_outcomes, items)

        async with AsyncCrawlSession(concurrency=self.workers, default_delay=delay) as session:
            async def handle_job(job: dict[str, Any]) -> None:
                try:
                    res = await async_crawl(session, job['url'], stop=self.stop.is_set)
                    out_buf.append(('ok', job, res, False, False))
                except ScanError as e:
                    out_buf.append(('err', job, e, e.retry, self.stop.is_set()))
                except Exception as e:
                    out_buf.append(('err', job, 'İşlem hatası: ' + type(e).__name__, True, self.stop.is_set()))

            last_flush = time.monotonic()
            while not self.stop.is_set():
                done = {t for t in active if t.done()}
                active -= done
                if len(out_buf) >= 24 or (out_buf and time.monotonic() - last_flush >= 0.3):
                    await flush()
                    last_flush = time.monotonic()

                capacity = self.workers - len(active)
                if capacity > 0:
                    try:
                        claimed = await asyncio.to_thread(self.store.claim_batch, min(capacity, batch_size))
                    except sqlite3.Error:
                        claimed = []
                    for job in claimed:
                        t = asyncio.create_task(handle_job(job))
                        active.add(t)
                    if not claimed:
                        if active:
                            await asyncio.wait(active, timeout=0.15, return_when=asyncio.FIRST_COMPLETED)
                        else:
                            await flush()
                            await asyncio.sleep(0.2)
                        continue
                else:
                    await asyncio.wait(active, timeout=0.2, return_when=asyncio.FIRST_COMPLETED)

            if active:
                await asyncio.gather(*active, return_exceptions=True)
            await flush()

    def close(self) -> None:
        self.stop.set()
        if self._thread is not None:
            self._thread.join(timeout=15.0)
        if self.pool is not None:
            self.pool.shutdown(wait=True)


class Handler(BaseHTTPRequestHandler):
    server_version = 'LeadLocal/3.0'
    CLOUD_ORIGINS = (
        'https://haritalar.web.app',
        'https://haritalar.firebaseapp.com',
        'https://haritalar.77.216.202.133.sslip.io',
    )

    def _allowed_origins(self) -> tuple[str, ...]:
        port = self.server.server_port  # type: ignore[attr-defined]
        return (f'http://127.0.0.1:{port}', f'http://localhost:{port}', *self.CLOUD_ORIGINS)

    def _cors_headers(self) -> dict[str, str]:
        origin = self.headers.get('Origin')
        if origin and origin in self._allowed_origins():
            return {
                'Access-Control-Allow-Origin': origin,
                'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
                'Access-Control-Allow-Headers': 'Content-Type, X-Local-Token, X-Bridge-Key',
                'Access-Control-Allow-Private-Network': 'true',
                'Access-Control-Expose-Headers': 'Content-Disposition',
                'Vary': 'Origin',
            }
        return {}

    def send_data(
        self,
        body: bytes,
        typ: str = 'application/json; charset=utf-8',
        code: int = 200,
        extra: dict[str, str] | None = None,
    ) -> None:
        out_body = body
        use_gzip = False
        ae = (self.headers.get('Accept-Encoding') or '').lower()
        if (
            'gzip' in ae
            and len(body) > 1024
            and typ.startswith(('application/json', 'text/'))
            and not (extra and 'Content-Encoding' in extra)
        ):
            comp = zlib.compressobj(level=4, wbits=16 + zlib.MAX_WBITS)
            out_body = comp.compress(body) + comp.flush()
            use_gzip = True
        self.send_response(code)
        self.send_header('Content-Type', typ)
        self.send_header('Content-Length', str(len(out_body)))
        if use_gzip:
            self.send_header('Content-Encoding', 'gzip')
            self.send_header('Vary', 'Accept-Encoding')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header(
            'Content-Security-Policy',
            "default-src 'self'; script-src 'self' https://unpkg.com blob:; worker-src 'self' blob:; child-src blob:; "
            "style-src 'self' 'unsafe-inline' https://unpkg.com; "
            "connect-src 'self' https://dns.google https://cloudflare-dns.com https://crt.sh https://api.certspotter.com https://nominatim.openstreetmap.org "
            "https://photon.komoot.io https://api.openstreetmap.org "
            "https://maps.mail.ru https://overpass-api.de https://overpass.private.coffee https://overpass.kumi.systems https://unpkg.com "
            "https://basemaps.cartocdn.com https://*.basemaps.cartocdn.com https://tiles.openfreemap.org; "
            "img-src 'self' data: blob: https://basemaps.cartocdn.com https://*.basemaps.cartocdn.com; "
            "font-src 'self' data: https://basemaps.cartocdn.com https://*.basemaps.cartocdn.com https://tiles.openfreemap.org; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        try:
            self.end_headers()
            self.wfile.write(out_body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return

    def out(self, value: Any, code: int = 200) -> None:
        raw = _orjson.dumps(value) if _orjson is not None else json.dumps(value, ensure_ascii=False).encode()
        self.send_data(raw, code=code)

    def check(self, api: bool = False) -> bool:
        port = self.server.server_port  # type: ignore[attr-defined]
        if self.headers.get('Host') not in (f'127.0.0.1:{port}', f'localhost:{port}'):
            self.out({'error': 'Geçersiz Host'}, 403)
            return False
        origin = self.headers.get('Origin')
        if origin is not None and origin not in self._allowed_origins():
            self.out({'error': 'Geçersiz Origin'}, 403)
            return False
        if api and not secrets.compare_digest(self.headers.get('X-Local-Token', ''), TOKEN):
            b_key_cfg = os.environ.get('HARITALAR_BRIDGE_KEY', '').strip()
            b_key_hdr = self.headers.get('X-Bridge-Key', '').strip()
            if (
                urlsplit(self.path).path == '/api/industrial/tenders_signals/ingest_bridge'
                and b_key_cfg
                and b_key_hdr
                and secrets.compare_digest(b_key_hdr, b_key_cfg)
            ):
                return True
            self.out({'error': 'Oturum anahtarı gerekli'}, 403)
            return False
        return True

    def do_OPTIONS(self) -> None:
        port = self.server.server_port  # type: ignore[attr-defined]
        if self.headers.get('Host') not in (f'127.0.0.1:{port}', f'localhost:{port}'):
            self.out({'error': 'Geçersiz Host'}, 403)
            return
        origin = self.headers.get('Origin')
        if origin is not None and origin not in self._allowed_origins():
            self.out({'error': 'Geçersiz Origin'}, 403)
            return
        self.send_response(204)
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        self.send_header('Access-Control-Max-Age', '600')
        self.end_headers()

    def do_GET(self) -> None:
        p = urlsplit(self.path)
        q = parse_qs(p.query)
        api = p.path.startswith('/api/')
        if not self.check(api and p.path != '/api/session'):
            return
        s: Store = self.server.store  # type: ignore[attr-defined]
        try:
            if p.path == '/api/session':
                self.out({'token': TOKEN, 'engine': 'v8-apex' if _apex_v8 else 'v7-pro'})
                return
            if _apex_v8 is not None and p.path.startswith('/api/v8/'):
                v8_db = str(getattr(s, 'path', DATA / 'leads.sqlite3'))
                v8_res = _apex_v8.handle_apex_http_request('GET', p.path, q, v8_db)
                if v8_res is not None:
                    v8_code, v8_ctype, v8_body = v8_res
                    self.send_response(v8_code)
                    self.send_header('Content-Type', v8_ctype)
                    self.send_header('Content-Length', str(len(v8_body)))
                    if p.path == '/api/v8/export-crm.html':
                        self.send_header('Content-Disposition', 'attachment; filename="Satis_Takip_CRM.html"')
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('X-Content-Type-Options', 'nosniff')
                    for k, v in self._cors_headers().items():
                        self.send_header(k, v)
                    self.end_headers()
                    self.wfile.write(v8_body)
                    return
            if _apex_v8 is not None and p.path == '/api/export.bundle':
                with tempfile.TemporaryDirectory(prefix='vb_bundle_') as tmp:
                    v8_db = str(getattr(s, 'path', DATA / 'leads.sqlite3'))
                    pkg_dir = Path(tmp) / 'paket'
                    packager = _apex_v8.VeriBankasiFulfillmentPackager(db_path=v8_db)
                    packager.export_full_bundle(
                        output_dir=str(pkg_dir),
                        package_title=q.get('title', ['Kurumsal Firma Paketi'])[0][:120],
                        quota=max(1, int(q.get('quota', ['1000'])[0])),
                        city_filter=q.get('region', [''])[0],
                        sector_query=q.get('sector', [''])[0],
                    )
                    archive_base = str(Path(tmp) / 'veri_bankasi_teslimat')
                    zip_file = Path(shutil.make_archive(archive_base, 'zip', root_dir=str(pkg_dir)))
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/zip')
                    self.send_header('Content-Length', str(zip_file.stat().st_size))
                    self.send_header('Content-Disposition', 'attachment; filename="veri_bankasi_paket.zip"')
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('X-Content-Type-Options', 'nosniff')
                    for k, v in self._cors_headers().items():
                        self.send_header(k, v)
                    self.end_headers()
                    with zip_file.open('rb') as f:
                        shutil.copyfileobj(f, self.wfile)
                return
            if p.path == '/api/status':
                self.out(s.status())
                return
            if p.path == '/api/jobs':
                self.out(
                    s.listing(
                        q.get('q', [''])[0][:200],
                        q.get('status', [''])[0],
                        100,
                        max(0, int(q.get('offset', ['0'])[0])),
                    )
                )
                return
            if p.path == '/api/contacts':
                self.out(s.details(int(q['id'][0])))
                return
            if p.path == '/api/phones':
                self.out({'phones': s.job_phones(int(q['id'][0]))})
                return
            if p.path == '/api/places':
                self.out(
                    catalog.listing(
                        s,
                        q.get('sector', [''])[0],
                        q.get('region', [''])[0],
                        q.get('minimum', ['0'])[0],
                        q.get('box', [''])[0],
                        int(q.get('offset', ['0'])[0]),
                        q.get('district', [''])[0],
                    )
                )
                return
            if p.path == '/api/portfolio':
                self.out(
                    catalog.portfolio_listing(
                        s,
                        q.get('sector', [''])[0],
                        q.get('region', [''])[0],
                        q.get('district', [''])[0],
                        q.get('contact_mode', ['all'])[0],
                        q.get('minimum', ['0'])[0],
                        q.get('box', [''])[0],
                        int(q.get('offset', ['0'])[0]),
                        int(q.get('limit', ['100'])[0]),
                        q.get('nace', [''])[0],
                    )
                )
                return
            if p.path == '/api/industrial/commercial_buyers/sources' and commercial_buyer_engine is not None:
                self.out(commercial_buyer_engine.get_github_repositories_catalog(DATA / 'leads.sqlite3'))
                return
            if p.path == '/api/industrial/commercial_buyers' and commercial_buyer_engine is not None:
                self.out(
                    commercial_buyer_engine.query_commercial_buyers(
                        s,
                        product=q.get('product', [''])[0],
                        segment=q.get('segment', [''])[0],
                        source_filter=q.get('source_filter', ['all'])[0],
                        province=q.get('province', [''])[0],
                        contact_mode=q.get('contact_mode', ['all'])[0],
                        search_q=q.get('q', [''])[0],
                        offset=int(q.get('offset', ['0'])[0]),
                        limit=int(q.get('limit', ['100'])[0]),
                    )
                )
                return
            if p.path == '/api/industrial/tenders_signals' and tender_signal_engine is not None:
                self.out(
                    tender_signal_engine.query_tenders_signals(
                        getattr(s, 'path', DATA / 'leads.sqlite3'),
                        category_type=q.get('category_type', [''])[0] or q.get('category', [''])[0],
                        ownership_tier=q.get('ownership_tier', ['all'])[0],
                        signal_nature=q.get('signal_nature', ['all'])[0],
                        product=q.get('product', [''])[0],
                        province=q.get('province', [''])[0],
                        status_filter=q.get('status_filter', ['all'])[0],
                        contact_mode=q.get('contact_mode', ['all'])[0],
                        search_q=q.get('q', [''])[0],
                        offset=int(q.get('offset', ['0'])[0]),
                        limit=int(q.get('limit', ['100'])[0]),
                    )
                )
                return
            if p.path.startswith('/api/industrial/') and industrial_engine is None:
                self.out({'error': 'Endüstriyel modül bu sunucuda devre dışı', 'module': 'industrial_engine'}, 503)
                return
            if p.path == '/api/industrial/status':
                force_st = q.get('selftest', ['0'])[0] in ('1', 'true', 'yes')
                self.out(industrial_engine.get_engine_status(force_selftest=force_st))
                return
            if p.path == '/api/industrial/analytics':
                force_an = q.get('refresh', ['0'])[0] in ('1', 'true', 'yes')
                self.out(industrial_engine.get_database_analytics(DATA / 'leads.sqlite3', force_refresh=force_an))
                return
            if p.path == '/api/industrial/h3_clusters':
                reg = q.get('region', ['İstanbul, Türkiye'])[0]
                sec = q.get('sector', [''])[0]
                res_lvl = int(q.get('resolution', ['7'])[0])
                self.out(industrial_engine.get_city_h3_clusters(DATA / 'leads.sqlite3', reg, sec, res_lvl))
                return
            if p.path == '/api/industrial/domain_intel':
                dom = q.get('domain', [''])[0].strip()
                if not dom:
                    raise ValueError('Alan adı gerekli')
                self.out(industrial_engine.inspect_domain_infrastructure(dom))
                return
            if p.path == '/api/ct_logs':
                query_str = q.get('query', [''])[0]
                limit_int = int(q.get('limit', ['50'])[0])
                if not (1 <= limit_int <= 200):
                    raise ValueError('Sertifika sorgu sınırı 1..200 arasında olmalı')
                try:
                    if engine.fetch_ct_logs is getattr(engine, '_ORIG_FETCH_CT_LOGS', None):
                        ct_meta = asyncio.run(engine.fetch_ct_logs_with_meta(query_str, limit_int))
                        if ct_meta.get('upstream_failed'):
                            self.out(
                                {
                                    'error': 'Sertifika şeffaflık sunucularına ulaşılamadı',
                                    'tier_errors': ct_meta.get('tier_errors', []),
                                },
                                502,
                            )
                            return
                        logs = ct_meta['records']
                        self.out({
                            'query': query_str,
                            'count': len(logs),
                            'domains': logs,
                            'records': logs,
                            'source_engine': ct_meta.get('source_engine', ''),
                            'tier_errors': ct_meta.get('tier_errors', []),
                        })
                        return
                    res_ct = engine.fetch_ct_logs(query_str, limit_int)
                    logs = asyncio.run(res_ct) if inspect.isawaitable(res_ct) else res_ct
                except Exception as exc:
                    self.out({'error': str(exc)}, 500)
                    return
                self.out({'query': query_str, 'count': len(logs), 'domains': logs, 'records': logs, 'source_engine': 'custom'})
                return
            if p.path == '/api/export.xlsx':
                exp_sec = q.get('sector', [''])[0] or catalog.nace_to_sector_hint(q.get('nace', [''])[0])
                with tempfile.TemporaryDirectory(prefix='lead_export_') as tmp:
                    dest = Path(tmp) / 'leads.xlsx'
                    generate_xlsx(
                        s,
                        dest,
                        exp_sec,
                        q.get('region', [''])[0],
                        float(q.get('minimum', ['0'])[0]),
                        q.get('box', [''])[0],
                        q.get('district', [''])[0],
                        q.get('contact_mode', ['all'])[0],
                    )
                    self.send_response(200)
                    self.send_header(
                        'Content-Type',
                        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    )
                    self.send_header('Content-Length', str(dest.stat().st_size))
                    self.send_header('Content-Disposition', 'attachment; filename="firmalar.xlsx"')
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('X-Content-Type-Options', 'nosniff')
                    for k, v in self._cors_headers().items():
                        self.send_header(k, v)
                    self.end_headers()
                    with dest.open('rb') as f:
                        shutil.copyfileobj(f, self.wfile)
                return
            if p.path == '/api/portfolio.csv':
                csv_sec = q.get('sector', [''])[0] or catalog.nace_to_sector_hint(q.get('nace', [''])[0])
                with tempfile.TemporaryDirectory(prefix='lead_csv_export_') as tmp:
                    dest = Path(tmp) / 'firmalar.csv'
                    generate_csv(
                        s,
                        dest,
                        csv_sec,
                        q.get('region', [''])[0],
                        float(q.get('minimum', ['0'])[0]),
                        q.get('box', [''])[0],
                        q.get('district', [''])[0],
                        q.get('contact_mode', ['all'])[0],
                    )
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/csv; charset=utf-8')
                    self.send_header('Content-Length', str(dest.stat().st_size))
                    self.send_header('Content-Disposition', 'attachment; filename="firmalar.csv"')
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('X-Content-Type-Options', 'nosniff')
                    for k, v in self._cors_headers().items():
                        self.send_header(k, v)
                    self.end_headers()
                    with dest.open('rb') as f:
                        shutil.copyfileobj(f, self.wfile)
                return
            if p.path == '/api/keyword/enterprise_status':
                if _tier0_ent is None:
                    self.out({'available': False, 'enterprise': {}, 'flywheel': {}, 'dlq': {'total': 0, 'recent': []}})
                else:
                    self.out({
                        'available': True,
                        'enterprise': _tier0_ent.get_enterprise_capabilities(),
                        'flywheel': _tier0_ent.get_flywheel_stats(),
                        'dlq': _tier0_ent.get_dlq_summary(limit=10),
                        'marketplaces': [
                            {'key': m['key'], 'name': m['name'], 'region': m['region']}
                            for m in getattr(keyword_harvester, 'list_marketplace_platforms', lambda: [])()
                        ],
                    })
                return
            if p.path == '/api/keyword/stream':
                if _tier0_ent is None:
                    self.out({'error': 'Enterprise SSE akış modülü yüklü değil'}, 503)
                    return
                job_id = q.get('job_id', [''])[0].strip()
                if not job_id:
                    raise ValueError('job_id gerekli')
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
                self.send_header('Cache-Control', 'no-cache, no-transform')
                self.send_header('Connection', 'close')
                self.send_header('X-Accel-Buffering', 'no')
                self.send_header('X-Content-Type-Options', 'nosniff')
                for k, v in self._cors_headers().items():
                    self.send_header(k, v)
                self.end_headers()
                offset = 0
                t_start = time.monotonic()
                last_ping = time.monotonic()
                while time.monotonic() - t_start < 180.0:
                    evts, done = _tier0_ent.read_job_events_since(job_id, offset=offset)
                    for ev in evts:
                        offset += 1
                        payload = json.dumps(ev.get('data') or {}, ensure_ascii=False)
                        frame = f"id: {ev.get('id', offset)}\nevent: {ev.get('event', 'message')}\ndata: {payload}\n\n".encode('utf-8')
                        try:
                            self.wfile.write(frame)
                            self.wfile.flush()
                        except OSError:
                            return
                        last_ping = time.monotonic()
                    if done:
                        break
                    if time.monotonic() - last_ping >= 8.0:
                        try:
                            self.wfile.write(b': keepalive\n\n')
                            self.wfile.flush()
                        except OSError:
                            return
                        last_ping = time.monotonic()
                    time.sleep(0.25)
                return
            if p.path == '/api/keyword/latest':
                kw_db = getattr(s, 'path', DATA / 'leads.sqlite3')
                rid_raw = q.get('run_id', [''])[0].strip()
                rid = int(rid_raw) if rid_raw.isdigit() else None
                saved = keyword_harvester.load_latest_harvest_run(kw_db, run_id=rid)
                self.out(saved or {'empty': True, 'records': []})
                return
            if p.path == '/api/keyword/export.xlsx':
                kw_db = getattr(s, 'path', DATA / 'leads.sqlite3')
                rid_raw = q.get('run_id', [''])[0].strip()
                rid = int(rid_raw) if rid_raw.isdigit() else None
                saved = keyword_harvester.load_latest_harvest_run(kw_db, run_id=rid)
                if not saved or not saved.get('records'):
                    self.out({'error': 'Dışa aktarılacak anahtar kelime sonucu bulunamadı'}, 404)
                    return
                with tempfile.NamedTemporaryFile(prefix='kw_export_', suffix='.xlsx', delete=False) as tf:
                    tmp_xlsx = Path(tf.name)
                try:
                    keyword_harvester.export_harvest_xlsx(saved['records'], str(saved.get('keyword', '')), tmp_xlsx)
                    xlsx_bytes = tmp_xlsx.read_bytes()
                finally:
                    tmp_xlsx.unlink(missing_ok=True)
                self.send_data(
                    xlsx_bytes,
                    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    extra={'Content-Disposition': 'attachment; filename="anahtar-kelime-cikti.xlsx"'},
                )
                return
            if p.path == '/api/keyword/export.csv':
                kw_db = getattr(s, 'path', DATA / 'leads.sqlite3')
                rid_raw = q.get('run_id', [''])[0].strip()
                rid = int(rid_raw) if rid_raw.isdigit() else None
                saved = keyword_harvester.load_latest_harvest_run(kw_db, run_id=rid)
                if not saved or not saved.get('records'):
                    self.out({'error': 'Dışa aktarılacak anahtar kelime sonucu bulunamadı'}, 404)
                    return
                csv_bytes = keyword_harvester.export_harvest_csv_bytes(saved['records'], str(saved.get('keyword', '')))
                self.send_data(
                    csv_bytes,
                    'text/csv; charset=utf-8',
                    extra={'Content-Disposition': 'attachment; filename="anahtar-kelime-cikti.csv"'},
                )
                return
            if p.path == '/api/export':
                self.send_data(
                    s.export(),
                    'text/csv; charset=utf-8',
                    extra={'Content-Disposition': 'attachment; filename="lead-contacts.csv"'},
                )
                return
            files = {
                '/': ('index.html', 'text/html; charset=utf-8'),
                '/index.html': ('index.html', 'text/html; charset=utf-8'),
                '/satis.js': ('satis.js', 'text/javascript; charset=utf-8'),
                '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
                '/xlsx-engine.js': ('xlsx-engine.js', 'text/javascript; charset=utf-8'),
                '/style.css': ('style.css', 'text/css; charset=utf-8'),
                '/data/manifest.json': ('data/manifest.json', 'application/json; charset=utf-8'),
                '/downloads/lead-intelligence-pro.zip': ('downloads/lead-intelligence-pro.zip', 'application/zip'),
            }
            if re.fullmatch(r'/satis-[0-9a-f]{12}\.json\.gz', p.path):
                files[p.path] = (p.path[1:], 'application/gzip')
            if p.path in files:
                f_name, typ = files[p.path]
                f_path = ROOT / 'hosting' / f_name
                if f_path.is_file():
                    self.send_data(f_path.read_bytes(), typ)
                    return
            if p.path.startswith('/data/') and p.path.endswith('.json.gz'):
                safe_name = Path(p.path).name
                gz_path = (ROOT / 'hosting' / 'data' / safe_name).resolve()
                if gz_path.parent == (ROOT / 'hosting' / 'data').resolve() and gz_path.is_file():
                    self.send_data(gz_path.read_bytes(), 'application/gzip')
                    return
            self.out({'error': 'Bulunamadı'}, 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except (ValueError, KeyError):
            self.out({'error': 'Geçersiz parametre'}, 400)
        except Exception as e:
            self.out({'error': 'Yerel işlem hatası: ' + type(e).__name__}, 500)

    def do_POST(self) -> None:
        if not self.check(True):
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            p = urlsplit(self.path).path
            s: Store = self.server.store  # type: ignore[attr-defined]
            if not 0 < size <= (catalog.MAX_BYTES if p == '/api/places/import' else 8_000_000):
                raise ValueError('İstek boyutu sınırı')
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                raise ValueError('JSON gerekli')
            d = json.loads(self.rfile.read(size))
            if p.startswith('/api/industrial/') and industrial_engine is None:
                self.out({'error': 'Endüstriyel modül bu sunucuda devre dışı', 'module': 'industrial_engine'}, 503)
                return
            if p == '/api/keyword/harvest':
                kw = str(d.get('keyword', '')).strip()
                if len(kw) < 2:
                    raise ValueError('En az 2 karakterlik bir anahtar kelime girin')
                kw_db = getattr(s, 'path', DATA / 'leads.sqlite3')
                scope_v = str(d.get('scope', 'hybrid')).strip().lower() or 'hybrid'
                country_v = str(d.get('country', 'Türkiye')).strip() or 'Türkiye'
                city_v = str(d.get('city', '')).strip()[:100]
                t_limit = max(50, min(2500, int(d.get('target_limit', 500))))
                m_sites = max(0, min(100, int(d.get('max_sites', 16))))
                use_local = bool(d.get('use_local_db', True))
                use_web = bool(d.get('use_web', True))
                use_gh = bool(d.get('use_github', True))
                use_ct = bool(d.get('use_ct', False))
                use_maps = bool(d.get('use_maps', True))
                use_mkts = bool(d.get('use_marketplaces', True))
                mkt_regions = tuple(d.get('marketplace_regions') or ('tr', 'global'))
                mkt_platforms = d.get('marketplace_platforms') or None
                fast_p1 = bool(d.get('fast_phase1', True))
                if fast_p1:
                    res = keyword_harvester.harvest_phase1_instant(
                        keyword=kw,
                        scope=scope_v,
                        country=country_v,
                        city=city_v,
                        db_path=kw_db,
                        target_limit=t_limit,
                        use_local_db=use_local,
                        use_web=use_web,
                        use_github=use_gh,
                        use_ct=use_ct,
                        use_maps=use_maps,
                        use_marketplaces=use_mkts,
                        marketplace_regions=mkt_regions,
                        marketplace_platforms=mkt_platforms,
                    )
                    if bool(d.get('start_stream', False)):
                        res['job_id'] = keyword_harvester.start_persistent_stream_job(
                            keyword=kw,
                            phase1_payload=res,
                            scope=scope_v,
                            country=country_v,
                            city=city_v,
                            db_path=kw_db,
                            use_web=use_web,
                            use_permutation_smtp=bool(d.get('use_permutation_smtp', True)),
                            verify_mx=bool(d.get('verify_mx', True)),
                            use_maps=use_maps,
                            use_marketplaces=use_mkts,
                            marketplace_regions=mkt_regions,
                            marketplace_platforms=mkt_platforms,
                        )
                else:
                    res = keyword_harvester.harvest_contacts_by_keyword(
                        keyword=kw,
                        scope=scope_v,
                        country=country_v,
                        city=city_v,
                        db_path=kw_db,
                        max_sites=m_sites,
                        use_local_db=use_local,
                        use_web=use_web,
                        use_github=use_gh,
                        use_ct=use_ct,
                        use_permutation_smtp=bool(d.get('use_permutation_smtp', True)),
                        verify_mx=bool(d.get('verify_mx', True)),
                        use_maps=use_maps,
                        use_marketplaces=use_mkts,
                        marketplace_regions=mkt_regions,
                        marketplace_platforms=mkt_platforms,
                    )
                self.out(res)
                return
            if p == '/api/keyword/marketplaces_search':
                q_str = str(d.get('query', '') or d.get('keyword', '')).strip()
                if len(q_str) < 2:
                    raise ValueError('Pazaryeri araması için en az 2 karakter gerekli')
                res = keyword_harvester.search_live_marketplaces_direct(
                    query=q_str,
                    scope=str(d.get('scope', 'hybrid')).strip().lower() or 'hybrid',
                    country=str(d.get('country', 'Türkiye')).strip() or 'Türkiye',
                    city=str(d.get('city', '')).strip()[:100],
                    regions=tuple(d.get('regions') or d.get('marketplace_regions') or ('tr', 'global')),
                    platforms=d.get('platforms') or d.get('marketplace_platforms') or None,
                    include_live_storefront=bool(d.get('include_live_storefront', True)),
                    crawl_sites=bool(d.get('crawl_sites', True)),
                    limit=max(10, min(2500, int(d.get('limit', 500)))),
                    db_path=getattr(s, 'path', DATA / 'leads.sqlite3'),
                )
                self.out(res)
                return
            if p == '/api/keyword/maps_search':
                q_str = str(d.get('query', '') or d.get('keyword', '')).strip()
                if len(q_str) < 2:
                    raise ValueError('Canlı harita araması için en az 2 karakter gerekli')
                res = keyword_harvester.search_live_maps_direct(
                    query=q_str,
                    country=str(d.get('country', 'Türkiye')).strip() or 'Türkiye',
                    city=str(d.get('city', '')).strip()[:100],
                    include_browser_engines=bool(d.get('include_browser_engines', True)),
                    crawl_sites=bool(d.get('crawl_sites', True)),
                    limit=max(10, min(500, int(d.get('limit', 250)))),
                )
                self.out(res)
                return
            if p == '/api/keyword/stop':
                if _tier0_ent is not None and d.get('job_id'):
                    _tier0_ent.cancel_stream_job(str(d['job_id']).strip())
                self.out({'stopped': True, 'job_id': str(d.get('job_id', ''))})
                return
            if p == '/api/keyword/discover_more':
                kw = str(d.get('keyword', '')).strip()
                if len(kw) < 2:
                    raise ValueError('Anahtar kelime gerekli')
                t0 = time.perf_counter()
                profile = keyword_harvester.expand_keyword_profile(kw)
                scope_info = keyword_harvester.resolve_country_scope(
                    str(d.get('scope', 'hybrid')),
                    str(d.get('country', 'Türkiye')),
                    str(d.get('city', ''))[:100],
                )
                pages = max(1, min(3, int(d.get('pages', 3))))
                hits, _ = keyword_harvester.search_web_osint_dorks(
                    profile, scope_info,
                    max_results_per_dork=20,
                    include_execs=bool(d.get('include_execs', True)),
                    include_pdfs=bool(d.get('include_pdfs', True)),
                    pages=pages,
                    timeout_sec=6.0,
                )
                targets: list[dict[str, str]] = []
                seen_h: set[str] = set()
                snippet_leads: list[dict[str, Any]] = []
                def_iso = scope_info['iso'] if scope_info['iso'] != 'WORLD' else 'TR'
                for wh in hits:
                    dom = wh.get('domain', '')
                    snip_blob = f"{wh.get('title', '')} {wh.get('snippet', '')}"
                    s_ems = keyword_harvester.extract_emails_from_text(snip_blob, domain_hint=dom)
                    s_phs, _ = keyword_harvester.extract_phones_from_html_and_text('', snip_blob, [], [], default_country=def_iso)
                    s_dms = keyword_harvester.extract_decision_makers_tier0(snip_blob, profile=profile, source_label='Canlı Snippet NER')
                    if s_ems or s_phs or s_dms:
                        snippet_leads.append(keyword_harvester._score_and_enrich_lead({
                            'company_name': wh.get('title', '').split('|')[0].split(' - ')[0].strip()[:120] or dom,
                            'website': wh['url'],
                            'domain': dom,
                            'country': 'Türkiye' if dom.endswith('.tr') else scope_info['country'],
                            'city': scope_info.get('city', ''),
                            'district': '',
                            'address': '',
                            'category': kw,
                            'emails': s_ems,
                            'phones': s_phs,
                            'decision_makers': s_dms,
                            'corporate_ids': {'vkn': '', 'mersis': '', 'kep': '', 'eu_vat': ''},
                            'source_channel': wh.get('source_channel') or 'Meta-OSINT',
                            'waterfall_stages': ['L2:Genişletilmiş OSINT'],
                            'snippet': wh.get('snippet', '')[:220],
                            'matched_keyword': kw,
                        }, profile, verify_mx=False))
                    if wh.get('kind') in ('web', 'pdf') and dom and dom not in seen_h:
                        seen_h.add(dom)
                        targets.append({'url': wh['url'], 'source': wh.get('source_channel') or 'Meta-OSINT', 'snippet': wh.get('snippet', '')})
                if bool(d.get('use_ct', True)):
                    for cu in keyword_harvester.search_ct_domains_by_keyword(profile, scope_info, limit=14):
                        dom = (urlsplit(cu).hostname or '').lower().lstrip('www.')
                        if dom and dom not in seen_h:
                            seen_h.add(dom)
                            targets.append({'url': cu, 'source': 'CT-SSL', 'snippet': ''})
                self.out({
                    'targets': targets,
                    'snippet_leads': snippet_leads,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 1),
                })
                return
            if p == '/api/keyword/enrich_batch':
                kw = str(d.get('keyword', '')).strip()
                targets = d.get('targets') or []
                if not isinstance(targets, list):
                    raise ValueError('targets liste olmalı')
                res = keyword_harvester.enrich_target_batch(
                    keyword=kw or 'satın alma',
                    targets=targets[:25],
                    scope=str(d.get('scope', 'hybrid')),
                    country=str(d.get('country', 'Türkiye')),
                    use_permutation_smtp=bool(d.get('use_permutation_smtp', True)),
                    verify_mx=bool(d.get('verify_mx', True)),
                    db_path=getattr(s, 'path', DATA / 'leads.sqlite3'),
                )
                self.out(res)
                return
            if p == '/api/keyword/permute_verify':
                dom = str(d.get('domain', '')).strip().lower().lstrip('www.')
                if not dom or '.' not in dom:
                    raise ValueError('Geçerli alan adı gerekli')
                kw = str(d.get('keyword', '')).strip() or 'satın alma'
                profile = keyword_harvester.expand_keyword_profile(kw)
                dms = d.get('decision_makers') or []
                obs = d.get('observed_emails') or []
                inf_pat = keyword_harvester.infer_corporate_email_pattern(obs, dom)
                cands = keyword_harvester.generate_email_permutations(dom, dms, profile, inferred_pattern=inf_pat)
                mx = keyword_harvester.verify_domain_mx_fast(dom)
                sidecar_url = keyword_harvester.ensure_aftership_sidecar_running()
                reacher_url = keyword_harvester._resolve_active_reacher_url()

                async def _check_all() -> list[dict[str, Any]]:
                    out_list: list[dict[str, Any]] = []
                    for c in cands[:8]:
                        st, conf, meth = await keyword_harvester.verify_email_via_sidecars_or_smtp(
                            c['email'], sidecar_url=sidecar_url, reacher_url=reacher_url, mx_host=mx.get('mx_host', '')
                        )
                        out_list.append({**c, 'smtp_status': st, 'confidence': conf, 'method': meth})
                    return out_list

                checked = asyncio.run(_check_all())
                self.out({'domain': dom, 'mx': mx, 'inferred_pattern': inf_pat, 'candidates': checked})
                return
            if p == '/api/keyword/export.xlsx':
                records = d.get('records')
                if not isinstance(records, list) or not records:
                    raise ValueError('Dışa aktarılacak kayıt listesi boş')
                kw = str(d.get('keyword', '')).strip()
                with tempfile.NamedTemporaryFile(prefix='kw_post_', suffix='.xlsx', delete=False) as tf:
                    tmp_xlsx = Path(tf.name)
                try:
                    keyword_harvester.export_harvest_xlsx(records, kw, tmp_xlsx)
                    xlsx_bytes = tmp_xlsx.read_bytes()
                finally:
                    tmp_xlsx.unlink(missing_ok=True)
                self.send_data(
                    xlsx_bytes,
                    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    extra={'Content-Disposition': 'attachment; filename="anahtar-kelime-cikti.xlsx"'},
                )
                return
            if p == '/api/keyword/export.csv':
                records = d.get('records')
                if not isinstance(records, list) or not records:
                    raise ValueError('Dışa aktarılacak kayıt listesi boş')
                kw = str(d.get('keyword', '')).strip()
                self.send_data(
                    keyword_harvester.export_harvest_csv_bytes(records, kw),
                    'text/csv; charset=utf-8',
                    extra={'Content-Disposition': 'attachment; filename="anahtar-kelime-cikti.csv"'},
                )
                return
            if p == '/api/industrial/commercial_buyers' and commercial_buyer_engine is not None:
                self.out(
                    commercial_buyer_engine.query_commercial_buyers(
                        s,
                        product=str(d.get('product', '')).strip(),
                        segment=str(d.get('segment', '')).strip(),
                        source_filter=str(d.get('source_filter', 'all')).strip(),
                        province=str(d.get('province', '')).strip(),
                        contact_mode=str(d.get('contact_mode', 'all')).strip(),
                        search_q=str(d.get('q', '')).strip(),
                        offset=int(d.get('offset', 0)),
                        limit=int(d.get('limit', 100)),
                    )
                )
                return
            if p == '/api/industrial/commercial_buyers/sync' and commercial_buyer_engine is not None:
                self.out(commercial_buyer_engine.sync_github_commercial_repositories(DATA / 'leads.sqlite3'))
                return
            if p == '/api/industrial/commercial_buyers/export.xlsx' and commercial_buyer_engine is not None:
                rows_exp = d.get('rows')
                if not isinstance(rows_exp, list) or not rows_exp:
                    q_res = commercial_buyer_engine.query_commercial_buyers(
                        s,
                        product=str(d.get('product', '')).strip(),
                        segment=str(d.get('segment', '')).strip(),
                        source_filter=str(d.get('source_filter', 'all')).strip(),
                        province=str(d.get('province', '')).strip(),
                        contact_mode=str(d.get('contact_mode', 'all')).strip(),
                        search_q=str(d.get('q', '')).strip(),
                        offset=0,
                        limit=500,
                    )
                    rows_exp = q_res.get('rows', [])
                with tempfile.NamedTemporaryFile(prefix='cb_xlsx_', suffix='.xlsx', delete=False) as tf:
                    tmp_xlsx = Path(tf.name)
                try:
                    commercial_buyer_engine.export_commercial_buyers_xlsx(rows_exp, tmp_xlsx)
                    xlsx_bytes = tmp_xlsx.read_bytes()
                finally:
                    tmp_xlsx.unlink(missing_ok=True)
                self.send_data(
                    xlsx_bytes,
                    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    extra={'Content-Disposition': 'attachment; filename="ticari-urun-alicilari.xlsx"'},
                )
                return
            if p == '/api/industrial/commercial_buyers/export.csv' and commercial_buyer_engine is not None:
                rows_csv = d.get('rows')
                if not isinstance(rows_csv, list) or not rows_csv:
                    q_res = commercial_buyer_engine.query_commercial_buyers(
                        s,
                        product=str(d.get('product', '')).strip(),
                        segment=str(d.get('segment', '')).strip(),
                        source_filter=str(d.get('source_filter', 'all')).strip(),
                        province=str(d.get('province', '')).strip(),
                        contact_mode=str(d.get('contact_mode', 'all')).strip(),
                        search_q=str(d.get('q', '')).strip(),
                        offset=0,
                        limit=500,
                    )
                    rows_csv = q_res.get('rows', [])
                self.send_data(
                    commercial_buyer_engine.export_commercial_buyers_csv_bytes(rows_csv),
                    'text/csv; charset=utf-8',
                    extra={'Content-Disposition': 'attachment; filename="ticari-urun-alicilari.csv"'},
                )
                return
            if p == '/api/industrial/tenders_signals' and tender_signal_engine is not None:
                self.out(
                    tender_signal_engine.query_tenders_signals(
                        getattr(s, 'path', DATA / 'leads.sqlite3'),
                        category_type=str(d.get('category_type', '')).strip(),
                        ownership_tier=str(d.get('ownership_tier', 'all')).strip(),
                        signal_nature=str(d.get('signal_nature', 'all')).strip(),
                        product=str(d.get('product', '')).strip(),
                        province=str(d.get('province', '')).strip(),
                        status_filter=str(d.get('status_filter', 'all')).strip(),
                        contact_mode=str(d.get('contact_mode', 'all')).strip(),
                        search_q=str(d.get('q', '')).strip(),
                        offset=int(d.get('offset', 0)),
                        limit=int(d.get('limit', 100)),
                    )
                )
                return
            if p == '/api/industrial/tenders_signals/scan_live' and tender_signal_engine is not None:
                inc_net = bool(d.get('include_network', True))
                self.out(
                    tender_signal_engine.scan_and_persist_live_tenders(
                        getattr(s, 'path', DATA / 'leads.sqlite3'),
                        include_network=inc_net,
                    )
                )
                return
            if p == '/api/industrial/tenders_signals/ingest_bridge' and tender_signal_engine is not None:
                items_in = d.get('items')
                if not isinstance(items_in, list):
                    raise ValueError('items listesi gerekli')
                self.out(
                    tender_signal_engine.ingest_bridge_signals(
                        getattr(s, 'path', DATA / 'leads.sqlite3'),
                        items_in,
                    )
                )
                return
            if p == '/api/industrial/tenders_signals/export.xlsx' and tender_signal_engine is not None:
                rows_ts = d.get('rows')
                if not isinstance(rows_ts, list) or not rows_ts:
                    q_ts = tender_signal_engine.query_tenders_signals(
                        getattr(s, 'path', DATA / 'leads.sqlite3'),
                        category_type=str(d.get('category_type', '')).strip(),
                        ownership_tier=str(d.get('ownership_tier', 'all')).strip(),
                        signal_nature=str(d.get('signal_nature', 'all')).strip(),
                        product=str(d.get('product', '')).strip(),
                        province=str(d.get('province', '')).strip(),
                        status_filter=str(d.get('status_filter', 'all')).strip(),
                        contact_mode=str(d.get('contact_mode', 'all')).strip(),
                        search_q=str(d.get('q', '')).strip(),
                        offset=0,
                        limit=500,
                    )
                    rows_ts = q_ts.get('rows', [])
                with tempfile.NamedTemporaryFile(prefix='ts_xlsx_', suffix='.xlsx', delete=False) as tf:
                    tmp_ts_xlsx = Path(tf.name)
                try:
                    tender_signal_engine.export_tenders_signals_xlsx(rows_ts, tmp_ts_xlsx)
                    ts_xlsx_bytes = tmp_ts_xlsx.read_bytes()
                finally:
                    tmp_ts_xlsx.unlink(missing_ok=True)
                self.send_data(
                    ts_xlsx_bytes,
                    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    extra={'Content-Disposition': 'attachment; filename="guncel-ihale-ve-taseron-talepleri.xlsx"'},
                )
                return
            if p == '/api/industrial/tenders_signals/export.csv' and tender_signal_engine is not None:
                rows_ts_csv = d.get('rows')
                if not isinstance(rows_ts_csv, list) or not rows_ts_csv:
                    q_ts_csv = tender_signal_engine.query_tenders_signals(
                        getattr(s, 'path', DATA / 'leads.sqlite3'),
                        category_type=str(d.get('category_type', '')).strip(),
                        ownership_tier=str(d.get('ownership_tier', 'all')).strip(),
                        signal_nature=str(d.get('signal_nature', 'all')).strip(),
                        product=str(d.get('product', '')).strip(),
                        province=str(d.get('province', '')).strip(),
                        status_filter=str(d.get('status_filter', 'all')).strip(),
                        contact_mode=str(d.get('contact_mode', 'all')).strip(),
                        search_q=str(d.get('q', '')).strip(),
                        offset=0,
                        limit=500,
                    )
                    rows_ts_csv = q_ts_csv.get('rows', [])
                self.send_data(
                    tender_signal_engine.export_tenders_signals_csv_bytes(rows_ts_csv),
                    'text/csv; charset=utf-8',
                    extra={'Content-Disposition': 'attachment; filename="guncel-ihale-ve-taseron-talepleri.csv"'},
                )
                return
            if p == '/api/industrial/dedup':
                records = d.get('records', [])
                if not isinstance(records, list) or len(records) > 50000:
                    raise ValueError('En çok 50.000 kayıt')
                self.out(industrial_engine.deduplicate_records_splink_with_meta(records))
                return
            if p == '/api/industrial/fuzzy_match':
                records = d.get('records', [])
                query_str = str(d.get('query', '')).strip()
                if not isinstance(records, list) or len(records) > 50000:
                    raise ValueError('En çok 50.000 kayıt')
                limit_int = int(d.get('limit', 200))
                if not (1 <= limit_int <= 1000):
                    raise ValueError('Sıralama sınırı 1..1000 arasında olmalı')
                cutoff_f = float(d.get('score_cutoff', 52.0))
                if not math.isfinite(cutoff_f) or not (0.0 <= cutoff_f <= 100.0):
                    raise ValueError('Geçersiz bulanık eşleşme eşiği (0..100 arası sonlu sayı olmalı)')
                ranked = industrial_engine.fuzzy_rank_records(records, query_str, limit=limit_int, score_cutoff=cutoff_f)
                self.out({'count': len(ranked), 'records': ranked, 'engine_used': 'rapidfuzz-3.14-cpp-simd'})
                return
            if p == '/api/industrial/crawl':
                url = d.get('url', '')
                if not url:
                    raise ValueError('URL gerekli')
                stealth = bool(d.get('stealth', False))
                use_llm = bool(d.get('use_llm', False))
                tech_probe = bool(d.get('tech_probe', False))
                res = asyncio.run(
                    industrial_engine.tiered_crawl_intelligence(
                        url, stealth, use_llm=use_llm, include_tech_probe=tech_probe
                    )
                )
                self.out(res)
                return
            if p == '/api/industrial/tech_probe' and _apex_v8 is not None:
                domain = str(d.get('domain') or d.get('url') or '').strip()
                deep = bool(d.get('deep', False))
                self.out(_apex_v8.probe_domain_projectdiscovery(domain, deep_crawl=deep))
                return
            if p == '/api/industrial/pdf_extract' and _apex_v8 is not None:
                file_b64 = str(d.get('file_b64') or '').strip()
                if file_b64:
                    if ',' in file_b64[:64]:
                        file_b64 = file_b64.split(',', 1)[1]
                    if len(file_b64) > 14_000_000:
                        raise ValueError('Yüklenen PDF 10 MB sınırını aşıyor')
                    try:
                        raw_pdf = base64.b64decode(file_b64, validate=True)
                    except Exception as b64_exc:
                        raise ValueError(f'Geçersiz PDF base64 verisi: {b64_exc}')
                    if len(raw_pdf) > 10_000_000 or not raw_pdf.lstrip().startswith(b'%PDF-'):
                        raise ValueError('Geçerli bir PDF ikili dosyası gerekli')
                    with tempfile.NamedTemporaryFile(prefix='upload_', suffix='.pdf', delete=False) as tf:
                        tf.write(raw_pdf)
                        tmp_upload = Path(tf.name)
                    try:
                        res_pdf = _apex_v8.parse_corporate_pdf_with_docling(str(tmp_upload))
                        if d.get('filename'):
                            res_pdf['source'] = str(d['filename'])[:160]
                        self.out(res_pdf)
                    finally:
                        tmp_upload.unlink(missing_ok=True)
                    return
                pdf_src = str(d.get('url') or d.get('path') or '').strip()
                if pdf_src and not pdf_src.startswith(('http://', 'https://')):
                    pdf_src = str(_apex_v8.assert_safe_http_local_file(pdf_src, ('.pdf',), str(DATA / 'leads.sqlite3')))
                self.out(_apex_v8.parse_corporate_pdf_with_docling(pdf_src))
                return
            if p == '/api/industrial/verify_email' and _apex_v8 is not None:
                deliv = _apex_v8.LiveDeliverabilityEngine(
                    aftership_sidecar_url=os.environ.get('APEX_AFTERSHIP_URL', 'http://127.0.0.1:8089')
                )
                import dataclasses

                emails_list = d.get('emails')
                if isinstance(emails_list, list):
                    cleaned = [str(e or '').strip() for e in emails_list[:100] if str(e or '').strip()]
                    if not cleaned:
                        raise ValueError('Doğrulama için en az bir e-posta listesi gerekli')
                    results = asyncio.run(deliv.verify_batch(cleaned))
                    self.out({
                        'count': len(results),
                        'results': [dataclasses.asdict(r) for r in results],
                        'engine_used': 'aftership-go-mit' if deliv.sidecar_healthy(timeout=0.35) else 'dns-mx-verified',
                    })
                    return
                raw_email = str(d.get('email') or '').strip()
                if not raw_email or '@' not in raw_email:
                    raise ValueError('Geçerli bir e-posta adresi gerekli')
                self.out(dataclasses.asdict(asyncio.run(deliv.verify_email(raw_email))))
                return
            if p == '/api/industrial/classify_nace' and _apex_v8 is not None:
                name = str(d.get('name') or '').strip()
                summary = str(d.get('summary') or '').strip()
                use_llm = d.get('use_llm', True) is not False
                if not name and not summary:
                    raise ValueError('Sınıflandırma için firma adı veya özet gerekli')
                clf = _apex_v8.SemanticNaceClassifier()
                qual_obj = _apex_v8.LocalStructuredQualifier()
                text_all = f'{name} {summary}'.strip()
                qual = qual_obj.qualify_text_with_mlx(text_all) if use_llm else qual_obj.qualify_text(text_all)
                self.out({
                    'nace': clf.classify(name, summary),
                    'qualification': qual,
                })
                return
            if p == '/api/industrial/overture/sync':
                raw_bbox = d.get('bbox', [28.9, 41.0, 29.1, 41.2])
                if not isinstance(raw_bbox, (list, tuple)) or len(raw_bbox) != 4:
                    raise ValueError('Geçersiz BBox formatı [minx, miny, maxx, maxy]')
                bbox_tuple = (float(raw_bbox[0]), float(raw_bbox[1]), float(raw_bbox[2]), float(raw_bbox[3]))
                limit = int(d.get('limit', 500))
                if not (1 <= limit <= 2000):
                    raise ValueError('Overture kayıt sınırı 1..2000 arasında olmalı')
                places = industrial_engine.fetch_overture_places(bbox_tuple, limit=limit)
                self.out({'count': len(places), 'places': places, 'engine_used': 'overture-s3-pyarrow'})
                return
            if p == '/api/industrial/global_search':
                city_str = str(d.get('city', '')).strip()[:100] or '__all__'
                country_str = str(d.get('country', 'Türkiye')).strip()[:100] or 'Türkiye'
                sector_str = str(d.get('sector', '')).strip()[:200]
                nace_str = str(d.get('nace', '')).strip()[:40]
                if not sector_str and nace_str:
                    sector_str = catalog.nace_to_sector_hint(nace_str)
                offset_i = int(d.get('offset', 0))
                limit_i = int(d.get('limit', 100))
                if offset_i < 0 or not (1 <= limit_i <= 1000):
                    raise ValueError('Sayfalama parametreleri geçersiz')
                if not self.server.discovery.acquire(timeout=45.0):  # type: ignore[attr-defined]
                    self.out({'error': 'Önceki küresel tarama tamamlanıyor, birkaç saniye sonra tekrar deneyin'}, 409)
                    return
                try:
                    res = industrial_engine.global_sector_city_search(
                        s,
                        city=city_str,
                        country=country_str,
                        sector=sector_str,
                        box=d.get('box'),
                        contact_mode=str(d.get('contact_mode', 'all'))[:40],
                        district=str(d.get('district', ''))[:100],
                        offset=offset_i,
                        limit=limit_i,
                        force_refresh=bool(d.get('force_refresh', False)),
                    )
                    self.out(res)
                except (RuntimeError, TimeoutError) as up_err:
                    self.out({'error': str(up_err), 'upstream_failed': True}, 502)
                finally:
                    self.server.discovery.release()  # type: ignore[attr-defined]
                return
            if p == '/api/erp/webhook':
                webhook_url = str(d.get('webhook_url', '')).strip()
                payload = d.get('payload')
                if not isinstance(payload, dict):
                    raise ValueError('Geçersiz ERP payload')
                res = industrial_engine.dispatch_erp_webhook(webhook_url, payload)
                self.out(res)
                return
            if p in ('/api/places/import', '/api/places/download', '/api/places/queue'):
                if d.get('authorized') is not True:
                    raise ValueError('Kaynak ve kullanım koşulları onayı gerekli')
                if p == '/api/places/queue':
                    self.out(
                        catalog.queue(
                            s,
                            d['sector'],
                            d['region'],
                            d.get('minimum', 0),
                            d.get('box'),
                            int(d.get('limit', 5000)),
                            d.get('district', ''),
                        )
                    )
                    return
                if not self.server.discovery.acquire(timeout=45.0):  # type: ignore[attr-defined]
                    self.out({'error': 'Önceki bölge taraması tamamlanıyor, birkaç saniye sonra tekrar deneyin'}, 409)
                    return
                try:
                    if p == '/api/places/import':
                        self.out(catalog.ingest(s, d['data'], d['region'], catalog.SOURCE + ' / kullanıcı GeoJSON aktarımı'))
                    else:
                        self.out(
                            catalog.download(
                                s,
                                d['region'],
                                d['box'],
                                d.get('sector', ''),
                                d.get('source_mode', 'hybrid'),
                            )
                        )
                finally:
                    self.server.discovery.release()  # type: ignore[attr-defined]
                return
            if p == '/api/add':
                if d.get('authorized') is not True:
                    raise ValueError('Kaynak kullanım izni onayı gerekli')
                rows = d['rows']
                if not isinstance(rows, list) or len(rows) > 50000 or any(not isinstance(x, dict) for x in rows):
                    raise ValueError('En çok 50.000 kayıt')
                self.out(s.add(rows))
                return
            if p == '/api/discover':
                if d.get('authorized') is not True:
                    raise ValueError('Kaynak kullanım izni onayı gerekli')
                if not self.server.discovery.acquire(blocking=False):  # type: ignore[attr-defined]
                    self.out({'error': 'Bir rehber araştırması zaten çalışıyor'}, 409)
                    return
                try:
                    self.out(discover(self.server.fetch, d['url']))  # type: ignore[attr-defined]
                finally:
                    self.server.discovery.release()  # type: ignore[attr-defined]
                return
            if p == '/api/pause':
                s.pause(bool(d['paused']))
                self.out(s.status())
                return
            if p == '/api/retry':
                self.out({'updated': s.retry(int(d['id']))})
                return
            if p == '/api/retry-failed':
                self.out({'updated': s.retry_all_failed()})
                return
            if p == '/api/delete':
                self.out({'updated': s.delete(int(d['id']))})
                return
            if p == '/api/suppress':
                s.suppress(d['email'])
                self.out({'ok': True})
                return
            if p == '/api/backup':
                dest = DATA / ('backup-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.sqlite3')
                s.backup(dest)
                self.out({'file': str(dest)})
                return
            self.out({'error': 'Bulunamadı'}, 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except (ValueError, KeyError, TypeError, ScanError) as e:
            self.out({'error': str(e)}, 400)
        except Exception as e:
            self.out({'error': 'Yerel işlem hatası: ' + type(e).__name__}, 500)

    def log_message(self, fmt: str, *args: Any) -> None:
        pass


class IndustrialHTTPServer(ThreadingHTTPServer):
    """High-concurrency local HTTP server with 128-socket SYN backlog (prevents macOS listen(5) TCP resets)."""

    request_queue_size = 128
    daemon_threads = True
    allow_reuse_address = True


def _start_aftership_sidecar_if_available() -> subprocess.Popen[Any] | None:
    """Launch compiled AfterShip Go SMTP verifier sidecar on 127.0.0.1:8089 if free and enabled."""
    if os.environ.get('LEAD_AUTO_SIDECAR', '1') == '0':
        return None
    bin_path = ROOT / 'sidecars' / 'aftership_verifier'
    if not bin_path.is_file() or not os.access(bin_path, os.X_OK):
        return None
    import socket as _sock
    try:
        with _sock.create_connection(('127.0.0.1', 8089), timeout=0.35):
            return None
    except OSError:
        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    try:
        return subprocess.Popen(
            [str(bin_path)],
            cwd=str(ROOT / 'sidecars'),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=False,
        )
    except Exception:
        return None


def _start_v8_prewarm_thread(db_path: Path) -> None:
    """Warm FastEmbed ONNX, libpostal-c, DuckDB OLAP cache, and cached MLX weights asynchronously."""
    if _apex_v8 is None or os.environ.get('LEAD_SKIP_PREWARM', '0') == '1':
        return
    _apex_v8.set_prewarm_state({'started': True, 'done': False})

    def _worker() -> None:
        t0 = time.perf_counter()
        steps: dict[str, str] = {}
        try:
            _apex_v8.SemanticNaceClassifier()._ensure_ready()
            steps['fastembed_hnsw'] = 'warm'
        except Exception as exc:
            steps['fastembed_hnsw'] = f'err:{type(exc).__name__}'
        try:
            _apex_v8.normalize_b2b_address('Organize Sanayi Bölgesi Bursa')
            steps['libpostal_c'] = 'warm'
        except Exception as exc:
            steps['libpostal_c'] = f'err:{type(exc).__name__}'
        try:
            if industrial_engine is not None and db_path.is_file() and 0 < db_path.stat().st_size < 150_000_000:
                industrial_engine.get_database_analytics(db_path)
                steps['duckdb_analytics'] = 'warm'
            else:
                steps['duckdb_analytics'] = 'lazy_large_db'
        except Exception as exc:
            steps['duckdb_analytics'] = f'err:{type(exc).__name__}'
        try:
            snap = _apex_v8._find_cached_hf_snapshot('mlx-community/Qwen2.5-7B-Instruct-4bit')
            if snap:
                _apex_v8._get_mlx_model(snap)
                steps['mlx_7b_4bit'] = 'warm'
            else:
                steps['mlx_7b_4bit'] = 'not_cached'
        except Exception as exc:
            steps['mlx_7b_4bit'] = f'err:{type(exc).__name__}'
        elapsed = round((time.perf_counter() - t0) * 1000, 1)
        _apex_v8.set_prewarm_state({'done': True, 'elapsed_ms': elapsed, 'steps': steps})

    threading.Thread(target=_worker, name='v8-prewarm', daemon=True).start()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--workers', type=int, default=64, choices=range(1, 257), metavar='1..256')
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    DATA.mkdir(parents=True, exist_ok=True)
    import fcntl

    with open(DATA / 'instance.lock', 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit('Bu veri tabanı için başka bir uygulama çalışıyor.')
        sidecar_proc = _start_aftership_sidecar_if_available()
        store = Store(DATA / 'leads.sqlite3')
        fetch = Fetcher()
        server = IndustrialHTTPServer(('127.0.0.1', args.port), Handler)
        server.store = store  # type: ignore[attr-defined]
        server.fetch = fetch  # type: ignore[attr-defined]
        server.discovery = threading.BoundedSemaphore(4)  # type: ignore[attr-defined]
        workers = Workers(store, fetch, args.workers)
        workers.start()
        _start_v8_prewarm_thread(DATA / 'leads.sqlite3')
        if tender_signal_engine is not None and os.environ.get('LEAD_TENDER_AUTORUN', '1') == '1':
            def _native_tender_daemon() -> None:
                time.sleep(35.0)  # Let ONNX/GLiNER warmup complete first without GIL contention
                while True:
                    try:
                        cur_q = tender_signal_engine.query_tenders_signals(
                            DATA / 'leads.sqlite3', limit=1, auto_bootstrap=False
                        )
                        if int(cur_q.get('total') or 0) < 80:
                            tender_signal_engine.scan_and_persist_live_tenders(DATA / 'leads.sqlite3', include_network=True)
                    except Exception:
                        logging.getLogger(__name__).debug('tender refresh cycle warning', exc_info=True)
                    time.sleep(14400.0)  # Native 4-hour refresh cycle (Zero n8n)
                    try:
                        tender_signal_engine.scan_and_persist_live_tenders(DATA / 'leads.sqlite3', include_network=True)
                    except Exception:
                        logging.getLogger(__name__).debug('tender periodic refresh warning', exc_info=True)
            threading.Thread(target=_native_tender_daemon, name='tender-live-refresh', daemon=True).start()
        if _tier0_ent is not None and os.environ.get('LEAD_PREWARM_GLINER', '1') == '1':
            threading.Thread(target=_tier0_ent.ensure_gliner_loaded, name='gliner-prewarm', daemon=True).start()
        print(
            f'LEAD INTELLIGENCE PRO V3 (Industrial Async Engine — {args.workers} Korutin): '
            f'http://127.0.0.1:{args.port}\nVeri: {DATA}\nDurdurmak için Ctrl+C',
            flush=True,
        )
        if not args.no_browser:
            webbrowser.open(f'http://127.0.0.1:{args.port}')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
        finally:
            server.server_close()
            workers.close()
            store.backup(DATA / 'last-shutdown.sqlite3')
            store.close()
            if sidecar_proc is not None and sidecar_proc.poll() is None:
                sidecar_proc.terminate()
                try:
                    sidecar_proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    sidecar_proc.kill()


if __name__ == '__main__':
    main()
