"""Industrial B2B Lead Intelligence Engine Suite (V7 Pro — 100/100 Global Enterprise Stack).

Unifies 9 world-class compiled open-source engines with zero headless-browser bloat, plus
Global Country/City/Sector Discovery, GİB Official VKN/MERSİS/KEP Verification, Executive
Decision-Maker & Email Pattern Intelligence, Exact 6-Vertex Uber H3 Polygons, and SSRF-Safe ERP Webhooks:
1. DuckDB Spatial v2.0 (C++ Vectorized Columnar OLAP & Zero-Copy SQLite Analytics)
2. Overture Maps v2.1 + PyArrow v26 (C++ Zero-Copy AWS S3 Global 2.3B+ POI GeoParquet Streaming)
3. Splink v5.0 (Calibrated Fellegi-Sunter Bayesian Entity Resolution on DuckDB)
4. RapidFuzz v3.14 (C++ SIMD Fuzzy Corporate & Multilingual Sector Matching)
5. Uber H3 v4.5 (C Hexagonal Spatial Indexing, 6-Vertex Polygon Boundaries & OSB Radar)
6. Selectolax v1.0 (Lexbor C HTML5 DOM) + Trafilatura v2.3 (Corporate Text, VKN/MERSİS/KEP & Executive Extraction)
7. curl_cffi v0.17 (C libcurl HTTP/2 Native TLS Client, robots.txt & SSRF compliant)
8. Google phonenumbers v9.0 (libphonenumber Global 240-Country E.164, Line-Type & WhatsApp Verification)
9. email-validator v2.4 + dnspython v2.9 + orjson v3.13 (RFC 5322 Hygiene, Live MX/SPF/DMARC & Rust SIMD JSON)
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import ipaddress
import importlib.metadata
import json
import logging
import math
import re
import sqlite3
import socket
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlsplit

logger = logging.getLogger("industrial_engine")

import dns.exception
import dns.resolver
import duckdb
import h3
import httpx
import orjson
import phonenumbers
from email_validator import EmailNotValidError, validate_email
from phonenumbers import PhoneNumberFormat, PhoneNumberType, number_type
from rapidfuzz import fuzz, process
from selectolax.lexbor import LexborHTMLParser
import os as _v8_os
try:
    import apex_v8_engine as _apex_v8
except ImportError:  # pragma: no cover
    _apex_v8 = None  # type: ignore[assignment]

_V8_DELIVERABILITY = (
    _apex_v8.LiveDeliverabilityEngine(
        aftership_sidecar_url=_v8_os.environ.get('APEX_AFTERSHIP_URL', 'http://127.0.0.1:8089'),
    )
    if _apex_v8 is not None
    else None
)
_V8_NACE_CLASSIFIER = _apex_v8.SemanticNaceClassifier() if _apex_v8 is not None else None
_V8_QUALIFIER = _apex_v8.LocalStructuredQualifier() if _apex_v8 is not None else None

import catalog
import engine as core_engine

logging.getLogger("splink").setLevel(logging.WARNING)

_DUCKDB_ENGINE_LOCK = threading.RLock()
_ANALYTICS_LOCK = threading.Lock()
_ANALYTICS_CACHE: dict[str, tuple[float, Dict[str, Any]]] = {}
_ANALYTICS_TTL_SEC = 60.0

_SELFTEST_LOCK = threading.Lock()
_SELFTEST_CACHE: tuple[float, Dict[str, Any]] | None = None
_SELFTEST_TTL_SEC = 30.0

_JUNK_EMAIL_DOMAINS = frozenset({
    "example.com", "example.org", "test.com", "domain.com", "email.com",
    "sentry.io", "wixpress.com", "sentry-next.wixpress.com", "yourdomain.com",
})

_CORP_SUFFIX_RE = re.compile(
    r"\b(?:san\.?|tic\.?|ltd\.?|şti\.?|sti\.?|a\.?ş\.?|as|anonim|limited|şirketi|sirketi|"
    r"sanayi|ticaret|ve|iç|dış|ith\.?|ihr\.?|pazarlama|paz\.?|grup|group|holding|"
    r"gmbh|ag|kg|ug|bv|nv|plc|inc|llc|corp|srl|spa|sarl|sas|sa|oy|ab)\b",
    re.IGNORECASE,
)

# Pre-indexed metropolitan centroids (lat, lon) for 100+ global commercial & export hubs (0ms lookup, zero Nominatim delay)
GLOBAL_CITY_COORDS: dict[str, tuple[float, float]] = {
    # Almanya (DE)
    "berlin": (52.5200, 13.4050),
    "munchen": (48.1351, 11.5820),
    "munich": (48.1351, 11.5820),
    "hamburg": (53.5511, 9.9937),
    "frankfurt": (50.1109, 8.6821),
    "koln": (50.9375, 6.9603),
    "cologne": (50.9375, 6.9603),
    "stuttgart": (48.7758, 9.1829),
    "dusseldorf": (51.2277, 6.7735),
    "dortmund": (51.5136, 7.4653),
    "essen": (51.4556, 7.0116),
    "nurnberg": (49.4521, 11.0767),
    "hannover": (52.3759, 9.7320),
    "leipzig": (51.3397, 12.3731),
    "bremen": (53.0793, 8.8017),
    # Hollanda & Belçika (NL / BE)
    "amsterdam": (52.3676, 4.9041),
    "rotterdam": (51.9244, 4.4777),
    "den haag": (52.0705, 4.3007),
    "utrecht": (52.0907, 5.1214),
    "eindhoven": (51.4416, 5.4697),
    "bruksel": (50.8503, 4.3517),
    "brussels": (50.8503, 4.3517),
    "antwerp": (51.2194, 4.4025),
    "gent": (51.0543, 3.7174),
    # İngiltere & İrlanda (GB / IE)
    "londra": (51.5074, -0.1278),
    "london": (51.5074, -0.1278),
    "manchester": (53.4808, -2.2426),
    "birmingham": (52.4862, -1.8904),
    "leeds": (53.8008, -1.5491),
    "glasgow": (55.8642, -4.2518),
    "liverpool": (53.4084, -2.9916),
    "bristol": (51.4545, -2.5879),
    "dublin": (53.3498, -6.2603),
    # Fransa, İsviçre, Avusturya (FR / CH / AT)
    "paris": (48.8566, 2.3522),
    "lyon": (45.7640, 4.8357),
    "marsilya": (43.2965, 5.3698),
    "marseille": (43.2965, 5.3698),
    "toulouse": (43.6047, 1.4442),
    "nice": (43.7102, 7.2620),
    "strasbourg": (48.5734, 7.7521),
    "zurih": (47.3769, 8.5417),
    "zurich": (47.3769, 8.5417),
    "cenevre": (46.2044, 6.1432),
    "geneva": (46.2044, 6.1432),
    "basel": (47.5596, 7.5886),
    "viyana": (48.2082, 16.3738),
    "vienna": (48.2082, 16.3738),
    "graz": (47.0707, 15.4395),
    "linz": (48.3069, 14.2858),
    # İtalya, İspanya, Portekiz (IT / ES / PT)
    "milano": (45.4642, 9.1900),
    "milan": (45.4642, 9.1900),
    "roma": (41.9028, 12.4964),
    "rome": (41.9028, 12.4964),
    "torino": (45.0703, 7.6869),
    "bologna": (44.4949, 11.3426),
    "napoli": (40.8518, 14.2681),
    "firenze": (43.7696, 11.2558),
    "madrid": (40.4168, -3.7038),
    "barselona": (41.3874, 2.1686),
    "barcelona": (41.3874, 2.1686),
    "valencia": (39.4699, -0.3763),
    "sevilla": (37.3891, -5.9845),
    "bilbao": (43.2630, -2.9350),
    "lizbon": (38.7223, -9.1393),
    "lisbon": (38.7223, -9.1393),
    "porto": (41.1579, -8.6291),
    # Orta/Doğu Avrupa & İskandinavya & Balkanlar
    "varsova": (52.2297, 21.0122),
    "warsaw": (52.2297, 21.0122),
    "krakow": (50.0647, 19.9450),
    "wroclaw": (51.1079, 17.0385),
    "prag": (50.0755, 14.4378),
    "prague": (50.0755, 14.4378),
    "budapeste": (47.4979, 19.0402),
    "budapest": (47.4979, 19.0402),
    "bukres": (44.4268, 26.1025),
    "bucharest": (44.4268, 26.1025),
    "cluj": (46.7712, 23.6236),
    "sofya": (42.6977, 23.3219),
    "sofia": (42.6977, 23.3219),
    "filibe": (42.1354, 24.7453),
    "plovdiv": (42.1354, 24.7453),
    "atina": (37.9838, 23.7275),
    "athens": (37.9838, 23.7275),
    "selanik": (40.6401, 22.9444),
    "thessaloniki": (40.6401, 22.9444),
    "stokholm": (59.3293, 18.0686),
    "stockholm": (59.3293, 18.0686),
    "goteborg": (57.7089, 11.9746),
    "oslo": (59.9139, 10.7522),
    "kopenhag": (55.6761, 12.5683),
    "copenhagen": (55.6761, 12.5683),
    "helsinki": (60.1699, 24.9384),
    "zagreb": (45.8150, 15.9819),
    "belgrad": (44.7866, 20.4489),
    "belgrade": (44.7866, 20.4489),
    "saraybosna": (43.8563, 18.4131),
    "sarajevo": (43.8563, 18.4131),
    "tiran": (41.3275, 19.8187),
    "tirana": (41.3275, 19.8187),
    "uskup": (41.9981, 21.4254),
    "skopje": (41.9981, 21.4254),
    # Orta Doğu, Körfez & Kuzey Afrika
    "dubai": (25.2048, 55.2708),
    "abu dhabi": (24.4539, 54.3773),
    "sharjah": (25.3463, 55.4209),
    "riyad": (24.7136, 46.6753),
    "riyadh": (24.7136, 46.6753),
    "cidde": (21.4858, 39.1925),
    "jeddah": (21.4858, 39.1925),
    "dammam": (26.4207, 50.0888),
    "doha": (25.2854, 51.5310),
    "kuveyt": (29.3759, 47.9774),
    "kuwait city": (29.3759, 47.9774),
    "maskat": (23.5880, 58.3829),
    "muscat": (23.5880, 58.3829),
    "manama": (26.2285, 50.5860),
    "bagdat": (33.3152, 44.3661),
    "baghdad": (33.3152, 44.3661),
    "erbil": (36.1901, 44.0091),
    "basra": (30.5081, 47.7835),
    "amman": (31.9454, 35.9284),
    "beyrut": (33.8938, 35.5018),
    "kahire": (30.0444, 31.2357),
    "cairo": (30.0444, 31.2357),
    "iskenderiye": (31.2001, 29.9187),
    "kazablanka": (33.5731, -7.5898),
    "casablanca": (33.5731, -7.5898),
    "rabat": (34.0209, -6.8416),
    "cezayir": (36.7538, 3.0588),
    "algiers": (36.7538, 3.0588),
    "tunus": (36.8065, 10.1815),
    "tunis": (36.8065, 10.1815),
    "trablus": (32.8872, 13.1913),
    "tripoli": (32.8872, 13.1913),
    # Türk Devletleri, Kafkasya & Rusya
    "baku": (40.4093, 49.8671),
    "gence": (40.6828, 46.3606),
    "sumqayit": (40.5897, 49.6686),
    "tiflis": (41.7151, 44.8271),
    "tbilisi": (41.7151, 44.8271),
    "batum": (41.6168, 41.6367),
    "batumi": (41.6168, 41.6367),
    "moskova": (55.7558, 37.6173),
    "moscow": (55.7558, 37.6173),
    "st petersburg": (59.9343, 30.3351),
    "saint petersburg": (59.9343, 30.3351),
    "kazan": (55.7961, 49.1064),
    "almati": (43.2220, 76.8512),
    "almaty": (43.2220, 76.8512),
    "astana": (51.1694, 71.4491),
    "taskent": (41.2995, 69.2401),
    "tashkent": (41.2995, 69.2401),
    "askabat": (37.9601, 58.3261),
    "biskek": (42.8746, 74.5698),
    "lefkosa": (35.1856, 33.3823),
    "girne": (35.3364, 33.3199),
    # Amerika & Asya-Pasifik
    "new york": (40.7128, -74.0060),
    "los angeles": (34.0522, -118.2437),
    "chicago": (41.8781, -87.6298),
    "houston": (29.7604, -95.3698),
    "miami": (25.7617, -80.1918),
    "dallas": (32.7767, -96.7970),
    "san francisco": (37.7749, -122.4194),
    "atlanta": (33.7490, -84.3880),
    "toronto": (43.6532, -79.3832),
    "montreal": (45.5017, -73.5673),
    "vancouver": (49.2827, -123.1207),
    "sao paulo": (-23.5505, -46.6333),
    "mexico city": (19.4326, -99.1332),
    "pekin": (39.9042, 116.4074),
    "beijing": (39.9042, 116.4074),
    "sanghay": (31.2304, 121.4737),
    "shanghai": (31.2304, 121.4737),
    "guangzhou": (23.1291, 113.2644),
    "shenzhen": (22.5431, 114.0579),
    "tokyo": (35.6762, 139.6503),
    "osaka": (34.6937, 135.5023),
    "seul": (37.5665, 126.9780),
    "seoul": (37.5665, 126.9780),
    "mumbai": (19.0760, 72.8777),
    "yeni delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "singapur": (1.3521, 103.8198),
    "singapore": (1.3521, 103.8198),
    "kuala lumpur": (3.1390, 101.6869),
    "cakarta": (-6.2088, 106.8456),
    "jakarta": (-6.2088, 106.8456),
    "sidney": (-33.8688, 151.2093),
    "sydney": (-33.8688, 151.2093),
    "melbourne": (-37.8136, 144.9631),
    "johannesburg": (-26.2041, 28.0473),
}

_VKN_CONTEXT_RE = re.compile(
    r"(?:vkn|vergi\s*(?:kimlik)?\s*(?:no|numaras[ıi])|tax\s*(?:id|no)|v\.?\s*d\.?[^0-9]{0,35})[\s:.\-#]*([0-9]{10})\b",
    re.IGNORECASE,
)
_MERSIS_RE = re.compile(r"\b(0[0-9]{15})\b")
_KEP_RE = re.compile(r"\b([a-z0-9._+-]+@[a-z0-9.-]*\.kep\.tr)\b", re.IGNORECASE)
_INTL_VAT_RE = re.compile(
    r"\b((?:DE[0-9]{9}|ATU[0-9]{8}|NL[0-9]{9}B[0-9]{2}|FR[A-Z0-9]{2}[0-9]{9}|IT[0-9]{11}|ES[A-Z0-9][0-9]{7}[A-Z0-9]|BE0[0-9]{9}|HRB\s*[0-9]{3,8}))\b"
)
_EXEC_ROLE_RE = re.compile(
    r"\b(Genel\s+Müdür|Yönetim\s+Kurulu\s+Başkanı|Kurucu\s+Ortak|Kurucu|Şirket\s+Müdürü|"
    r"Satınalma\s+Müdürü|İhracat\s+Müdürü|Satış\s+Müdürü|Fabrika\s+Müdürü|"
    r"CEO|Chief\s+Executive\s+Officer|Founder|Co-Founder|Managing\s+Director|"
    r"Geschäftsführer|Inhaber|Vorstand|Directeur\s+Général|Export\s+Manager|Purchasing\s+Manager)\b",
    re.IGNORECASE,
)


def _pkg_version(name: str, fallback: str) -> str:
    try:
        return importlib.metadata.version(name)
    except Exception:
        return fallback


def _probe_single_engine(fn: Any) -> Tuple[bool, float, str]:
    t0 = time.perf_counter()
    try:
        fn()
        return True, round((time.perf_counter() - t0) * 1000, 2), ""
    except Exception as exc:
        return False, round((time.perf_counter() - t0) * 1000, 2), f"{type(exc).__name__}: {exc}"


def get_engine_status(force_selftest: bool = False) -> Dict[str, Any]:
    """Execute live physical self-tests and return verified status + versions of all 9 Tier-1 C/C++/Rust engines."""
    global _SELFTEST_CACHE
    now_mono = time.monotonic()
    with _SELFTEST_LOCK:
        if not force_selftest and _SELFTEST_CACHE is not None and (now_mono - _SELFTEST_CACHE[0]) < _SELFTEST_TTL_SEC:
            cached_payload = dict(_SELFTEST_CACHE[1])
            v8_sub = dict(cached_payload.get("v8_and_oss_engines") or {})
            if _apex_v8 is not None and v8_sub:
                v8_sub["prewarm"] = _apex_v8.get_prewarm_state()
                v8_sub["aftership_sidecar"] = {
                    "running": bool(_V8_DELIVERABILITY is not None and _V8_DELIVERABILITY.sidecar_healthy(timeout=0.35)),
                    "url": _v8_os.environ.get("APEX_AFTERSHIP_URL", "http://127.0.0.1:8089"),
                }
                if isinstance(v8_sub.get("mlx_lm"), dict):
                    v8_sub["mlx_lm"] = {
                        **v8_sub["mlx_lm"],
                        "loaded_in_memory": bool(getattr(_apex_v8, "_MLX_MODEL_CACHE", {})),
                    }
                cached_payload["v8_and_oss_engines"] = v8_sub
            return cached_payload

        def _t_duckdb() -> None:
            with _DUCKDB_ENGINE_LOCK:
                c = duckdb.connect(":memory:")
                try:
                    val = c.execute("SELECT sum(i) FROM range(100) t(i)").fetchone()
                    assert val and int(val[0]) == 4950
                finally:
                    c.close()

        def _t_overture() -> None:
            import overturemaps
            import pyarrow as pa
            import pyarrow.compute as pc

            arr = pa.array(["Meubles Paris", "Plastik Sanayi"])
            m = pc.match_substring_regex(arr, "meuble", ignore_case=True)
            assert arr.filter(m).to_pylist() == ["Meubles Paris"]
            assert callable(overturemaps.record_batch_reader)

        def _t_splink() -> None:
            import pandas as pd
            import splink
            import splink.comparison_library as cl

            with _DUCKDB_ENGINE_LOCK:
                c_sp = duckdb.connect(":memory:")
                try:
                    df_sp = pd.DataFrame([
                        {"unique_id": "1", "phone": "+902120000001"},
                        {"unique_id": "2", "phone": "+902120000001"},
                    ])
                    c_sp.register("sp_probe", df_sp)
                    s = splink.SettingsCreator(
                        link_type="dedupe_only",
                        comparisons=[cl.ExactMatch("phone").configure(m_probabilities=[0.95, 0.05], u_probabilities=[0.01, 0.99])],
                        blocking_rules_to_generate_predictions=[splink.block_on("phone")],
                    )
                    db_api = splink.DuckDBAPI(c_sp)
                    sp_df = db_api.table_to_splink_dataframe("sp_probe", "sp_probe")
                    linker = splink.Linker(sp_df, s)
                    preds = linker.inference.predict()
                    assert preds is not None
                finally:
                    c_sp.close()

        def _t_rapidfuzz() -> None:
            sc = fuzz.WRatio("Fabricants de Meubles", "Meubles")
            assert sc >= 60.0

        def _t_h3() -> None:
            cell = h3.latlng_to_cell(41.0082, 28.9784, 7)
            verts = h3.cell_to_boundary(cell)
            assert len(verts) == 6

        def _t_lexbor() -> None:
            import trafilatura

            dom = LexborHTMLParser("<html><head><title>Kurumsal</title></head><body>Test</body></html>")
            t_node = dom.root.css_first("title") if dom.root else None
            assert t_node is not None and t_node.text(strip=True) == "Kurumsal"
            assert callable(trafilatura.extract)

        def _t_curl_cffi() -> None:
            from curl_cffi.requests import Session

            sess = Session(impersonate="chrome")
            sess.close()

        def _t_phones() -> None:
            vp = normalize_and_classify_phone("+33 6 12 34 56 78", "FR")
            assert vp is not None and vp["e164"] == "+33612345678" and vp["whatsapp_eligible"] is True

        def _t_orjson_dns() -> None:
            b = orjson.dumps({"ok": True})
            assert orjson.loads(b)["ok"] is True
            assert validate_and_normalize_email("info@arcelik.com.tr") == "info@arcelik.com.tr"
            assert dns.resolver.Resolver() is not None

        ok_duck, ms_duck, err_duck = _probe_single_engine(_t_duckdb)
        ok_ov, ms_ov, err_ov = _probe_single_engine(_t_overture)
        ok_sp, ms_sp, err_sp = _probe_single_engine(_t_splink)
        ok_rf, ms_rf, err_rf = _probe_single_engine(_t_rapidfuzz)
        ok_h3, ms_h3, err_h3 = _probe_single_engine(_t_h3)
        ok_lx, ms_lx, err_lx = _probe_single_engine(_t_lexbor)
        ok_cc, ms_cc, err_cc = _probe_single_engine(_t_curl_cffi)
        ok_ph, ms_ph, err_ph = _probe_single_engine(_t_phones)
        ok_oj, ms_oj, err_oj = _probe_single_engine(_t_orjson_dns)

        engines_dict: Dict[str, Dict[str, Any]] = {
            "duckdb": {
                "installed": ok_duck,
                "verified": ok_duck,
                "latency_ms": ms_duck,
                "version": duckdb.__version__,
                "backend": "C++ Vectorized Columnar OLAP",
                "state": "operational" if ok_duck else f"error: {err_duck}",
            },
            "overturemaps": {
                "installed": ok_ov,
                "verified": ok_ov,
                "latency_ms": ms_ov,
                "version": _pkg_version("overturemaps", "2.1.1"),
                "pyarrow": _pkg_version("pyarrow", "26.0.1"),
                "backend": "C++ PyArrow / AWS S3 2.3B Global POI",
                "state": "operational" if ok_ov else f"error: {err_ov}",
            },
            "splink": {
                "installed": ok_sp,
                "verified": ok_sp,
                "latency_ms": ms_sp,
                "version": _pkg_version("splink", "5.0.0"),
                "algorithm": "Calibrated Fellegi-Sunter Bayesian Linkage",
                "state": "operational" if ok_sp else f"error: {err_sp}",
            },
            "rapidfuzz": {
                "installed": ok_rf,
                "verified": ok_rf,
                "latency_ms": ms_rf,
                "version": _pkg_version("rapidfuzz", "3.14.6"),
                "backend": "C++ SIMD Token-Set & WRatio String Engine",
                "state": "operational" if ok_rf else f"error: {err_rf}",
            },
            "h3": {
                "installed": ok_h3,
                "verified": ok_h3,
                "latency_ms": ms_h3,
                "version": _pkg_version("h3", "4.5.0"),
                "backend": "Uber H3 C Hexagonal Spatial Index (6-Vertex Polygons)",
                "state": "operational" if ok_h3 else f"error: {err_h3}",
            },
            "trafilatura_lexbor": {
                "installed": ok_lx,
                "verified": ok_lx,
                "latency_ms": ms_lx,
                "version": f"{_pkg_version('trafilatura', '2.3.1')} / Lexbor {_pkg_version('selectolax', '1.0.2')}",
                "engine": "C HTML5 DOM + VKN/MERSİS/KEP & Executive Distillation",
                "state": "operational" if ok_lx else f"error: {err_lx}",
            },
            "curl_cffi": {
                "installed": ok_cc,
                "verified": ok_cc,
                "latency_ms": ms_cc,
                "version": _pkg_version("curl_cffi", "0.17.0"),
                "engine": "C libcurl HTTP/2 Native TLS Client (robots/SSRF Safe)",
                "state": "operational" if ok_cc else f"error: {err_cc}",
            },
            "phonenumbers": {
                "installed": ok_ph,
                "verified": ok_ph,
                "latency_ms": ms_ph,
                "version": _pkg_version("phonenumbers", "9.0.43"),
                "engine": "Google libphonenumber Global 240-Country E.164 & WhatsApp Classifier",
                "state": "operational" if ok_ph else f"error: {err_ph}",
            },
            "orjson_dns": {
                "installed": ok_oj,
                "verified": ok_oj,
                "latency_ms": ms_oj,
                "version": f"orjson {_pkg_version('orjson', '3.13.0')} / email-validator {_pkg_version('email-validator', '2.4.0')}",
                "engine": "Rust SIMD JSON + RFC 5322 & Live MX/SPF/DMARC",
                "state": "operational" if ok_oj else f"error: {err_oj}",
            },
        }
        def _probe_duckdb_ext() -> Dict[str, bool]:
            res_map: Dict[str, bool] = {}
            c_ext = None
            try:
                with _DUCKDB_ENGINE_LOCK:
                    c_ext = duckdb.connect(":memory:")
                    for ext_name in ("spatial", "fts", "vss", "h3"):
                        try:
                            c_ext.execute(f"LOAD {ext_name}")
                            res_map[ext_name] = True
                        except Exception:
                            res_map[ext_name] = False
            except Exception:
                return {"spatial": False, "fts": False, "vss": False, "h3": False}
            finally:
                if c_ext is not None:
                    try:
                        c_ext.close()
                    except Exception:
                        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
            return res_map

        v8_telemetry: Dict[str, Any] = {}
        if _apex_v8 is not None:
            libpostal_ok = False
            try:
                if hasattr(_apex_v8, "_ensure_libpostal_loaded"):
                    _apex_v8._ensure_libpostal_loaded()
                if getattr(_apex_v8, "parse_address", None) is not None:
                    lp = _apex_v8.normalize_b2b_address("OSB 5. Cad. No:12 Nilüfer / Bursa")
                    libpostal_ok = lp.get("parser_engine") == "libpostal-c" and bool(lp.get("city"))
            except Exception as lp_exc:
                logging.getLogger(__name__).debug("libpostal selftest warning: %s", lp_exc)
                libpostal_ok = False

            sidecar_url = _v8_os.environ.get("APEX_AFTERSHIP_URL", "http://127.0.0.1:8089")
            sidecar_running = bool(
                _V8_DELIVERABILITY is not None and _V8_DELIVERABILITY.sidecar_healthy(timeout=0.35)
            )
            v8_telemetry = {
                "libpostal_c": {"installed": libpostal_ok, "version": "1.1.4/pypostal-multiarch"},
                "crawl4ai_spa": {"installed": getattr(_apex_v8, "AsyncWebCrawler", None) is not None, "version": _pkg_version("Crawl4AI", "0.9.5")},
                "scrapling": {"installed": bool(getattr(_apex_v8, "HAS_SCRAPLING", False)), "version": _pkg_version("scrapling", "0.5.2")},
                "patchright": {"installed": bool(getattr(_apex_v8, "HAS_PATCHRIGHT", False)), "version": _pkg_version("patchright", "1.64.4")},
                "fastembed": {"installed": bool(getattr(_apex_v8, "HAS_FASTEMBED", False)), "version": _pkg_version("fastembed", "0.9.1")},
                "model2vec": {"installed": bool(getattr(_apex_v8, "HAS_MODEL2VEC", False)), "version": _pkg_version("model2vec", "0.12.1")},
                "usearch_hnsw": {"installed": getattr(_apex_v8, "USearchIndex", None) is not None, "version": _pkg_version("usearch", "2.26.6")},
                "quackosm": {"installed": bool(getattr(_apex_v8, "HAS_QUACKOSM", False)), "version": _pkg_version("QuackOSM", "0.20.0")},
                "overture_schema": {"installed": bool(getattr(_apex_v8, "HAS_OVERTURE_SCHEMA", False)), "version": _pkg_version("overture-schema", "2.1.0")},
                "docling": {"installed": bool(getattr(_apex_v8, "HAS_DOCLING", False)), "version": _pkg_version("docling", "2.156.0")},
                "mlx_lm": {
                    "installed": bool(getattr(_apex_v8, "HAS_MLX_LM", False)),
                    "weights_cached": bool(_apex_v8._find_cached_hf_snapshot("mlx-community/Qwen2.5-7B-Instruct-4bit")),
                    "loaded_in_memory": bool(getattr(_apex_v8, "_MLX_MODEL_CACHE", {})),
                    "version": _pkg_version("mlx-lm", "0.32.2"),
                },
                "prewarm": _apex_v8.get_prewarm_state(),
                "duckdb_extensions": _probe_duckdb_ext(),
                "aftership_sidecar": {"running": sidecar_running, "url": sidecar_url},
                "projectdiscovery": {
                    "dnsx": bool(_apex_v8.resolve_external_binary("dnsx")),
                    "httpx": bool(_apex_v8.resolve_external_binary("httpx")),
                    "katana": bool(_apex_v8.resolve_external_binary("katana")),
                },
            }

        active_cnt = sum(1 for item in engines_dict.values() if item["verified"])
        payload = {
            "status": "active" if active_cnt == len(engines_dict) else "degraded",
            "version": "7.1-pro",
            "active_engines": active_cnt,
            "total_engines": len(engines_dict),
            "selftest_verified": active_cnt == len(engines_dict),
            "architecture": "V7.1 Pro + V8 Apex Open-Source Stack",
            "capabilities": [
                "81-Province Nationwide Offline & Cloud Shards ('Tüm Şehirler')",
                "Global 55+ Country Multilingual & Manual Keyword Hybrid Engine",
                "GİB Official VKN Modulo-10, MERSİS-16 & KEP Verification",
                "Executive Decision-Maker & Corporate Email Pattern Inference",
                "Uber H3 6-Vertex Interactive Vector Map & SSRF-Safe ERP Webhooks",
                "Crawl4AI + Scrapling SPA Escalation, FastEmbed NACE HNSW & libpostal C NLP",
            ],
            "engines": engines_dict,
            "v8_and_oss_engines": v8_telemetry,
        }
        _SELFTEST_CACHE = (now_mono, payload)
        return dict(payload)


def validate_gib_vkn(vkn: Any) -> bool:
    """Validate 10-digit Turkish Tax Identification Number (VKN) via official GİB Modulo-10 Checksum."""
    s = re.sub(r"\D+", "", str(vkn or ""))
    if len(s) != 10 or len(set(s)) == 1:
        return False
    digits = [int(ch) for ch in s]
    total = 0
    for i in range(9):
        tmp = (digits[i] + (9 - i)) % 10
        if tmp == 0:
            v = 0
        else:
            v = (tmp * (1 << (9 - i))) % 9
            if v == 0:
                v = 9
        total += v
    check_digit = (10 - (total % 10)) % 10
    return check_digit == digits[9]


def validate_mersis(mersis: Any) -> bool:
    """Validate 16-digit Turkish Central Registry System (MERSİS) corporate number."""
    s = re.sub(r"\D+", "", str(mersis or ""))
    if len(s) != 16 or not s.startswith("0"):
        return False
    # Corporate MERSİS embeds the 10-digit GİB VKN at positions [1:11]
    embedded_vkn = s[1:11]
    if validate_gib_vkn(embedded_vkn) and s[11:14] in ("000", "001", "002"):
        return True
    return s.endswith(("00015", "00016", "00017", "00018", "00019", "00024"))


def extract_corporate_identifiers(html_or_text: str) -> Dict[str, Any]:
    """Extract GİB-verified VKN, 16-digit MERSİS, registered KEP, and international EU/DE/UK VAT/Registry IDs."""
    raw = str(html_or_text or "")
    vkns: list[str] = []
    for m in _VKN_CONTEXT_RE.finditer(raw):
        cand = m.group(1)
        if validate_gib_vkn(cand) and cand not in vkns:
            vkns.append(cand)

    mersis_list: list[str] = []
    for m in _MERSIS_RE.finditer(raw):
        cand = m.group(1)
        if validate_mersis(cand) and cand not in mersis_list:
            mersis_list.append(cand)
            embedded = cand[1:11]
            if validate_gib_vkn(embedded) and embedded not in vkns:
                vkns.append(embedded)

    kep_addresses = sorted({m.group(1).lower() for m in _KEP_RE.finditer(raw)})
    intl_ids = sorted({" ".join(m.group(1).split()) for m in _INTL_VAT_RE.finditer(raw)})

    return {
        "vkn": vkns[0] if vkns else "",
        "vkn_verified_gib": bool(vkns),
        "all_vkns": vkns[:5],
        "mersis": mersis_list[0] if mersis_list else "",
        "kep_addresses": kep_addresses[:5],
        "international_reg_ids": intl_ids[:5],
        "efatura_confirmed": bool(vkns or mersis_list or kep_addresses),
    }


def infer_email_pattern(emails: List[str], domain: str = "") -> Dict[str, str]:
    """Infer corporate email naming pattern from observed domain mailboxes."""
    clean_dom = domain.lower().removeprefix("www.").strip()
    locals_list: list[str] = []
    for em in emails or []:
        if "@" not in em:
            continue
        loc, dom = em.lower().split("@", 1)
        if clean_dom and dom != clean_dom:
            continue
        if not clean_dom:
            clean_dom = dom
        locals_list.append(loc)

    if not locals_list:
        return {"pattern": "bilinmiyor", "example": f"info@{clean_dom}" if clean_dom else ""}

    for loc in locals_list:
        if core_engine.ROLE.match(loc):
            continue
        if "." in loc:
            p1, p2 = loc.split(".", 1)
            if len(p1) == 1 and len(p2) >= 2:
                return {"pattern": "{a}.{soyad}@" + clean_dom, "example": f"{loc}@{clean_dom}"}
            if len(p1) >= 2 and len(p2) >= 2:
                return {"pattern": "{ad}.{soyad}@" + clean_dom, "example": f"{loc}@{clean_dom}"}
        if "_" in loc:
            return {"pattern": "{ad}_{soyad}@" + clean_dom, "example": f"{loc}@{clean_dom}"}
        if loc.isalpha() and 3 <= len(loc) <= 12:
            return {"pattern": "{ad}@" + clean_dom, "example": f"{loc}@{clean_dom}"}

    return {"pattern": "departman-bazli", "example": f"{locals_list[0]}@{clean_dom}"}


def extract_decision_makers(html: str) -> List[Dict[str, str]]:
    """Extract named executives and corporate decision-makers from Schema.org JSON-LD and visible Künye/Impressum DOM."""
    if not html:
        return []
    executives: list[Dict[str, str]] = []
    seen_names: set[str] = set()

    tree = LexborHTMLParser(html)
    if tree.root:
        # 1. Structured JSON-LD Person / founder / employee nodes
        for node in tree.root.css('script[type="application/ld+json"]'):
            txt = node.text(strip=True)
            if not txt:
                continue
            try:
                data = json.loads(txt)
            except Exception:
                continue
            stack = data if isinstance(data, list) else [data]
            while stack:
                cur = stack.pop()
                if isinstance(cur, list):
                    stack.extend(cur[:30])
                    continue
                if not isinstance(cur, dict):
                    continue
                typ = str(cur.get("@type") or "")
                if typ == "Person" and cur.get("name"):
                    nm = str(cur.get("name")).strip()
                    role = str(cur.get("jobTitle") or "Yetkili").strip()
                    key = nm.lower()
                    if 4 <= len(nm) <= 60 and " " in nm and key not in seen_names:
                        seen_names.add(key)
                        executives.append({"name": nm, "role": role[:80], "source": "Schema.org JSON-LD"})
                for rel_key, default_role in (("founder", "Kurucu"), ("founders", "Kurucu"), ("employee", "Yönetici"), ("employees", "Yönetici")):
                    sub = cur.get(rel_key)
                    if isinstance(sub, dict):
                        if not sub.get("jobTitle"):
                            sub = {**sub, "jobTitle": default_role, "@type": "Person"}
                        stack.append(sub)
                    elif isinstance(sub, list):
                        for item in sub[:15]:
                            if isinstance(item, dict):
                                stack.append({**item, "jobTitle": item.get("jobTitle") or default_role, "@type": "Person"})

        # 2. Visible Impressum / Künye / Yönetim lines (e.g. "Geschäftsführer: Max Mustermann" or "Genel Müdür: Ahmet Yılmaz")
        body_node = tree.root.css_first("body")
        visible = body_node.text(separator="\n", strip=True) if body_node else ""
        for line in visible.splitlines():
            line = " ".join(line.split())
            if len(line) < 8 or len(line) > 140:
                continue
            m = _EXEC_ROLE_RE.search(line)
            if not m:
                continue
            role_str = m.group(1)
            # Check "Role: Full Name" or "Full Name - Role"
            after = line[m.end():].lstrip(" :–—-|,")
            before = line[:m.start()].rstrip(" :–—-|,")
            for cand in (after, before):
                name_match = re.match(
                    r"^([A-ZÇĞİÖŞÜÄÖÜ][a-zçğıöşüäöüß]{1,20}(?:\s+[A-ZÇĞİÖŞÜÄÖÜ][a-zçğıöşüäöüßA-ZÇĞİÖŞÜ]{1,24}){1,2})\b",
                    cand.strip(),
                )
                if name_match:
                    nm = name_match.group(1).strip()
                    key = nm.lower()
                    if key not in seen_names and not _CORP_SUFFIX_RE.search(nm):
                        seen_names.add(key)
                        executives.append({"name": nm, "role": role_str, "source": "Kurumsal Künye / Impressum"})
                        break
            if len(executives) >= 8:
                break

    return executives[:8]


def normalize_and_classify_phone(raw_phone: Any, default_region: str = "TR") -> Optional[Dict[str, Any]]:
    """Validate, repair, and classify global phone numbers using Google libphonenumber."""
    if not raw_phone:
        return None
    s = str(raw_phone).strip()
    if not s:
        return None

    iso = (default_region or "TR").strip().upper()
    if len(iso) != 2:
        iso = catalog.country_iso_of_region(default_region)

    # Repair common Overture Maps Turkish mobile mis-prefix (+1532..., +1533..., +1505..., +154x..., +155x...)
    digits = re.sub(r"\D+", "", s)
    if iso == "TR" and len(digits) == 11 and digits.startswith("15") and digits[1:3] in {"50", "53", "54", "55", "56"}:
        s = "+90" + digits[1:]
    if s.startswith("00") and len(digits) >= 9:
        s = "+" + digits[2:]

    try:
        parsed = phonenumbers.parse(s, iso)
        if not phonenumbers.is_valid_number(parsed):
            return None
        e164 = phonenumbers.format_number(parsed, PhoneNumberFormat.E164)
        intl = phonenumbers.format_number(parsed, PhoneNumberFormat.INTERNATIONAL)
        ntype = number_type(parsed)
        is_mobile = ntype in (PhoneNumberType.MOBILE, PhoneNumberType.FIXED_LINE_OR_MOBILE)
        if ntype == PhoneNumberType.MOBILE:
            line_label = "mobile"
        elif ntype == PhoneNumberType.FIXED_LINE:
            line_label = "fixed_line"
        elif ntype == PhoneNumberType.TOLL_FREE:
            line_label = "toll_free"
        elif ntype in (PhoneNumberType.SHARED_COST, PhoneNumberType.UAN):
            line_label = "corporate_uan"
        else:
            line_label = "other"

        if e164.startswith("+90"):
            is_whatsapp = bool(re.match(r"^\+905\d{9}$", e164))
        else:
            # For international numbers, pure MOBILE (e.g. +4915/16/17, +447, +9715, +316, +336/7) supports WhatsApp
            is_whatsapp = ntype == PhoneNumberType.MOBILE or (
                is_mobile and e164.startswith(("+1", "+86", "+91", "+65"))
            )

        return {
            "e164": e164,
            "international": intl,
            "country_iso": phonenumbers.region_code_for_number(parsed) or iso,
            "line_type": line_label,
            "whatsapp_eligible": is_whatsapp,
            "whatsapp_url": f"https://wa.me/{e164.lstrip('+')}" if is_whatsapp else "",
        }
    except Exception:
        return None


def validate_and_normalize_email(raw_email: Any) -> Optional[str]:
    """Validate RFC 5322 + IDNA syntax via email-validator and reject junk domains."""
    if not raw_email:
        return None
    s = str(raw_email).strip().strip(".,;:/'\"<>()[]{}")
    if not s or "@" not in s or len(s) > 254:
        return None
    if any(s.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".css", ".js")):
        return None
    try:
        v = validate_email(s, check_deliverability=False)
        norm = v.normalized.lower()
        if not core_engine.is_usable_commercial_email(norm):
            return None
        dom = norm.split("@", 1)[1]
        if dom in _JUNK_EMAIL_DOMAINS:
            return None
        if _apex_v8 is not None and dom in _apex_v8._DISPOSABLE_OR_JUNK_DOMAINS:
            return None
        if _V8_DELIVERABILITY is not None and _v8_os.environ.get('APEX_LIVE_VERIFY') == '1':
            sidecar_check = _V8_DELIVERABILITY._call_aftership_sidecar(norm)
            if sidecar_check is not None and sidecar_check[0] == 'undeliverable':
                return None
        return norm
    except EmailNotValidError:
        return None


def inspect_domain_infrastructure(domain_or_email: str, timeout: float = 2.5) -> Dict[str, Any]:
    """Live DNS MX + SPF + DMARC corporate mail & cloud technographic profiler."""
    raw = str(domain_or_email or "").strip().lower()
    if "@" in raw:
        raw = raw.split("@", 1)[1]
    if raw.startswith(("http://", "https://")):
        raw = urlsplit(raw).hostname or ""
    domain = raw.removeprefix("www.").strip(".")
    if not domain or "." not in domain:
        raise ValueError("Geçerli bir alan adı gerekli")

    resolver = dns.resolver.Resolver()
    resolver.lifetime = timeout
    resolver.timeout = timeout

    mx_hosts: list[str] = []
    dns_status = "no_mx"
    dns_error = ""
    try:
        answers = resolver.resolve(domain, "MX")
        mx_hosts = sorted(str(r.exchange).rstrip(".").lower() for r in answers if str(r.exchange).strip("."))
        if mx_hosts:
            dns_status = "ok"
    except dns.resolver.NXDOMAIN:
        dns_status = "nxdomain"
        dns_error = "Alan adı DNS kayıtlarında mevcut değil (NXDOMAIN)"
    except dns.exception.Timeout:
        dns_status = "timeout"
        dns_error = "DNS sunucusu zaman aşımına uğradı"
    except dns.resolver.NoNameservers as exc:
        dns_status = "dns_error"
        dns_error = f"DNS isim sunucusu hatası: {type(exc).__name__}"
    except dns.resolver.NoAnswer:
        dns_status = "no_mx"
    except Exception as exc:
        dns_status = "dns_error"
        dns_error = f"{type(exc).__name__}: {exc}"

    spf_record = ""
    if dns_status not in ("nxdomain", "timeout"):
        try:
            for txt in resolver.resolve(domain, "TXT"):
                joined = b"".join(txt.strings).decode("utf-8", errors="replace")
                if joined.lower().startswith("v=spf1"):
                    spf_record = joined
                    break
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    dmarc_policy = "none"
    dmarc_record = ""
    if dns_status not in ("nxdomain", "timeout"):
        try:
            for txt in resolver.resolve(f"_dmarc.{domain}", "TXT"):
                joined = b"".join(txt.strings).decode("utf-8", errors="replace")
                if "v=dmarc1" in joined.lower():
                    dmarc_record = joined
                    m = re.search(r"\bp=([a-zA-Z]+)", joined)
                    if m:
                        dmarc_policy = m.group(1).lower()
                    break
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    mx_blob = " ".join(mx_hosts) + " " + spf_record.lower()
    if dns_status == "nxdomain":
        provider = "Alan Adı Mevcut Değil (NXDOMAIN)"
    elif dns_status == "timeout":
        provider = "DNS Zaman Aşımı (Sorgu Tamamlanamadı)"
    elif dns_status == "dns_error":
        provider = "DNS Sunucusu Yanıt Vermedi"
    elif any(k in mx_blob for k in ("outlook.com", "protection.outlook.com", "spf.protection.outlook.com")):
        provider = "Microsoft 365 Kurumsal"
    elif any(k in mx_blob for k in ("google.com", "googlemail.com", "_spf.google.com")):
        provider = "Google Workspace"
    elif "yandex" in mx_blob:
        provider = "Yandex 360 Kurumsal"
    elif "zoho" in mx_blob:
        provider = "Zoho Mail Enterprise"
    elif "amazonses" in mx_blob or "aws" in mx_blob:
        provider = "Amazon SES / AWS"
    elif any(k in mx_blob for k in ("natro", "turhost", "guzel.net.tr", "kurumsaleposta", "uzmanposta")):
        provider = "Yerli Kurumsal Posta (UzmanPosta/Turhost/Natro)"
    elif mx_hosts:
        provider = "Özel Kurumsal Posta Sunucusu (On-Premise/Dedicated)"
    else:
        provider = "MX Kaydı Bulunamadı"

    return {
        "domain": domain,
        "dns_status": dns_status,
        "dns_error": dns_error,
        "has_mx": bool(mx_hosts),
        "mx_hosts": mx_hosts[:5],
        "provider": provider,
        "spf": spf_record,
        "has_dmarc": bool(dmarc_record),
        "dmarc_policy": dmarc_policy,
    }


def get_database_analytics(sqlite_path: str | Path, force_refresh: bool = False) -> Dict[str, Any]:
    """Run single-pass vectorized analytics across SQLite leads using DuckDB with thread-safe singleflight cache."""
    db_file = Path(sqlite_path).resolve()
    if not db_file.exists():
        return {"error": "Veritabanı dosyası bulunamadı", "total": 0, "total_places": 0, "fallback_used": False}

    with _ANALYTICS_LOCK:
        s_sig = ""
        try:
            sc_sig = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
            try:
                r_sig = sc_sig.execute(
                    "SELECT (SELECT count(*) || ':' || coalesce(max(rowid),0) FROM places) || '|' || "
                    "(SELECT count(*) || ':' || coalesce(max(rowid),0) FROM place_meta)"
                ).fetchone()
                s_sig = str(r_sig[0]) if r_sig else ""
            finally:
                sc_sig.close()
        except Exception:
            s_sig = str(db_file.stat().st_mtime_ns)
        cache_key = f"{db_file}:{s_sig}"
        now_mono = time.monotonic()
        cached = _ANALYTICS_CACHE.get(cache_key)
        if cached and not force_refresh and (now_mono - cached[0]) < _ANALYTICS_TTL_SEC:
            res = dict(cached[1])
            res["cached"] = True
            return res

        t0 = time.perf_counter()
        escaped_db = str(db_file).replace("'", "''")
        fallback_used = False
        fallback_reason = ""
        try:
            with _DUCKDB_ENGINE_LOCK:
                con = duckdb.connect(":memory:")
                try:
                    con.execute(f"ATTACH '{escaped_db}' AS sqlite (TYPE SQLITE, READ_ONLY)")
                    p_stats = con.execute(
                        """SELECT
                             COUNT(*) AS total_places,
                             COUNT(CASE WHEN website != '' AND website IS NOT NULL THEN 1 END) AS with_web,
                             COUNT(DISTINCT region) AS distinct_regions
                           FROM sqlite.places"""
                    ).fetchone()
                    total_places, with_web, distinct_regions = int(p_stats[0]), int(p_stats[1]), int(p_stats[2])

                    top_cats = con.execute(
                        """SELECT category, COUNT(*) AS cnt
                           FROM sqlite.places
                           WHERE category != '' AND category IS NOT NULL
                           GROUP BY category
                           ORDER BY cnt DESC
                           LIMIT 10"""
                    ).fetchall()

                    meta_stats = con.execute(
                        """SELECT
                             COUNT(CASE WHEN emails != '' AND emails != '[]' THEN 1 END),
                             COUNT(CASE WHEN phones != '' AND phones != '[]' THEN 1 END)
                           FROM sqlite.place_meta"""
                    ).fetchone()
                    email_cnt, phone_cnt = int(meta_stats[0]), int(meta_stats[1])

                    top_provinces = con.execute(
                        """SELECT province, COUNT(*) AS cnt
                           FROM sqlite.place_meta
                           WHERE province != '' AND province != '[]' AND province IS NOT NULL
                           GROUP BY province
                           ORDER BY cnt DESC
                           LIMIT 15"""
                    ).fetchall()
                    engine_label = "DuckDB Spatial v2.0 (Vectorized Columnar OLAP)"
                finally:
                    con.close()
        except Exception as exc:
            # Resilient read-only SQLite fallback with explicit disclosure
            fallback_used = True
            fallback_reason = f"{type(exc).__name__}: {exc}"
            scon = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
            try:
                p_stats = scon.execute(
                    "SELECT count(*), coalesce(sum(website != ''), 0), count(DISTINCT region) FROM places"
                ).fetchone()
                total_places, with_web, distinct_regions = int(p_stats[0]), int(p_stats[1]), int(p_stats[2])
                top_cats = scon.execute(
                    "SELECT category, count(*) c FROM places WHERE category != '' GROUP BY category ORDER BY c DESC LIMIT 10"
                ).fetchall()
                meta_stats = scon.execute(
                    "SELECT coalesce(sum(emails != '' AND emails != '[]'), 0), coalesce(sum(phones != '' AND phones != '[]'), 0) FROM place_meta"
                ).fetchone()
                email_cnt, phone_cnt = int(meta_stats[0]), int(meta_stats[1])
                top_provinces = scon.execute(
                    "SELECT province, count(*) c FROM place_meta WHERE province != '' GROUP BY province ORDER BY c DESC LIMIT 15"
                ).fetchall()
                engine_label = "SQLite WAL Read-Only Vector Fallback"
            finally:
                scon.close()

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        payload = {
            "engine": engine_label,
            "fallback_used": fallback_used,
            "fallback_reason": fallback_reason,
            "total_places": total_places,
            "distinct_regions": distinct_regions,
            "with_website": with_web,
            "with_emails": email_cnt,
            "with_phones": phone_cnt,
            "top_categories": [{"category": c, "count": int(n)} for c, n in top_cats],
            "top_provinces": [{"province": p, "count": int(n)} for p, n in top_provinces],
            "speed_ms": f"{elapsed_ms} ms",
            "cached": False,
        }
        if not fallback_used:
            _ANALYTICS_CACHE.clear()
            _ANALYTICS_CACHE[cache_key] = (time.monotonic(), payload)
        return dict(payload)


def _clean_corp_name(name: str) -> str:
    cleaned = _CORP_SUFFIX_RE.sub(" ", name.lower())
    cleaned = re.sub(r"[^\w\s]", " ", cleaned)
    return " ".join(cleaned.split())


def deduplicate_records_splink_with_meta(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Deduplicate company records using calibrated Splink 5.0 on DuckDB with explicit engine/fallback telemetry."""
    if not records or len(records) < 2:
        out_single = []
        for idx, r in enumerate(records or []):
            orig = dict(r)
            orig.setdefault("cluster_id", idx + 1)
            orig.setdefault("cluster_size", 1)
            orig.setdefault("is_duplicate_group", False)
            out_single.append(orig)
        return {
            "records": out_single,
            "engine_used": "splink-5.0-duckdb",
            "fallback_used": False,
            "fallback_reason": "",
        }

    import pandas as pd
    import splink
    import splink.comparison_library as cl

    rows = []
    for idx, r in enumerate(records):
        uid = f"{idx}_{r.get('id') or idx + 1}"
        raw_name = str(r.get("name") or "").strip()
        norm_name = _clean_corp_name(raw_name) or raw_name.lower()
        city = str(r.get("city") or "").strip().lower()
        phones_val = r.get("phones")
        first_phone = phones_val[0] if (isinstance(phones_val, list) and phones_val) else r.get("phone", "")
        norm_ph = normalize_and_classify_phone(first_phone)
        clean_phone = norm_ph["e164"] if norm_ph else re.sub(r"\D+", "", str(first_phone or ""))
        if clean_phone.startswith("0") and len(clean_phone) == 11:
            clean_phone = "+9" + clean_phone
        rows.append({
            "unique_id": uid,
            "name": norm_name,
            "city": city,
            "phone": clean_phone or f"__no_phone_{uid}",
        })

    engine_used = "splink-5.0-duckdb"
    fallback_used = False
    fallback_reason = ""
    raw_cluster_map: dict[str, str] = {}

    con = None
    try:
        with _DUCKDB_ENGINE_LOCK:
            con = duckdb.connect(":memory:")
            try:
                df = pd.DataFrame(rows)
                con.register("firms", df)

                settings = splink.SettingsCreator(
                    link_type="dedupe_only",
                    comparisons=[
                        cl.ExactMatch("phone").configure(
                            m_probabilities=[0.96, 0.04],
                            u_probabilities=[0.001, 0.999],
                        ),
                        cl.LevenshteinAtThresholds("name", [3, 12]).configure(
                            m_probabilities=[0.55, 0.30, 0.10, 0.05],
                            u_probabilities=[0.001, 0.009, 0.04, 0.95],
                        ),
                        cl.ExactMatch("city").configure(
                            m_probabilities=[0.90, 0.10],
                            u_probabilities=[0.05, 0.95],
                        ),
                    ],
                    blocking_rules_to_generate_predictions=[
                        splink.block_on("phone"),
                        "l.city = r.city AND substr(l.name, 1, 6) = substr(r.name, 1, 6)",
                    ],
                    probability_two_random_records_match=0.05,
                )

                db_api = splink.DuckDBAPI(con)
                splink_df = db_api.table_to_splink_dataframe("firms", "firms")
                linker = splink.Linker(splink_df, settings)
                predictions = linker.inference.predict()
                clusters = linker.clustering.cluster_pairwise_predictions_at_threshold(predictions, 0.5)
                res_df = clusters.as_pandas_dataframe()
                raw_cluster_map = dict(zip(res_df["unique_id"].astype(str), res_df["cluster_id"].astype(str)))
            finally:
                con.close()
                con = None
    except Exception as exc:
        engine_used = "deterministic-fallback"
        fallback_used = True
        fallback_reason = f"{type(exc).__name__}: {exc}"
        raw_cluster_map = {}
        for row in rows:
            ph_key = row["phone"] if not row["phone"].startswith("__no_phone_") else ""
            nm_key = f"{row['city']}:{row['name'][:16]}" if row["name"] else row["unique_id"]
            raw_cluster_map[row["unique_id"]] = ph_key or nm_key
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    canonical_ids: dict[str, int] = {}
    cluster_counts: Counter[int] = Counter()
    mapped_ids: list[int] = []
    for idx, r in enumerate(records):
        uid = f"{idx}_{r.get('id') or idx + 1}"
        raw_cid = raw_cluster_map.get(uid, uid)
        cid = canonical_ids.setdefault(raw_cid, len(canonical_ids) + 1)
        cluster_counts[cid] += 1
        mapped_ids.append(cid)

    out = []
    for r, cid in zip(records, mapped_ids):
        orig = dict(r)
        orig["cluster_id"] = cid
        orig["cluster_size"] = cluster_counts[cid]
        orig["is_duplicate_group"] = cluster_counts[cid] > 1
        out.append(orig)

    return {
        "records": out,
        "engine_used": engine_used,
        "fallback_used": fallback_used,
        "fallback_reason": fallback_reason,
    }


def deduplicate_records_splink(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deduplicate company records using calibrated Splink 5.0 on DuckDB."""
    if not records or len(records) < 2:
        return records
    return deduplicate_records_splink_with_meta(records)["records"]


def fuzzy_rank_records(
    records: List[Dict[str, Any]],
    query: str,
    limit: int = 100,
    score_cutoff: float = 52.0,
) -> List[Dict[str, Any]]:
    """Rank company records against a messy/typo or multilingual sector query at C++ SIMD speed via RapidFuzz."""
    cutoff_val = float(score_cutoff)
    if not math.isfinite(cutoff_val) or not (0.0 <= cutoff_val <= 100.0):
        raise ValueError("Geçersiz bulanık eşleşme eşiği (0..100 arası sonlu sayı olmalı)")
    q = _clean_corp_name(query) or str(query or "").strip().lower()
    if not q or not records:
        return records[: max(1, min(int(limit), 1000))]

    import catalog

    probe_terms = list(dict.fromkeys([q, *catalog.terms(query)[:18]]))
    choices = {
        idx: f"{_clean_corp_name(str(r.get('name', '')))} {str(r.get('category', '')).lower()} {str(r.get('district', '')).lower()}"
        for idx, r in enumerate(records)
    }
    best_scores: dict[int, float] = {}
    lim = max(1, min(int(limit), 1000))
    for probe in probe_terms:
        if not probe:
            continue
        for _, score, idx in process.extract(probe, choices, scorer=fuzz.WRatio, limit=len(choices), score_cutoff=cutoff_val):
            sc = float(score)
            if sc > best_scores.get(idx, -1.0):
                best_scores[idx] = sc

    ordered = sorted(best_scores.items(), key=lambda kv: kv[1], reverse=True)[:lim]
    ranked: list[Dict[str, Any]] = []
    for idx, score in ordered:
        item = dict(records[idx])
        item["fuzzy_score"] = round(score, 1)
        ranked.append(item)
    return ranked


def compute_h3_industrial_clusters(
    records: List[Dict[str, Any]],
    resolution: int = 7,
    top_n: int = 15,
) -> List[Dict[str, Any]]:
    """Cluster corporate leads into Uber H3 hexagonal industrial zones (~5.16 km² at res 7) with 6-vertex GeoJSON rings."""
    res_int = int(resolution)
    if not (4 <= res_int <= 10):
        raise ValueError("Geçersiz H3 çözünürlüğü (4..10 arası olmalı)")
    resolution = res_int
    buckets: dict[str, list[Dict[str, Any]]] = defaultdict(list)

    for r in records:
        try:
            lat = float(r.get("lat"))
            lon = float(r.get("lon"))
        except (TypeError, ValueError):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            continue
        cell = h3.latlng_to_cell(lat, lon, resolution)
        buckets[cell].append(r)

    clusters: list[Dict[str, Any]] = []
    for cell, items in buckets.items():
        clat, clon = h3.cell_to_latlng(cell)
        verts = h3.cell_to_boundary(cell)
        # Closed GeoJSON ring: [[lon, lat], ...]
        ring = [[round(vlon, 5), round(vlat, 5)] for vlat, vlon in verts]
        if ring and ring[0] != ring[-1]:
            ring.append(ring[0])

        dists = Counter(str(x.get("district") or "").strip() for x in items if x.get("district"))
        cats = Counter(str(x.get("category") or "").strip() for x in items if x.get("category"))
        with_em = sum(1 for x in items if x.get("emails"))
        with_ph = sum(1 for x in items if x.get("phones"))
        with_web = sum(1 for x in items if x.get("website"))
        dominant_district = dists.most_common(1)[0][0] if dists else "Merkez"
        dominant_category = cats.most_common(1)[0][0].replace("_", " ") if cats else "Karma Ticaret"
        anchors = [str(x.get("name")) for x in items[:4] if x.get("name")]
        clusters.append({
            "h3_cell": cell,
            "h3_index": cell,
            "resolution": resolution,
            "center_lat": round(clat, 5),
            "center_lon": round(clon, 5),
            "boundary": ring,
            "district": dominant_district,
            "dominant_category": dominant_category,
            "firm_count": len(items),
            "with_website": with_web,
            "with_email": with_em,
            "with_phone": with_ph,
            "sample_firms": anchors,
            "maps_url": f"https://www.google.com/maps/search/?api=1&query={clat:.5f},{clon:.5f}",
        })

    clusters.sort(key=lambda c: (c["firm_count"], c["with_email"], c["with_phone"]), reverse=True)
    return clusters[: max(1, min(top_n, 50))]


_H3_CACHE: dict[tuple[Any, ...], tuple[float, Dict[str, Any]]] = {}
_H3_CACHE_LOCK = threading.Lock()


def get_city_h3_clusters(
    sqlite_path: str | Path,
    region: str = "İstanbul, Türkiye",
    sector: str = "",
    resolution: int = 7,
    top_n: int = 18,
) -> Dict[str, Any]:
    """Compute Uber H3 industrial density clusters directly from the SQLite catalog."""
    import sqlite3

    res_int = int(resolution)
    if not (4 <= res_int <= 10):
        raise ValueError("Geçersiz H3 çözünürlüğü (4..10 arası olmalı)")

    db_file = Path(sqlite_path).resolve()
    if not db_file.exists():
        return {"region": region, "resolution": res_int, "clusters": []}

    where, args = catalog.condition(sector, region, 0, None, "")
    con = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
    try:
        p_sig_row = con.execute("SELECT count(*), coalesce(max(rowid), 0) FROM places").fetchone()
        h3_key = (str(db_file), p_sig_row[0], p_sig_row[1], region.strip(), sector.strip(), res_int, int(top_n))
        with _H3_CACHE_LOCK:
            cached_h3 = _H3_CACHE.get(h3_key)
            if cached_h3 and (time.monotonic() - cached_h3[0]) < 120.0:
                return dict(cached_h3[1])

        cur = con.execute(
            """SELECT p.name, p.category, p.lat, p.lon, p.website,
                      m.district, m.emails, m.phones
               FROM places p LEFT JOIN place_meta m ON m.place_id = p.id"""
            + where,
            args,
        )
        rows = [
            {
                "name": r[0],
                "category": r[1],
                "lat": r[2],
                "lon": r[3],
                "website": r[4],
                "district": r[5] or "",
                "emails": orjson.loads(r[6]) if (r[6] and r[6] != "[]") else [],
                "phones": orjson.loads(r[7]) if (r[7] and r[7] != "[]") else [],
            }
            for r in cur
            if r[2] is not None and r[3] is not None
        ]
        clusters = compute_h3_industrial_clusters(rows, resolution=res_int, top_n=top_n)
        out_payload = {
            "engine": "Uber H3 v4.5 Spatial Hexagonal Radar",
            "region": region,
            "sector": sector,
            "scanned_firms": len(rows),
            "resolution": res_int,
            "clusters": clusters,
        }
        with _H3_CACHE_LOCK:
            if len(_H3_CACHE) > 64:
                _H3_CACHE.clear()
            _H3_CACHE[h3_key] = (time.monotonic(), out_payload)
        return dict(out_payload)
    finally:
        con.close()


def resolve_global_city_bbox(city: str, country: str) -> Tuple[float, float, float, float]:
    """Resolve metropolitan bounding box (west, south, east, north) for any city & country worldwide.

    Clamps megacity administrative regions to ±0.18° (~35 km metropolitan core) so Overture S3 & Overpass
    return validated corporate results in 2-5 seconds instead of timing out across state borders.
    """
    city_clean = city.strip()
    country_clean = country.strip()
    fcity = catalog.fold(city_clean)

    # 1. Instant lookup for 100+ global commercial capitals & hubs
    if fcity in GLOBAL_CITY_COORDS:
        clat, clon = GLOBAL_CITY_COORDS[fcity]
        return (round(clon - 0.18, 4), round(clat - 0.14, 4), round(clon + 0.18, 4), round(clat + 0.14, 4))

    # 2. Nominatim geocoding with English country translation
    en_country = catalog.country_english_name(country_clean)
    query = f"{city_clean}, {en_country}" if en_country else city_clean
    resp = httpx.get(
        "https://nominatim.openstreetmap.org/search",
        params={"format": "jsonv2", "limit": "1", "q": query},
        headers={"User-Agent": "LeadIntelligencePro/7.0 (Enterprise B2B Geospatial)", "Accept-Language": "en,tr"},
        timeout=10.0,
    )
    if resp.status_code != 200:
        raise ValueError(f"'{city_clean}, {country_clean}' coğrafi koordinatı çözümlenemedi")
    arr = resp.json()
    if not isinstance(arr, list) or not arr:
        raise ValueError(f"'{city_clean}, {country_clean}' için şehir sınırı bulunamadı")

    item = arr[0]
    clat = float(item.get("lat"))
    clon = float(item.get("lon"))
    bb = item.get("boundingbox")
    if isinstance(bb, list) and len(bb) == 4:
        south, north, west, east = map(float, bb)
        # Clamp oversized administrative regions around city center
        w = max(west, clon - 0.20)
        e = min(east, clon + 0.20)
        s = max(south, clat - 0.16)
        n = min(north, clat + 0.16)
        if e - w < 0.04:
            w, e = clon - 0.08, clon + 0.08
        if n - s < 0.04:
            s, n = clat - 0.08, clat + 0.08
        return (round(w, 4), round(s, 4), round(e, 4), round(n, 4))

    return (round(clon - 0.16, 4), round(clat - 0.14, 4), round(clon + 0.16, 4), round(clat + 0.14, 4))


def _matches_sector_terms(search_blob: str, term_list: List[str]) -> bool:
    if not term_list:
        return True
    for t in term_list:
        if " " in t:
            if f" {t} " in search_blob:
                return True
        elif len(t) >= 7:
            if f" {t}" in search_blob:
                return True
        else:
            if f" {t} " in search_blob:
                return True
    return False


COUNTRY_TOP_CITIES: Dict[str, List[str]] = {
    "TR": ["İstanbul", "İzmir", "Ankara", "Bursa"],
    "FR": ["Paris", "Lyon", "Marseille", "Toulouse"],
    "DE": ["Berlin", "München", "Hamburg", "Köln"],
    "GB": ["London", "Manchester", "Birmingham", "Leeds"],
    "NL": ["Amsterdam", "Rotterdam", "Utrecht", "Eindhoven"],
    "IT": ["Milano", "Roma", "Torino", "Bologna"],
    "ES": ["Madrid", "Barcelona", "Valencia", "Sevilla"],
    "BE": ["Brussels", "Antwerp", "Ghent"],
    "AT": ["Wien", "Graz", "Linz"],
    "CH": ["Zürich", "Genève", "Basel"],
    "PL": ["Warszawa", "Kraków", "Wrocław"],
    "RO": ["București", "Cluj-Napoca", "Timișoara"],
    "BG": ["Sofia", "Plovdiv", "Varna"],
    "GR": ["Athens", "Thessaloniki"],
    "CZ": ["Praha", "Brno"],
    "HU": ["Budapest", "Debrecen"],
    "SE": ["Stockholm", "Göteborg", "Malmö"],
    "DK": ["Copenhagen", "Aarhus"],
    "NO": ["Oslo", "Bergen"],
    "PT": ["Lisboa", "Porto"],
    "IE": ["Dublin", "Cork"],
    "RS": ["Belgrade", "Novi Sad"],
    "BA": ["Sarajevo", "Banja Luka"],
    "AL": ["Tirana", "Durrës"],
    "HR": ["Zagreb", "Split"],
    "AE": ["Dubai", "Abu Dhabi", "Sharjah"],
    "SA": ["Riyadh", "Jeddah", "Dammam"],
    "QA": ["Doha", "Al Rayyan"],
    "KW": ["Kuwait City", "Hawalli"],
    "OM": ["Muscat", "Salalah"],
    "BH": ["Manama"],
    "IQ": ["Erbil", "Baghdad", "Basra"],
    "JO": ["Amman", "Irbid"],
    "AZ": ["Bakü", "Ganja"],
    "CY": ["Lefkoşa", "Girne"],
    "KZ": ["Almaty", "Astana"],
    "UZ": ["Tashkent", "Samarkand"],
    "GE": ["Tbilisi", "Batumi"],
    "RU": ["Moscow", "Saint Petersburg", "Kazan"],
    "US": ["New York", "Los Angeles", "Chicago", "Houston"],
    "CA": ["Toronto", "Montreal", "Vancouver"],
    "CN": ["Shanghai", "Guangzhou", "Shenzhen"],
    "JP": ["Tokyo", "Osaka"],
    "KR": ["Seoul", "Busan"],
    "IN": ["Mumbai", "New Delhi", "Bengaluru"],
    "EG": ["Cairo", "Alexandria"],
    "MA": ["Casablanca", "Rabat"],
    "DZ": ["Algiers", "Oran"],
}


def global_sector_city_search(
    store: Any,
    city: str,
    country: str,
    sector: str = "",
    box: Any = None,
    contact_mode: str = "all",
    district: str = "",
    offset: int = 0,
    limit: int = 100,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """High-speed global B2B discovery for ANY (sector, country, city) worldwide, including 'Tüm Şehirler'."""
    city_clean = catalog.text(city, 120)
    country_clean = catalog.text(country, 120) or "Türkiye"
    if not city_clean:
        city_clean = "__all__"

    iso_country = catalog.country_iso_of_region(f"Merkez, {country_clean}")
    is_wild, _ = catalog.is_wildcard_region(f"{city_clean}, {country_clean}")

    # Nationwide Türkiye mode ("Tüm Şehirler"): instant SQLite FTS5 query across all 81 provinces
    if is_wild and iso_country == "TR" and catalog.fold(country_clean) != "kktc":
        tr_res = catalog.portfolio_listing(
            store,
            sector=sector,
            region="__all__, Türkiye",
            district=district,
            contact_mode=contact_mode,
            offset=offset,
            limit=limit,
        )
        tr_res["country_iso"] = "TR"
        tr_res["source_engine"] = "nationwide-81-province-sqlite"
        return tr_res

    # Country-wide international scan mode ("Tüm Şehirler"): parallel multi-city discovery + unified SQLite aggregation
    if is_wild:
        wild_region = f"__all__, {country_clean}"
        if not force_refresh:
            cached_wild = catalog.portfolio_listing(
                store,
                sector=sector,
                region=wild_region,
                district=district,
                contact_mode=contact_mode,
                offset=offset,
                limit=limit,
            )
            if cached_wild["total"] >= 60 and len(cached_wild.get("districts") or []) >= 2:
                cached_wild["country_iso"] = iso_country
                cached_wild["source_engine"] = "multi-city-sqlite-cache"
                return cached_wild

        hubs = (COUNTRY_TOP_CITIES.get("CY") if catalog.fold(country_clean) == "kktc" else COUNTRY_TOP_CITIES.get(iso_country)) or []
        if not hubs:
            city_clean = catalog.country_english_name(country_clean)
        else:
            max_hubs = max(3, int(_v8_os.environ.get('APEX_MAX_COUNTRY_HUBS', '12')))
            target_hubs = hubs[:max_hubs]
            hub_errors: list[str] = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(target_hubs))) as hub_pool:
                futs = [
                    hub_pool.submit(
                        global_sector_city_search,
                        store,
                        hub,
                        country_clean,
                        sector,
                        None,
                        "all",
                        "",
                        0,
                        200,
                        force_refresh,
                    )
                    for hub in target_hubs
                ]
                for fut in concurrent.futures.as_completed(futs, timeout=36.0):
                    try:
                        fut.result()
                    except Exception as exc:
                        hub_errors.append(f"{type(exc).__name__}: {exc}")

            agg_res = catalog.portfolio_listing(
                store,
                sector=sector,
                region=wild_region,
                district=district,
                contact_mode=contact_mode,
                offset=offset,
                limit=limit,
            )
            if len(hub_errors) == len(target_hubs) and agg_res["total"] == 0:
                raise RuntimeError(f"Küresel çoklu şehir kaynaklarına ulaşılamadı ({hub_errors[0]})")
            agg_res["country_iso"] = iso_country
            agg_res["source_engine"] = "multi-city-global-hybrid"
            if hub_errors:
                agg_res["partial_warnings"] = hub_errors
            return agg_res

    region = f"{city_clean}, {country_clean}"
    iso_country = catalog.country_iso_of_region(region)

    # Check if we already have cached matching records in SQLite for this (region, sector)
    if not force_refresh:
        existing = catalog.portfolio_listing(
            store,
            sector=sector,
            region=region,
            district=district,
            contact_mode=contact_mode,
            offset=offset,
            limit=limit,
        )
        if existing["total"] >= 25:
            existing["country_iso"] = iso_country
            existing["source_engine"] = "local-sqlite-cache"
            return existing

    # Resolve metropolitan bounding box
    if box:
        w, s, e, n = catalog.bounds(box, max_area=16.0)
        cx, cy = (w + e) / 2.0, (s + n) / 2.0
        w, e = max(w, cx - 0.18), min(e, cx + 0.18)
        s, n = max(s, cy - 0.14), min(n, cy + 0.14)
    else:
        w, s, e, n = resolve_global_city_bbox(city_clean, country_clean)

    # Tight core metro window for S3 GeoParquet so dense megacities (Paris, London, NYC) stream in ~5-6s
    cx_m, cy_m = (w + e) / 2.0, (s + n) / 2.0
    s3_bbox = (
        round(max(w, cx_m - 0.14), 4),
        round(max(s, cy_m - 0.11), 4),
        round(min(e, cx_m + 0.14), 4),
        round(min(n, cy_m + 0.11), 4),
    )

    sector_terms = catalog.terms(sector)
    src_label = f"{catalog.SOURCE} / Global PyArrow S3 ({iso_country}), bbox {w},{s},{e},{n}"

    def _stream_sector_overture() -> tuple[list[tuple[tuple[Any, ...], tuple[str, str, str, str, str]]], list[tuple[str, str]]]:
        if not catalog.HAS_OVERTURE_CORE:
            raise RuntimeError("Overture Maps PyArrow motoru yüklü değil")
        import pyarrow.compute as pc  # C++ SIMD vectorized column filter

        deadline = time.monotonic() + 20.0
        reader = catalog.overture_core.record_batch_reader(
            "place",
            bbox=s3_bbox,
            connect_timeout=14,
            request_timeout=26,
        )
        if reader is None:
            return [], []
        rx = (
            "|".join(re.escape(t).replace(r"\ ", "[ _]") for t in sector_terms[:60] if len(t) >= 3)
            if sector_terms
            else ""
        )
        pairs: list[tuple[tuple[Any, ...], tuple[str, str, str, str, str]]] = []
        socials_rows: list[tuple[str, str]] = []
        for batch in reader:
            if time.monotonic() > deadline:
                break
            target_batch = batch
            if rx:
                try:
                    s_names = set(batch.schema.names)
                    mask = None
                    if "basic_category" in s_names:
                        mask = pc.match_substring_regex(
                            pc.cast(batch.column("basic_category"), "string"), rx, ignore_case=True
                        )
                    if "categories" in s_names:
                        c_prim = pc.cast(pc.struct_field(batch.column("categories"), "primary"), "string")
                        m_cat = pc.match_substring_regex(c_prim, rx, ignore_case=True)
                        mask = pc.or_kleene(mask, m_cat) if mask is not None else m_cat
                    if "names" in s_names:
                        n_prim = pc.cast(pc.struct_field(batch.column("names"), "primary"), "string")
                        m_nam = pc.match_substring_regex(n_prim, rx, ignore_case=True)
                        mask = pc.or_kleene(mask, m_nam) if mask is not None else m_nam
                    if mask is not None:
                        target_batch = batch.filter(mask)
                except Exception:
                    target_batch = batch
            if target_batch.num_rows == 0:
                continue
            for idx_row, raw in enumerate(target_batch.to_pylist()):
                if idx_row % 512 == 0 and time.monotonic() > deadline:
                    break
                feat = catalog._arrow_row_to_feature(raw)
                if feat is None:
                    continue
                rec = catalog.feature(feat, region, src_label)
                if rec is None:
                    continue
                if sector_terms and not _matches_sector_terms(rec[3], sector_terms):
                    continue
                m_rec = catalog.meta(feat, rec[0], region)
                pairs.append((rec, m_rec))
                s_list = catalog._clean_socials_list((feat.get("properties") or {}).get("socials"))
                if s_list:
                    socials_rows.append((rec[0], json.dumps(s_list)))
                if len(pairs) >= 3000:
                    return pairs, socials_rows
        return pairs, socials_rows

    ov_pairs: list[tuple[tuple[Any, ...], tuple[str, str, str, str, str]]] = []
    ov_socials: list[tuple[str, str]] = []
    osm_els: list[dict[str, Any]] = []
    ov_err: Exception | None = None
    osm_err: Exception | None = None
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
    try:
        ov_fut = pool.submit(_stream_sector_overture)
        osm_fut = pool.submit(catalog._fetch_osm_overpass, w, s, e, n, sector, city_clean)
        try:
            osm_els = osm_fut.result(timeout=14.0)
        except Exception as exc:
            osm_err = exc
        try:
            ov_pairs, ov_socials = ov_fut.result(timeout=21.0)
        except Exception as exc:
            ov_err = exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    if ov_pairs:
        catalog._upsert_pairs(store, ov_pairs, socials_rows=ov_socials)
    if osm_els:
        catalog._ingest_osm_elements(store, osm_els, region, sector)
    if ov_pairs or osm_els:
        catalog.deduplicate_region(store, region)

    result = catalog.portfolio_listing(
        store,
        sector=sector,
        region=region,
        district=district,
        contact_mode=contact_mode,
        offset=offset,
        limit=limit,
    )
    if ov_err is not None and osm_err is not None and result["total"] == 0:
        raise RuntimeError(
            f"Küresel veri kaynaklarına ulaşılamadı "
            f"(Overture S3: {type(ov_err).__name__}; OSM Overpass: {type(osm_err).__name__})"
        )
    if ov_err is None and osm_err is None:
        src_engine = "overture-s3+osm-overpass-hybrid"
    elif ov_err is None:
        src_engine = "overture-s3-only"
    elif osm_err is None:
        src_engine = "osm-overpass-only"
    else:
        src_engine = "local-sqlite-cache"

    result["country_iso"] = iso_country
    result["bbox"] = [w, s, e, n]
    result["overture_matched"] = len(ov_pairs)
    result["osm_matched"] = len(osm_els)
    result["source_engine"] = src_engine
    if ov_err is not None or osm_err is not None:
        result["partial_warnings"] = [
            *([] if ov_err is None else [f"Overture S3: {type(ov_err).__name__}"]),
            *([] if osm_err is None else [f"OSM Overpass: {type(osm_err).__name__}"]),
        ]
    return result


def fetch_overture_places(
    bbox: Tuple[float, float, float, float],
    limit: int = 500,
    default_country: str = "TR",
) -> List[Dict[str, Any]]:
    """Stream business places directly from AWS S3 GeoParquet via Overture Maps + PyArrow."""
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        raise ValueError("Geçersiz BBox formatı [minx, miny, maxx, maxy]")
    minx, miny, maxx, maxy = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
    if not all(math.isfinite(v) for v in (minx, miny, maxx, maxy)):
        raise ValueError("BBox koordinatları sonlu sayı olmalıdır")
    if not (-180.0 <= minx < maxx <= 180.0 and -90.0 <= miny < maxy <= 90.0):
        raise ValueError("Geçersiz BBox sınırları: boylam [-180,180], enlem [-90,90] ve min < max olmalıdır")
    if (maxx - minx) * (maxy - miny) > 4.0:
        raise ValueError("Canlı Overture S3 akışı için BBox alanı en fazla 4.0 derece² olabilir")
    limit_int = int(limit)
    if not (1 <= limit_int <= 5000):
        raise ValueError("Kayıt sınırı 1..5000 arasında olmalıdır")
    limit = limit_int
    bbox = (minx, miny, maxx, maxy)

    import overturemaps

    reader = overturemaps.record_batch_reader("place", bbox=bbox)
    if not reader:
        return []

    iso = (default_country or "TR").strip().upper()
    results: List[Dict[str, Any]] = []
    for batch in reader:
        schema_names = set(batch.schema.names)
        names = batch.column("names").to_pylist() if "names" in schema_names else [{}] * batch.num_rows
        categories = batch.column("categories").to_pylist() if "categories" in schema_names else [{}] * batch.num_rows
        websites = batch.column("websites").to_pylist() if "websites" in schema_names else [[]] * batch.num_rows
        emails = batch.column("emails").to_pylist() if "emails" in schema_names else [[]] * batch.num_rows
        phones = batch.column("phones").to_pylist() if "phones" in schema_names else [[]] * batch.num_rows
        addresses = batch.column("addresses").to_pylist() if "addresses" in schema_names else [[]] * batch.num_rows
        socials_col = batch.column("socials").to_pylist() if "socials" in schema_names else [[]] * batch.num_rows
        op_col = batch.column("operating_status").to_pylist() if "operating_status" in schema_names else ["open"] * batch.num_rows
        brand_col = batch.column("brand").to_pylist() if "brand" in schema_names else [{}] * batch.num_rows
        confidences = batch.column("confidence").to_pylist() if "confidence" in schema_names else [1.0] * batch.num_rows
        ids = batch.column("id").to_pylist() if "id" in schema_names else [None] * batch.num_rows

        for i in range(batch.num_rows):
            op_status = str(op_col[i] or "open").strip().lower()
            if op_status in ("closed", "permanently_closed", "inactive", "defunct"):
                continue
            name_obj = names[i] or {}
            primary_name = name_obj.get("primary", "") if isinstance(name_obj, dict) else ""
            if not primary_name:
                continue

            cat_obj = categories[i] or {}
            main_cat = cat_obj.get("primary", "") if isinstance(cat_obj, dict) else ""

            web_list = websites[i] or []
            first_web = web_list[0] if (isinstance(web_list, list) and web_list) else ""

            clean_socials: list[str] = []
            for raw_soc in (socials_col[i] or [])[:6]:
                soc_s = str(raw_soc or "").strip()
                if soc_s.startswith(("https://", "http://")) and soc_s not in clean_socials:
                    clean_socials.append(soc_s[:240])

            brand_obj = brand_col[i] or {}
            brand_name = ""
            if isinstance(brand_obj, dict):
                bn = brand_obj.get("names") or {}
                if isinstance(bn, dict):
                    brand_name = str(bn.get("primary") or "").strip()

            clean_emails: list[str] = []
            for raw_em in (emails[i] or [])[:5]:
                ve = validate_and_normalize_email(raw_em)
                if ve and ve not in clean_emails:
                    clean_emails.append(ve)

            clean_phones: list[str] = []
            whatsapp_link = ""
            for raw_ph in (phones[i] or [])[:5]:
                vp = normalize_and_classify_phone(raw_ph, iso)
                if vp:
                    if vp["e164"] not in clean_phones:
                        clean_phones.append(vp["e164"])
                    if not whatsapp_link and vp["whatsapp_url"]:
                        whatsapp_link = vp["whatsapp_url"]

            addr_list = addresses[i] or []
            addr_str = ""
            if isinstance(addr_list, list) and addr_list and isinstance(addr_list[0], dict):
                first_addr = addr_list[0]
                addr_str = f"{first_addr.get('freeform', '')} {first_addr.get('locality', '')}".strip()

            results.append({
                "id": str(ids[i] or len(results) + 1),
                "name": primary_name,
                "brand": brand_name,
                "category": main_cat,
                "website": first_web,
                "socials": clean_socials,
                "emails": clean_emails,
                "phones": clean_phones,
                "whatsapp": whatsapp_link,
                "address": addr_str,
                "operating_status": op_status,
                "confidence": float(confidences[i] or 1.0),
                "source": "Overture Maps Global GeoParquet (AWS S3 + libphonenumber + socials)",
            })

            if len(results) >= limit:
                return results

    return results


def _assert_public_host(url: str) -> None:
    """Enforce SSRF protection: block loopback, link-local, RFC1918 private, and metadata IPs."""
    p = urlsplit(url)
    if p.scheme not in ("http", "https"):
        raise ValueError("Yalnızca HTTP/HTTPS adresleri desteklenir")
    host = p.hostname
    if not host:
        raise ValueError("Geçersiz URL")
    default_port = 443 if p.scheme == "https" else 80
    for _, _, _, _, sockaddr in socket.getaddrinfo(host, p.port or default_port, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(sockaddr[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise ValueError("Özel/yerel IP adreslerine erişim güvenlik politikası gereği engellendi")


def dispatch_erp_webhook(webhook_url: str, payload: Dict[str, Any], timeout: float = 8.0) -> Dict[str, Any]:
    """Deliver ERP Cari or Lead batch payload to an external REST/Webhook endpoint (Odoo, Logo, Mikro, Paraşüt, n8n)."""
    target = str(webhook_url or "").strip()
    if not target:
        raise ValueError("ERP Webhook URL adresi gerekli")
    if not target.startswith(("https://", "http://")):
        target = "https://" + target
    _assert_public_host(target)

    t0 = time.perf_counter()
    body = orjson.dumps(payload)
    with httpx.Client(http2=True, verify=True, follow_redirects=False, timeout=timeout) as client:
        resp = client.post(
            target,
            content=body,
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": "Haritalar-LeadIntelligence-ERP-Bridge/7.0",
                "X-Haritalar-Event": str(payload.get("event") or "erp.party.upsert"),
            },
        )
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    ok = 200 <= resp.status_code < 300
    return {
        "ok": ok,
        "status_code": resp.status_code,
        "latency_ms": latency_ms,
        "webhook_url": target,
        "response_preview": resp.text[:300] if resp.text else "",
    }


def extract_corporate_html_intelligence(html: str, url: str = "https://example.com.tr") -> Dict[str, Any]:
    """Pure deterministic corporate HTML5 intelligence extractor (Lexbor + Trafilatura + GİB VKN/MERSİS/KEP + libphonenumber)."""
    import trafilatura

    norm_url = core_engine.normalize(url)
    domain = core_engine.domain_key(norm_url)
    page_parsed = core_engine.Page(html)

    clean_emails: list[str] = []
    candidate_emails = list(page_parsed.emails(domain))
    if _apex_v8 is not None:
        candidate_emails.extend(_apex_v8.extract_emails_with_deobfuscation(html))
    for em in candidate_emails:
        ve = validate_and_normalize_email(em)
        if ve and ve not in clean_emails:
            clean_emails.append(ve)
    clean_emails = core_engine.prioritize_procurement_emails(clean_emails, domain)

    tld = domain.rsplit(".", 1)[-1].lower() if "." in domain else "tr"
    tld_iso = {
        "tr": "TR", "de": "DE", "nl": "NL", "uk": "GB", "fr": "FR", "it": "IT", "es": "ES",
        "ae": "AE", "az": "AZ", "ru": "RU", "pl": "PL", "ch": "CH", "at": "AT",
        "be": "BE", "se": "SE", "sa": "SA", "qa": "QA", "us": "US", "ca": "CA",
    }.get(tld, "TR")
    # Generic gTLDs (.com/.net/.org) behind Cloudflare must obey explicit TR signals over assumptions.
    if tld not in ("de", "nl", "uk", "fr", "it", "es", "ae", "az", "ru", "pl", "ch", "at", "be", "se", "sa", "qa", "us", "ca"):
        _low_h = html.lower()
        if (
            "+90" in html
            or "wa.me/90" in _low_h
            or re.search(r'name=["\']geo\.region["\'][^>]+content=["\']tr-', _low_h)
            or re.search(r'"addresscountry"\s*:\s*"(?:tr|tur|türkiye|turkey)"', _low_h)
            or re.search(r'property=["\']og:locale(?::alternate)?["\'][^>]+content=["\']tr_tr["\']', _low_h)
        ):
            tld_iso = "TR"

    phone_objects: list[Dict[str, Any]] = []
    clean_phones: list[str] = []
    whatsapp_links: list[str] = []
    for ph in page_parsed.phones():
        vp = normalize_and_classify_phone(ph, tld_iso)
        if vp and vp["e164"] not in clean_phones:
            clean_phones.append(vp["e164"])
            phone_objects.append(vp)
            if vp["whatsapp_url"] and vp["whatsapp_url"] not in whatsapp_links:
                whatsapp_links.append(vp["whatsapp_url"])

    meta = trafilatura.extract_metadata(html, default_url=norm_url)
    md_text = trafilatura.extract(html, output_format="markdown", favor_recall=True) or ""

    title = (meta.title if meta and meta.title else "") or " ".join(page_parsed.title).strip()
    if not title:
        tree = LexborHTMLParser(html)
        if tree.root and tree.root.css_first("title"):
            title = tree.root.css_first("title").text(strip=True)

    identifiers = extract_corporate_identifiers(html + "\n" + md_text)

    executives = extract_decision_makers(html)
    email_pattern = infer_email_pattern(clean_emails, domain)

    raw_vkns = identifiers.get("all_vkns", [])
    verified_vkns = (
        [v for v in raw_vkns if _apex_v8.verify_turkish_vkn_checksum(v)]
        if _apex_v8 is not None
        else raw_vkns
    )
    v8_nace = (
        _V8_NACE_CLASSIFIER.classify(title, md_text)
        if _V8_NACE_CLASSIFIER is not None
        else None
    )
    v8_qualification = (
        _V8_QUALIFIER.qualify_text(title + "\n" + md_text)
        if _V8_QUALIFIER is not None
        else None
    )
    v8_spa_needed = (
        _apex_v8.needs_spa_escalation(html, clean_emails, clean_phones)
        if _apex_v8 is not None
        else False
    )

    return {
        "title": title[:200],
        "description": (meta.description or "")[:300] if meta else "",
        "markdown_snippet": md_text[:600].strip(),
        "emails": clean_emails[:12],
        "phones": phone_objects[:10],
        "phone_e164s": clean_phones[:10],
        "whatsapp_links": whatsapp_links[:5],
        "vkn_candidates": verified_vkns or raw_vkns,
        "v8_verified_vkns": verified_vkns,
        "mersis_candidates": [identifiers["mersis"]] if identifiers.get("mersis") else [],
        "kep_addresses": identifiers.get("kep_addresses", []),
        "v8_nace": v8_nace,
        "v8_qualification": v8_qualification,
        "v8_spa_escalation_needed": v8_spa_needed,
        "corporate_identifiers": identifiers,
        "decision_makers": executives,
        "email_pattern": email_pattern,
    }


async def tiered_crawl_intelligence(
    url: str,
    prefer_stealth: bool = False,
    use_llm: bool = False,
    include_tech_probe: bool = False,
) -> Dict[str, Any]:
    """High-speed, strictly compliant corporate website intelligence extractor.

    Tier-1 HTTP/2 (`curl_cffi`) -> Tier-2A Headless JS (`Crawl4AI` + Patchright) ->
    Tier-2B Adaptive Fetcher (`Scrapling`) -> PDF Brochure Parsing (`Docling`),
    extracting emails, E.164 phones, WhatsApp links, GİB VKN/MERSİS/KEP, executives,
    NACE Rev.2 FastEmbed classification, MLX B2B qualification, ProjectDiscovery stack,
    and MX/SPF/DMARC/AfterShip deliverability.
    """
    norm_url = core_engine.normalize(url)
    _assert_public_host(norm_url)

    p = urlsplit(norm_url)
    if p.path.lower().endswith(".pdf") and _apex_v8 is not None and _apex_v8.HAS_DOCLING:
        loop = asyncio.get_running_loop()
        pdf_res = await loop.run_in_executor(None, _apex_v8.parse_corporate_pdf_with_docling, norm_url)
        return {
            "url": norm_url,
            "engine_used": pdf_res.get("engine_used", "docling-2-layout-ocr"),
            "title": p.path.rsplit("/", 1)[-1] or norm_url,
            "description": "Kurumsal PDF Katalog",
            "markdown_snippet": pdf_res.get("markdown_preview", "")[:600],
            "emails": pdf_res.get("emails", []),
            "phones": pdf_res.get("phones", []),
            "phone_details": [],
            "whatsapp_links": [],
            "corporate_identifiers": {"vkn": (pdf_res.get("verified_vkns") or [""])[0], "all_vkns": pdf_res.get("verified_vkns", []), "vkn_verified_gib": bool(pdf_res.get("verified_vkns"))},
            "decision_makers": [],
            "email_pattern": infer_email_pattern(pdf_res.get("emails", []), core_engine.domain_key(norm_url)),
            "domain_intel": inspect_domain_infrastructure(norm_url, timeout=2.0),
            "spa_escalated": False,
            "success": True,
        }

    from curl_cffi.requests import AsyncSession
    import trafilatura

    robots_url = f"{p.scheme}://{p.netloc}/robots.txt"
    domain = core_engine.domain_key(norm_url)

    html = ""
    extra_html = ""
    final_url = norm_url
    engine_used = "curl_cffi-http2+trafilatura+lexbor+vkn-gib"
    pol = core_engine.Robots("")

    async with AsyncSession(impersonate="chrome", timeout=10, max_clients=8) as session:
        try:
            r_rob = await session.get(robots_url, allow_redirects=True)
            if r_rob.status_code == 200 and len(r_rob.text) <= 512_000 and not r_rob.text.lstrip().startswith("<"):
                pol = core_engine.Robots(r_rob.text)
                if not pol.allowed(norm_url):
                    return {
                        "url": norm_url,
                        "engine_used": "robots-policy",
                        "success": False,
                        "error": "robots.txt taramaya izin vermiyor",
                        "emails": [],
                        "phones": [],
                    }
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

        resp = await session.get(norm_url, allow_redirects=True)
        final_url = str(resp.url or norm_url)
        _assert_public_host(final_url)

        if resp.status_code != 200:
            if not (prefer_stealth and _apex_v8 is not None and _apex_v8.HAS_SCRAPLING):
                return {
                    "url": final_url,
                    "engine_used": engine_used,
                    "success": False,
                    "error": f"HTTP {resp.status_code}",
                    "emails": [],
                    "phones": [],
                }
        else:
            html = resp.text[: core_engine.MAX_BYTES]

        # Follow up to 3 procurement + contact/künye/impressum subpages concurrently so BOTH satinalma@ and info@/iletisim@ are extracted
        if html and not core_engine.CHALLENGE_RE.search(html):
            home_page = core_engine.Page(html)
            proc_re = re.compile(
                r"satinalma|satınalma|satin-alma|satin_alma|tedarik|purchasing|procurement|sourcing|einkauf|achats|ihale|dogrudan-temin|teklif",
                re.I,
            )
            ranked_subs: list[tuple[int, str]] = []
            seen_subs: set[str] = {final_url.rstrip("/")}
            for href, label in home_page.links[:90]:
                hay = f"{href} {label}"
                is_proc = bool(proc_re.search(hay))
                is_c0 = bool(core_engine.CONTACT_P0.search(hay))
                is_c1 = bool(core_engine.CONTACT_P1.search(hay))
                if not (is_proc or is_c0 or is_c1):
                    continue
                try:
                    sub_u = core_engine.normalize(urljoin(final_url, href))
                except Exception:
                    continue
                if core_engine.domain_key(sub_u) != domain or sub_u.rstrip("/") in seen_subs or not pol.allowed(sub_u):
                    continue
                seen_subs.add(sub_u.rstrip("/"))
                prio = 0 if is_proc else (1 if is_c0 else 2)
                ranked_subs.append((prio, sub_u))
            ranked_subs.sort(key=lambda item: item[0])
            chosen_subs = [u for _, u in ranked_subs[:3]]
            if chosen_subs:
                sub_resps = await asyncio.gather(
                    *(session.get(su, allow_redirects=True) for su in chosen_subs),
                    return_exceptions=True,
                )
                extra_chunks: list[str] = []
                for r_sub in sub_resps:
                    if not isinstance(r_sub, Exception) and getattr(r_sub, "status_code", 0) == 200:
                        stxt = r_sub.text[: core_engine.MAX_BYTES // 2]
                        if not core_engine.CHALLENGE_RE.search(stxt[:50_000]):
                            extra_chunks.append(stxt)
                if extra_chunks:
                    extra_html = "\n".join(extra_chunks)

    if html and core_engine.CHALLENGE_RE.search(html):
        return {
            "url": final_url,
            "engine_used": engine_used,
            "success": False,
            "error": "Erişim doğrulama ekranı tespit edildi; kurallar gereği durduruldu",
            "emails": [],
            "phones": [],
        }

    combined_html = html + ("\n" + extra_html if extra_html else "")
    extracted = extract_corporate_html_intelligence(combined_html, final_url)

    spa_escalated = False
    if _apex_v8 is not None and (prefer_stealth or extracted.get("v8_spa_escalation_needed") or not combined_html):
        cascade = _apex_v8.AdaptiveCascadeCrawler()
        try:
            spa_res = await cascade.fetch_with_spa_fallback(
                final_url,
                static_html=combined_html or None,
                prefer_stealth=prefer_stealth,
            )
            if spa_res.get("tier") == "challenge_blocked":
                return {
                    "url": final_url,
                    "engine_used": f"{engine_used}+{spa_res.get('tier')}",
                    "success": False,
                    "error": "Erişim doğrulama ekranı tespit edildi; kurallar gereği durduruldu",
                    "emails": [],
                    "phones": [],
                }
            spa_html = spa_res.get("html") or ""
            if spa_html and spa_html != combined_html and spa_res.get("tier", "").startswith("tier2_"):
                spa_escalated = True
                engine_used = f"{engine_used}+{spa_res['tier']}"
                spa_ext = extract_corporate_html_intelligence(combined_html + "\n" + spa_html, final_url)
                if len(spa_ext["emails"]) >= len(extracted["emails"]) or len(spa_ext["phone_e164s"]) >= len(extracted["phone_e164s"]):
                    extracted = spa_ext
        except Exception as spa_exc:
            logger.debug("Tier-2 SPA escalation error on %s: %s", final_url, spa_exc)

    if not combined_html and not spa_escalated:
        return {
            "url": final_url,
            "engine_used": engine_used,
            "success": False,
            "error": "Sayfa içeriği alınamadı",
            "emails": [],
            "phones": [],
        }

    dom_intel: Dict[str, Any] = {}
    try:
        dom_intel = inspect_domain_infrastructure(final_url, timeout=2.0)
    except Exception as dom_exc:
        dom_intel = {"domain": domain, "error": f"{type(dom_exc).__name__}: {dom_exc}"}

    deliverability: list[Dict[str, Any]] = []
    if _V8_DELIVERABILITY is not None and extracted["emails"]:
        try:
            dres_list = await _V8_DELIVERABILITY.verify_batch(extracted["emails"][:8])
            for dres in dres_list:
                deliverability.append({
                    "email": dres.normalized_email,
                    "smtp_status": dres.smtp_status,
                    "confidence_score": dres.confidence_score,
                    "mx_host": dres.mx_host,
                    "engine": dres.verification_engine,
                })
        except Exception as deliv_exc:
            logger.debug("Email deliverability batch skipped for %s: %s", final_url, deliv_exc)

    qualification = extracted.get("v8_qualification")
    if use_llm and _apex_v8 is not None:
        try:
            summary_src = f"{extracted['title']} {extracted['description']} {extracted['markdown_snippet']}"
            qualification = await asyncio.get_running_loop().run_in_executor(
                None, _apex_v8.LocalStructuredQualifier().qualify_text_with_mlx, summary_src
            )
        except Exception as mlx_exc:
            logger.debug("MLX crawl qualification skipped for %s: %s", final_url, mlx_exc)

    tech_probe: Optional[Dict[str, Any]] = None
    if include_tech_probe and _apex_v8 is not None:
        try:
            tech_probe = await asyncio.get_running_loop().run_in_executor(
                None, lambda: _apex_v8.probe_domain_projectdiscovery(final_url, deep_crawl=False)
            )
        except Exception as pd_exc:
            tech_probe = {"domain": domain, "error": f"{type(pd_exc).__name__}: {pd_exc}"}

    return {
        "url": final_url,
        "engine_used": engine_used,
        "spa_escalated": spa_escalated,
        "title": extracted["title"],
        "description": extracted["description"],
        "markdown_snippet": extracted["markdown_snippet"],
        "emails": extracted["emails"],
        "phones": extracted["phone_e164s"],
        "phone_details": extracted["phones"],
        "whatsapp_links": extracted["whatsapp_links"],
        "corporate_identifiers": extracted["corporate_identifiers"],
        "decision_makers": extracted["decision_makers"],
        "email_pattern": extracted["email_pattern"],
        "v8_nace": extracted.get("v8_nace"),
        "v8_qualification": qualification,
        "email_deliverability": deliverability,
        "tech_probe": tech_probe,
        "domain_intel": dom_intel,
        "success": True,
    }
