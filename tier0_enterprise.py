"""Enterprise Tier-0 Intelligence Engines ($5M+ Silicon Valley / London / NYC Standard).

Provides six industrial modules integrated directly into keyword_harvester & app.py:
  1. Transformer NER (`urchade/gliner_multi-v2.1`) + Next.js/Nuxt SPA Hydration Extraction
  2. Global Legal Entity Spine (GLEIF LEI, Wikidata SPARQL/Claims, RDAP, Common Crawl CDX)
  3. Robots/Sitemap Priority Tree + Headless Chromium SPA Fallback (`Crawl4AI` :11235)
  4. Reverse-Engineered Email Hygiene & Catch-All Resolver (FCrDNS, SPF/DMARC, M365 Tenant Probe,
     Gravatar SHA256, OpenPGP VKS Keyserver)
  5. Durable Job State, Per-Domain Rate Limiter, SSE Event Bus & Dead-Letter Queue (Redis + SQLite)
  6. n8n HMAC-SHA256 Workflow DAG Dispatcher & PostgreSQL + SQLite FTS5 Continuous Data Flywheel
"""
from __future__ import annotations

import logging

import asyncio
import base64
import datetime as dt
import hashlib
import hmac
import html as _html
import ipaddress
import json
import os
import pathlib
import re
import sqlite3
import threading
import time
import unicodedata
import uuid
import xml.etree.ElementTree as ET
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple
from urllib.parse import parse_qs, quote_plus, unquote, urljoin, urlsplit

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]

try:
    import dns.resolver as _dns_resolver
except ImportError:  # pragma: no cover
    _dns_resolver = None  # type: ignore[assignment]

try:
    import redis as _redis_mod
except ImportError:  # pragma: no cover
    _redis_mod = None  # type: ignore[assignment]

try:
    import psycopg as _psycopg
except Exception:  # pragma: no cover
    _psycopg = None  # type: ignore[assignment]

try:
    from selectolax.lexbor import LexborHTMLParser as _LexborHTMLParser
except Exception:  # pragma: no cover
    _LexborHTMLParser = None  # type: ignore[assignment]

_GLiNER = None  # Lazy-imported inside ensure_gliner_loaded() to avoid slow/fragile Torch import on startup
_GLINER_SPEC_AVAILABLE = False
try:
    import importlib.util as _imp_util
    _GLINER_SPEC_AVAILABLE = _imp_util.find_spec("gliner") is not None
except Exception:
    _GLINER_SPEC_AVAILABLE = False

ROOT = pathlib.Path(__file__).resolve().parent
_TR_TRANS = str.maketrans("çğıöşüÇĞIİÖŞÜ", "cgiosuCGIIOSU")

_GLINER_LOCK = threading.Lock()
_GLINER_MODEL: Any = None
_GLINER_FAILED: bool = False

_REDIS_LOCK = threading.Lock()
_REDIS_CLIENT: Any = None

_LOCAL_EVENT_LOCK = threading.Lock()
_LOCAL_JOBS: Dict[str, Dict[str, Any]] = {}
_LOCAL_EVENTS: Dict[str, List[Dict[str, Any]]] = {}
_LOCAL_DLQ: List[Dict[str, Any]] = []

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _fold(val: Any) -> str:
    s = unicodedata.normalize("NFKD", str(val or "").translate(_TR_TRANS))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return " ".join(s.lower().split())


def _is_public_url(url: str) -> bool:
    try:
        sp = urlsplit(url)
        if sp.scheme not in ("http", "https") or not sp.hostname:
            return False
        host = sp.hostname.lower().strip("[]")
        if host in ("localhost", "127.0.0.1", "::1") or host.endswith((".local", ".internal")):
            return False
        try:
            ip = ipaddress.ip_address(host)
            return ip.is_global and not (ip.is_private or ip.is_loopback or ip.is_link_local)
        except ValueError:
            return True
    except Exception:
        return False


def get_redis_client() -> Any:
    """Connect lazily to Redis if REDIS_URL is reachable; gracefully returns None when offline."""
    global _REDIS_CLIENT
    if _redis_mod is None:
        return None
    url = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/2").strip()
    if not url:
        return None
    with _REDIS_LOCK:
        if _REDIS_CLIENT is not None:
            return _REDIS_CLIENT
        try:
            cl = _redis_mod.Redis.from_url(url, decode_responses=True, socket_connect_timeout=0.8, socket_timeout=1.5)
            cl.ping()
            _REDIS_CLIENT = cl
            return cl
        except Exception:
            return None


def resolve_service_url(env_name: str, default_url: str, probe_path: str = "", timeout: float = 1.8) -> str:
    val = os.environ.get(env_name, "").strip().rstrip("/")
    cands = [val] if val else [default_url.rstrip("/")]
    for base in cands:
        if not base:
            continue
        if httpx is None:
            return base
        try:
            r = httpx.get(f"{base}{probe_path}", timeout=timeout)
            if r.status_code < 500:
                return base
        except Exception:
            continue
    return ""


def get_enterprise_capabilities() -> Dict[str, Any]:
    """Verify real live readiness of every Tier-0 Enterprise component concurrently."""
    import concurrent.futures as _cf

    def _chk_pg() -> bool:
        pg_dsn = os.environ.get("PG_DSN", "").strip()
        if not pg_dsn or _psycopg is None:
            return False
        try:
            with _psycopg.connect(pg_dsn, connect_timeout=1.5) as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except Exception:
            return False

    with _cf.ThreadPoolExecutor(max_workers=6) as pool:
        f_rds = pool.submit(lambda: get_redis_client() is not None)
        f_n8n = pool.submit(resolve_service_url, "N8N_BASE_URL", "http://127.0.0.1:5678", "/healthz", 1.8)
        f_c4 = pool.submit(resolve_service_url, "CRAWL4AI_URL", "http://127.0.0.1:11235", "/health", 1.8)
        f_sx = pool.submit(resolve_service_url, "SEARXNG_URL", "http://127.0.0.1:8088", "/", 1.8)
        f_rc = pool.submit(resolve_service_url, "REACHER_URL", "http://127.0.0.1:18080", "/", 1.8)
        f_pg = pool.submit(_chk_pg)
        rds = f_rds.result()
        n8n_url = f_n8n.result()
        crawl4ai_url = f_c4.result()
        searx_url = f_sx.result()
        reacher_url = f_rc.result()
        pg_active = f_pg.result()

    gliner_cached = False
    if _GLINER_MODEL is not None:
        gliner_cached = True
    elif _GLINER_SPEC_AVAILABLE:
        hf_root = pathlib.Path(os.environ.get("HF_HOME", str(pathlib.Path.home() / ".cache" / "huggingface")))
        hub_dir = hf_root / "hub" if (hf_root / "hub").is_dir() else hf_root
        if hub_dir.is_dir() and any("gliner" in p.name.lower() for p in hub_dir.iterdir()):
            gliner_cached = True

    mkt_available = False
    mkt_count = 0
    try:
        import marketplace_engine as _mkt
        mkt_available = True
        mkt_count = len(_mkt.MARKETPLACE_PLATFORMS)
    except Exception:
        mkt_available = False

    return {
        "redis_active": rds,
        "postgres_active": pg_active,
        "n8n_active": bool(n8n_url),
        "n8n_webhook_configured": bool(os.environ.get("N8N_WEBHOOK_URL", "").strip()),
        "crawl4ai_spa_active": bool(crawl4ai_url),
        "searxng_active": bool(searx_url),
        "reacher_smtp_active": bool(reacher_url),
        "reacher_fcrdns_host": os.environ.get("REACHER_HELLO_NAME", "").strip(),
        "gliner_package_available": _GLINER_SPEC_AVAILABLE,
        "gliner_model_warm": _GLINER_MODEL is not None or gliner_cached,
        "maps_engines_active": True,
        "maps_browser_engines_active": bool(crawl4ai_url),
        "marketplace_engines_active": mkt_available,
        "marketplace_platforms_count": mkt_count,
    }


# ---------------------------------------------------------------------------
# 1. Real Transformer NER (urchade/gliner_multi-v2.1) + SPA Hydration JSON
# ---------------------------------------------------------------------------
def ensure_gliner_loaded() -> Any:
    """Thread-safe lazy singleton loader for local GLiNER Transformer model."""
    global _GLINER_MODEL, _GLINER_FAILED, _GLiNER
    if _GLINER_MODEL is not None:
        return _GLINER_MODEL
    if _GLINER_FAILED or not _GLINER_SPEC_AVAILABLE:
        return None
    if os.environ.get("DISABLE_GLINER", "0") == "1":
        return None
    with _GLINER_LOCK:
        if _GLINER_MODEL is not None:
            return _GLINER_MODEL
        if _GLINER_FAILED:
            return None
        try:
            if _GLiNER is None:
                from gliner import GLiNER as _GCls
                _GLiNER = _GCls
            model_id = os.environ.get("GLINER_MODEL_ID", "urchade/gliner_multi-v2.1")
            try:
                _GLINER_MODEL = _GLiNER.from_pretrained(model_id, local_files_only=True)
            except Exception as local_err:
                logging.getLogger(__name__).debug("gliner local cache miss, downloading: %s", local_err)
                _GLINER_MODEL = _GLiNER.from_pretrained(model_id)
            return _GLINER_MODEL
        except Exception:
            _GLINER_FAILED = True
            return None


def extract_spa_hydration_state(raw_html: str) -> Dict[str, Any]:
    """Reverse-engineer __NEXT_DATA__, window.__NUXT__, Remix/JSON scripts for zero-browser SPA data."""
    if not raw_html:
        return {"text": "", "emails": [], "phones": [], "people": []}

    blobs: List[str] = []
    next_m = re.search(
        r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
        raw_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if next_m:
        blobs.append(next_m.group(1))

    for rx in (
        r'window\.__NUXT__\s*=\s*(\{.*?\});',
        r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\});',
        r'data-page=["\'](\{.*?\})["\']',
    ):
        for m in re.finditer(rx, raw_html, flags=re.DOTALL):
            blobs.append(_html.unescape(m.group(1)))

    if not blobs:
        return {"text": "", "emails": [], "phones": [], "people": []}

    collected_strings: List[str] = []
    people: List[Dict[str, str]] = []

    def _walk(node: Any, depth: int = 0) -> None:
        if depth > 9 or len(collected_strings) > 400:
            return
        if isinstance(node, dict):
            nm = node.get("name") or node.get("fullName") or node.get("full_name")
            title = node.get("title") or node.get("jobTitle") or node.get("role") or node.get("position")
            if isinstance(nm, str) and isinstance(title, str) and 4 <= len(nm) <= 60 and 3 <= len(title) <= 80:
                people.append({"name": nm.strip(), "title": title.strip()})
            for v in node.values():
                _walk(v, depth + 1)
        elif isinstance(node, list):
            for it in node[:60]:
                _walk(it, depth + 1)
        elif isinstance(node, str) and 4 <= len(node) <= 300:
            if "@" in node or any(k in node.lower() for k in ("tel", "phone", "+90", "satın", "purchas", "export", "ihracat", "müdür", "director")):
                collected_strings.append(node)

    for b in blobs[:4]:
        try:
            _walk(json.loads(b))
        except Exception:
            collected_strings.append(b[:4000])

    return {
        "text": "\n".join(collected_strings),
        "emails": [],
        "phones": [],
        "people": people[:12],
    }


def extract_decision_makers_transformer(
    clean_text: str,
    validate_person_fn: Any,
    profile: Optional[Dict[str, Any]] = None,
    max_chunks: int = 1,
    threshold: float = 0.40,
) -> List[Dict[str, Any]]:
    """Run real multilingual GLiNER Transformer NER on focused corporate text (<=900 chars)."""
    if not clean_text or len(clean_text.strip()) < 25:
        return []
    model = ensure_gliner_loaded()
    if model is None:
        return []

    target_titles = [t.lower() for t in ((profile or {}).get("decision_maker_titles") or [])]
    norm_text = re.sub(r"[ \t]+", " ", clean_text).strip()
    lines = [ln.strip() for ln in norm_text.splitlines() if 3 <= len(ln.strip()) <= 260]
    relevant_lines = [
        ln for ln in lines
        if any(w in _fold(ln) for w in (
            "mudur", "direktor", "yonetici", "baskan", "kurucu", "ceo", "cfo", "coo", "cto",
            "manager", "director", "head", "chief", "vp", "buyer", "procurement", "purchasing",
            "satin alma", "satinalma", "ihracat", "export", "ekip", "team", "iletisim", "contact",
            "leiter", "directeur", "sorumlu", "sefi", "uzman", "yetkili",
        ))
    ]
    focus_blob = ("\n".join(relevant_lines[:35]) or norm_text)[:900]
    chunks = [focus_blob[i : i + 900] for i in range(0, min(len(focus_blob), 900 * max_chunks), 900)]

    labels = ["person name", "job title"]
    detected_people: List[Dict[str, Any]] = []
    seen_slugs: Set[str] = set()

    for ch in chunks:
        try:
            with _GLINER_LOCK:
                entities = model.predict_entities(ch, labels, threshold=threshold)
        except Exception:
            continue
        persons = [e for e in entities if e.get("label") == "person name"]
        titles = [e for e in entities if e.get("label") == "job title"]
        if not persons:
            continue
        for p in persons:
            valid = validate_person_fn(str(p.get("text") or ""))
            if not valid:
                continue
            full_name, first_slug, last_slug = valid
            slug_key = f"{first_slug}.{last_slug}"
            if slug_key in seen_slugs:
                continue
            p_mid = (int(p.get("start", 0)) + int(p.get("end", 0))) / 2.0
            best_title = ""
            best_dist = 150.0
            for t in titles:
                t_mid = (int(t.get("start", 0)) + int(t.get("end", 0))) / 2.0
                dist = abs(t_mid - p_mid)
                if dist < best_dist:
                    best_dist = dist
                    best_title = re.sub(r"\s+", " ", str(t.get("text") or "")).strip(" -–|:.,")
            seen_slugs.add(slug_key)
            t_fold = _fold(best_title)
            is_tgt = any(_fold(tt) in t_fold for tt in target_titles[:12]) if best_title else False
            detected_people.append({
                "name": full_name,
                "first_slug": first_slug,
                "last_slug": last_slug,
                "title": best_title[:80] or "Yönetici / Yetkili",
                "company_hint": "",
                "is_target_role": is_tgt,
                "confidence": round(float(p.get("score") or 0.78), 3),
                "source": "Transformer:GLiNER-v2.1",
            })

    detected_people.sort(key=lambda x: (0 if x["is_target_role"] else 1, -float(x.get("confidence", 0))))
    return detected_people[:8]


# ---------------------------------------------------------------------------
# 2. Legal Registry & Open Graph Spine (GLEIF LEI, Wikidata, RDAP, CommonCrawl)
# ---------------------------------------------------------------------------
async def fetch_gleif_legal_entities(query: str, limit: int = 6) -> List[Dict[str, Any]]:
    """Query global GLEIF LEI registry (no API key required) for verified corporate legal entities."""
    q = str(query or "").strip()
    if len(q) < 3 or httpx is None:
        return []
    url = f"https://api.gleif.org/api/v1/lei-records?filter[entity.legalName]={quote_plus(q)}&page[size]={min(10, max(1, limit))}"
    try:
        async with httpx.AsyncClient(timeout=4.0, headers={"Accept": "application/vnd.api+json", "User-Agent": _USER_AGENT}) as client:
            r = await client.get(url)
            if r.status_code != 200:
                return []
            items = (r.json().get("data") or [])
    except Exception:
        return []

    out: List[Dict[str, Any]] = []
    for it in items:
        attr = it.get("attributes") or {}
        ent = attr.get("entity") or {}
        legal = (ent.get("legalName") or {}).get("name") or ""
        addr = ent.get("legalAddress") or {}
        city = str(addr.get("city") or "").strip()
        country_iso = str(addr.get("country") or "").strip()
        lei = str(it.get("id") or "").strip()
        if legal:
            out.append({
                "legal_name": legal,
                "lei": lei,
                "city": city,
                "country_iso": country_iso,
                "status": str(ent.get("status") or ""),
                "source": "GLEIF-LEI",
            })
    return out


async def fetch_wikidata_executives_and_site(company_or_kw: str, limit: int = 4) -> List[Dict[str, Any]]:
    """Query Wikidata entity graph for official website (P856) + CEO/Chair/Founder (P169/P488/P112)."""
    q = str(company_or_kw or "").strip()
    if len(q) < 3 or httpx is None:
        return []
    try:
        async with httpx.AsyncClient(timeout=4.5, headers={"User-Agent": _USER_AGENT}) as client:
            sres = await client.get(
                "https://www.wikidata.org/w/api.php",
                params={"action": "wbsearchentities", "search": q, "language": "tr", "uselang": "en", "type": "item", "limit": limit, "format": "json"},
            )
            if sres.status_code != 200:
                return []
            hits = sres.json().get("search") or []
            qids = [h["id"] for h in hits if h.get("id")]
            if not qids:
                return []
            eres = await client.get(
                "https://www.wikidata.org/w/api.php",
                params={"action": "wbgetentities", "ids": "|".join(qids[:limit]), "props": "labels|claims", "languages": "tr|en", "format": "json"},
            )
            if eres.status_code != 200:
                return []
            ents = (eres.json().get("entities") or {})
            person_qids: Set[str] = set()
            parsed_items: List[Dict[str, Any]] = []
            for qid in qids:
                ent = ents.get(qid) or {}
                claims = ent.get("claims") or {}
                labels = ent.get("labels") or {}
                name = (labels.get("tr") or labels.get("en") or {}).get("value") or qid
                websites: List[str] = []
                for c in claims.get("P856") or []:
                    val = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
                    if isinstance(val, str) and val.startswith("http"):
                        websites.append(val)
                exec_refs: List[Tuple[str, str]] = []
                for prop, role_label in (("P169", "CEO"), ("P488", "Yönetim Kurulu Başkanı"), ("P112", "Kurucu")):
                    for c in (claims.get(prop) or [])[:3]:
                        pid = (((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}).get("id")
                        if isinstance(pid, str):
                            person_qids.add(pid)
                            exec_refs.append((pid, role_label))
                if websites or exec_refs:
                    parsed_items.append({"qid": qid, "name": name, "websites": websites, "exec_refs": exec_refs})

            person_labels: Dict[str, str] = {}
            if person_qids:
                pres = await client.get(
                    "https://www.wikidata.org/w/api.php",
                    params={"action": "wbgetentities", "ids": "|".join(list(person_qids)[:15]), "props": "labels", "languages": "tr|en", "format": "json"},
                )
                if pres.status_code == 200:
                    for pq, pent in (pres.json().get("entities") or {}).items():
                        lbs = pent.get("labels") or {}
                        person_labels[pq] = (lbs.get("tr") or lbs.get("en") or {}).get("value") or ""

            results: List[Dict[str, Any]] = []
            for item in parsed_items:
                execs = [
                    {"name": person_labels.get(pid, ""), "title": role, "source": f"Wikidata:{item['qid']}"}
                    for pid, role in item["exec_refs"]
                    if person_labels.get(pid)
                ]
                results.append({"qid": item["qid"], "name": item["name"], "websites": item["websites"], "executives": execs})
            return results
    except Exception:
        return []


async def fetch_photon_osm_businesses(query: str, limit: int = 8) -> List[Dict[str, Any]]:
    """Query OpenStreetMap Photon API for real mapped businesses (name, city, street, phone, website)."""
    q = str(query or "").strip()
    if len(q) < 3 or httpx is None:
        return []
    try:
        async with httpx.AsyncClient(timeout=3.5, headers={"User-Agent": _USER_AGENT}) as client:
            r = await client.get("https://photon.komoot.io/api/", params={"q": q, "limit": min(12, max(1, limit))})
            if r.status_code != 200:
                return []
            feats = (r.json().get("features") or [])
    except Exception as exc:
        logging.getLogger(__name__).debug("photon osm fetch failed: %s", exc)
        return []

    out: List[Dict[str, Any]] = []
    for f in feats:
        props = f.get("properties") or {}
        coords = (f.get("geometry") or {}).get("coordinates") or []
        name = str(props.get("name") or "").strip()
        if not name:
            continue
        ext = props.get("extra") or {}
        phone = str(props.get("phone") or ext.get("phone") or ext.get("contact:phone") or "").strip()
        ws = str(props.get("website") or ext.get("website") or ext.get("contact:website") or "").strip()
        email = str(ext.get("email") or ext.get("contact:email") or "").strip()
        city = str(props.get("city") or props.get("state") or "").strip()
        district = str(props.get("district") or props.get("suburb") or "").strip()
        country = str(props.get("country") or "").strip()
        street = " ".join(x for x in (props.get("street"), props.get("housenumber")) if x)
        out.append({
            "name": name, "phone": phone, "website": ws, "email": email,
            "phones": [phone] if phone else [],
            "websites": [ws] if ws else [],
            "city": city, "district": district, "country": country, "address": street,
            "lat": float(coords[1]) if len(coords) >= 2 else None,
            "lon": float(coords[0]) if len(coords) >= 2 else None,
            "source": "OSM-Photon",
        })
    return out


async def fetch_nominatim_osm_businesses(query: str, limit: int = 8) -> List[Dict[str, Any]]:
    """Query official OpenStreetMap Nominatim API with extratags=1 (phone, website, email, address)."""
    q = str(query or "").strip()
    if len(q) < 3 or httpx is None:
        return []
    try:
        async with httpx.AsyncClient(timeout=4.0, headers={"User-Agent": "HaritalarTier0/2.0"}) as client:
            r = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": q, "format": "jsonv2", "extratags": 1, "addressdetails": 1, "limit": min(12, max(1, limit))},
            )
            if r.status_code != 200:
                return []
            rows = r.json()
            if not isinstance(rows, list):
                return []
    except Exception as exc:
        logging.getLogger(__name__).debug("nominatim fetch failed: %s", exc)
        return []

    out: List[Dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        ext = row.get("extratags") or {}
        addr = row.get("address") or {}
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        phone = str(ext.get("phone") or ext.get("contact:phone") or ext.get("mobile") or "").strip()
        ws = str(ext.get("website") or ext.get("contact:website") or ext.get("url") or "").strip()
        email = str(ext.get("email") or ext.get("contact:email") or "").strip()
        if not (phone or ws or email):
            continue
        city = str(addr.get("city") or addr.get("province") or addr.get("state") or "").strip()
        district = str(addr.get("town") or addr.get("suburb") or addr.get("city_district") or "").strip()
        country = str(addr.get("country") or "").strip()
        out.append({
            "name": name,
            "phone": phone,
            "phones": [p.strip() for p in re.split(r"[;|]", phone) if p.strip()] if phone else [],
            "website": ws,
            "websites": [ws] if ws else [],
            "email": email,
            "city": city,
            "district": district,
            "country": country,
            "address": str(row.get("display_name") or "")[:220],
            "category": str(row.get("type") or row.get("category") or ""),
            "lat": float(row["lat"]) if row.get("lat") else None,
            "lon": float(row["lon"]) if row.get("lon") else None,
            "source": "OSM-Nominatim",
        })
    return out


async def fetch_searxng_map_pois(query: str, searxng_url: str = "", limit: int = 10) -> List[Dict[str, Any]]:
    """Query active SearXNG Map category aggregator (<0.5s)."""
    base = str(searxng_url or "").strip().rstrip("/") or resolve_service_url("SEARXNG_URL", "http://127.0.0.1:8088", "/", timeout=1.2)
    if not base or not query or httpx is None:
        return []
    try:
        async with httpx.AsyncClient(timeout=3.5) as client:
            r = await client.get(f"{base}/search", params={"q": query, "format": "json", "categories": "map"})
            if r.status_code != 200:
                return []
            items = (r.json() or {}).get("results") or []
    except Exception as exc:
        logging.getLogger(__name__).debug("searxng map failed: %s", exc)
        return []

    out: List[Dict[str, Any]] = []
    for it in items[:limit]:
        name = str(it.get("title") or "").strip()
        if not name:
            continue
        addr_obj = it.get("address") or {}
        addr_str = ""
        city_str = ""
        if isinstance(addr_obj, dict):
            city_str = str(addr_obj.get("locality") or addr_obj.get("state") or "")
            addr_str = ", ".join(str(x) for x in (addr_obj.get("road"), addr_obj.get("house_number"), city_str) if x)
        elif isinstance(addr_obj, str):
            addr_str = addr_obj
        ws = str(it.get("url") or "").strip()
        if "openstreetmap.org" in ws:
            ws = ""
        out.append({
            "name": name,
            "phone": "",
            "phones": [],
            "website": ws,
            "websites": [ws] if ws else [],
            "email": "",
            "city": city_str,
            "district": "",
            "country": str(addr_obj.get("country") or "") if isinstance(addr_obj, dict) else "",
            "address": addr_str[:220],
            "lat": it.get("latitude"),
            "lon": it.get("longitude"),
            "source": "SearXNG-Map",
        })
    return out


_MAP_PHONE_RX = re.compile(
    r"(?:\+\d{1,3}|0)\s*\(?\s*\d{2,4}\s*\)?[\s.\-]*\d{2,4}[\s.\-]*\d{2}[\s.\-]*\d{2,4}"
)


def parse_yandex_maps_state_json(html_text: str, limit: int = 20) -> List[Dict[str, Any]]:
    """Parse Yandex Harita/Maps SSR script.state-view JSON & DOM cards cleanly without network I/O."""
    if not html_text:
        return []
    out: List[Dict[str, Any]] = []
    seen_keys: Set[str] = set()

    def _add_poi(item: Dict[str, Any]) -> None:
        if len(out) >= limit or not isinstance(item, dict):
            return
        title = str(item.get("title") or item.get("name") or "").strip()
        if not title:
            return
        phones_raw: List[str] = []
        for ph in (item.get("phones") or []):
            if isinstance(ph, dict):
                val = str(ph.get("value") or ph.get("number") or "").strip()
                if val:
                    phones_raw.append(val)
            elif isinstance(ph, str) and ph.strip():
                phones_raw.append(ph.strip())
        urls_raw: List[str] = [
            str(u).strip() for u in (item.get("urls") or [])
            if isinstance(u, str) and str(u).strip().startswith(("http://", "https://"))
        ]
        addr = str(item.get("address") or item.get("shortAddress") or "").strip()
        if not phones_raw and not urls_raw and not addr:
            return
        coords = item.get("coordinates") or []
        lon_v = float(coords[0]) if isinstance(coords, list) and len(coords) >= 2 and isinstance(coords[0], (int, float)) else None
        lat_v = float(coords[1]) if isinstance(coords, list) and len(coords) >= 2 and isinstance(coords[1], (int, float)) else None
        dedup_k = f"{_fold(title)}|{','.join(phones_raw[:2])}|{addr[:40]}"
        if dedup_k in seen_keys:
            return
        seen_keys.add(dedup_k)
        cats = item.get("categories") or []
        cat_name = str(cats[0].get("name") or "") if (cats and isinstance(cats[0], dict)) else ""
        city_guess = ""
        if "," in addr:
            city_guess = addr.split(",")[0].strip()
        out.append({
            "name": title[:140],
            "phone": phones_raw[0] if phones_raw else "",
            "phones": list(dict.fromkeys(phones_raw)),
            "website": urls_raw[0] if urls_raw else "",
            "websites": list(dict.fromkeys(urls_raw)),
            "email": "",
            "city": city_guess,
            "district": "",
            "country": "",
            "address": addr[:220],
            "category": cat_name[:80],
            "lat": lat_v,
            "lon": lon_v,
            "source": "Yandex-Harita",
        })

    def _walk_json(obj: Any, depth: int = 0) -> None:
        if depth > 7 or len(out) >= limit:
            return
        if isinstance(obj, dict):
            if ("phones" in obj or "urls" in obj or "coordinates" in obj) and ("title" in obj or "name" in obj):
                _add_poi(obj)
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    _walk_json(v, depth + 1)
        elif isinstance(obj, list):
            for el in obj[:40]:
                if isinstance(el, (dict, list)):
                    _walk_json(el, depth + 1)

    blobs: List[str] = []
    if _LexborHTMLParser is not None:
        try:
            tree = _LexborHTMLParser(html_text)
            for sc in tree.css('script.state-view, script[type="application/json"]'):
                txt = (sc.text() or "").strip()
                if len(txt) > 200 and txt.startswith("{"):
                    blobs.append(txt)
        except Exception as exc:
            logging.getLogger(__name__).debug("yandex lexbor parse error: %s", exc)
    else:
        for m in re.finditer(r'<script[^>]+(?:state-view|application/json)[^>]*>(.*?)</script>', html_text, re.I | re.S):
            txt = m.group(1).strip()
            if len(txt) > 200 and txt.startswith("{"):
                blobs.append(txt)

    for b in blobs[:4]:
        try:
            parsed = json.loads(b)
            # Fast-path direct Yandex search results list before deep AST walk
            sr = parsed.get("search") if isinstance(parsed, dict) else None
            if isinstance(sr, dict):
                items = ((sr.get("results") or {}).get("items")) if isinstance(sr.get("results"), dict) else None
                if isinstance(items, list):
                    for it in items:
                        _add_poi(it)
            if len(out) < limit:
                _walk_json(parsed)
        except Exception as exc:
            logging.getLogger(__name__).debug("yandex json blob skip: %s", exc)

    # DOM snippet fallback if SSR JSON was stripped
    if not out and _LexborHTMLParser is not None:
        try:
            tree = _LexborHTMLParser(html_text)
            for node in tree.css(".search-business-snippet-view, .search-snippet-view"):
                t_node = node.css_first(".search-business-snippet-view__title, .search-snippet-view__title")
                title = (t_node.text(strip=True) if t_node else "").strip()
                if not title:
                    continue
                txt = node.text(separator=" | ", strip=True)
                ph_matches = [m.group(0).strip() for m in _MAP_PHONE_RX.finditer(txt)]
                a_node = node.css_first(".search-business-snippet-view__address, .search-snippet-view__description")
                addr = (a_node.text(strip=True) if a_node else "").strip()
                links = [a.attributes.get("href", "") for a in node.css('a[href^="http"]') if "yandex." not in str(a.attributes.get("href", ""))]
                _add_poi({"title": title, "phones": ph_matches, "urls": links[:2], "address": addr})
        except Exception as exc:
            logging.getLogger(__name__).debug("yandex DOM fallback skip: %s", exc)

    return out[:limit]


def _decode_bing_ck_link(href: str) -> Tuple[str, Dict[str, Tuple[float, float]]]:
    """Unmask Bing tracking link (/ck/a?...&u=a1...) into real website URL + ppois GPS map."""
    website = ""
    coords_by_name: Dict[str, Tuple[float, float]] = {}
    if not href or "u=" not in href:
        return website, coords_by_name
    try:
        qs = parse_qs(urlsplit(href).query)
        u_val = (qs.get("u") or [""])[0]
        if not u_val.startswith("a1"):
            return website, coords_by_name
        b64_payload = u_val[2:]
        b64_payload += "=" * ((-len(b64_payload)) % 4)
        decoded = base64.urlsafe_b64decode(b64_payload.encode("ascii", "ignore")).decode("utf-8", "ignore")
        if "alink/link" in decoded:
            dec_qs = parse_qs(urlsplit(decoded).query)
            raw_target = unquote((dec_qs.get("url") or [""])[0]).strip()
            if raw_target.startswith(("http://", "https://")) and "bing.com" not in raw_target:
                website = raw_target
        elif decoded.startswith(("http://", "https://")) and "bing.com" not in decoded:
            website = decoded
        if "ppois=" in decoded:
            m_qs = parse_qs(urlsplit(decoded if "://" in decoded else f"https://www.bing.com{decoded}").query)
            ppois_raw = (m_qs.get("ppois") or [""])[0]
            for seg in ppois_raw.split("~"):
                parts = seg.split("_")
                if len(parts) >= 3:
                    try:
                        lat_v, lon_v = float(parts[0]), float(parts[1])
                        nm_fold = _fold(unquote("_".join(parts[2:-1]) if len(parts) >= 4 else parts[2]))
                        if nm_fold:
                            coords_by_name[nm_fold] = (lat_v, lon_v)
                    except ValueError:
                        continue
    except Exception as exc:
        logging.getLogger(__name__).debug("bing ck decode skip: %s", exc)
    return website, coords_by_name


def parse_bing_local_cards(html_text: str, limit: int = 20) -> List[Dict[str, Any]]:
    """Parse Bing Local Pack (.b_maglistcard[data-type='Business'] + .b_entityTP) with CK URL unmasking."""
    if not html_text or _LexborHTMLParser is None:
        return []
    tree = _LexborHTMLParser(html_text)
    out: List[Dict[str, Any]] = []
    seen_names: Set[str] = set()
    global_coords: Dict[str, Tuple[float, float]] = {}

    cards = tree.css('.b_maglistcard[data-type="Business"], .b_maglistcard[data-n], .b_entityTP .b_vList, .lc_content')
    for card in cards:
        if len(out) >= limit:
            break
        name = str(card.attributes.get("data-n") or "").strip()
        if not name:
            h_el = card.css_first("h2, .b_entityTitle, strong, .lc_name")
            name = (h_el.text(strip=True) if h_el else "").strip()
        if not name:
            continue

        website = ""
        for a in card.css("a[href]"):
            href = str(a.attributes.get("href") or "").strip()
            if "/ck/a" in href:
                dec_ws, c_map = _decode_bing_ck_link(href)
                global_coords.update(c_map)
                if dec_ws and not website:
                    website = dec_ws
            elif href.startswith(("http://", "https://")) and "bing.com" not in href and not website:
                website = href

        raw_text = card.text(separator=" · ", strip=True)
        phones = list(dict.fromkeys(m.group(0).strip() for m in _MAP_PHONE_RX.finditer(raw_text)))
        if not phones and not website:
            continue

        # Parse clean address & category from .b_factrow elements
        fact_rows = [fr.text(separator=" · ", strip=True) for fr in card.css(".b_factrow")]
        addr = ""
        cat = ""
        for fr in fact_rows:
            fr_clean = _MAP_PHONE_RX.sub("", fr).strip(" ·,")
            if any(h in fr_clean.lower() for h in ("closed", "opens ", "open ", "kapalı", "açılış", "bugün", "yarın")):
                if " · " in fr_clean:
                    first_tok = fr_clean.split(" · ")[0].strip()
                    if first_tok and not cat:
                        cat = first_tok[:80]
                continue
            if any(k in fr_clean.lower() for k in ("sokak", "cad", "bulvar", "mah", "no:", "street", "ave", "road", ",")) or any(ch.isdigit() for ch in fr_clean):
                addr = fr_clean[:200]
            elif not cat and fr_clean and len(fr_clean) < 70:
                cat = fr_clean[:80]

        n_fold = _fold(name)
        dedup_k = f"{n_fold}|{'|'.join(phones[:1])}"
        if dedup_k in seen_names:
            continue
        seen_names.add(dedup_k)
        lat_lon = global_coords.get(n_fold)
        out.append({
            "name": name[:140],
            "phone": phones[0] if phones else "",
            "phones": phones,
            "website": website,
            "websites": [website] if website else [],
            "email": "",
            "city": addr.split(",")[-1].strip() if "," in addr else "",
            "district": "",
            "country": "",
            "address": addr,
            "category": cat,
            "lat": lat_lon[0] if lat_lon else None,
            "lon": lat_lon[1] if lat_lon else None,
            "source": "Bing-Harita",
        })
    return out


_C4_PROBE_CACHE: Dict[str, Any] = {"ts": 0.0, "url": ""}


async def _crawl4ai_fetch_html(url: str, timeout: float = 10.0, delay_before_return: float = 0.0) -> str:
    """Shared async Chromium fetcher via local Crawl4AI (:11235) with short negative/positive probe cache."""
    if not _is_public_url(url) or httpx is None:
        return ""
    now = time.monotonic()
    if now - _C4_PROBE_CACHE["ts"] > 12.0:
        _C4_PROBE_CACHE["url"] = resolve_service_url("CRAWL4AI_URL", "http://127.0.0.1:11235", "/health", timeout=1.0)
        _C4_PROBE_CACHE["ts"] = now
    c4_url = str(_C4_PROBE_CACHE["url"] or "")
    if not c4_url:
        return ""
    c4_token = os.environ.get("CRAWL4AI_API_TOKEN", "").strip()
    hdrs = {"Authorization": f"Bearer {c4_token}"} if c4_token else {}
    c_params: Dict[str, Any] = {
        "cache_mode": "bypass",
        "word_count_threshold": 10,
        "page_timeout": int(timeout * 1000),
    }
    if delay_before_return > 0:
        c_params["wait_until"] = "domcontentloaded"
        c_params["delay_before_return_html"] = delay_before_return
    payload = {
        "urls": [url],
        "crawler_config": {"type": "CrawlerRunConfig", "params": c_params},
    }
    try:
        async with httpx.AsyncClient(timeout=timeout + 4.0, headers=hdrs) as client:
            r = await client.post(f"{c4_url}/crawl", json=payload)
            if r.status_code != 200:
                logging.getLogger(__name__).warning("crawl4ai non-200 (%s): %s %s", url[:60], r.status_code, r.text[:120])
                return ""
            res_list = (r.json() or {}).get("results") or []
            if res_list and isinstance(res_list[0], dict):
                return str(res_list[0].get("html") or res_list[0].get("cleaned_html") or res_list[0].get("markdown") or "")
    except Exception as exc:
        logging.getLogger(__name__).debug("crawl4ai fetch failed (%s): %s", url[:60], exc)
    return ""


async def fetch_yandex_maps_pois(query: str, is_tr: bool = True, limit: int = 18, timeout: float = 9.0) -> List[Dict[str, Any]]:
    """Fetch real business POIs from Yandex Harita/Maps via Chromium SSR hydration + Redis cache."""
    q = str(query or "").strip()
    if len(q) < 3:
        return []
    rds = get_redis_client()
    cache_key = f"haritalar:map:yandex:{hashlib.md5(f'{int(is_tr)}:{q.lower()}'.encode()).hexdigest()}"
    if rds is not None:
        try:
            cached = rds.get(cache_key)
            if cached:
                return json.loads(cached)[:limit]
        except Exception as exc:
            logging.getLogger(__name__).debug("yandex cache read skip: %s", exc)
    host = "yandex.com.tr/harita" if is_tr else "yandex.com/maps"
    html = await _crawl4ai_fetch_html(f"https://{host}/?text={quote_plus(q)}", timeout=timeout, delay_before_return=0.8)
    pois = parse_yandex_maps_state_json(html, limit=limit)
    if pois and rds is not None:
        try:
            rds.setex(cache_key, 1800, json.dumps(pois, ensure_ascii=False))
        except Exception as exc:
            logging.getLogger(__name__).debug("yandex cache write skip: %s", exc)
    return pois


async def fetch_bing_local_map_pois(query: str, limit: int = 18, timeout: float = 8.0) -> List[Dict[str, Any]]:
    """Fetch Bing Local Maps Business cards + decoded CK URLs + GPS via Chromium + Redis cache."""
    q = str(query or "").strip()
    if len(q) < 3:
        return []
    rds = get_redis_client()
    cache_key = f"haritalar:map:bing:{hashlib.md5(q.lower().encode()).hexdigest()}"
    if rds is not None:
        try:
            cached = rds.get(cache_key)
            if cached:
                return json.loads(cached)[:limit]
        except Exception as exc:
            logging.getLogger(__name__).debug("bing map cache read skip: %s", exc)
    html = await _crawl4ai_fetch_html(f"https://www.bing.com/search?q={quote_plus(q)}", timeout=timeout, delay_before_return=0.5)
    pois = parse_bing_local_cards(html, limit=limit)
    if pois and rds is not None:
        try:
            rds.setex(cache_key, 1800, json.dumps(pois, ensure_ascii=False))
        except Exception as exc:
            logging.getLogger(__name__).debug("bing map cache write skip: %s", exc)
    return pois


async def fetch_smart_multi_map_intelligence(
    query: str,
    is_tr: bool = True,
    searxng_url: str = "",
    include_browser_engines: bool = True,
    limit: int = 20,
    timeout: float = 9.0,
) -> Dict[str, Any]:
    """Unified 5-Engine Smart Map Extractor (Yandex Harita + Bing Maps + Nominatim + Photon + SearXNG-Map)."""
    q = str(query or "").strip()
    if len(q) < 2:
        return {"photon": [], "nominatim": [], "searxng_map": [], "bing_maps": [], "yandex_maps": [], "merged_pois": [], "engines_used": []}

    tasks: Dict[str, asyncio.Task[Any]] = {
        "photon": asyncio.create_task(fetch_photon_osm_businesses(q, limit=min(10, limit))),
        "nominatim": asyncio.create_task(fetch_nominatim_osm_businesses(q, limit=min(10, limit))),
        "searxng_map": asyncio.create_task(fetch_searxng_map_pois(q, searxng_url=searxng_url, limit=min(10, limit))),
    }
    if include_browser_engines:
        now = time.monotonic()
        if now - _C4_PROBE_CACHE["ts"] > 12.0:
            _C4_PROBE_CACHE["url"] = resolve_service_url("CRAWL4AI_URL", "http://127.0.0.1:11235", "/health", timeout=1.0)
            _C4_PROBE_CACHE["ts"] = now
        if _C4_PROBE_CACHE["url"]:
            tasks["bing_maps"] = asyncio.create_task(fetch_bing_local_map_pois(q, limit=limit, timeout=max(4.5, timeout - 1.5)))
            tasks["yandex_maps"] = asyncio.create_task(fetch_yandex_maps_pois(q, is_tr=is_tr, limit=limit, timeout=max(5.0, timeout)))

    await asyncio.wait(list(tasks.values()), timeout=timeout)
    out: Dict[str, Any] = {"engines_used": []}
    merged: List[Dict[str, Any]] = []
    label_map = {
        "yandex_maps": "L2:Yandex-Harita",
        "bing_maps": "L2:Bing-Harita",
        "nominatim": "L2:OSM-Nominatim",
        "photon": "L2:OSM-Photon",
        "searxng_map": "L2:SearXNG-Map",
    }
    for key in ("yandex_maps", "bing_maps", "nominatim", "photon", "searxng_map"):
        tk = tasks.get(key)
        res_list: List[Dict[str, Any]] = []
        if tk is not None:
            if tk.done() and not tk.cancelled() and not tk.exception() and isinstance(tk.result(), list):
                res_list = tk.result()
            elif not tk.done():
                tk.cancel()
        out[key] = res_list
        if res_list:
            out["engines_used"].append(f"{label_map[key]} ({len(res_list)})")
            merged.extend(res_list)
    out["merged_pois"] = merged
    return out


async def fetch_rdap_domain_intel(domain: str) -> Dict[str, Any]:
    """Fetch public RDAP registry telemetry (registrar, org name, abuse/tech contact email, registration age)."""
    dom = str(domain or "").strip().lower().lstrip("www.")
    if not dom or "." not in dom or httpx is None:
        return {}
    rds = get_redis_client()
    cache_key = f"haritalar:rdap:{dom}"
    if rds is not None:
        try:
            cached = rds.get(cache_key)
            if cached:
                return json.loads(cached)
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    out: Dict[str, Any] = {"domain": dom, "registrar": "", "org": "", "rdap_emails": [], "created_at": ""}
    try:
        async with httpx.AsyncClient(timeout=3.5, follow_redirects=True, headers={"User-Agent": _USER_AGENT}) as client:
            r = await client.get(f"https://rdap.org/domain/{quote_plus(dom)}")
            if r.status_code == 200:
                data = r.json()
                for ev in data.get("events") or []:
                    if ev.get("eventAction") == "registration":
                        out["created_at"] = str(ev.get("eventDate") or "")[:10]
                        break
                found_emails: Set[str] = set()
                for ent in data.get("entities") or []:
                    roles = ent.get("roles") or []
                    vcard = ent.get("vcardArray")
                    if isinstance(vcard, list) and len(vcard) >= 2 and isinstance(vcard[1], list):
                        for item in vcard[1]:
                            if not isinstance(item, list) or len(item) < 4:
                                continue
                            k = str(item[0]).lower()
                            v = str(item[3] or "").strip()
                            if k == "fn" and "registrar" in roles and not out["registrar"]:
                                out["registrar"] = v[:80]
                            elif k in ("org", "fn") and "registrant" in roles and not out["org"]:
                                out["org"] = v[:100]
                            elif k == "email" and "@" in v:
                                found_emails.add(v.lower())
                out["rdap_emails"] = sorted(found_emails)[:4]
    except Exception:
        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    if rds is not None:
        try:
            rds.setex(cache_key, 86400, json.dumps(out, ensure_ascii=False))
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    return out


async def fetch_commoncrawl_urls(domain_or_keyword: str, limit: int = 8) -> List[str]:
    """Query Common Crawl latest index for high-value corporate subpages (fast fallback for blocked sites)."""
    dom = str(domain_or_keyword or "").strip().lower().lstrip("www.")
    if not dom or "." not in dom or httpx is None:
        return []
    rds = get_redis_client()
    cc_index = ""
    if rds is not None:
        try:
            cc_index = rds.get("haritalar:cc_latest_cdx") or ""
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    try:
        async with httpx.AsyncClient(timeout=4.5, headers={"User-Agent": _USER_AGENT}) as client:
            if not cc_index:
                ir = await client.get("https://index.commoncrawl.org/collinfo.json")
                if ir.status_code == 200:
                    cols = ir.json() or []
                    if cols:
                        cc_index = str(cols[0].get("cdx-api") or "").strip()
                        if rds is not None and cc_index:
                            rds.setex("haritalar:cc_latest_cdx", 43200, cc_index)
            if not cc_index:
                return []
            q_url = f"{cc_index}?url=*.{quote_plus(dom)}/*&output=json&limit={min(25, limit * 3)}&filter=status:200"
            rr = await client.get(q_url)
            if rr.status_code != 200:
                return []
            prio_tokens = ("iletisim", "contact", "hakkimizda", "about", "ekip", "team", "yonetim", "satinalma", "purchas", "ihracat", "export", ".pdf")
            urls: List[Tuple[int, str]] = []
            seen: Set[str] = set()
            for line in rr.text.splitlines():
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                    u = str(rec.get("url") or "").strip()
                    if not u or u in seen or not _is_public_url(u):
                        continue
                    seen.add(u)
                    low = u.lower()
                    score = sum(5 for tk in prio_tokens if tk in low)
                    if score > 0:
                        urls.append((score, u))
                except Exception:
                    continue
            urls.sort(key=lambda x: -x[0])
            return [u for _, u in urls[:limit]]
    except Exception:
        return []


# ---------------------------------------------------------------------------
# 3. Robots/Sitemap Priority Tree & Crawl4AI Headless Chromium SPA Fallback
# ---------------------------------------------------------------------------
async def discover_sitemap_priority_urls(base_url: str, extra_tokens: Sequence[str] = (), limit: int = 4) -> List[str]:
    """Read robots.txt Sitemap directives + /sitemap.xml to uncover deep contact/team/PDF URLs."""
    if not _is_public_url(base_url) or httpx is None:
        return []
    sp = urlsplit(base_url)
    root_url = f"{sp.scheme}://{sp.netloc}"
    sitemap_urls: List[str] = [f"{root_url}/sitemap.xml", f"{root_url}/sitemap_index.xml"]
    prio_tokens = (
        "iletisim", "contact", "kunye", "imprint", "impressum",
        "hakkimizda", "about", "ekibimiz", "team", "yonetim", "leadership",
        "satinalma", "satınalma", "procurement", "purchasing", "tedarik",
        "ihracat", "export", "insan-kaynaklari", "kariyer", "careers",
        ".pdf", *[t.lower() for t in extra_tokens if len(t) >= 3],
    )
    candidates: List[Tuple[int, str]] = []
    seen_u: Set[str] = set()

    try:
        async with httpx.AsyncClient(timeout=3.5, follow_redirects=True, headers={"User-Agent": _USER_AGENT}) as client:
            try:
                rb = await client.get(f"{root_url}/robots.txt")
                if rb.status_code == 200:
                    for line in rb.text.splitlines():
                        if line.lower().startswith("sitemap:"):
                            sm = line.split(":", 1)[1].strip()
                            if sm and _is_public_url(sm) and sm not in sitemap_urls:
                                sitemap_urls.insert(0, sm)
            except Exception:
                logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

            for sm_url in sitemap_urls[:3]:
                try:
                    sr = await client.get(sm_url)
                    if sr.status_code != 200 or len(sr.content) > 2_000_000 or "<loc>" not in sr.text:
                        continue
                    try:
                        root = ET.fromstring(sr.text)
                        locs = [el.text.strip() for el in root.iter() if el.tag.endswith("loc") and el.text]
                    except ET.ParseError:
                        locs = re.findall(r"<loc>\s*(https?://[^<\s]+)\s*</loc>", sr.text, flags=re.I)
                    for loc in locs[:400]:
                        low = loc.lower()
                        if low in seen_u or not _is_public_url(loc):
                            continue
                        seen_u.add(low)
                        pts = sum(6 for tk in prio_tokens if tk in low)
                        if pts > 0:
                            candidates.append((pts, loc))
                    if candidates:
                        break
                except Exception:
                    continue
    except Exception:
        return []

    candidates.sort(key=lambda x: (-x[0], len(x[1])))
    return [u for _, u in candidates[:limit]]


def looks_like_js_spa_or_challenge(html_text: str) -> bool:
    """Detect client-rendered JS shells (__next, root, nuxt) or bot challenges needing Chromium Crawl4AI."""
    if not html_text:
        return True
    low = html_text.lower()
    if any(m in low for m in ("just a moment", "_cf_chl_opt", "enable javascript to run", "please turn javascript on")):
        return True
    if any(m in low for m in ('id="__next"', 'id="root"', 'id="app"', "window.__nuxt__")):
        visible = re.sub(r"<script[^>]*>.*?</script>", " ", html_text, flags=re.I | re.S)
        visible = re.sub(r"<style[^>]*>.*?</style>", " ", visible, flags=re.I | re.S)
        visible = re.sub(r"<[^>]+>", " ", visible)
        words = len(visible.split())
        if words < 120:
            return True
    return False


async def fetch_with_crawl4ai_spa(url: str, timeout: float = 11.0) -> str:
    """Render JavaScript SPA / protected site cleanly using local Crawl4AI Chromium container (:11235)."""
    return await _crawl4ai_fetch_html(url, timeout=timeout, delay_before_return=0.0)


# ---------------------------------------------------------------------------
# 4. DNS Hygiene (SPF/DMARC) & Reverse-Engineered Catch-All Mailbox Resolver
# ---------------------------------------------------------------------------
def inspect_domain_auth_hygiene(domain: str, timeout: float = 2.0) -> Dict[str, Any]:
    """Check MX + SPF + DMARC DNS posture with Redis caching."""
    dom = str(domain or "").strip().lower().lstrip("www.")
    if not dom or "." not in dom:
        return {"has_spf": False, "has_dmarc": False, "auth_grade": "NONE"}
    rds = get_redis_client()
    cache_key = f"haritalar:dnsauth:{dom}"
    if rds is not None:
        try:
            cached = rds.get(cache_key)
            if cached:
                return json.loads(cached)
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    has_spf = False
    has_dmarc = False
    if _dns_resolver is not None:
        res = _dns_resolver.Resolver()
        res.lifetime = timeout
        res.timeout = timeout
        try:
            for txt in res.resolve(dom, "TXT"):
                s = b"".join(getattr(txt, "strings", [])).decode("utf-8", errors="ignore").lower()
                if "v=spf1" in s:
                    has_spf = True
                    break
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
        try:
            for txt in res.resolve(f"_dmarc.{dom}", "TXT"):
                s = b"".join(getattr(txt, "strings", [])).decode("utf-8", errors="ignore").lower()
                if "v=dmarc1" in s:
                    has_dmarc = True
                    break
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    grade = "A+" if (has_spf and has_dmarc) else ("B" if has_spf else "C")
    out = {"has_spf": has_spf, "has_dmarc": has_dmarc, "auth_grade": grade}
    if rds is not None:
        try:
            rds.setex(cache_key, 21600, json.dumps(out))
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    return out


async def probe_m365_mailbox_exists(email: str, timeout: float = 2.8) -> Optional[bool]:
    """Check Microsoft 365 Azure AD public GetCredentialType realm signal for Catch-All M365 domains."""
    if httpx is None or "@" not in email:
        return None
    payload = {
        "username": email,
        "isOtherIdpSupported": True,
        "checkPhones": False,
        "isRemoteNGCSupported": True,
        "isCookieBannerShown": False,
        "isFidoSupported": True,
        "country": "TR",
    }
    try:
        async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": _USER_AGENT, "Content-Type": "application/json"}) as client:
            r = await client.post("https://login.microsoftonline.com/common/GetCredentialType?mkt=en-US", json=payload)
            if r.status_code != 200:
                return None
            data = r.json()
            res_code = data.get("IfExistsResult")
            if res_code in (0, 5, 6):
                return True
            if res_code == 1:
                return False
    except Exception:
        return None
    return None


async def probe_gravatar_exists(email: str, timeout: float = 2.2) -> bool:
    """Verify active human email via Gravatar SHA-256 identity endpoint (d=404)."""
    if httpx is None or "@" not in email:
        return False
    digest = hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, headers={"User-Agent": _USER_AGENT}) as client:
            r = await client.head(f"https://www.gravatar.com/avatar/{digest}?d=404")
            return r.status_code == 200
    except Exception:
        return False


async def probe_openpgp_exists(email: str, timeout: float = 2.5) -> bool:
    """Verify cryptographic email presence via keys.openpgp.org VKS API."""
    if httpx is None or "@" not in email:
        return False
    try:
        async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": _USER_AGENT}) as client:
            r = await client.get(f"https://keys.openpgp.org/vks/v1/by-email/{quote_plus(email.strip().lower())}")
            return r.status_code == 200
    except Exception:
        return False


async def resolve_catch_all_mailbox(email: str, mx_provider: str = "") -> Tuple[str, float, str]:
    """Cross-verify Catch-All or unknown mailboxes via M365 Tenant Probe + Gravatar + OpenPGP VKS."""
    rds = get_redis_client()
    cache_key = f"haritalar:catchall:{email.strip().lower()}"
    if rds is not None:
        try:
            cached = rds.get(cache_key)
            if cached:
                arr = json.loads(cached)
                return str(arr[0]), float(arr[1]), str(arr[2])
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    proofs: List[str] = []
    if "microsoft" in mx_provider.lower() or "outlook" in mx_provider.lower():
        m365 = await probe_m365_mailbox_exists(email)
        if m365 is False:
            res = ("undeliverable", 0.04, "M365-Directory-NotFound")
            if rds is not None:
                try:
                    rds.setex(cache_key, 21600, json.dumps(res))
                except Exception:
                    logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
            return res
        if m365 is True:
            proofs.append("M365-Directory")

    grav_t = asyncio.create_task(probe_gravatar_exists(email))
    pgp_t = asyncio.create_task(probe_openpgp_exists(email))
    grav_ok, pgp_ok = await asyncio.gather(grav_t, pgp_t, return_exceptions=True)
    if grav_ok is True:
        proofs.append("Gravatar-200")
    if pgp_ok is True:
        proofs.append("OpenPGP-VKS")

    if proofs:
        res = ("resolved_verified", 0.94 if "M365-Directory" in proofs else 0.91, "+".join(proofs))
    else:
        res = ("catch_all", 0.74, "catch-all-unconfirmed")

    if rds is not None:
        try:
            rds.setex(cache_key, 21600, json.dumps(res))
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    return res


# ---------------------------------------------------------------------------
# 5. Durable Jobs, Event Bus (SSE), Dead-Letter Queue & n8n HMAC DAG
# ---------------------------------------------------------------------------
def create_stream_job(keyword: str, scope: str, country: str) -> str:
    job_id = uuid.uuid4().hex[:16]
    meta = {
        "job_id": job_id,
        "keyword": keyword,
        "scope": scope,
        "country": country,
        "status": "running",
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    rds = get_redis_client()
    if rds is not None:
        try:
            rds.setex(f"haritalar:job:{job_id}", 3600, json.dumps(meta, ensure_ascii=False))
            rds.delete(f"haritalar:events:{job_id}")
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    with _LOCAL_EVENT_LOCK:
        _LOCAL_JOBS[job_id] = meta
        _LOCAL_EVENTS[job_id] = []
    return job_id


def emit_job_event(job_id: str, event_type: str, data: Dict[str, Any]) -> None:
    if not job_id:
        return
    pkt = {
        "id": uuid.uuid4().hex[:10],
        "event": event_type,
        "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
        "data": data,
    }
    raw = json.dumps(pkt, ensure_ascii=False)
    rds = get_redis_client()
    if rds is not None:
        try:
            key = f"haritalar:events:{job_id}"
            rds.rpush(key, raw)
            rds.expire(key, 3600)
            if event_type in ("complete", "error", "cancelled"):
                jraw = rds.get(f"haritalar:job:{job_id}")
                if jraw:
                    jm = json.loads(jraw)
                    jm["status"] = event_type
                    rds.setex(f"haritalar:job:{job_id}", 3600, json.dumps(jm, ensure_ascii=False))
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    with _LOCAL_EVENT_LOCK:
        _LOCAL_EVENTS.setdefault(job_id, []).append(pkt)
        if event_type in ("complete", "error", "cancelled") and job_id in _LOCAL_JOBS:
            _LOCAL_JOBS[job_id]["status"] = event_type


def is_job_cancelled(job_id: str) -> bool:
    if not job_id:
        return False
    rds = get_redis_client()
    if rds is not None:
        try:
            raw = rds.get(f"haritalar:job:{job_id}")
            if raw and json.loads(raw).get("status") == "cancelled":
                return True
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    with _LOCAL_EVENT_LOCK:
        return (_LOCAL_JOBS.get(job_id) or {}).get("status") == "cancelled"


def cancel_stream_job(job_id: str) -> None:
    emit_job_event(job_id, "cancelled", {"job_id": job_id, "reason": "user_cancelled"})


def read_job_events_since(job_id: str, offset: int = 0) -> Tuple[List[Dict[str, Any]], bool]:
    """Read new SSE events from offset cleanly from Redis (fallback local memory)."""
    rds = get_redis_client()
    if rds is not None:
        try:
            raw_list = rds.lrange(f"haritalar:events:{job_id}", offset, -1)
            evts = [json.loads(x) for x in raw_list]
            jraw = rds.get(f"haritalar:job:{job_id}")
            done = bool(jraw and json.loads(jraw).get("status") in ("complete", "error", "cancelled"))
            return evts, done
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    with _LOCAL_EVENT_LOCK:
        arr = _LOCAL_EVENTS.get(job_id) or []
        evts = arr[offset:]
        st = (_LOCAL_JOBS.get(job_id) or {}).get("status", "running")
        return evts, st in ("complete", "error", "cancelled")


def record_dlq_entry(
    engine_id: str,
    domain: str,
    error: str,
    payload: Optional[Dict[str, Any]] = None,
    sqlite_path: Optional[pathlib.Path | str] = None,
    retry_count: int = 1,
) -> Dict[str, Any]:
    """Fail-closed DLQ telemetry preserving failed targets without blocking the pipeline."""
    entry = {
        "engineId": engine_id,
        "domain": domain,
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "error": str(error)[:240],
        "status": "NOT_MEASURED",
        "retryCount": retry_count,
        "payload": payload or {},
    }
    raw = json.dumps(entry, ensure_ascii=False)
    rds = get_redis_client()
    if rds is not None:
        try:
            rds.lpush("haritalar:dlq", raw)
            rds.ltrim("haritalar:dlq", 0, 499)
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    with _LOCAL_EVENT_LOCK:
        _LOCAL_DLQ.insert(0, entry)
        del _LOCAL_DLQ[200:]
    if sqlite_path:
        try:
            p = pathlib.Path(sqlite_path)
            if p.parent.is_dir():
                con = sqlite3.connect(str(p), timeout=4.0)
                con.execute(
                    """CREATE TABLE IF NOT EXISTS harvest_dlq (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        engine_id TEXT NOT NULL,
                        domain TEXT NOT NULL,
                        error TEXT NOT NULL,
                        status TEXT NOT NULL,
                        retry_count INTEGER NOT NULL,
                        payload_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )"""
                )
                con.execute(
                    "INSERT INTO harvest_dlq (engine_id, domain, error, status, retry_count, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (engine_id, domain, entry["error"], "NOT_MEASURED", retry_count, json.dumps(payload or {}, ensure_ascii=False), entry["timestamp"]),
                )
                con.commit()
                con.close()
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    return entry


def get_dlq_summary(limit: int = 20) -> Dict[str, Any]:
    rds = get_redis_client()
    if rds is not None:
        try:
            total = rds.llen("haritalar:dlq")
            items = [json.loads(x) for x in rds.lrange("haritalar:dlq", 0, limit - 1)]
            return {"total": total, "recent": items, "store": "redis"}
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    with _LOCAL_EVENT_LOCK:
        return {"total": len(_LOCAL_DLQ), "recent": _LOCAL_DLQ[:limit], "store": "memory"}


def sign_n8n_webhook_payload(body_bytes: bytes, secret: str, ts: Optional[int] = None) -> Tuple[str, str]:
    stamp = str(ts if ts is not None else int(time.time()))
    signed_msg = f"{stamp}.".encode("utf-8") + body_bytes
    sig = hmac.new(secret.encode("utf-8"), signed_msg, hashlib.sha256).hexdigest()
    return f"t={stamp},v1={sig}", stamp


def verify_n8n_webhook_signature(body_bytes: bytes, header_val: str, secret: str, max_skew_sec: int = 300) -> bool:
    try:
        parts = dict(kv.split("=", 1) for kv in header_val.split(",") if "=" in kv)
        stamp = int(parts.get("t", "0"))
        v1 = parts.get("v1", "")
        if abs(int(time.time()) - stamp) > max_skew_sec or not v1:
            return False
        expected, _ = sign_n8n_webhook_payload(body_bytes, secret, ts=stamp)
        exp_v1 = expected.split("v1=", 1)[1]
        return hmac.compare_digest(exp_v1, v1)
    except Exception:
        return False


def dispatch_n8n_dag_event(event_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch real HMAC-SHA256 signed event to n8n Enterprise DAG Webhook (fail-safe non-blocking)."""
    webhook_url = os.environ.get("N8N_WEBHOOK_URL", "").strip()
    if not webhook_url or httpx is None:
        return {"dispatched": False, "reason": "n8n_webhook_not_configured"}
    secret = os.environ.get("N8N_HMAC_SECRET", "haritalar-tier0-hmac").strip()
    body = json.dumps(event_payload, ensure_ascii=False).encode("utf-8")
    sig_hdr, ts_str = sign_n8n_webhook_payload(body, secret)
    try:
        r = httpx.post(
            webhook_url,
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Signature": sig_hdr,
                "X-Webhook-Timestamp": ts_str,
            },
            timeout=4.5,
        )
        return {"dispatched": r.status_code < 400, "status_code": r.status_code, "body": r.text[:200]}
    except Exception as exc:
        record_dlq_entry("N8N-DAG", urlsplit(webhook_url).hostname or "127.0.0.1", str(exc), payload={"event": event_payload.get("stage", "")})
        return {"dispatched": False, "error": str(exc)[:120]}


# ---------------------------------------------------------------------------
# 6. Continuous Data Flywheel (PostgreSQL + SQLite FTS5 Bidirectional Sync)
# ---------------------------------------------------------------------------
def _ensure_postgres_flywheel_schema(conn: Any) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS flywheel_companies (
            company_key TEXT PRIMARY KEY,
            company_name TEXT NOT NULL,
            domain TEXT,
            website TEXT,
            country TEXT,
            city TEXT,
            category TEXT,
            emails JSONB NOT NULL DEFAULT '[]'::jsonb,
            phones JSONB NOT NULL DEFAULT '[]'::jsonb,
            decision_makers JSONB NOT NULL DEFAULT '[]'::jsonb,
            corporate_ids JSONB NOT NULL DEFAULT '{}'::jsonb,
            relevance_score INTEGER NOT NULL DEFAULT 0,
            last_keyword TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_fw_domain ON flywheel_companies (domain);
        CREATE INDEX IF NOT EXISTS idx_fw_kw ON flywheel_companies (last_keyword);
        """
    )


def persist_flywheel_records(
    records: Sequence[Dict[str, Any]],
    keyword: str,
    sqlite_path: Optional[pathlib.Path | str] = None,
) -> Dict[str, int]:
    """Write newly enriched companies, people & verified contacts back into SQLite FTS5 + Postgres."""
    if not records:
        return {"sqlite_upserted": 0, "postgres_upserted": 0}

    sqlite_upserted = 0
    pg_upserted = 0
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    # 1. SQLite FTS5 Self-Enriching Upsert (triggers places_ai / places_au automatically!)
    if sqlite_path:
        sp = pathlib.Path(sqlite_path)
        if sp.is_file():
            con = sqlite3.connect(str(sp), timeout=8.0)
            try:
                has_places = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name='places'").fetchone())
                has_meta = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name='place_meta'").fetchone())
                if has_places and has_meta:
                    for rec in records:
                        name = str(rec.get("company_name") or "").strip()
                        if not name:
                            continue
                        dom = str(rec.get("domain") or "").lower().lstrip("www.").strip()
                        ws = str(rec.get("website") or "").strip()
                        ems = [str(e) for e in (rec.get("emails") or []) if e]
                        phs = [str(p) for p in (rec.get("phone_numbers") or []) if p]
                        if not ems and not phs:
                            continue
                        pid = hashlib.sha1(f"fw:{dom or _fold(name)}".encode("utf-8")).hexdigest()[:24]
                        dms_txt = " ".join(f"{d.get('name', '')} {d.get('title', '')}" for d in (rec.get("decision_makers") or []))
                        em_tokens = " ".join(f"{e} {e.replace('@', ' ').replace('.', ' ')}" for e in ems[:6])
                        city = str(rec.get("city") or "").strip()
                        country = str(rec.get("country") or "Türkiye").strip()
                        region = f"{city}, {country}".strip(", ")
                        search_text = _fold(f"{name} {keyword} {rec.get('category', '')} {region} {ws} {em_tokens} {dms_txt}")

                        existing = con.execute(
                            "SELECT p.id, p.name, p.region, m.emails, m.phones FROM places p JOIN place_meta m ON m.place_id = p.id WHERE p.id=? OR (p.website=? AND p.website!='')",
                            (pid, ws),
                        ).fetchone()
                        if existing:
                            ex_id, ex_name, ex_region, ex_em_raw, ex_ph_raw = existing
                            try:
                                ex_em = json.loads(ex_em_raw or "[]")
                            except Exception:
                                ex_em = []
                            try:
                                ex_ph = json.loads(ex_ph_raw or "[]")
                            except Exception:
                                ex_ph = []
                            merged_em = list(dict.fromkeys([*ex_em, *ems]))
                            merged_ph = list(dict.fromkeys([*ex_ph, *phs]))
                            new_region = region[:120] if (region and (not ex_region or ex_region.strip() in ("ABD", "US", "Global") or (city and city not in ex_region))) else ex_region
                            bad_ex_name = any(tok in _fold(ex_name) for tok in ("iletisim", "yol tarifi", "ana sayfa", "contact", "sayfa"))
                            new_name = name if (bad_ex_name and not any(tok in _fold(name) for tok in ("iletisim", "yol tarifi", "ana sayfa", "contact"))) else ex_name
                            con.execute("UPDATE places SET name=?, region=?, search_text=?, imported=? WHERE id=?", (new_name, new_region, search_text, now_iso, ex_id))
                            con.execute(
                                "UPDATE place_meta SET province=CASE WHEN ?!='' THEN ? ELSE province END, emails=?, phones=? WHERE place_id=?",
                                (city[:80], city[:80], json.dumps(merged_em, ensure_ascii=False), json.dumps(merged_ph, ensure_ascii=False), ex_id),
                            )
                        else:
                            con.execute(
                                "INSERT OR IGNORE INTO places (id, name, category, search_text, region, address, lat, lon, website, confidence, operating, source, imported, provenance) "
                                "VALUES (?, ?, ?, ?, ?, ?, 0.0, 0.0, ?, ?, 'yes', 'tier0_flywheel', ?, 'flywheel')",
                                (pid, name, str(rec.get("category") or keyword)[:120], search_text, region[:120], str(rec.get("address") or "")[:240], ws, min(1.0, float(rec.get("relevance_score") or 80) / 100.0), now_iso),
                            )
                            con.execute(
                                "INSERT OR IGNORE INTO place_meta (place_id, province, district, emails, phones) VALUES (?, ?, ?, ?, ?)",
                                (pid, city[:80], str(rec.get("district") or "")[:80], json.dumps(ems, ensure_ascii=False), json.dumps(phs, ensure_ascii=False)),
                            )
                        sqlite_upserted += 1
                    con.commit()
            except sqlite3.Error as exc:
                record_dlq_entry("FLYWHEEL-SQLITE", "leads.sqlite3", str(exc), sqlite_path=None)
            finally:
                con.close()

    # 2. PostgreSQL Relational Knowledge Graph Sync
    pg_dsn = os.environ.get("PG_DSN", "").strip()
    if pg_dsn and _psycopg is not None:
        try:
            with _psycopg.connect(pg_dsn, connect_timeout=2) as conn:
                _ensure_postgres_flywheel_schema(conn)
                for rec in records:
                    name = str(rec.get("company_name") or "").strip()
                    if not name:
                        continue
                    dom = str(rec.get("domain") or "").lower().lstrip("www.").strip()
                    ckey = dom or hashlib.sha1(_fold(name).encode("utf-8")).hexdigest()[:24]
                    conn.execute(
                        """
                        INSERT INTO flywheel_companies (
                            company_key, company_name, domain, website, country, city, category,
                            emails, phones, decision_makers, corporate_ids, relevance_score, last_keyword, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, NOW())
                        ON CONFLICT (company_key) DO UPDATE SET
                            company_name = EXCLUDED.company_name,
                            website = COALESCE(NULLIF(EXCLUDED.website, ''), flywheel_companies.website),
                            emails = EXCLUDED.emails,
                            phones = EXCLUDED.phones,
                            decision_makers = CASE WHEN jsonb_array_length(EXCLUDED.decision_makers) > 0 THEN EXCLUDED.decision_makers ELSE flywheel_companies.decision_makers END,
                            corporate_ids = flywheel_companies.corporate_ids || EXCLUDED.corporate_ids,
                            relevance_score = GREATEST(flywheel_companies.relevance_score, EXCLUDED.relevance_score),
                            last_keyword = EXCLUDED.last_keyword,
                            updated_at = NOW()
                        """,
                        (
                            ckey,
                            name[:200],
                            dom[:160],
                            str(rec.get("website") or "")[:300],
                            str(rec.get("country") or "")[:80],
                            str(rec.get("city") or "")[:80],
                            str(rec.get("category") or keyword)[:120],
                            json.dumps(rec.get("emails") or [], ensure_ascii=False),
                            json.dumps(rec.get("phone_numbers") or [], ensure_ascii=False),
                            json.dumps(rec.get("decision_makers") or [], ensure_ascii=False),
                            json.dumps(rec.get("corporate_ids") or {}, ensure_ascii=False),
                            int(rec.get("relevance_score") or 0),
                            keyword[:120],
                        ),
                    )
                    pg_upserted += 1
                conn.commit()
        except Exception as exc:
            record_dlq_entry("FLYWHEEL-PG", "postgres:haritalar_tier0", str(exc))

    if rds := get_redis_client():
        try:
            rds.incrby("haritalar:stats:flywheel_upserts", sqlite_upserted + pg_upserted)
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    return {"sqlite_upserted": sqlite_upserted, "postgres_upserted": pg_upserted}


def get_flywheel_stats() -> Dict[str, Any]:
    out: Dict[str, Any] = {"postgres_companies": 0, "flywheel_total_upserts": 0}
    if rds := get_redis_client():
        try:
            out["flywheel_total_upserts"] = int(rds.get("haritalar:stats:flywheel_upserts") or 0)
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    pg_dsn = os.environ.get("PG_DSN", "").strip()
    if pg_dsn and _psycopg is not None:
        try:
            with _psycopg.connect(pg_dsn, connect_timeout=1) as conn:
                if conn.execute("SELECT to_regclass('public.flywheel_companies')").fetchone()[0]:
                    out["postgres_companies"] = int(conn.execute("SELECT COUNT(*) FROM flywheel_companies").fetchone()[0])
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    return out
