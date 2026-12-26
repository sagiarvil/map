#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Apex V8 Global Industrial B2B Engine & Veri Bankası Fulfillment Orchestrator
=============================================================================
Target Repository : https://github.com/sagiarvil/map
Target Service    : https://htmlandhtml.com/veri-bankasi/

Drop-in V8 upgrade module bridging the 6 architectural bottlenecks in V7 Pro
(`industrial_engine.py`, `engine.py`, `export_xlsx.py`, `app.py`):

  [Engine 10] Global Corporate Graph Discovery
              - Common Crawl Columnar Parquet & Host Index via DuckDB httpfs
                (https://github.com/commoncrawl/cc-host-index)
              - GLEIF Golden Copy 3.49M+ Verified Legal Entities Stream
                (https://www.gleif.org/en/lei-data/gleif-golden-copy)
              - OpenStreetMap Industrial Landuse/Works C++ PBF Stream
                (https://github.com/osmcode/pyosmium)

  [Engine 11] Adaptive Cascade SPA & Obfuscation Crawler
              - Tier 1: Static HTTP/2 (`curl_cffi` / `httpx` + `selectolax`)
                + Native Cloudflare `data-cfemail` XOR Decoder
              - Tier 2: On-demand JS/SPA Escalation (`unclecode/crawl4ai`
                or `apify/crawlee-python`) with strict SSRF & robots.txt guards

  [Engine 12] Live Mailbox & Catch-All Deliverability Engine
              - Commercial-safe MIT Sidecar Bridge (`AfterShip/email-verifier`)
                or `reacherhq/check-if-email-exists` REST adapter
              - Native Asyncio Non-Sending SMTP `EHLO` -> Canary Catch-All ->
                `RCPT TO` State Machine with per-MX Token-Bucket Rate Limiting

  [Engine 13] Statistical Address NLP, Checksum & Semantic NACE HNSW Matcher
              - Turkish VKN (GİB Mod-10/9), MERSİS, EU VAT & ISO-17442 LEI
                mathematical checksums (`arthurdejong/python-stdnum` + native)
              - Global/Turkish OSB Address Parser (`openvenues/libpostal` + TR)
              - Sub-ms NACE Rev.2 Vector Index (`unum-cloud/usearch` HNSW)

  [Engine 14] Local Apple Silicon M4 MLX / `dottxt-ai/outlines` Qualifier
              - Zero-API-cost FSM/JSON-Schema structured B2B role & ISO/CE
                certificate extraction (`Qwen2.5-14B-Instruct-4bit`)

  [Engine 15] Veri Bankası Atomic Order Packager (`100 / 500 / 1000 / 5000`)
              - Enforces strict >=1 corporate phone + >=1 verified email quota
              - Exports `firmalar.xlsx`, `firmalar.csv`,
                `yeni_veri_birlestirme.json`, and zero-dependency Light-Mode
                single-file `Satis_Takip_CRM.html` with Smart Merge preservation
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import csv
import dataclasses
import datetime as dt
import hashlib
import html
import io
import ipaddress
import json
import logging
import math
import os
import pathlib
import random
import re
import socket
import sqlite3
import string
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

logger = logging.getLogger("apex_v8_engine")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("[%(asctime)s] [APEX-V8] %(levelname)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)

import glob
import importlib.util
import shutil
import subprocess

# ---------------------------------------------------------------------------
# Optional High-Performance Native Bindings (Graceful Progressive Enhancement)
# ---------------------------------------------------------------------------
try:
    import duckdb  # type: ignore
except ImportError:
    duckdb = None  # type: ignore

try:
    import osmium  # type: ignore  # https://github.com/osmcode/pyosmium
except ImportError:
    osmium = None  # type: ignore

try:
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig  # type: ignore
except ImportError:
    AsyncWebCrawler = None  # type: ignore

expand_address = None  # type: ignore
parse_address = None  # type: ignore
_LIBPOSTAL_INIT_DONE = False
_LIBPOSTAL_LOCK = threading.Lock()


def _has_libpostal_available() -> bool:
    if parse_address is not None:
        return True
    if importlib.util.find_spec("postal") is None:
        return False
    env_dir = os.environ.get("LIBPOSTAL_DATA_DIR", "").strip()
    if env_dir and pathlib.Path(env_dir).is_dir():
        return True
    for d in (
        str(pathlib.Path(__file__).resolve().parent / "data" / "libpostal"),
        "/opt/homebrew/share/libpostal",
        "/usr/local/share/libpostal",
        "/usr/share/libpostal",
        "/var/lib/libpostal",
        "/opt/libpostal",
    ):
        if pathlib.Path(d).is_dir():
            os.environ.setdefault("LIBPOSTAL_DATA_DIR", d)
            return True
    return False


def _ensure_libpostal_loaded() -> bool:
    global expand_address, parse_address, _LIBPOSTAL_INIT_DONE
    if _LIBPOSTAL_INIT_DONE:
        return parse_address is not None
    if not _has_libpostal_available():
        _LIBPOSTAL_INIT_DONE = True
        return False
    with _LIBPOSTAL_LOCK:
        if _LIBPOSTAL_INIT_DONE:
            return parse_address is not None
        try:
            from postal.expand import expand_address as _exp  # type: ignore
            from postal.parser import parse_address as _prs  # type: ignore
            expand_address = _exp
            parse_address = _prs
        except Exception:
            expand_address = None
            parse_address = None
        _LIBPOSTAL_INIT_DONE = True
    return parse_address is not None

try:
    from stdnum import lei as stdnum_lei  # type: ignore  # https://github.com/arthurdejong/python-stdnum
    from stdnum.eu import vat as stdnum_euvat  # type: ignore
except ImportError:
    stdnum_lei = None  # type: ignore
    stdnum_euvat = None  # type: ignore

try:
    from usearch.index import Index as USearchIndex  # type: ignore  # https://github.com/unum-cloud/usearch
except ImportError:
    USearchIndex = None  # type: ignore

try:
    import numpy as np  # type: ignore
except ImportError:
    np = None  # type: ignore

try:
    import xlsxwriter  # type: ignore
except ImportError:
    xlsxwriter = None  # type: ignore

try:
    import phonenumbers  # type: ignore
    from phonenumbers import PhoneNumberType  # type: ignore
except ImportError:
    phonenumbers = None  # type: ignore
    PhoneNumberType = None  # type: ignore

try:
    import dns.resolver  # type: ignore
except ImportError:
    dns = None  # type: ignore

# Lazy-loaded ML / Geo / Stealth package availability (avoids cold-import slowdown)
HAS_SCRAPLING = (
    importlib.util.find_spec("scrapling") is not None
    and importlib.util.find_spec("scrapling.fetchers") is not None
    and importlib.util.find_spec("browserforge") is not None
)
HAS_PATCHRIGHT = importlib.util.find_spec("patchright") is not None
HAS_FASTEMBED = importlib.util.find_spec("fastembed") is not None
HAS_MODEL2VEC = importlib.util.find_spec("model2vec") is not None
HAS_QUACKOSM = importlib.util.find_spec("quackosm") is not None
HAS_OVERTURE_SCHEMA = importlib.util.find_spec("overture.schema.places") is not None
HAS_DOCLING = importlib.util.find_spec("docling") is not None
HAS_MLX_LM = importlib.util.find_spec("mlx_lm") is not None


def resolve_external_binary(name: str) -> str:
    """Resolve an installed binary from PATH, persistent `sidecars/`, or Go's `~/go/bin`."""
    direct = shutil.which(name)
    if direct:
        return direct
    for cand in (
        pathlib.Path(__file__).resolve().parent / "sidecars" / name,
        pathlib.Path.home() / "go" / "bin" / name,
    ):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return ""


def _find_cached_hf_snapshot(repo_slug: str) -> str:
    """Return local cached HuggingFace snapshot directory if model.safetensors exists offline."""
    candidate_hubs: List[pathlib.Path] = []
    if os.environ.get("HF_HUB_CACHE"):
        candidate_hubs.append(pathlib.Path(os.environ["HF_HUB_CACHE"]))
    if os.environ.get("HF_HOME"):
        candidate_hubs.append(pathlib.Path(os.environ["HF_HOME"]) / "hub")
    candidate_hubs.append(pathlib.Path.home() / ".cache" / "huggingface" / "hub")
    slug_dir = f"models--{repo_slug.replace('/', '--')}"
    for base_hub in candidate_hubs:
        hub_dir = base_hub / slug_dir / "snapshots"
        for snap in sorted(glob.glob(str(hub_dir / "*")), reverse=True):
            snap_path = pathlib.Path(snap)
            if (snap_path / "model.safetensors").is_file() and (snap_path / "tokenizer.json").is_file():
                return str(snap_path)
    return ""


# ===========================================================================
# SECURITY & SANITIZATION PRIMITIVES (Compatible with sagiarvil/map engine.py)
# ===========================================================================

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

_DISPOSABLE_OR_JUNK_DOMAINS: Set[str] = {
    "example.com",
    "example.org",
    "test.com",
    "domain.com",
    "email.com",
    "sentry.io",
    "wixpress.com",
    "mailinator.com",
    "guerrillamail.com",
    "10minutemail.com",
    "tempmail.com",
    "yopmail.com",
    "sharklasers.com",
}

_FREE_CONSUMER_DOMAINS: Set[str] = {
    "gmail.com",
    "hotmail.com",
    "outlook.com",
    "yahoo.com",
    "icloud.com",
    "yandex.com",
    "yandex.com.tr",
    "windowslive.com",
    "mynet.com",
}

_CORPORATE_ROLE_PREFIXES: Set[str] = {
    "info",
    "iletisim",
    "contact",
    "satis",
    "sales",
    "export",
    "ihracat",
    "import",
    "satinalma",
    "purchasing",
    "procurement",
    "muhasebe",
    "finans",
    "teklif",
    "kurumsal",
    "merkez",
    "fabrika",
    "b2b",
    "office",
}


def csv_formula_safe(value: Any) -> str:
    """Prevent CSV/Excel formula injection (matches export_xlsx._csv_safe)."""
    if value is None:
        return ""
    text = str(value).strip()
    if text and text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def is_safe_public_ip(ip_str: str) -> bool:
    """Block RFC1918, loopback, link-local, multicast, CGNAT & cloud metadata IPs."""
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return False
    # Block AWS/GCP/Azure metadata IP explicitly
    if ip_str == "169.254.169.254":
        return False
    return True


def verify_ssrf_safe_url(url: str) -> Tuple[bool, str]:
    """Validate scheme (HTTPS/HTTP) and ensure all resolved DNS A/AAAA records are public."""
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception as exc:
        return False, f"invalid_url:{exc}"
    if parsed.scheme not in ("https", "http"):
        return False, "unsupported_scheme"
    host = parsed.hostname
    if not host:
        return False, "missing_host"
    if host.lower() in ("localhost", "metadata.google.internal"):
        return False, "blocked_host"
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror:
        return False, "dns_resolution_failed"
    for info in infos:
        ip_str = info[4][0]
        if not is_safe_public_ip(ip_str):
            return False, f"ssrf_blocked_private_ip:{ip_str}"
    return True, "ok"


# ===========================================================================
# ENGINE 10: GLOBAL CORPORATE GRAPH DISCOVERY (Common Crawl + GLEIF + Osmium)
# ===========================================================================


@dataclasses.dataclass
class DiscoveredCorporateEntity:
    source: str
    company_name: str
    website: str
    domain: str
    country_code: str
    city: str = ""
    district: str = ""
    address: str = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    lei_or_reg_id: str = ""
    raw_category: str = ""


class GlobalDiscoveryEngine:
    """
    Eliminates sagiarvil/map's 3-city Overture ceiling (`hubs[:3]`) and `crt.sh` 4s timeouts
    by combining Common Crawl S3 Parquet via DuckDB, GLEIF 3.49M Legal Entities, and PyOsmium.
    """

    DEFAULT_CC_CRAWL = "CC-MAIN-2026-38"

    def __init__(self, cc_crawl_id: str = DEFAULT_CC_CRAWL) -> None:
        self.cc_crawl_id = cc_crawl_id

    def build_commoncrawl_duckdb_sql(
        self,
        tld_suffix: str = "com.tr",
        url_keyword_regex: str = "iletisim|hakkimizda|contact|about|urunler|products",
        limit: int = 5000,
    ) -> str:
        """
        Parameterized DuckDB zero-copy S3 Parquet query over Common Crawl Columnar Index.
        Ref: https://commoncrawl.org/url-index & https://github.com/commoncrawl/cc-host-index
        """
        safe_tld = re.sub(r"[^a-z0-9.]", "", tld_suffix.lower()).lstrip(".")
        safe_regex = url_keyword_regex.replace("'", "")
        safe_limit = max(1, min(int(limit), 100_000))
        parquet_glob = (
            f"https://data.commoncrawl.org/cc-index/table/cc-main/warc/"
            f"crawl={self.cc_crawl_id}/subset=warc/*.parquet"
        )
        return f"""
INSTALL httpfs;
LOAD httpfs;
SET s3_region='us-east-1';
SELECT
    url_host_registered_domain AS domain,
     arbitrary(url_host_name) AS sample_host,
    COUNT(*) AS indexed_pages,
    arbitrary(url) AS contact_candidate_url
FROM read_parquet('{parquet_glob}')
WHERE url_host_tld = '{safe_tld}'
  AND fetch_status = 200
  AND content_mime_detected = 'text/html'
  AND regexp_matches(url_path, '(?i)({safe_regex})')
GROUP BY url_host_registered_domain
ORDER BY indexed_pages DESC
LIMIT {safe_limit};
""".strip()

    def query_commoncrawl_corporate_hosts(
        self,
        tld_suffix: str = "com.tr",
        url_keyword_regex: str = "iletisim|hakkimizda|contact|about",
        limit: int = 1000,
    ) -> List[DiscoveredCorporateEntity]:
        if duckdb is None:
            raise RuntimeError("duckdb>=1.4.0 / 2.0.0 gerekli (`pip install duckdb`).")
        sql = self.build_commoncrawl_duckdb_sql(tld_suffix, url_keyword_regex, limit)
        con = duckdb.connect(":memory:")
        try:
            rows = con.execute(sql).fetchall()
        finally:
            con.close()
        country_guess = "TR" if tld_suffix.endswith(".tr") else tld_suffix.split(".")[-1].upper()
        results: List[DiscoveredCorporateEntity] = []
        for domain, sample_host, _pages, _url in rows:
            if not domain or domain in _DISPOSABLE_OR_JUNK_DOMAINS:
                continue
            host = sample_host or domain
            results.append(
                DiscoveredCorporateEntity(
                    source=f"commoncrawl:{self.cc_crawl_id}",
                    company_name=domain.split(".")[0].replace("-", " ").title(),
                    website=f"https://{host}",
                    domain=domain.lower(),
                    country_code=country_guess,
                )
            )
        return results

    @staticmethod
    def parse_gleif_golden_copy_csv(
        csv_stream: Iterable[str],
        country_codes: Optional[Set[str]] = None,
        city_filter: Optional[str] = None,
        limit: int = 5000,
    ) -> List[DiscoveredCorporateEntity]:
        """
        Streams GLEIF Golden Copy Level-1 CSV records (3.49M+ active global legal entities).
        Ref: https://www.gleif.org/en/lei-data/gleif-golden-copy
        """
        reader = csv.DictReader(csv_stream)
        normalized_countries = {c.upper() for c in country_codes} if country_codes else None
        city_norm = city_filter.casefold().strip() if city_filter else None
        entities: List[DiscoveredCorporateEntity] = []

        for row in reader:
            status = (
                row.get("Registration.RegistrationStatus")
                or row.get("RegistrationStatus")
                or "ISSUED"
            )
            if status.upper() != "ISSUED":
                continue
            country = (
                row.get("Entity.LegalAddress.Country")
                or row.get("LegalAddress.Country")
                or ""
            ).upper()
            if normalized_countries and country not in normalized_countries:
                continue
            city = (
                row.get("Entity.LegalAddress.City")
                or row.get("LegalAddress.City")
                or ""
            ).strip()
            if city_norm and city_norm not in city.casefold():
                continue
            name = (
                row.get("Entity.LegalName")
                or row.get("LegalName")
                or ""
            ).strip()
            lei = (row.get("LEI") or "").strip()
            addr_line = (
                row.get("Entity.LegalAddress.FirstAddressLine")
                or row.get("LegalAddress.FirstAddressLine")
                or ""
            ).strip()
            postal = (
                row.get("Entity.LegalAddress.PostalCode")
                or row.get("LegalAddress.PostalCode")
                or ""
            ).strip()
            full_address = ", ".join(p for p in (addr_line, postal, city, country) if p)
            if not name:
                continue
            entities.append(
                DiscoveredCorporateEntity(
                    source="gleif:golden-copy",
                    company_name=name,
                    website="",
                    domain="",
                    country_code=country,
                    city=city,
                    address=full_address,
                    lei_or_reg_id=lei,
                    raw_category="GLEIF Verified Legal Entity",
                )
            )
            if len(entities) >= limit:
                break
        return entities

    @staticmethod
    def scan_osm_industrial_pbf(pbf_path: str, limit: int = 10000) -> List[DiscoveredCorporateEntity]:
        """
        C++ streaming extraction of factories, OSB parcels, and corporate offices via PyOsmium.
        Ref: https://github.com/osmcode/pyosmium
        """
        if osmium is None:
            raise RuntimeError("pyosmium kurulu değil (`pip install osmium`).")

        discovered: List[DiscoveredCorporateEntity] = []

        class _IndustrialHandler(osmium.SimpleHandler):  # type: ignore
            def _extract_tags(self, tags: Any, lon: Optional[float], lat: Optional[float]) -> None:
                if len(discovered) >= limit:
                    return
                name = tags.get("name")
                if not name:
                    return
                industrial_tag = (
                    tags.get("industrial")
                    or tags.get("man_made")
                    or tags.get("office")
                    or tags.get("craft")
                )
                if not industrial_tag and tags.get("landuse") != "industrial":
                    return
                website = tags.get("website") or tags.get("contact:website") or ""
                domain = urllib.parse.urlparse(website).netloc.lower().removeprefix("www.") if website else ""
                city = tags.get("addr:city") or tags.get("addr:province") or ""
                district = tags.get("addr:district") or tags.get("addr:suburb") or ""
                street = tags.get("addr:street") or ""
                housenumber = tags.get("addr:housenumber") or ""
                addr = ", ".join(p for p in (street, housenumber, district, city) if p)
                discovered.append(
                    DiscoveredCorporateEntity(
                        source="osm:pyosmium-pbf",
                        company_name=name,
                        website=website,
                        domain=domain,
                        country_code=(tags.get("addr:country") or "TR").upper(),
                        city=city,
                        district=district,
                        address=addr,
                        latitude=lat,
                        longitude=lon,
                        raw_category=str(industrial_tag or "industrial"),
                    )
                )

            def node(self, n: Any) -> None:
                lon = n.location.lon if n.location.valid() else None
                lat = n.location.lat if n.location.valid() else None
                self._extract_tags(n.tags, lon, lat)

            def area(self, a: Any) -> None:
                self._extract_tags(a.tags, None, None)

        handler = _IndustrialHandler()
        handler.apply_file(pbf_path, locations=True)
        return discovered

    @staticmethod
    def scan_osm_pbf_via_quackosm(pbf_path: str, limit: int = 10000) -> List[DiscoveredCorporateEntity]:
        """
        DuckDB + PyArrow columnar extraction of OSM PBF industrial/office/shop entities via `QuackOSM`.
        Ref: https://github.com/kraina-ai/quackosm
        """
        if not HAS_QUACKOSM:
            raise RuntimeError("quackosm kurulu değil (`pip install quackosm`).")
        import quackosm  # type: ignore

        tags_filter = {
            "industrial": True,
            "man_made": ["works", "factory"],
            "office": True,
            "craft": True,
            "landuse": ["industrial"],
        }
        with tempfile.TemporaryDirectory(prefix="quackosm_") as tmp_dir:
            gdf = quackosm.convert_pbf_to_geodataframe(
                pbf_path,
                tags_filter=tags_filter,
                explode_tags=True,
                keep_all_tags=True,
                ignore_cache=True,
                verbosity_mode="silent",
                working_directory=tmp_dir,
            )
        discovered: List[DiscoveredCorporateEntity] = []
        for _idx, row in gdf.iterrows():
            name = str(row.get("name") or "").strip()
            if not name:
                continue
            website = str(row.get("website") or row.get("contact:website") or "").strip()
            domain = urllib.parse.urlparse(website).netloc.lower().removeprefix("www.") if website else ""
            city = str(row.get("addr:city") or row.get("addr:province") or "").strip()
            district = str(row.get("addr:district") or row.get("addr:suburb") or "").strip()
            street = str(row.get("addr:street") or "").strip()
            housenumber = str(row.get("addr:housenumber") or "").strip()
            addr = ", ".join(p for p in (street, housenumber, district, city) if p)
            geom = row.get("geometry")
            lat = lon = None
            if geom is not None and not geom.is_empty:
                pt = geom.centroid
                lon, lat = round(float(pt.x), 6), round(float(pt.y), 6)
            raw_cat = str(
                row.get("industrial")
                or row.get("office")
                or row.get("craft")
                or row.get("man_made")
                or "industrial"
            ).strip()
            discovered.append(
                DiscoveredCorporateEntity(
                    source="osm:quackosm-duckdb",
                    company_name=name,
                    website=website,
                    domain=domain,
                    country_code=str(row.get("addr:country") or "TR").upper()[:2],
                    city=city,
                    district=district,
                    address=addr,
                    latitude=lat,
                    longitude=lon,
                    raw_category=raw_cat,
                )
            )
            if len(discovered) >= limit:
                break
        return discovered


# ===========================================================================
# ENGINE 11: ADAPTIVE CASCADE SPA & ANTI-OBFUSCATION CRAWLER
# ===========================================================================

_CFEMAIL_RE = re.compile(r'data-cfemail=["\']([0-9a-fA-F]{4,})["\']')
_EMAIL_EXTRACT_RE = re.compile(r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,24}\b")
_CHALLENGE_GATE_RE = re.compile(
    r"(?:cf-browser-verification|cf-chl-bypass|challenges\.cloudflare\.com/turnstile|"
    r"g-recaptcha|h-captcha|verify\s+you\s+are\s+human|attention\s+required!\s*\|\s*cloudflare)",
    re.I,
)
_SPA_SHELL_MARKERS = (
    'id="__next"',
    "__NEXT_DATA__",
    "__NUXT__",
    'id="root"></div>',
    'id="app"></div>',
    "ng-version=",
    "webpackJsonp",
)


def decode_cloudflare_cfemail(hex_payload: str) -> str:
    """Decode Cloudflare Email Address Obfuscation (`data-cfemail`) in pure Python."""
    clean = hex_payload.strip()
    if len(clean) < 4 or len(clean) % 2 != 0:
        return ""
    try:
        key = int(clean[:2], 16)
        chars = [chr(int(clean[i : i + 2], 16) ^ key) for i in range(2, len(clean), 2)]
        decoded = "".join(chars).strip().lower()
        return decoded if "@" in decoded else ""
    except ValueError:
        return ""


def extract_emails_with_deobfuscation(raw_html: str) -> List[str]:
    """Extract standard, mailto, URL-encoded, and Cloudflare-obfuscated emails from HTML."""
    found: Set[str] = set()
    unescaped = html.unescape(urllib.parse.unquote(raw_html))

    for cf_hex in _CFEMAIL_RE.findall(raw_html):
        decoded = decode_cloudflare_cfemail(cf_hex)
        if decoded:
            found.add(decoded)

    for match in _EMAIL_EXTRACT_RE.findall(unescaped):
        candidate = match.strip().lower().rstrip(".")
        domain = candidate.split("@", 1)[-1]
        if domain in _DISPOSABLE_OR_JUNK_DOMAINS:
            continue
        if any(candidate.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".css", ".js", ".woff2")):
            continue
        found.add(candidate)

    return sorted(found)


def needs_spa_escalation(raw_html: str, extracted_emails: Sequence[str], extracted_phones: Sequence[str]) -> bool:
    """
    Determine if a corporate page requires Tier-2 JS rendering (`Crawl4AI` / `Scrapling`).
    Escalates ONLY when contacts are missing AND DOM exhibits SPA hydration shells (and never on CAPTCHA gates).
    """
    if _CHALLENGE_GATE_RE.search(raw_html):
        return False
    if extracted_emails and extracted_phones:
        return False
    stripped_len = len(re.sub(r"<[^>]+>", "", raw_html).strip())
    if stripped_len < 350:
        return True
    return any(marker in raw_html for marker in _SPA_SHELL_MARKERS)


class AdaptiveCascadeCrawler:
    """
    Tier-1 Static HTTP -> Tier-2A Headless JS (`unclecode/crawl4ai` + Patchright)
    -> Tier-2B Adaptive Fetcher (`D4Vinci/Scrapling`).
    Preserves `robots.txt` compliance, challenge stops, and SSRF private-network blocking.
    """

    def __init__(self, user_agent: str = "HTMLandHTML-LeadIntelBot/8.0 (+https://htmlandhtml.com)") -> None:
        self.user_agent = user_agent
        self._robots_cache: Dict[str, urllib.robotparser.RobotFileParser] = {}

    def is_allowed_by_robots(self, url: str) -> bool:
        parsed = urllib.parse.urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        rp = self._robots_cache.get(origin)
        if rp is None:
            rp = urllib.robotparser.RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            ok, _reason = verify_ssrf_safe_url(robots_url)
            if not ok:
                return False
            try:
                req = urllib.request.Request(robots_url, headers={"User-Agent": self.user_agent})
                with urllib.request.urlopen(req, timeout=4.0) as resp:
                    if resp.status == 200:
                        rp.parse(resp.read().decode("utf-8", errors="ignore").splitlines())
                    else:
                        rp.allow_all = True  # type: ignore[attr-defined]
            except Exception:
                rp.allow_all = True  # type: ignore[attr-defined]
            self._robots_cache[origin] = rp
        return rp.can_fetch(self.user_agent, url)

    async def _fetch_via_scrapling(self, url: str, prefer_stealth: bool = False) -> Tuple[str, str]:
        """Run D4Vinci/Scrapling Fetcher or StealthyFetcher safely in thread executor."""
        if not HAS_SCRAPLING:
            return "", ""

        def _sync_scrapling() -> Tuple[str, str]:
            from scrapling.fetchers import Fetcher, StealthyFetcher  # type: ignore

            if prefer_stealth:
                page = StealthyFetcher.fetch(url, headless=True, network_idle=True, timeout=15000)
                eng = "tier2_scrapling_patchright"
            else:
                page = Fetcher.get(url, timeout=10, stealthy_headers=True)
                eng = "tier2_scrapling_http"
            raw_html = getattr(page, "html_content", None)
            if raw_html:
                html_out = str(raw_html)
            else:
                raw_body = getattr(page, "body", b"")
                html_out = raw_body.decode("utf-8", errors="ignore") if isinstance(raw_body, (bytes, bytearray)) else str(raw_body or "")
            return html_out, eng

        loop = asyncio.get_running_loop()
        return await asyncio.wait_for(loop.run_in_executor(None, _sync_scrapling), timeout=20.0)

    async def fetch_with_spa_fallback(
        self,
        url: str,
        static_html: Optional[str] = None,
        prefer_stealth: bool = False,
    ) -> Dict[str, Any]:
        ok, reason = verify_ssrf_safe_url(url)
        if not ok:
            return {"url": url, "tier": "blocked", "reason": reason, "emails": [], "html": ""}
        if not self.is_allowed_by_robots(url):
            return {"url": url, "tier": "robots_disallowed", "reason": "robots_txt", "emails": [], "html": ""}

        html_doc = static_html or ""
        if not html_doc:
            req = urllib.request.Request(url, headers={"User-Agent": self.user_agent})
            try:
                loop = asyncio.get_running_loop()
                html_doc = await loop.run_in_executor(
                    None,
                    lambda: urllib.request.urlopen(req, timeout=10.0).read().decode("utf-8", errors="ignore"),
                )
            except Exception as exc:
                return {"url": url, "tier": "static_error", "reason": str(exc), "emails": [], "html": ""}

        if _CHALLENGE_GATE_RE.search(html_doc):
            return {"url": url, "tier": "challenge_blocked", "reason": "anti_bot_gate", "emails": [], "html": html_doc}

        emails = extract_emails_with_deobfuscation(html_doc)
        if not prefer_stealth and not needs_spa_escalation(html_doc, emails, []):
            return {"url": url, "tier": "tier1_static", "reason": "ok", "emails": emails, "html": html_doc}

        # Tier-2A Escalation via Crawl4AI (Apache-2.0: https://github.com/unclecode/crawl4ai)
        rendered_html = html_doc
        merged_emails = set(emails)
        tier_used = "tier1_static_spa_detected"
        reason_out = "ok"

        if AsyncWebCrawler is not None:
            try:
                browser_cfg = BrowserConfig(headless=True, text_mode=True)
                run_cfg = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, page_timeout=15000)
                async with AsyncWebCrawler(config=browser_cfg) as crawler:
                    result = await crawler.arun(url=url, config=run_cfg)
                    candidate_html = getattr(result, "html", "") or ""
                    if _CHALLENGE_GATE_RE.search(candidate_html):
                        return {"url": url, "tier": "challenge_blocked", "reason": "anti_bot_gate", "emails": sorted(merged_emails), "html": candidate_html}
                    if candidate_html:
                        rendered_html = candidate_html
                        merged_emails |= set(extract_emails_with_deobfuscation(candidate_html))
                        tier_used = "tier2_crawl4ai_spa"
            except Exception as exc:
                reason_out = f"crawl4ai:{type(exc).__name__}"

        # Tier-2B Adaptive Escalation via Scrapling if Crawl4AI was absent or yielded no emails
        if (prefer_stealth or not merged_emails) and HAS_SCRAPLING:
            try:
                sc_html, sc_eng = await self._fetch_via_scrapling(url, prefer_stealth=prefer_stealth)
                if sc_html and not _CHALLENGE_GATE_RE.search(sc_html):
                    rendered_html = sc_html
                    merged_emails |= set(extract_emails_with_deobfuscation(sc_html))
                    tier_used = sc_eng if tier_used != "tier2_crawl4ai_spa" else f"{tier_used}+{sc_eng}"
            except Exception as exc:
                reason_out = f"{reason_out}+scrapling:{type(exc).__name__}".strip("+")

        return {
            "url": url,
            "tier": tier_used,
            "reason": reason_out,
            "emails": sorted(merged_emails),
            "html": rendered_html,
        }


# ===========================================================================
# ENGINE 12: LIVE MAILBOX & CATCH-ALL DELIVERABILITY ENGINE
# ===========================================================================


@dataclasses.dataclass
class EmailDeliverabilityResult:
    email: str
    normalized_email: str
    domain: str
    syntax_valid: bool
    is_corporate_domain: bool
    is_role_account: bool
    mx_host: str
    smtp_status: str  # deliverable | catch_all | undeliverable | greylisted_or_blocked | mx_only_valid
    confidence_score: float  # 0.0 .. 1.0
    verification_engine: str


class LiveDeliverabilityEngine:
    """
    Replaces `validate_and_normalize_email(..., check_deliverability=False)` in `industrial_engine.py`.
    Supports:
      1. MIT-licensed `AfterShip/email-verifier` microservice (`http://127.0.0.1:8089/v1/verify`)
      2. `reacherhq/check-if-email-exists` REST sidecar (`http://127.0.0.1:8080/v0/check_email`)
      3. Native Asyncio Non-Sending SMTP `EHLO` + Catch-All Canary + `RCPT TO` probe
    """

    def __init__(
        self,
        aftership_sidecar_url: str = "",
        reacher_sidecar_url: str = "",
        helo_domain: str = "verify.htmlandhtml.com",
        sender_probe: str = "postmaster@htmlandhtml.com",
        enable_direct_smtp_probe: bool = False,
        smtp_timeout: float = 7.0,
    ) -> None:
        self.aftership_sidecar_url = aftership_sidecar_url.rstrip("/")
        self.reacher_sidecar_url = reacher_sidecar_url.rstrip("/")
        self.helo_domain = helo_domain
        self.sender_probe = sender_probe
        self.enable_direct_smtp_probe = enable_direct_smtp_probe
        self.smtp_timeout = smtp_timeout
        self._mx_cache: Dict[str, Tuple[str, str]] = {}
        self._domain_locks: Dict[str, asyncio.Semaphore] = {}

    def resolve_primary_mx(self, domain: str) -> Tuple[str, str]:
        """Returns (status, primary_mx_host). Status in {'mx', 'null_mx', 'no_mx', 'nxdomain'}."""
        cached = self._mx_cache.get(domain)
        if cached is not None:
            return cached

        if dns is not None:
            try:
                answers = dns.resolver.resolve(domain, "MX", lifetime=4.0)
                records = sorted(
                    [(int(r.preference), str(r.exchange).rstrip(".")) for r in answers],
                    key=lambda x: x[0],
                )
                if not records or records[0][1] in ("", "."):
                    res = ("null_mx", "")
                else:
                    res = ("mx", records[0][1])
            except dns.resolver.NXDOMAIN:
                res = ("nxdomain", "")
            except Exception:
                res = ("no_mx", "")
        else:
            # Fallback to A-record existence check if dnspython is absent
            try:
                socket.gethostbyname(domain)
                res = ("mx", domain)
            except socket.gaierror:
                res = ("nxdomain", "")

        self._mx_cache[domain] = res
        return res

    async def _smtp_rcpt_probe(self, mx_host: str, target_email: str, domain: str) -> str:
        """
        RFC-5321 non-sending SMTP verification with Catch-All canary check.
        Never issues DATA command; closes cleanly with QUIT after RCPT TO.
        """
        sem = self._domain_locks.setdefault(mx_host, asyncio.Semaphore(2))
        async with sem:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(mx_host, 25), timeout=self.smtp_timeout
                )
            except Exception:
                return "greylisted_or_blocked"

            async def _cmd(line: Optional[str] = None) -> Tuple[int, str]:
                if line is not None:
                    writer.write((line + "\r\n").encode("utf-8"))
                    await writer.drain()
                resp_lines: List[str] = []
                code = 0
                while True:
                    raw = await asyncio.wait_for(reader.readline(), timeout=self.smtp_timeout)
                    if not raw:
                        break
                    decoded = raw.decode("utf-8", errors="ignore").rstrip("\r\n")
                    resp_lines.append(decoded)
                    if len(decoded) >= 3 and decoded[:3].isdigit():
                        code = int(decoded[:3])
                        if len(decoded) == 3 or decoded[3] == " ":
                            break
                    else:
                        break
                return code, "\n".join(resp_lines)

            try:
                banner_code, _ = await _cmd(None)
                if banner_code != 220:
                    return "greylisted_or_blocked"
                ehlo_code, _ = await _cmd(f"EHLO {self.helo_domain}")
                if ehlo_code not in (250, 220):
                    await _cmd(f"HELO {self.helo_domain}")

                mail_code, _ = await _cmd(f"MAIL FROM:<{self.sender_probe}>")
                if mail_code != 250:
                    return "greylisted_or_blocked"

                # Step 1: Canary probe for Catch-All detection
                rand_token = "".join(random.choices(string.ascii_lowercase + string.digits, k=18))
                canary_addr = f"canary-{rand_token}@{domain}"
                canary_code, _ = await _cmd(f"RCPT TO:<{canary_addr}>")
                if canary_code == 250:
                    await _cmd("QUIT")
                    return "catch_all"

                # Step 2: Real target mailbox RCPT TO probe
                rcpt_code, _ = await _cmd(f"RCPT TO:<{target_email}>")
                await _cmd("QUIT")
                if rcpt_code == 250:
                    return "deliverable"
                if rcpt_code in (550, 551, 553, 554):
                    return "undeliverable"
                return "greylisted_or_blocked"
            except Exception:
                return "greylisted_or_blocked"
            finally:
                try:
                    writer.close()
                    await writer.wait_closed()
                except Exception as close_exc:
                    logger.debug("SMTP stream cleanup ignored: %s", close_exc)

    def sidecar_healthy(self, timeout: float = 1.2) -> bool:
        """Return True if the AfterShip Go sidecar responds healthy on /healthz."""
        if not self.aftership_sidecar_url:
            return False
        try:
            with urllib.request.urlopen(f"{self.aftership_sidecar_url}/healthz", timeout=timeout) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _call_aftership_sidecar(self, email_addr: str) -> Optional[Tuple[str, float, str]]:
        if not self.aftership_sidecar_url:
            return None
        url = f"{self.aftership_sidecar_url}/v1/verify?email={urllib.parse.quote(email_addr)}"
        try:
            with urllib.request.urlopen(url, timeout=8.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            syntax_valid = (data.get("syntax") or {}).get("valid", True)
            if not syntax_valid:
                return ("undeliverable", 0.0, "aftership-go-mit")
            reachable = data.get("reachable", "unknown")
            has_mx = bool(data.get("has_mx_records", False))
            is_catch_all = bool((data.get("smtp") or {}).get("catch_all", False))
            if not has_mx:
                return ("undeliverable", 0.0, "aftership-go-mit")
            if is_catch_all:
                return ("catch_all", 0.74, "aftership-go-mit")
            if reachable == "yes":
                return ("deliverable", 0.98, "aftership-go-mit")
            if reachable == "no":
                return ("undeliverable", 0.02, "aftership-go-mit")
            return ("mx_only_valid", 0.68, "aftership-go-mit")
        except Exception:
            return None

    async def verify_email(self, raw_email: str) -> EmailDeliverabilityResult:
        clean = raw_email.strip().lower()
        if not _EMAIL_EXTRACT_RE.fullmatch(clean):
            return EmailDeliverabilityResult(
                email=raw_email,
                normalized_email=clean,
                domain="",
                syntax_valid=False,
                is_corporate_domain=False,
                is_role_account=False,
                mx_host="",
                smtp_status="undeliverable",
                confidence_score=0.0,
                verification_engine="syntax-gate",
            )

        local_part, domain = clean.split("@", 1)
        if domain in _DISPOSABLE_OR_JUNK_DOMAINS:
            return EmailDeliverabilityResult(
                email=raw_email,
                normalized_email=clean,
                domain=domain,
                syntax_valid=True,
                is_corporate_domain=False,
                is_role_account=False,
                mx_host="",
                smtp_status="undeliverable",
                confidence_score=0.0,
                verification_engine="disposable-gate",
            )

        is_corp = domain not in _FREE_CONSUMER_DOMAINS
        is_role = local_part in _CORPORATE_ROLE_PREFIXES

        loop = asyncio.get_running_loop()
        sidecar_hit = await loop.run_in_executor(None, self._call_aftership_sidecar, clean)
        if sidecar_hit is not None:
            status, score, eng = sidecar_hit
            return EmailDeliverabilityResult(
                email=raw_email,
                normalized_email=clean,
                domain=domain,
                syntax_valid=True,
                is_corporate_domain=is_corp,
                is_role_account=is_role,
                mx_host="sidecar-verified",
                smtp_status=status,
                confidence_score=score,
                verification_engine=eng,
            )

        mx_state, mx_host = self.resolve_primary_mx(domain)
        if mx_state in ("nxdomain", "null_mx", "no_mx"):
            return EmailDeliverabilityResult(
                email=raw_email,
                normalized_email=clean,
                domain=domain,
                syntax_valid=True,
                is_corporate_domain=is_corp,
                is_role_account=is_role,
                mx_host="",
                smtp_status="undeliverable",
                confidence_score=0.0,
                verification_engine="dns-mx-gate",
            )

        if self.enable_direct_smtp_probe and mx_host:
            smtp_state = await self._smtp_rcpt_probe(mx_host, clean, domain)
            score_map = {
                "deliverable": 0.97,
                "catch_all": 0.75,
                "greylisted_or_blocked": 0.65,
                "undeliverable": 0.0,
            }
            return EmailDeliverabilityResult(
                email=raw_email,
                normalized_email=clean,
                domain=domain,
                syntax_valid=True,
                is_corporate_domain=is_corp,
                is_role_account=is_role,
                mx_host=mx_host,
                smtp_status=smtp_state,
                confidence_score=score_map.get(smtp_state, 0.65),
                verification_engine="native-async-smtp",
            )

        base_score = 0.78 if is_corp else 0.58
        return EmailDeliverabilityResult(
            email=raw_email,
            normalized_email=clean,
            domain=domain,
            syntax_valid=True,
            is_corporate_domain=is_corp,
            is_role_account=is_role,
            mx_host=mx_host,
            smtp_status="mx_only_valid",
            confidence_score=base_score,
            verification_engine="dns-mx-verified",
        )

    async def verify_batch(self, emails: Sequence[str], concurrency: int = 12) -> List[EmailDeliverabilityResult]:
        """Verify multiple corporate emails concurrently without duplicates while preserving order."""
        sem = asyncio.Semaphore(max(1, min(24, concurrency)))
        unique: List[str] = []
        seen: Set[str] = set()
        for em in emails:
            clean = str(em or "").strip().lower()
            if clean and clean not in seen:
                seen.add(clean)
                unique.append(clean)

        async def _one(addr: str) -> EmailDeliverabilityResult:
            async with sem:
                return await self.verify_email(addr)

        if not unique:
            return []
        return list(await asyncio.gather(*(_one(e) for e in unique)))


def normalize_and_verify_phone(raw_phone: str, default_region: str = "TR") -> Optional[Dict[str, Any]]:
    """
    Normalizes corporate fixed & business-published mobile lines to ITU-T E.164.
    Uses Google `libphonenumber` when available, with strict TR/E.164 fallback.
    """
    cleaned = re.sub(r"[^\d+]", "", raw_phone.strip())
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]

    if phonenumbers is not None:
        try:
            parsed = phonenumbers.parse(cleaned, default_region)
            if not phonenumbers.is_valid_number(parsed):
                return None
            e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
            intl = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
            num_type = phonenumbers.number_type(parsed)
            is_mobile = num_type in (
                PhoneNumberType.MOBILE,
                PhoneNumberType.FIXED_LINE_OR_MOBILE,
            )
            if e164.startswith("+90"):
                is_mobile = bool(re.fullmatch(r"\+905\d{9}", e164))
            wa_url = f"https://wa.me/{e164.lstrip('+')}" if is_mobile else ""
            return {
                "e164": e164,
                "international": intl,
                "line_type": "MOBILE" if is_mobile else "FIXED_LINE",
                "whatsapp_url": wa_url,
            }
        except Exception:
            return None

    # Deterministic fallback when `phonenumbers` is not installed in environment
    digits = re.sub(r"\D", "", cleaned)
    if default_region == "TR":
        if len(digits) == 10 and digits[0] in "23458":
            digits = "90" + digits
        elif len(digits) == 11 and digits.startswith("0") and digits[1] in "23458":
            digits = "90" + digits[1:]
    if len(digits) < 10 or len(digits) > 15:
        return None
    e164 = "+" + digits
    is_tr_mobile = bool(re.fullmatch(r"\+905\d{9}", e164))
    return {
        "e164": e164,
        "international": e164,
        "line_type": "MOBILE" if is_tr_mobile else "FIXED_LINE",
        "whatsapp_url": f"https://wa.me/{digits}" if is_tr_mobile else "",
    }


# ===========================================================================
# ENGINE 13: TAX/REGISTRY CHECKSUM, LIBPOSTAL ADDRESS NLP & USEARCH HNSW NACE
# ===========================================================================


def verify_turkish_vkn_checksum(vkn: str) -> bool:
    """
    Official GİB (Gelir İdaresi Başkanlığı) 10-digit Vergi Kimlik Numarası (VKN)
    Mod-10 / Power-of-2Checksum verification. Eliminates regex false positives!
    """
    digits = re.sub(r"\D", "", vkn)
    if len(digits) != 10:
        return False
    # Reject trivial uniform strings like 0000000000
    if len(set(digits)) == 1:
        return False
    total = 0
    for i in range(9):
        d = int(digits[i])
        tmp = (d + (9 - i)) % 10
        if tmp == 9:
            val = 9
        else:
            val = (tmp * (2 ** (9 - i))) % 9
        total += val
    check_digit = (10 - (total % 10)) % 10
    return check_digit == int(digits[9])


def verify_mersis_number(mersis: str) -> bool:
    """Validates 16-digit Turkish MERSİS numbers wrapping a valid 10-digit VKN."""
    digits = re.sub(r"\D", "", mersis)
    if len(digits) != 16 or not digits.startswith("0"):
        return False
    embedded_vkn = digits[1:11]
    suffix = digits[11:]
    return verify_turkish_vkn_checksum(embedded_vkn) and suffix in ("00015", "00016", "00017", "00018", "00019", "00001") or (
        verify_turkish_vkn_checksum(embedded_vkn) and suffix.isdigit()
    )


def validate_corporate_identifier(identifier: str) -> Dict[str, Any]:
    """
    Unified validator for Turkish VKN, MERSİS, ISO-17442 LEI, and EU VAT IDs.
    Uses `arthurdejong/python-stdnum` when installed + native GİB VKN math.
    """
    compact = re.sub(r"[\s\-]", "", identifier.strip()).upper()
    if re.fullmatch(r"\d{10}", compact):
        ok = verify_turkish_vkn_checksum(compact)
        return {"id": compact, "type": "TR_VKN", "valid": ok}
    if re.fullmatch(r"0\d{15}", compact):
        ok = verify_mersis_number(compact)
        return {"id": compact, "type": "TR_MERSIS", "valid": ok}
    if len(compact) == 20 and compact.isalnum():
        if stdnum_lei is not None:
            ok = bool(stdnum_lei.is_valid(compact))
        else:
            # ISO 7064 Mod 97-10 check
            rearranged = compact[4:] + compact[:4]
            numeric = "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in rearranged)
            ok = int(numeric) % 97 == 1
        return {"id": compact, "type": "ISO_LEI", "valid": ok}
    if stdnum_euvat is not None and len(compact) >= 8 and compact[:2].isalpha():
        return {"id": compact, "type": "EU_VAT", "valid": bool(stdnum_euvat.is_valid(compact))}
    return {"id": compact, "type": "UNKNOWN", "valid": False}


def _tr_title(text: str) -> str:
    """Turkish-aware title casing preserving dotted/dotless İ/I/ı/i."""
    words: List[str] = []
    for tok in (text or "").split():
        first, rest = tok[0], tok[1:]
        first_up = "İ" if first in ("i", "İ") else ("I" if first in ("ı", "I") else first.upper())
        rest_low = rest.replace("I", "ı").replace("İ", "i").lower()
        words.append(first_up + rest_low)
    return " ".join(words)


_TR_OSB_PATTERNS = re.compile(
    r"(?:^|\b)([a-zA-ZçğıöşüÇĞİÖŞÜ0-9.\s]{0,40}?(?:organize\s+sanayi\s+bölgesi|osb|küçük\s+sanayi\s+sitesi|sanayi\s+sitesi))\b",
    re.IGNORECASE,
)
_TR_POSTAL_RE = re.compile(r"\b(?:0[1-9]|[1-7]\d|8[01])\d{3}\b(?!\s*(?:sokak|sok\.?|sk\.?|cadde|cad\.?|cd\.?))", re.IGNORECASE)
_TR_SLASH_CITY_RE = re.compile(
    r"([A-Za-zÇĞİÖŞÜçğıöşü]{2,25})\s*/\s*([A-Za-zÇĞİÖŞÜçğıöşü]{2,25})\s*$"
)


def normalize_b2b_address(raw_address: str) -> Dict[str, str]:
    """
    Parses street/industrial addresses via `openvenues/libpostal` C NLP library if present,
    augmented with Turkish OSB (Organize Sanayi Bölgesi) & İl/İlçe structural extraction.
    """
    clean = re.sub(r"\s+", " ", (raw_address or "")).strip()
    parsed_dict: Dict[str, str] = {
        "normalized": clean,
        "industrial_zone": "",
        "postcode": "",
        "city": "",
        "district": "",
        "parser_engine": "regex-fallback",
    }
    if not clean:
        return parsed_dict

    osb_match = _TR_OSB_PATTERNS.search(clean)
    if osb_match:
        parsed_dict["industrial_zone"] = _tr_title(osb_match.group(1).strip())

    postal_match = _TR_POSTAL_RE.search(clean)
    if postal_match:
        parsed_dict["postcode"] = postal_match.group(0)

    if _ensure_libpostal_loaded() and parse_address is not None:
        components = dict((label, val) for val, label in parse_address(clean))
        state_val = str(components.get("state") or "").strip()
        city_val = str(components.get("city") or "").strip()
        sub_val = str(components.get("city_district") or components.get("suburb") or "").strip()
        # In libpostal Turkish parses, `state` often captures İl (e.g. Bursa) while `city` captures İlçe (e.g. Nilüfer).
        if state_val:
            parsed_dict["city"] = _tr_title(state_val)
            dist_cand = sub_val or (city_val if city_val.casefold() != state_val.casefold() else "")
            parsed_dict["district"] = _tr_title(dist_cand) if dist_cand else ""
        else:
            parsed_dict["city"] = _tr_title(city_val) if city_val else ""
            parsed_dict["district"] = _tr_title(sub_val) if sub_val else ""
        parsed_dict["postcode"] = str(components.get("postcode") or parsed_dict["postcode"]).strip()
        parsed_dict["parser_engine"] = "libpostal-c"
        if expand_address is not None:
            expansions = expand_address(clean)
            if expansions:
                parsed_dict["normalized"] = expansions[0]

    # Resolve Turkish slash convention ("... Nilüfer / Bursa") if libpostal merged them or left city empty
    if "/" in parsed_dict["city"] or not parsed_dict["city"]:
        slash_match = _TR_SLASH_CITY_RE.search(clean)
        if slash_match:
            parsed_dict["district"] = _tr_title(slash_match.group(1).strip())
            parsed_dict["city"] = _tr_title(slash_match.group(2).strip())
    return parsed_dict


# Core Industrial & B2B NACE Rev.2 Reference Taxonomy (42 Turkish & Multilingual Sectors)
DEFAULT_NACE_CATALOG: List[Tuple[str, str, str]] = [
    ("08.11", "Süs ve yapı taşları, kireç taşı, alçı taşı çıkarımı", "mermer granit doğaltaş traverten ocak taş işleme marble stone"),
    ("10.71", "Fırın ve unlu mamuller imalatı", "ekmek unlu mamul pastane gıda fırın bisküvi bakery pastry"),
    ("13.20", "Dokuma tekstil ürünleri imalatı", "tekstil kumaş dokuma iplik boyahane apre örme fabric weaving textile"),
    ("14.13", "Diğer dış giyim eşyası imalatı", "hazır giyim konfeksiyon moda tekstil ceket pantolon elbise apparel garment"),
    ("15.20", "Ayakkabı imalatı", "ayakkabı bot deri saraciye taban çanta kundura footwear shoes leather"),
    ("16.23", "Bina doğraması ve marangozluk ürünleri imalatı", "ahşap mobilya mutfak banyo kapı dolap marangoz kereste parke woodworking cabinetry"),
    ("18.12", "Diğer matbaacılık ve baskı hizmetleri", "matbaa ofset dijital baskı etiket kutu kartvizit promosyon printing"),
    ("20.42", "Parfüm, kozmetik ve tuvalet müstahzarları imalatı", "kozmetik parfüm krem sabun deterjan kimya temizlik ürünü cosmetics"),
    ("22.22", "Plastik ambalaj malzemeleri imalatı", "plastik ambalaj paketleme poşet pet şişe streç film thermoform packaging"),
    ("25.11", "Metal yapı ve yapı parçaları imalatı", "çelik konstrüksiyon metal sac işleme lazer kesim profil demir ferforje steel"),
    ("25.62", "Metallerin makinede işlenmesi (Talaşlı imalat)", "cnc torna freze talaşlı imalat kalıp döküm taşlama metal işleme machining"),
    ("27.12", "Elektrik dağıtım ve kontrol cihazları imalatı", "elektrik pano şalt otomasyon trafo kablo aydınlatma switchgear electrical"),
    ("28.29", "Diğer genel amaçlı makinelerin imalatı", "endüstriyel makina konveyör paketleme hattı hidrolik pnömatik kompresör machinery"),
    ("28.30", "Tarım ve ormancılık makineleri imalatı", "tarım makina traktör biçerdöver sulama pulluk ekipman agricultural machinery"),
    ("31.01", "Büro ve mağaza mobilyaları imalatı", "ofis mobilya otel mobilyası mağaza raf koltuk kanepe masa sandalye furniture"),
    ("32.12", "Mücevher ve benzeri eşyaların imalatı", "kuyumcu altın gümüş pırlanta mücevher takı saat jewelry gold"),
    ("32.50", "Tıbbi ve dişçilik ile ilgili araç ve gereçlerin imalatı", "medikal tıbbi cihaz ortopedi protez laboratuvar diş malzemesi medical device"),
    ("35.11", "Elektrik enerjisi üretimi (Güneş ve yenilenebilir enerji)", "güneş enerjisi solar ges fotovoltaik panel inverter rüzgar yenilenebilir enerji"),
    ("38.32", "Tasfiye edilmiş malzemelerin geri kazanımı", "geri dönüşüm hurda atık plastik kağıt metal bertaraf recycling"),
    ("41.20", "İkamet amaçlı olan veya olmayan binaların inşaatı", "inşaat müteahhit konut proje taahhüt şantiye yapı hafriyat construction contractor"),
    ("43.39", "Diğer bina tamamlama ve bitirme işleri", "tadilat dekorasyon boya alçıpan mantolama cephe iç mekan renovation interior"),
    ("45.20", "Motorlu kara taşıtlarının bakım ve onarımı", "otomotiv oto servis tamir yedek parça lastik kaporta boya automotive service"),
    ("46.21", "Tahıl, işlenmemiş tütün, tohum ve hayvan yemi toptan ticareti", "hububat bakliyat tahıl buğday arpa mısır yem gübre zirai tarım toptan agro"),
    ("46.39", "Gıda, içecek ve tütün toptan ticareti", "toptan gıda şarküteri bakkal market tedarik zeytinyağı kahve çay wholesale food"),
    ("46.73", "Ağaç, inşaat malzemesi ve sıhhi teçhizat toptan ticareti", "yapı market hırdavat nalbur seramik vitrifiye çimento boya armatür building supplies"),
    ("47.59", "Belirli bir mala tahsis edilmiş mağazalarda mobilya, aydınlatma vb.", "avize aydınlatma lamba halı perde ev dekorasyon züccaciye lighting carpet"),
    ("49.41", "Kara yolu ile yük taşımacılığı (Lojistik & Nakliye)", "lojistik nakliye taşımacılık kargo tır kamyon filosu uluslararası taşıma logistics"),
    ("52.10", "Depolama ve ambarlama (Soğuk zincir & Gümrük)", "depolama antrepo gümrükleme soğuk hava deposu lojistik merkez warehousing"),
    ("55.10", "Oteller ve benzer konaklama yerleri", "otel konaklama tatil köyü butik otel resort turizm rezervasyon hotel hospitality"),
    ("56.10", "Lokantalar ve seyyar yemek hizmeti faaliyetleri", "restoran lokanta kebap yemek kafe catering fast food bistro restaurant"),
    ("62.01", "Bilgisayar programlama faaliyetleri", "yazılım erp crm saas mobil uygulama yapay zeka web tasarım bulut siber yazılım"),
    ("68.31", "Gayrimenkul acenteleri (Emlak & Yatırım)", "emlak gayrimenkul danışmanlık arsa konut kiralama satış real estate"),
    ("69.10", "Hukuk faaliyetleri (Avukatlık & Hukuk Bürosu)", "avukatlık hukuk bürosu arabuluculuk ticaret hukuku danışmanlık legal law firm"),
    ("69.20", "Muhasebe, defter tutma, denetim ve vergi danışmanlığı", "mali müşavir smmm ymm muhasebe vergi denetim finans danışmanlık accounting"),
    ("71.11", "Mimarlık faaliyetleri", "mimarlık iç mimarlık tasarım dekorasyon proje çizim rölöve architecture design"),
    ("71.12", "Mühendislik faaliyetleri ve teknik danışmanlık", "mühendislik statik elektrik makina mekanik zemin etüdü proje ofisi engineering"),
    ("73.11", "Reklam ajansları ve dijital pazarlama", "reklam ajansı seo dijital pazarlama sosyal medya prodüksiyon medya media agency"),
    ("80.10", "Özel güvenlik faaliyetleri (OSGB & Yangın Sistemleri)", "güvenlik kamera alarm yangın söndürme isg osgb iş güvenliği security"),
    ("81.21", "Binaların genel temizliği ve tesis yönetimi", "temizlik şirketi dış cephe temizliği dezenfeksiyon ilaçlama haşere tesis yönetimi"),
    ("82.30", "Kongre ve ticari fuarların düzenlenmesi", "fuar stand organizasyon kongre etkinlik davet catering event management"),
    ("85.59", "Başka yerde sınıflandırılmamış diğer eğitimler", "kurs akademi sürücü kursu dil okulu kurumsal eğitim danışmanlık education"),
    ("86.21", "Genel hekimlik uygulama faaliyetleri (Sağlık & Diş Klinikleri)", "hastane tıp merkezi poliklinik diş kliniği doktor estetik sağlık eczane healthcare"),
]

_NEURAL_EMBED_LOCK = threading.RLock()
_CACHED_FASTEMBED_MODEL: Any = None
_CACHED_MODEL2VEC_MODEL: Any = None
_CACHED_NACE_VECTORS: Dict[str, Tuple[List[List[float]], Any, str]] = {}


def _get_fastembed_potion_model() -> Any:
    """Lazy-loads offline cached `minishlab/potion-multilingual-128M` via Qdrant FastEmbed (0 MB download at runtime)."""
    global _CACHED_FASTEMBED_MODEL
    if _CACHED_FASTEMBED_MODEL is not None:
        return _CACHED_FASTEMBED_MODEL
    if not HAS_FASTEMBED:
        return None
    snap = _find_cached_hf_snapshot("minishlab/potion-multilingual-128M")
    if not snap:
        return None
    with _NEURAL_EMBED_LOCK:
        if _CACHED_FASTEMBED_MODEL is None:
            from fastembed import TextEmbedding  # type: ignore

            _CACHED_FASTEMBED_MODEL = TextEmbedding(
                "minishlab/potion-multilingual-128M",
                specific_model_path=snap,
                local_files_only=True,
            )
    return _CACHED_FASTEMBED_MODEL


def _get_model2vec_potion_model() -> Any:
    """Lazy-loads offline cached `minishlab/potion-multilingual-128M` via MinishLab Model2Vec."""
    global _CACHED_MODEL2VEC_MODEL
    if _CACHED_MODEL2VEC_MODEL is not None:
        return _CACHED_MODEL2VEC_MODEL
    if not HAS_MODEL2VEC:
        return None
    snap = _find_cached_hf_snapshot("minishlab/potion-multilingual-128M")
    if not snap:
        return None
    with _NEURAL_EMBED_LOCK:
        if _CACHED_MODEL2VEC_MODEL is None:
            from model2vec import StaticModel  # type: ignore

            _CACHED_MODEL2VEC_MODEL = StaticModel.from_pretrained(snap)
    return _CACHED_MODEL2VEC_MODEL


class SemanticNaceClassifier:
    """
    Matches corporate web descriptions against NACE Rev.2 codes using `unum-cloud/usearch`
    C++ SIMD HNSW index with Qdrant `fastembed` or `model2vec` (`minishlab/potion-multilingual-128M` 256-dim)
    or deterministic character 3-gram cosine vectorization when offline/no-model.
    Ref: https://github.com/unum-cloud/usearch & https://github.com/qdrant/fastembed
    """

    def __init__(
        self,
        catalog: Sequence[Tuple[str, str, str]] = DEFAULT_NACE_CATALOG,
        ndim: int = 256,
        embed_fn: Optional[Callable[[str], Sequence[float]]] = None,
        embedding_backend: str = "auto",
    ) -> None:
        self.catalog = list(catalog)
        self.ndim = ndim
        self.embedding_backend = embedding_backend
        self._custom_embed_fn = embed_fn
        self.embed_fn = embed_fn or self._trigram_hash_embedding
        self._neural_mode = ""
        self._vectors: List[List[float]] = []
        self._index = None
        self._ready = False

    def _ensure_ready(self) -> None:
        if self._ready:
            return
        with _NEURAL_EMBED_LOCK:
            if self._ready:
                return
            if self._custom_embed_fn is None and self.ndim == 256:
                if self.embedding_backend in ("auto", "fastembed") and _get_fastembed_potion_model() is not None:
                    self.embed_fn = self._fastembed_potion_embedding
                    self._neural_mode = "fastembed"
                elif self.embedding_backend == "model2vec" and _get_model2vec_potion_model() is not None:
                    self.embed_fn = self._model2vec_potion_embedding
                    self._neural_mode = "model2vec"
                elif self.embedding_backend == "auto" and _get_model2vec_potion_model() is not None:
                    self.embed_fn = self._model2vec_potion_embedding
                    self._neural_mode = "model2vec"

            cache_sig = hashlib.sha256(
                ("|".join(f"{c}:{t}" for c, t, _ in self.catalog) + f"|{self.ndim}|{self._neural_mode}|{self._custom_embed_fn is not None}").encode("utf-8")
            ).hexdigest()[:16]

            if self._custom_embed_fn is None and cache_sig in _CACHED_NACE_VECTORS:
                vecs, idx_obj, nmode = _CACHED_NACE_VECTORS[cache_sig]
                self._vectors = vecs
                self._index = idx_obj
                self._neural_mode = nmode
                self._ready = True
                return

            vecs_out: List[List[float]] = []
            idx_out = USearchIndex(ndim=self.ndim, metric="cos", dtype="f32") if (USearchIndex is not None and np is not None) else None
            texts = [f"{code} {title} {keywords}" for code, title, keywords in self.catalog]
            if self._neural_mode == "fastembed" and texts:
                batch_vecs = list(_get_fastembed_potion_model().embed(texts))
                for idx, arr in enumerate(batch_vecs):
                    norm_val = float(math.sqrt(sum(float(x) * float(x) for x in arr))) or 1.0
                    vec = [float(x) / norm_val for x in arr]
                    vecs_out.append(vec)
                    if idx_out is not None and np is not None:
                        idx_out.add(idx, np.asarray(vec, dtype=np.float32))
            elif self._neural_mode == "model2vec" and texts:
                batch_vecs = _get_model2vec_potion_model().encode(texts)
                for idx, arr in enumerate(batch_vecs):
                    norm_val = float(math.sqrt(sum(float(x) * float(x) for x in arr))) or 1.0
                    vec = [float(x) / norm_val for x in arr]
                    vecs_out.append(vec)
                    if idx_out is not None and np is not None:
                        idx_out.add(idx, np.asarray(vec, dtype=np.float32))
            else:
                for idx, txt in enumerate(texts):
                    vec = list(self.embed_fn(txt))
                    vecs_out.append(vec)
                    if idx_out is not None and np is not None:
                        idx_out.add(idx, np.asarray(vec, dtype=np.float32))

            self._vectors = vecs_out
            self._index = idx_out
            if self._custom_embed_fn is None and len(_CACHED_NACE_VECTORS) < 16:
                _CACHED_NACE_VECTORS[cache_sig] = (vecs_out, idx_out, self._neural_mode)
            self._ready = True

    def _fastembed_potion_embedding(self, text: str) -> List[float]:
        fe_model = _get_fastembed_potion_model()
        if fe_model is None:
            return self._trigram_hash_embedding(text)
        arr = next(fe_model.embed([text]))
        norm_val = float(math.sqrt(sum(float(x) * float(x) for x in arr))) or 1.0
        return [float(x) / norm_val for x in arr]

    def _model2vec_potion_embedding(self, text: str) -> List[float]:
        m2v_model = _get_model2vec_potion_model()
        if m2v_model is None:
            return self._trigram_hash_embedding(text)
        arr = m2v_model.encode([text])[0]
        norm_val = float(math.sqrt(sum(float(x) * float(x) for x in arr))) or 1.0
        return [float(x) / norm_val for x in arr]

    def _trigram_hash_embedding(self, text: str) -> List[float]:
        """Zero-dependency multilingual character n-gram L2-normalized feature hashing."""
        norm = re.sub(r"[^\w\s]", " ", text.casefold())
        collapsed = re.sub(r"\s+", " ", norm).strip()
        norm = f"  {collapsed}  "
        vec = [0.0] * self.ndim
        for i in range(max(0, len(norm) - 2)):
            gram = norm[i : i + 3]
            digest = hashlib.blake2b(gram.encode("utf-8"), digest_size=4).digest()
            h = int.from_bytes(digest, "little")
            bucket = h % self.ndim
            sign = 1.0 if ((h >> 16) & 1) == 0 else -1.0
            vec[bucket] += sign
        mag = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / mag for v in vec]

    def classify(self, company_title: str, web_summary: str = "", top_k: int = 3) -> Dict[str, Any]:
        self._ensure_ready()
        query_vec = list(self.embed_fn(f"{company_title} {web_summary}"))
        k = max(1, min(top_k, len(self.catalog)))
        top_matches: List[Dict[str, Any]] = []
        if self._index is not None and np is not None and len(self.catalog) > 0:
            matches = self._index.search(np.asarray(query_vec, dtype=np.float32), k)
            for idx_raw, dist_raw in zip(matches.keys, matches.distances):
                idx = int(idx_raw)
                sim = float(1.0 - float(dist_raw))
                code, title, _ = self.catalog[idx]
                top_matches.append({"nace_code": code, "nace_title": title, "similarity": round(max(0.0, sim), 4)})
            engine_used = (
                f"{self._neural_mode}-potion-usearch-hnsw"
                if self._neural_mode
                else "usearch-hnsw-simd"
            )
        else:
            scored = []
            for idx, cat_vec in enumerate(self._vectors):
                sim = sum(a * b for a, b in zip(query_vec, cat_vec))
                scored.append((sim, idx))
            scored.sort(reverse=True)
            for sim, idx in scored[:k]:
                code, title, _ = self.catalog[idx]
                top_matches.append({"nace_code": code, "nace_title": title, "similarity": round(max(0.0, sim), 4)})
            engine_used = (
                f"{self._neural_mode}-potion-cosine"
                if self._neural_mode
                else "blake2b-trigram-cosine"
            )

        best = top_matches[0] if top_matches else {"nace_code": "00.00", "nace_title": "Sınıflandırılmamış", "similarity": 0.0}
        return {
            "nace_code": best["nace_code"],
            "nace_title": best["nace_title"],
            "similarity": best["similarity"],
            "engine": engine_used,
            "top_matches": top_matches,
        }


# ===========================================================================
# ENGINE 14: LOCAL M4 MLX / DOCLING PDF / PROJECTDISCOVERY OSINT ADAPTERS
# ===========================================================================

CORPORATE_PROFILE_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "business_role": {
            "type": "string",
            "enum": ["Üretici", "İhracatçı", "Toptancı", "Bayi/Perakende", "Hizmet/Yazılım", "Belirsiz"],
        },
        "certifications": {
            "type": "array",
            "items": {"type": "string"},
        },
        "export_active": {"type": "boolean"},
        "decision_maker_titles": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["business_role", "certifications", "export_active", "decision_maker_titles"],
}


_MLX_MODEL_LOCK = threading.RLock()
_MLX_INFER_LOCK = threading.Lock()
_MLX_MODEL_CACHE: Dict[str, Tuple[Any, Any]] = {}
_PREWARM_LOCK = threading.Lock()
_PREWARM_STATE: Dict[str, Any] = {"started": False, "done": False, "elapsed_ms": 0.0, "steps": {}}


def set_prewarm_state(update: Dict[str, Any]) -> None:
    with _PREWARM_LOCK:
        for k, v in update.items():
            if k == "steps" and isinstance(v, dict):
                _PREWARM_STATE.setdefault("steps", {}).update(v)
            else:
                _PREWARM_STATE[k] = v


def get_prewarm_state() -> Dict[str, Any]:
    with _PREWARM_LOCK:
        return {
            "started": bool(_PREWARM_STATE.get("started", False)),
            "done": bool(_PREWARM_STATE.get("done", False)),
            "elapsed_ms": float(_PREWARM_STATE.get("elapsed_ms", 0.0)),
            "steps": dict(_PREWARM_STATE.get("steps", {})),
        }


def _get_mlx_model(model_path: str) -> Optional[Tuple[Any, Any]]:
    if not HAS_MLX_LM or not model_path:
        return None
    with _MLX_MODEL_LOCK:
        cached = _MLX_MODEL_CACHE.get(model_path)
        if cached is not None:
            return cached
        from mlx_lm import load  # type: ignore

        loaded = load(model_path)
        if len(_MLX_MODEL_CACHE) >= 1:
            _MLX_MODEL_CACHE.clear()
        _MLX_MODEL_CACHE[model_path] = (loaded[0], loaded[1])
        return _MLX_MODEL_CACHE[model_path]


class LocalStructuredQualifier:
    """
    Zero-API-cost structured extraction using Apple Silicon `mlx-lm` when a local
    model directory is supplied/cached, with deterministic high-precision Turkish/global rules.
    """

    _CERT_RE = re.compile(r"\b(ISO\s*9001|ISO\s*14001|ISO\s*22000|ISO\s*27001|CE|UKCA|HACCP|FSC|OEKO-TEX|TSE)\b", re.I)

    def __init__(self, mlx_model_id: str = "mlx-community/Qwen2.5-7B-Instruct-4bit") -> None:
        self.mlx_model_id = mlx_model_id

    def qualify_text(self, text: str) -> Dict[str, Any]:
        lower = text.casefold()
        certs = sorted({m.upper().replace("  ", " ") for m in self._CERT_RE.findall(text)})
        export_active = any(
            kw in lower for kw in ("ihracat", "export", "ülkeye ihraç", "global shipping", "yurt dışı satış")
        )
        if any(kw in lower for kw in ("imalat", "üretim tesisi", "fabrikamız", "manufacturer", "osb", "üretici")):
            role = "Üretici"
        elif export_active:
            role = "İhracatçı"
        elif any(kw in lower for kw in ("toptan", "wholesaler", "distribütör", "ithalat")):
            role = "Toptancı"
        elif any(kw in lower for kw in ("yazılım", "danışmanlık", "mühendislik", "lojistik", "mimarlık")):
            role = "Hizmet/Yazılım"
        elif any(kw in lower for kw in ("mağaza", "perakende", "bayi", "showroom")):
            role = "Bayi/Perakende"
        else:
            role = "Belirsiz"

        titles: List[str] = []
        for role_kw in ("Genel Müdür", "Yönetim Kurulu Başkanı", "İhracat Müdürü", "Satınalma Müdürü", "Fabrika Müdürü", "Kurucu Ortak"):
            if role_kw.casefold() in lower:
                titles.append(role_kw)

        return {
            "business_role": role,
            "certifications": certs,
            "export_active": export_active,
            "decision_maker_titles": titles,
            "engine_used": "deterministic-turkish-rules",
        }

    def qualify_text_with_mlx(self, text: str, local_model_path: str = "") -> Dict[str, Any]:
        """Execute cached Apple Silicon MLX inference if local weights exist, validating JSON strictly against schema."""
        snap = local_model_path or _find_cached_hf_snapshot(self.mlx_model_id)
        if not HAS_MLX_LM or not snap:
            return self.qualify_text(text)
        try:
            from mlx_lm import generate  # type: ignore

            loaded = _get_mlx_model(snap)
            if loaded is None:
                return self.qualify_text(text)
            model, tokenizer = loaded
            user_prompt = (
                "Aşağıdaki kurumsal firma metninden sadece tek satır geçerli JSON üret "
                "(anahtarlar: business_role [Üretici|İhracatçı|Toptancı|Bayi/Perakende|Hizmet/Yazılım|Belirsiz], "
                "certifications [list], export_active [bool], decision_maker_titles [list]):\n"
                f"{text[:1800]}"
            )
            if hasattr(tokenizer, "apply_chat_template"):
                prompt = tokenizer.apply_chat_template(
                    [{"role": "user", "content": user_prompt}],
                    tokenize=False,
                    add_generation_prompt=True,
                )
            else:
                prompt = user_prompt + "\nJSON:"

            with _MLX_INFER_LOCK:
                raw_out = generate(model, tokenizer, prompt=prompt, max_tokens=180, verbose=False)

            cleaned = re.sub(r"```(?:json)?|```", "", str(raw_out)).strip()
            m = re.search(r"\{[\s\S]*\}", cleaned)
            if m:
                parsed = json.loads(m.group(0))
                valid_roles = set(CORPORATE_PROFILE_JSON_SCHEMA["properties"]["business_role"]["enum"])
                if parsed.get("business_role") in valid_roles and isinstance(parsed.get("certifications"), list):
                    return {
                        "business_role": parsed["business_role"],
                        "certifications": [str(c) for c in parsed.get("certifications", [])],
                        "export_active": bool(parsed.get("export_active", False)),
                        "decision_maker_titles": [str(t) for t in parsed.get("decision_maker_titles", [])],
                        "engine_used": "mlx-lm-apple-silicon",
                    }
            logger.debug("MLX output failed schema check, using deterministic fallback: %r", str(raw_out)[:160])
        except Exception as exc:
            logger.warning("MLX qualification fallback triggered (%s): %s", type(exc).__name__, exc)
        return self.qualify_text(text)


def parse_corporate_pdf_with_docling(url_or_path: str, max_bytes: int = 15_000_000) -> Dict[str, Any]:
    """
    Parse corporate PDF catalogs/price-lists/brochures via IBM `docling-project/docling`
    and extract emails, E.164 phones, VKN/MERSİS, and Markdown preview (SSRF-safe).
    """
    if not HAS_DOCLING:
        raise RuntimeError("docling kurulu değil (`pip install docling`).")
    from docling.document_converter import DocumentConverter  # type: ignore

    target = str(url_or_path or "").strip()
    if not target:
        raise ValueError("PDF dosya yolu veya URL gerekli")

    tmp_pdf: Optional[pathlib.Path] = None
    try:
        if target.startswith(("http://", "https://")):
            ok, reason = verify_ssrf_safe_url(target)
            if not ok:
                raise ValueError(f"SSRF engeli: {reason}")
            req = urllib.request.Request(target, headers={"User-Agent": "HTMLandHTML-LeadIntelBot/8.0"})
            with urllib.request.urlopen(req, timeout=20.0) as resp:
                raw_bytes = resp.read(max_bytes + 1)
            if len(raw_bytes) > max_bytes:
                raise ValueError("PDF boyutu 15 MB sınırını aşıyor")
            with tempfile.NamedTemporaryFile(prefix="docling_", suffix=".pdf", delete=False) as tf:
                tf.write(raw_bytes)
                tmp_pdf = pathlib.Path(tf.name)
            source_path = str(tmp_pdf)
        else:
            p = pathlib.Path(target).resolve()
            if not p.is_file() or p.suffix.lower() != ".pdf":
                raise ValueError("Geçerli bir .pdf dosyası bulunamadı")
            if p.stat().st_size > max_bytes:
                raise ValueError("PDF boyutu 15 MB sınırını aşıyor")
            source_path = str(p)

        from docling.datamodel.base_models import InputFormat  # type: ignore
        from docling.datamodel.pipeline_options import PdfPipelineOptions  # type: ignore
        from docling.document_converter import DocumentConverter, PdfFormatOption  # type: ignore

        fast_opts = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
        conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=fast_opts)})
        doc_res = conv.convert(source_path)
        md_text = doc_res.document.export_to_markdown() if getattr(doc_res, "document", None) else ""
        if len(md_text.strip()) < 30:
            ocr_conv = DocumentConverter()
            doc_res = ocr_conv.convert(source_path)
            md_text = doc_res.document.export_to_markdown() if getattr(doc_res, "document", None) else ""
        emails = extract_emails_with_deobfuscation(md_text)
        vkns = sorted({m for m in re.findall(r"\b([0-9]{10})\b", md_text) if verify_turkish_vkn_checksum(m)})
        raw_phones = re.findall(r"(?:\+90|0)\s*\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}", md_text)
        phones: List[str] = []
        for rp in raw_phones[:20]:
            np_res = normalize_and_verify_phone(rp, "TR")
            if np_res and np_res["e164"] not in phones:
                phones.append(np_res["e164"])

        return {
            "source": target,
            "engine_used": "docling-2-layout-ocr",
            "markdown_length": len(md_text),
            "markdown_preview": md_text[:2000],
            "emails": emails[:15],
            "phones": phones[:12],
            "verified_vkns": vkns[:5],
            "success": True,
        }
    finally:
        if tmp_pdf is not None and tmp_pdf.exists():
            try:
                tmp_pdf.unlink()
            except OSError as unlink_exc:
                logger.debug("Temp PDF unlink ignored (%s): %s", tmp_pdf, unlink_exc)


def probe_domain_projectdiscovery(domain_or_url: str, deep_crawl: bool = False) -> Dict[str, Any]:
    """
    Execute ProjectDiscovery Go binaries (`dnsx`, `httpx -tech-detect` WappalyzerGo, optional `katana`)
    against an SSRF-validated public corporate domain.
    """
    raw = str(domain_or_url or "").strip().lower()
    if raw.startswith(("http://", "https://")):
        host = (urllib.parse.urlparse(raw).hostname or "").strip(".")
    else:
        host = raw.split("/")[0].strip(".")
    host = host.removeprefix("www.")
    if not host or "." not in host:
        raise ValueError("Geçerli bir alan adı gerekli")

    ok, reason = verify_ssrf_safe_url(f"https://{host}")
    if not ok:
        raise ValueError(f"SSRF politikası engelledi: {reason}")

    dnsx_bin = resolve_external_binary("dnsx")
    httpx_bin = resolve_external_binary("httpx")
    katana_bin = resolve_external_binary("katana")

    dns_data: Dict[str, Any] = {}
    if dnsx_bin:
        try:
            p_dns = subprocess.run(
                [dnsx_bin, "-silent", "-a", "-mx", "-txt", "-resp", "-json"],
                input=host + "\n",
                text=True,
                capture_output=True,
                timeout=8,
            )
            for line in p_dns.stdout.splitlines():
                if line.strip().startswith("{"):
                    dns_data = json.loads(line)
                    break
        except Exception as exc:
            dns_data = {"error": f"{type(exc).__name__}: {exc}"}

    http_data: Dict[str, Any] = {}
    if httpx_bin:
        try:
            p_http = subprocess.run(
                [httpx_bin, "-silent", "-tech-detect", "-title", "-status-code", "-json"],
                input=f"https://{host}\n",
                text=True,
                capture_output=True,
                timeout=12,
            )
            for line in p_http.stdout.splitlines():
                if line.strip().startswith("{"):
                    http_data = json.loads(line)
                    break
        except Exception as exc:
            http_data = {"error": f"{type(exc).__name__}: {exc}"}

    endpoints: List[str] = []
    if deep_crawl and katana_bin:
        try:
            p_kat = subprocess.run(
                [katana_bin, "-silent", "-u", f"https://{host}", "-d", "1", "-timeout", "8"],
                text=True,
                capture_output=True,
                timeout=15,
            )
            for line in p_kat.stdout.splitlines():
                u_line = line.strip()
                if u_line.startswith(("http://", "https://")) and u_line not in endpoints:
                    endpoints.append(u_line)
                    if len(endpoints) >= 40:
                        break
        except Exception as kat_exc:
            logger.debug("Katana deep crawl skipped/failed for %s: %s", host, kat_exc)

    return {
        "domain": host,
        "binaries": {"dnsx": bool(dnsx_bin), "httpx": bool(httpx_bin), "katana": bool(katana_bin)},
        "dns": {
            "a": dns_data.get("a", []),
            "mx": dns_data.get("mx", []),
            "txt": dns_data.get("txt", []),
            "status_code": dns_data.get("status_code", ""),
        },
        "http": {
            "url": http_data.get("url", ""),
            "status_code": http_data.get("status_code", 0),
            "title": http_data.get("title", ""),
            "technologies": http_data.get("tech", []),
            "webserver": http_data.get("webserver", ""),
        },
        "discovered_urls": endpoints,
    }


# ===========================================================================
# ENGINE 15: VERİ BANKASI ORDER PACKAGER & SINGLE-FILE LIGHT-MODE HTML CRM
# ===========================================================================


@dataclasses.dataclass
class VerifiedCompanyRecord:
    record_id: str
    company_name: str
    sector: str
    nace_code: str
    nace_title: str
    business_role: str
    city: str
    district: str
    address: str
    website: str
    vkn_or_lei: str
    mail_infra: str
    whatsapp_url: str
    phones: List[str]
    emails: List[str]
    deliverability_status: str
    confidence_score: float


def _build_light_mode_single_file_crm_html(
    package_title: str,
    records: Sequence[VerifiedCompanyRecord],
    generated_at_iso: str,
) -> str:
    """
    Generates the standalone, zero-dependency, corporate Light-Mode HTML5 Sales Tracking CRM
    promised on https://htmlandhtml.com/veri-bankasi/ with Smart Merge (preserving old notes/deals).
    """
    crm_seed = [
        {
            "id": r.record_id,
            "company": r.company_name,
            "sector": r.sector or r.nace_title,
            "nace": r.nace_code,
            "role": r.business_role,
            "city": r.city,
            "district": r.district,
            "address": r.address,
            "website": r.website,
            "tax_id": r.vkn_or_lei,
            "whatsapp": r.whatsapp_url,
            "phones": r.phones,
            "emails": r.emails,
            "verify_status": r.deliverability_status,
            "score": round(r.confidence_score * 100),
            "stage": "Yeni Aday",
            "next_followup": "",
            "notes": "",
            "suppressed": False,
            "updated_at": generated_at_iso,
        }
        for r in records
    ]
    # Escape `</` inside JSON to prevent premature `</script>` termination
    embedded_json = json.dumps(crm_seed, ensure_ascii=False).replace("</", "<\\/")
    safe_title = html.escape(package_title)
    storage_key = "htmlandhtml_vb_crm_" + hashlib.sha256(package_title.encode("utf-8")).hexdigest()[:12]

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{safe_title} — html&amp;html Veri Bankası Yerel Satış Takip CRM</title>
<style>
  :root {{
    --bg-app: #f4f6f9;
    --bg-surface: #ffffff;
    --bg-subtle: #f8fafc;
    --border: #dce3ec;
    --border-strong: #b8c4d4;
    --text-main: #0f172a;
    --text-muted: #475569;
    --brand: #0a4d8c;
    --brand-hover: #083b6b;
    --brand-soft: #e6f0fa;
    --ok-bg: #e8f7ee;
    --ok-text: #146c43;
    --warn-bg: #fff8e6;
    --warn-text: #996500;
    --danger-bg: #fdecec;
    --danger-text: #b02a37;
    --radius: 8px;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
    background: var(--bg-app);
    color: var(--text-main);
    line-height: 1.45;
    font-size: 14px;
  }}
  header {{
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    padding: 14px 22px;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
  }}
  .brand-block {{ display: flex; align-items: center; gap: 12px; }}
  .brand-badge {{
    background: var(--brand);
    color: #fff;
    font-weight: 700;
    padding: 6px 10px;
    border-radius: 6px;
    letter-spacing: 0.4px;
    font-size: 13px;
  }}
  .brand-title h1 {{ font-size: 17px; font-weight: 700; color: var(--text-main); }}
  .brand-title p {{ font-size: 12px; color: var(--text-muted); }}
  .toolbar-actions {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  button, .btn-label {{
    background: var(--bg-surface);
    color: var(--text-main);
    border: 1px solid var(--border-strong);
    padding: 7px 12px;
    border-radius: 6px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }}
  button:hover, .btn-label:hover {{ background: var(--bg-subtle); }}
  button.primary {{ background: var(--brand); color: #fff; border-color: var(--brand); }}
  button.primary:hover {{ background: var(--brand-hover); }}
  .kpi-strip {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 12px;
    padding: 16px 22px 6px;
  }}
  .kpi-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 12px 16px;
  }}
  .kpi-card span {{ font-size: 12px; color: var(--text-muted); display: block; }}
  .kpi-card strong {{ font-size: 22px; color: var(--text-main); margin-top: 2px; display: block; }}
  .filters {{
    margin: 10px 22px;
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 12px 16px;
    display: grid;
    grid-template-columns: 2fr 1fr 1fr 1fr;
    gap: 10px;
  }}
  input[type="text"], input[type="date"], select, textarea {{
    width: 100%;
    padding: 8px 10px;
    border: 1px solid var(--border-strong);
    border-radius: 6px;
    background: #fff;
    color: var(--text-main);
    font-size: 13px;
  }}
  .workspace {{
    display: grid;
    grid-template-columns: 1.45fr 1fr;
    gap: 14px;
    padding: 4px 22px 24px;
  }}
  @media (max-width: 1024px) {{
    .filters {{ grid-template-columns: 1fr 1fr; }}
    .workspace {{ grid-template-columns: 1fr; }}
  }}
  .panel {{
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
  }}
  .table-wrap {{ overflow-x: auto; max-height: 68vh; overflow-y: auto; }}
  table {{ width: 100%; border-collapse: collapse; text-align: left; }}
  th {{
    position: sticky;
    top: 0;
    background: var(--bg-subtle);
    border-bottom: 1px solid var(--border);
    padding: 10px 12px;
    font-size: 12px;
    color: var(--text-muted);
    text-transform: uppercase;
  }}
  td {{
    padding: 10px 12px;
    border-bottom: 1px solid var(--border);
    vertical-align: top;
    font-size: 13px;
  }}
  tr.active-row {{ background: var(--brand-soft); }}
  tr:hover {{ background: #f1f5f9; cursor: pointer; }}
  .pill {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
  }}
  .pill-ok {{ background: var(--ok-bg); color: var(--ok-text); }}
  .pill-warn {{ background: var(--warn-bg); color: var(--warn-text); }}
  .pill-danger {{ background: var(--danger-bg); color: var(--danger-text); }}
  .detail-box {{ padding: 16px; display: flex; flex-direction: column; gap: 12px; }}
  .detail-box h2 {{ font-size: 16px; border-bottom: 1px solid var(--border); padding-bottom: 8px; }}
  .meta-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 13px; }}
  .meta-item {{ background: var(--bg-subtle); padding: 8px 10px; border-radius: 6px; border: 1px solid var(--border); }}
  .meta-item small {{ color: var(--text-muted); display: block; font-size: 11px; }}
  .contact-links a {{
    display: inline-block;
    margin: 3px 6px 3px 0;
    padding: 5px 10px;
    border-radius: 6px;
    background: var(--brand-soft);
    color: var(--brand);
    text-decoration: none;
    font-weight: 600;
    font-size: 12px;
  }}
  .status-banner {{
    margin: 0 22px 8px;
    padding: 9px 14px;
    border-radius: 6px;
    background: var(--ok-bg);
    color: var(--ok-text);
    font-weight: 600;
    display: none;
  }}
</style>
</head>
<body>
<header>
  <div class="brand-block">
    <span class="brand-badge">html&amp;html</span>
    <div class="brand-title">
      <h1>{safe_title} — Kurumsal Satış Takip CRM</h1>
      <p>Tek Dosya Yerel Mimari • Aylık Ücret Yok • Eski Görüşmeleri Koruyan Akıllı Veri Birleştirme</p>
    </div>
  </div>
  <div class="toolbar-actions">
    <label class="btn-label" title="Yeni sipariş JSON listesini eski görüşme notlarınızı silmeden birleştirir">
      + Yeni Liste Birleştir (.json)
      <input type="file" id="mergeInput" accept=".json" style="display:none">
    </label>
    <button type="button" id="btnBackup">Yedek İndir (.json)</button>
    <button type="button" id="btnExportCsv" class="primary">Güncel CRM CSV İndir</button>
  </div>
</header>

<div id="statusBanner" class="status-banner"></div>

<section class="kpi-strip">
  <div class="kpi-card"><span>Toplam Aktif Firma</span><strong id="kpiTotal">0</strong></div>
  <div class="kpi-card"><span>Teklif Gönderilen</span><strong id="kpiQuoted">0</strong></div>
  <div class="kpi-card"><span>Bugün / Geciken Takip</span><strong id="kpiFollowup">0</strong></div>
  <div class="kpi-card"><span>Kazanılan Satış</span><strong id="kpiWon">0</strong></div>
</section>

<section class="filters">
  <input type="text" id="qSearch" placeholder="Firma unvanı, sektör, NACE, telefon veya e-posta ara...">
  <select id="qCity"><option value="">Tüm İller / Şehirler</option></select>
  <select id="qStage">
    <option value="">Tüm Teklif Durumları</option>
    <option value="Yeni Aday">Yeni Aday</option>
    <option value="Arandı">Arandı</option>
    <option value="Teklif Gönderildi">Teklif Gönderildi</option>
    <option value="Müzakere">Müzakere</option>
    <option value="Kazanıldı">Kazanıldı</option>
    <option value="İYS / Ret (Pasif)">İYS / Ret (Pasif)</option>
  </select>
  <select id="qFollowup">
    <option value="">Tüm Takip Tarihleri</option>
    <option value="due">Bugün veya Geciken Takipler</option>
    <option value="scheduled">Planlı Takipler</option>
  </select>
</section>

<main class="workspace">
  <div class="panel">
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Firma &amp; Sektör</th>
            <th>İl / İlçe</th>
            <th>İletişim</th>
            <th>Teklif Durumu</th>
            <th>Sonraki Takip</th>
          </tr>
        </thead>
        <tbody id="companyRows"></tbody>
      </table>
    </div>
  </div>

  <div class="panel">
    <div class="detail-box" id="detailPanel">
      <h2>Firma Kartı Seçin</h2>
      <p style="color:var(--text-muted)">Sol listeden bir firmaya tıklayarak görüşme notu girebilir, teklif durumunu güncelleyebilir veya WhatsApp / E-posta başlatabilirsiniz.</p>
    </div>
  </div>
</main>

<script id="seedData" type="application/json">{embedded_json}</script>
<script>
(function() {{
  const STORAGE_KEY = {json.dumps(storage_key)};
  const seedRecords = JSON.parse(document.getElementById("seedData").textContent || "[]");
  let records = loadInitialState();
  let selectedId = records.length ? records[0].id : null;

  function normalizeKey(item) {{
    if (item.tax_id) return "tax:" + String(item.tax_id).trim();
    if (item.website) {{
      try {{
        const host = new URL(item.website.startsWith("http") ? item.website : "https://" + item.website).hostname.replace(/^www\\./, "");
        if (host) return "dom:" + host.toLowerCase();
      }} catch (e) {{}}
    }}
    const firstPhone = (item.phones && item.phones[0]) ? String(item.phones[0]).replace(/\\D/g, "") : "";
    return "cmp:" + String(item.company || "").toLowerCase().trim() + "|" + firstPhone;
  }}

  function smartMergeLists(existingList, incomingList) {{
    const map = new Map();
    existingList.forEach(item => map.set(normalizeKey(item), Object.assign({{}}, item)));
    let added = 0, enriched = 0;
    incomingList.forEach(inc => {{
      const key = normalizeKey(inc);
      if (!map.has(key)) {{
        map.set(key, Object.assign({{
          stage: "Yeni Aday",
          next_followup: "",
          notes: "",
          suppressed: false
        }}, inc));
        added++;
      }} else {{
        const cur = map.get(key);
        const mergedPhones = Array.from(new Set([...(cur.phones || []), ...(inc.phones || [])]));
        const mergedEmails = Array.from(new Set([...(cur.emails || []), ...(inc.emails || [])]));
        cur.phones = mergedPhones;
        cur.emails = mergedEmails;
        cur.address = cur.address || inc.address;
        cur.website = cur.website || inc.website;
        cur.whatsapp = cur.whatsapp || inc.whatsapp;
        // Preserve cur.notes, cur.stage, cur.next_followup, cur.suppressed!
        enriched++;
      }}
    }});
    return {{ merged: Array.from(map.values()), added, enriched }};
  }}

  function loadInitialState() {{
    try {{
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {{
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) {{
          return smartMergeLists(parsed, seedRecords).merged;
        }}
      }}
    }} catch (e) {{}}
    return seedRecords;
  }}

  function persist() {{
    try {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(records)); }} catch (e) {{}}
  }}

  function showNotice(msg) {{
    const el = document.getElementById("statusBanner");
    el.textContent = msg;
    el.style.display = "block";
    setTimeout(() => {{ el.style.display = "none"; }}, 4500);
  }}

  function populateCities() {{
    const select = document.getElementById("qCity");
    const current = select.value;
    const cities = Array.from(new Set(records.map(r => r.city).filter(Boolean))).sort();
    select.innerHTML = '<option value="">Tüm İller / Şehirler (' + cities.length + ')</option>';
    cities.forEach(c => {{
      const opt = document.createElement("option");
      opt.value = c;
      opt.textContent = c;
      select.appendChild(opt);
    }});
    select.value = current;
  }}

  function todayIso() {{
    return new Date().toISOString().slice(0, 10);
  }}

  function updateKpis() {{
    const today = todayIso();
    const active = records.filter(r => r.stage !== "İYS / Ret (Pasif)");
    document.getElementById("kpiTotal").textContent = active.length;
    document.getElementById("kpiQuoted").textContent = records.filter(r => r.stage === "Teklif Gönderildi" || r.stage === "Müzakere").length;
    document.getElementById("kpiFollowup").textContent = active.filter(r => r.next_followup && r.next_followup <= today).length;
    document.getElementById("kpiWon").textContent = records.filter(r => r.stage === "Kazanıldı").length;
  }}

  function stageBadgeClass(stage) {{
    if (stage === "Kazanıldı") return "pill pill-ok";
    if (stage === "İYS / Ret (Pasif)") return "pill pill-danger";
    if (stage === "Teklif Gönderildi" || stage === "Müzakere") return "pill pill-warn";
    return "pill";
  }}

  function esc(str) {{
    const div = document.createElement("div");
    div.textContent = str == null ? "" : String(str);
    return div.innerHTML;
  }}

  function renderTable() {{
    const q = document.getElementById("qSearch").value.toLowerCase().trim();
    const city = document.getElementById("qCity").value;
    const stage = document.getElementById("qStage").value;
    const fup = document.getElementById("qFollowup").value;
    const today = todayIso();

    const filtered = records.filter(r => {{
      if (city && r.city !== city) return false;
      if (stage && r.stage !== stage) return false;
      if (fup === "due" && (!r.next_followup || r.next_followup > today)) return false;
      if (fup === "scheduled" && !r.next_followup) return false;
      if (!q) return true;
      const hay = [r.company, r.sector, r.nace, r.city, r.district, ...(r.phones || []), ...(r.emails || []), r.notes].join(" ").toLowerCase();
      return hay.includes(q);
    }});

    const tbody = document.getElementById("companyRows");
    tbody.innerHTML = filtered.map(r => {{
      const activeCls = r.id === selectedId ? "active-row" : "";
      const p1 = (r.phones && r.phones[0]) || "-";
      const e1 = (r.emails && r.emails[0]) || "-";
      return '<tr class="' + activeCls + '" data-id="' + esc(r.id) + '">' +
        '<td><strong>' + esc(r.company) + '</strong><br><small style="color:var(--text-muted)">' + esc(r.sector) + (r.role ? ' • ' + esc(r.role) : '') + '</small></td>' +
        '<td>' + esc(r.city) + (r.district ? ' / ' + esc(r.district) : '') + '</td>' +
        '<td>' + esc(p1) + '<br><small>' + esc(e1) + '</small></td>' +
        '<td><span class="' + stageBadgeClass(r.stage) + '">' + esc(r.stage) + '</span></td>' +
        '<td>' + esc(r.next_followup || "-") + '</td>' +
      '</tr>';
    }}).join("");

    tbody.querySelectorAll("tr").forEach(tr => {{
      tr.addEventListener("click", () => {{
        selectedId = tr.getAttribute("data-id");
        renderTable();
        renderDetail();
      }});
    }});
    updateKpis();
  }}

  function renderDetail() {{
    const panel = document.getElementById("detailPanel");
    const rec = records.find(r => r.id === selectedId);
    if (!rec) {{
      panel.innerHTML = "<h2>Firma Kartı Seçin</h2>";
      return;
    }}
    const phoneLinks = (rec.phones || []).map(p => '<a href="tel:' + esc(p) + '">Ara: ' + esc(p) + '</a>').join("");
    const waLink = rec.whatsapp ? '<a href="' + esc(rec.whatsapp) + '" target="_blank" rel="noopener">WhatsApp Başlat</a>' : "";
    const mailLinks = (rec.emails || []).map(e => '<a href="mailto:' + esc(e) + '">' + esc(e) + '</a>').join("");
    const webLink = rec.website ? '<a href="' + esc(rec.website) + '" target="_blank" rel="noopener">Web Sitesi</a>' : "";

    panel.innerHTML =
      '<h2>' + esc(rec.company) + '</h2>' +
      '<div class="meta-grid">' +
        '<div class="meta-item"><small>Sektör / NACE</small>' + esc((rec.nace ? rec.nace + " - " : "") + rec.sector) + '</div>' +
        '<div class="meta-item"><small>Doğrulama Kalitesi</small>%' + esc(rec.score) + ' (' + esc(rec.verify_status) + ')</div>' +
        '<div class="meta-item"><small>İl / İlçe</small>' + esc(rec.city + (rec.district ? " / " + rec.district : "")) + '</div>' +
        '<div class="meta-item"><small>Kurumsal Rol / Kimlik</small>' + esc((rec.role || "-") + (rec.tax_id ? " • " + rec.tax_id : "")) + '</div>' +
      '</div>' +
      '<div class="meta-item"><small>Açık Adres</small>' + esc(rec.address || "-") + '</div>' +
      '<div class="contact-links">' + phoneLinks + waLink + mailLinks + webLink + '</div>' +
      '<label><strong>Teklif Durumu</strong><select id="dStage">' +
        ["Yeni Aday","Arandı","Teklif Gönderildi","Müzakere","Kazanıldı","İYS / Ret (Pasif)"].map(s =>
          '<option value="' + s + '"' + (rec.stage === s ? " selected" : "") + '>' + s + '</option>'
        ).join("") +
      '</select></label>' +
      '<label><strong>Sonraki Takip Tarihi</strong><input type="date" id="dFollowup" value="' + esc(rec.next_followup || "") + '"></label>' +
      '<label><strong>Görüşme &amp; Teklif Notları</strong><textarea id="dNotes" rows="5" placeholder="Görüşülen yetkili, verilen fiyat, özel talepler...">' + esc(rec.notes || "") + '</textarea></label>' +
      '<button type="button" class="primary" id="btnSaveCard">Firma Kartını Kaydet</button>';

    document.getElementById("btnSaveCard").addEventListener("click", () => {{
      rec.stage = document.getElementById("dStage").value;
      rec.next_followup = document.getElementById("dFollowup").value;
      rec.notes = document.getElementById("dNotes").value;
      rec.suppressed = (rec.stage === "İYS / Ret (Pasif)");
      rec.updated_at = new Date().toISOString();
      persist();
      renderTable();
      showNotice("Firma kartı ve görüşme notu yerel hafızaya kaydedildi.");
    }});
  }}

  document.getElementById("qSearch").addEventListener("input", renderTable);
  document.getElementById("qCity").addEventListener("change", renderTable);
  document.getElementById("qStage").addEventListener("change", renderTable);
  document.getElementById("qFollowup").addEventListener("change", renderTable);

  document.getElementById("btnBackup").addEventListener("click", () => {{
    const blob = new Blob([JSON.stringify(records, null, 2)], {{type: "application/json"}});
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "veri_bankasi_crm_yedek_" + todayIso() + ".json";
    a.click();
  }});

  document.getElementById("btnExportCsv").addEventListener("click", () => {{
    const safeCell = v => {{
      const s = String(v == null ? "" : v).replace(/"/g, '""');
      const guarded = /^[=+\\-@]/.test(s) ? "'" + s : s;
      return '"' + guarded + '"';
    }};
    const headers = ["Firma","Sektor","NACE","Il","Ilce","Telefonlar","Epostalar","Teklif_Durumu","Sonraki_Takip","Gorusme_Notu"];
    const rows = [headers.map(safeCell).join(",")];
    records.forEach(r => {{
      rows.push([
        r.company, r.sector, r.nace, r.city, r.district,
        (r.phones || []).join(" | "), (r.emails || []).join(" | "),
        r.stage, r.next_followup, r.notes
      ].map(safeCell).join(","));
    }});
    const blob = new Blob(["\\ufeff" + rows.join("\\r\\n")], {{type: "text/csv;charset=utf-8"}});
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "satis_takip_guncel_" + todayIso() + ".csv";
    a.click();
  }});

  document.getElementById("mergeInput").addEventListener("change", ev => {{
    const file = ev.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {{
      try {{
        const incoming = JSON.parse(reader.result);
        const list = Array.isArray(incoming) ? incoming : (incoming.records || []);
        const res = smartMergeLists(records, list);
        records = res.merged;
        persist();
        populateCities();
        renderTable();
        renderDetail();
        showNotice("Birleştirme tamamlandı: " + res.added + " yeni firma eklendi, " + res.enriched + " mevcut firma eski notlar korunarak güncellendi.");
      }} catch (err) {{
        alert("Geçersiz birleştirme dosyası: " + err.message);
      }}
    }};
    reader.readAsText(file, "utf-8");
    ev.target.value = "";
  }});

  populateCities();
  renderTable();
  renderDetail();
}})();
</script>
</body>
</html>
"""


class VeriBankasiFulfillmentPackager:
    """
    Connects directly to `sagiarvil/map`'s `data/leads.sqlite3` schema
    (`places`, `place_emails`, `place_phones`, `place_web_meta`, `suppression`)
    and produces the complete 4-artifact commercial order bundle for `htmlandhtml.com/veri-bankasi/`.
    """

    VALID_PACKAGE_QUOTAS = (100, 500, 1000, 5000)

    def __init__(
        self,
        db_path: str,
        classifier: Optional[SemanticNaceClassifier] = None,
        qualifier: Optional[LocalStructuredQualifier] = None,
    ) -> None:
        self.db_path = db_path
        self.classifier = classifier or SemanticNaceClassifier()
        self.qualifier = qualifier or LocalStructuredQualifier()

    def ensure_v8_schema(self) -> None:
        """Non-destructively ensures base + V8 verification tables exist in SQLite."""
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            existing_tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "places" not in existing_tables:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS places (
                        id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        category TEXT DEFAULT '',
                        region TEXT DEFAULT '',
                        city TEXT DEFAULT '',
                        district TEXT DEFAULT '',
                        address TEXT DEFAULT '',
                        website TEXT DEFAULT ''
                    );
                    """
                )
            else:
                cols = {r[1] for r in conn.execute("PRAGMA table_info(places)").fetchall()}
                if "region" not in cols:
                    try:
                        conn.execute("ALTER TABLE places ADD COLUMN region TEXT DEFAULT ''")
                    except sqlite3.OperationalError as exc:
                        logger.debug("Column add region skipped: %s", exc)
                if "city" not in cols:
                    try:
                        conn.execute("ALTER TABLE places ADD COLUMN city TEXT DEFAULT ''")
                    except sqlite3.OperationalError as exc:
                        logger.debug("Column add city skipped: %s", exc)
                if "district" not in cols:
                    try:
                        conn.execute("ALTER TABLE places ADD COLUMN district TEXT DEFAULT ''")
                    except sqlite3.OperationalError as exc:
                        logger.debug("Column add district skipped: %s", exc)

            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS place_emails (
                    place_id TEXT NOT NULL,
                    email TEXT NOT NULL,
                    mx TEXT DEFAULT 'mx',
                    smtp_status TEXT DEFAULT 'mx_only_valid',
                    confidence REAL DEFAULT 0.78,
                    PRIMARY KEY (place_id, email)
                );
                CREATE TABLE IF NOT EXISTS place_phones (
                    place_id TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    line_type TEXT DEFAULT 'FIXED_LINE',
                    whatsapp_url TEXT DEFAULT '',
                    PRIMARY KEY (place_id, phone)
                );
                CREATE TABLE IF NOT EXISTS place_web_meta (
                    place_id TEXT PRIMARY KEY,
                    nace_code TEXT DEFAULT '',
                    nace_title TEXT DEFAULT '',
                    business_role TEXT DEFAULT '',
                    vkn_or_lei TEXT DEFAULT '',
                    mail_infra TEXT DEFAULT '',
                    summary_text TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS suppression (
                    value TEXT PRIMARY KEY,
                    reason TEXT DEFAULT 'opt_out'
                );
                """
            )

    def load_qualified_records(
        self,
        quota: int = 1000,
        city_filter: str = "",
        sector_query: str = "",
        require_both_phone_and_email: bool = True,
    ) -> List[VerifiedCompanyRecord]:
        """
        Loads deduplicated, suppression-filtered records from SQLite without N+1 queries
        (matching `export_xlsx.py` snapshot discipline and supporting both V3/V7 and V8 tables).
        """
        self.ensure_v8_schema()
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.create_function("tr_norm", 1, lambda s: str(s or '').replace('İ', 'i').replace('I', 'ı').lower())
        try:
            conn.execute("BEGIN")
            existing_tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            supp_cols = {r[1] for r in conn.execute("PRAGMA table_info(suppression)").fetchall()} if "suppression" in existing_tables else set()
            supp_col = "value" if "value" in supp_cols else ("email" if "email" in supp_cols else "")
            suppressed: Set[str] = set()
            if supp_col:
                suppressed = {
                    str(r[supp_col]).strip().lower()
                    for r in conn.execute(f"SELECT {supp_col} FROM suppression").fetchall()
                    if r[supp_col]
                }

            emails_by_place: Dict[str, List[Tuple[str, str, float]]] = {}
            if "place_emails" in existing_tables:
                email_cols = {r[1] for r in conn.execute("PRAGMA table_info(place_emails)").fetchall()}
                has_smtp_col = "smtp_status" in email_cols
                has_conf_col = "confidence" in email_cols

                email_sql = (
                    "SELECT place_id, email, mx"
                    + (", smtp_status" if has_smtp_col else ", 'mx_only_valid' AS smtp_status")
                    + (", confidence" if has_conf_col else ", 0.78 AS confidence")
                    + " FROM place_emails WHERE mx NOT IN ('nxdomain', 'null_mx', 'no_mx')"
                )
                for row in conn.execute(email_sql):
                    em = str(row["email"]).strip().lower()
                    if not em or em in suppressed or row["smtp_status"] == "undeliverable":
                        continue
                    emails_by_place.setdefault(str(row["place_id"]), []).append(
                        (em, str(row["smtp_status"] or "mx_only_valid"), float(row["confidence"] or 0.78))
                    )

            if "contacts" in existing_tables and "place_jobs" in existing_tables:
                for row in conn.execute(
                    "SELECT l.place_id, t.email, t.mx FROM place_jobs l JOIN contacts t ON t.job_id = l.job_id "
                    "WHERE t.mx NOT IN ('nxdomain', 'null_mx', 'no_mx')"
                ):
                    em = str(row["email"]).strip().lower()
                    if em and em not in suppressed:
                        emails_by_place.setdefault(str(row["place_id"]), []).append((em, "mx_only_valid", 0.78))

            phones_by_place: Dict[str, List[Tuple[str, str]]] = {}
            if "place_phones" in existing_tables:
                phone_cols = {r[1] for r in conn.execute("PRAGMA table_info(place_phones)").fetchall()}
                has_wa_col = "whatsapp_url" in phone_cols
                phone_sql = (
                    "SELECT place_id, phone"
                    + (", whatsapp_url" if has_wa_col else ", '' AS whatsapp_url")
                    + " FROM place_phones"
                )
                for row in conn.execute(phone_sql):
                    raw_ph = str(row["phone"]).strip()
                    norm_ph = normalize_and_verify_phone(raw_ph)
                    e164 = norm_ph["e164"] if norm_ph else raw_ph
                    if not e164 or e164.lower() in suppressed:
                        continue
                    wa = str(row["whatsapp_url"] or (norm_ph["whatsapp_url"] if norm_ph else ""))
                    phones_by_place.setdefault(str(row["place_id"]), []).append((e164, wa))

            if "job_phones" in existing_tables and "place_jobs" in existing_tables:
                for row in conn.execute(
                    "SELECT l.place_id, t.phone FROM place_jobs l JOIN job_phones t ON t.job_id = l.job_id"
                ):
                    raw_ph = str(row["phone"]).strip()
                    norm_ph = normalize_and_verify_phone(raw_ph)
                    e164 = norm_ph["e164"] if norm_ph else raw_ph
                    if e164 and e164.lower() not in suppressed:
                        wa = norm_ph["whatsapp_url"] if norm_ph else ""
                        phones_by_place.setdefault(str(row["place_id"]), []).append((e164, wa))

            if "place_meta" in existing_tables:
                for row in conn.execute("SELECT place_id, province, district, emails, phones FROM place_meta"):
                    pid = str(row["place_id"])
                    raw_em = str(row["emails"] or "")
                    if raw_em:
                        try:
                            em_list = json.loads(raw_em) if raw_em.startswith("[") else [e.strip() for e in raw_em.split(",") if e.strip()]
                            for em in em_list:
                                em_c = str(em).strip().lower()
                                if em_c and em_c not in suppressed:
                                    emails_by_place.setdefault(pid, []).append((em_c, "mx_only_valid", 0.78))
                        except (ValueError, json.JSONDecodeError) as em_exc:
                            logger.debug("Malformed place_meta emails for %s: %s", pid, em_exc)
                    raw_ph = str(row["phones"] or "")
                    if raw_ph:
                        try:
                            ph_list = json.loads(raw_ph) if raw_ph.startswith("[") else [p.strip() for p in raw_ph.split(",") if p.strip()]
                            for ph in ph_list:
                                norm_ph = normalize_and_verify_phone(str(ph).strip())
                                e164 = norm_ph["e164"] if norm_ph else str(ph).strip()
                                if e164 and e164.lower() not in suppressed:
                                    wa = norm_ph["whatsapp_url"] if norm_ph else ""
                                    phones_by_place.setdefault(pid, []).append((e164, wa))
                        except (ValueError, json.JSONDecodeError) as ph_exc:
                            logger.debug("Malformed place_meta phones for %s: %s", pid, ph_exc)

            meta_cols = {r[1] for r in conn.execute("PRAGMA table_info(place_web_meta)").fetchall()} if "place_web_meta" in existing_tables else set()
            meta_by_place: Dict[str, Dict[str, str]] = {}
            if meta_cols:
                for row in conn.execute("SELECT * FROM place_web_meta"):
                    d = dict(row)
                    meta_by_place[str(d.get("place_id", ""))] = {k: str(v or "") for k, v in d.items()}

            place_cols = {r[1] for r in conn.execute("PRAGMA table_info(places)").fetchall()} if "places" in existing_tables else set()
            where_clauses: List[str] = []
            params: List[Any] = []
            if city_filter.strip():
                clause_parts = []
                if "city" in place_cols:
                    clause_parts.append("(tr_norm(city) = tr_norm(?) OR tr_norm(city) LIKE tr_norm(?) || '%')")
                    params.extend([city_filter.strip(), city_filter.strip()])
                if "region" in place_cols:
                    clause_parts.append("(tr_norm(region) = tr_norm(?) OR tr_norm(region) LIKE tr_norm(?) || '%')")
                    params.extend([city_filter.strip(), city_filter.strip()])
                if clause_parts:
                    where_clauses.append(f"({' OR '.join(clause_parts)})")

            place_sql = "SELECT * FROM places"
            if where_clauses:
                place_sql += " WHERE " + " AND ".join(where_clauses)

            qualified: List[VerifiedCompanyRecord] = []
            seen_dedup_keys: Set[str] = set()
            sector_norm = sector_query.casefold().strip()

            for p in conn.execute(place_sql, params):
                p_dict = dict(p)
                pid = str(p_dict["id"])
                p_emails = emails_by_place.get(pid, [])
                p_phones = phones_by_place.get(pid, [])

                if require_both_phone_and_email and (not p_emails or not p_phones):
                    continue

                # Sort emails by confidence descending
                p_emails.sort(key=lambda x: x[2], reverse=True)
                email_list = list(dict.fromkeys(e[0] for e in p_emails))
                best_status = p_emails[0][1] if p_emails else "unverified"
                best_conf = p_emails[0][2] if p_emails else 0.5

                phone_list = list(dict.fromkeys(ph[0] for ph in p_phones))
                wa_url = next((ph[1] for ph in p_phones if ph[1]), "")

                meta = meta_by_place.get(pid, {})
                summary_text = meta.get("summary_text", "")
                comp_name = str(p_dict.get("name", "")).strip()
                raw_cat = str(p_dict.get("category", "")).strip()

                nace_info = self.classifier.classify(comp_name, f"{raw_cat} {summary_text}")
                nace_code = meta.get("nace_code") or nace_info["nace_code"]
                nace_title = meta.get("nace_title") or nace_info["nace_title"]

                if sector_norm:
                    haystack = f"{comp_name} {raw_cat} {nace_title} {summary_text}".casefold()
                    if sector_norm not in haystack:
                        continue

                qual_info = self.qualifier.qualify_text(f"{comp_name} {raw_cat} {summary_text}")
                role = meta.get("business_role") or qual_info["business_role"]

                addr_raw = str(p_dict.get("address", "")).strip()
                addr_parsed = normalize_b2b_address(addr_raw)
                raw_city = str(p_dict.get("city") or p_dict.get("region") or "").strip()
                city = (raw_city.split(",")[0].strip() if raw_city else "") or addr_parsed["city"]
                district = str(p_dict.get("district") or "").strip() or addr_parsed["district"]
                website = str(p_dict.get("website", "")).strip()

                dedup_domain = urllib.parse.urlparse(website).netloc.lower().removeprefix("www.") if website else ""
                dedup_key = dedup_domain or (phone_list[0] if phone_list else comp_name.casefold())
                if dedup_key in seen_dedup_keys:
                    continue
                seen_dedup_keys.add(dedup_key)

                qualified.append(
                    VerifiedCompanyRecord(
                        record_id=pid,
                        company_name=comp_name,
                        sector=raw_cat or nace_title,
                        nace_code=nace_code,
                        nace_title=nace_title,
                        business_role=role,
                        city=city,
                        district=district,
                        address=addr_raw,
                        website=website,
                        vkn_or_lei=meta.get("vkn_or_lei", ""),
                        mail_infra=meta.get("mail_infra", "Kurumsal MX"),
                        whatsapp_url=wa_url,
                        phones=phone_list,
                        emails=email_list,
                        deliverability_status=best_status,
                        confidence_score=best_conf,
                    )
                )
                if len(qualified) >= quota:
                    break

            conn.rollback()
            return qualified
        finally:
            conn.close()

    def export_full_bundle(
        self,
        output_dir: str,
        package_title: str,
        quota: int = 1000,
        city_filter: str = "",
        sector_query: str = "",
    ) -> Dict[str, Any]:
        """
        Produces all 4 Veri Bankası deliverables in `output_dir`:
          1. `firmalar.xlsx`
          2. `firmalar.csv`
          3. `yeni_veri_birlestirme.json`
          4. `Satis_Takip_CRM.html`
        """
        out_path = pathlib.Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        records = self.load_qualified_records(
            quota=quota,
            city_filter=city_filter,
            sector_query=sector_query,
            require_both_phone_and_email=True,
        )

        max_emails = max((len(r.emails) for r in records), default=1)
        max_phones = max((len(r.phones) for r in records), default=1)

        base_headers = [
            "Firma Unvanı",
            "Sektör",
            "NACE Kodu",
            "NACE Faaliyet Tanımı",
            "Kurumsal Rol",
            "Doğrulama Durumu",
            "Güven Skoru (%)",
            "WhatsApp Linki",
            "İl",
            "İlçe",
            "Web Sitesi",
            "Açık Adres",
        ]
        email_headers = [f"E-posta {i}" for i in range(1, max_emails + 1)]
        phone_headers = [f"Telefon {i}" for i in range(1, max_phones + 1)]
        all_headers = base_headers + email_headers + phone_headers

        def _row_cells(rec: VerifiedCompanyRecord) -> List[str]:
            padded_emails = rec.emails + [""] * (max_emails - len(rec.emails))
            padded_phones = rec.phones + [""] * (max_phones - len(rec.phones))
            raw_cells = [
                rec.company_name,
                rec.sector,
                rec.nace_code,
                rec.nace_title,
                rec.business_role,
                rec.deliverability_status,
                str(round(rec.confidence_score * 100)),
                rec.whatsapp_url,
                rec.city,
                rec.district,
                rec.website,
                rec.address,
                *padded_emails,
                *padded_phones,
            ]
            return [csv_formula_safe(c) for c in raw_cells]

        # 1. Export UTF-8 BOM CSV (`firmalar.csv`)
        csv_file = out_path / "firmalar.csv"
        with csv_file.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(all_headers)
            for rec in records:
                writer.writerow(_row_cells(rec))

        # 2. Export Streaming Constant-Memory XLSX (`firmalar.xlsx`)
        xlsx_file = out_path / "firmalar.xlsx"
        if xlsxwriter is not None:
            wb = xlsxwriter.Workbook(
                str(xlsx_file),
                {"constant_memory": True, "strings_to_formulas": False, "strings_to_urls": False},
            )
            ws = wb.add_worksheet("Firmalar")
            hdr_fmt = wb.add_format(
                {"bold": True, "bg_color": "#0A4D8C", "font_color": "#FFFFFF", "border": 1}
            )
            cell_fmt = wb.add_format({"border": 1})
            for col_idx, h_text in enumerate(all_headers):
                ws.write(0, col_idx, h_text, hdr_fmt)
                ws.set_column(col_idx, col_idx, 22)
            for row_idx, rec in enumerate(records, start=1):
                for col_idx, val in enumerate(_row_cells(rec)):
                    ws.write_string(row_idx, col_idx, val, cell_fmt)
            wb.close()

        # 3. Export Smart-Merge Delta Payload (`yeni_veri_birlestirme.json`)
        merge_file = out_path / "yeni_veri_birlestirme.json"
        merge_payload = {
            "schema": "htmlandhtml.veri-bankasi.v8",
            "package_title": package_title,
            "generated_at": now_iso,
            "requested_quota": quota,
            "delivered_count": len(records),
            "records": [
                {
                    "id": r.record_id,
                    "company": r.company_name,
                    "sector": r.sector,
                    "nace": r.nace_code,
                    "role": r.business_role,
                    "city": r.city,
                    "district": r.district,
                    "address": r.address,
                    "website": r.website,
                    "tax_id": r.vkn_or_lei,
                    "whatsapp": r.whatsapp_url,
                    "phones": r.phones,
                    "emails": r.emails,
                    "verify_status": r.deliverability_status,
                    "score": round(r.confidence_score * 100),
                }
                for r in records
            ],
        }
        merge_file.write_text(json.dumps(merge_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        # 4. Export Single-File Offline Light-Mode CRM (`Satis_Takip_CRM.html`)
        crm_file = out_path / "Satis_Takip_CRM.html"
        crm_html = _build_light_mode_single_file_crm_html(package_title, records, now_iso)
        crm_file.write_text(crm_html, encoding="utf-8")

        return {
            "requested_quota": quota,
            "delivered_count": len(records),
            "quota_fulfilled": len(records) >= quota,
            "files": {
                "xlsx": str(xlsx_file) if xlsx_file.exists() else None,
                "csv": str(csv_file),
                "merge_json": str(merge_file),
                "crm_html": str(crm_file),
            },
        }


# ===========================================================================
# SIDECAR INFRASTRUCTURE GENERATOR (MIT AfterShip Go Verifier + Crawl4AI)
# ===========================================================================

AFTERSHIP_MIT_GO_SERVER = """package main

import (
\t"encoding/json"
\t"log"
\t"net/http"
\t"os"
\t"time"

\temailverifier "github.com/AfterShip/email-verifier"
)

func initVerifier() *emailverifier.Verifier {
\tv := emailverifier.NewVerifier().
\t\tConnectTimeout(4 * time.Second).
\t\tOperationTimeout(6 * time.Second)

\tif proxy := os.Getenv("APEX_SMTP_PROXY"); proxy != "" {
\t\tv.Proxy(proxy)
\t}

\tif os.Getenv("DISABLE_SMTP_CHECK") != "1" {
\t\tv.EnableSMTPCheck().
\t\t\tEnableCatchAllCheck()
\t}
\treturn v
}

var verifier = initVerifier()

func main() {
\tif os.Getenv("ENABLE_DISPOSABLE_AUTOUPDATE") == "1" {
\t\tgo func() {
\t\t\tverifier.EnableAutoUpdateDisposable()
\t\t}()
\t}
\tmux := http.NewServeMux()
\tmux.HandleFunc("/healthz", func(w http.ResponseWriter, r *http.Request) {
\t\tw.Header().Set("Content-Type", "application/json")
\t\t_, _ = w.Write([]byte(`{"status":"ok","service":"aftership-verifier"}`))
\t})
\tmux.HandleFunc("/v1/verify", func(w http.ResponseWriter, r *http.Request) {
\t\temail := r.URL.Query().Get("email")
\t\tw.Header().Set("Content-Type", "application/json")
\t\tret, err := verifier.Verify(email)
\t\tif ret != nil {
\t\t\t_ = json.NewEncoder(w).Encode(ret)
\t\t\treturn
\t\t}
\t\tif err != nil {
\t\t\tw.WriteHeader(http.StatusBadGateway)
\t\t\t_ = json.NewEncoder(w).Encode(map[string]any{"error": err.Error()})
\t\t\treturn
\t\t}
\t\t_ = json.NewEncoder(w).Encode(ret)
\t})
\tsrv := &http.Server{
\t\tAddr:         "127.0.0.1:8089",
\t\tHandler:      mux,
\t\tReadTimeout:  10 * time.Second,
\t\tWriteTimeout: 15 * time.Second,
\t}
\tlog.Println("[AfterShip-MIT] Live SMTP Verifier listening on http://127.0.0.1:8089")
\tlog.Fatal(srv.ListenAndServe())
}
"""

DOCKER_COMPOSE_APEX_YML = """services:
  crawl4ai-spa-engine:
    image: unclecode/crawl4ai:latest
    container_name: map_crawl4ai_v8
    ports:
      - "127.0.0.1:11235:11235"
    shm_size: "2g"
    restart: unless-stopped
"""


def write_sidecar_templates(target_dir: str) -> Dict[str, str]:
    base = pathlib.Path(target_dir)
    base.mkdir(parents=True, exist_ok=True)
    go_path = base / "aftership_verifier_server.go"
    compose_path = base / "docker-compose.apex.yml"
    go_path.write_text(AFTERSHIP_MIT_GO_SERVER, encoding="utf-8")
    compose_path.write_text(DOCKER_COMPOSE_APEX_YML, encoding="utf-8")
    return {"aftership_go_server": str(go_path), "docker_compose": str(compose_path)}


# ===========================================================================
# DROP-IN HTTP HOOK FOR `sagiarvil/map/app.py` (`BaseHTTPRequestHandler`)
# ===========================================================================


def assert_safe_http_local_file(raw_path: str, allowed_suffixes: Tuple[str, ...], data_root: Optional[str] = None) -> pathlib.Path:
    """Restrict HTTP-supplied local file paths strictly to app data dir or system temp dir."""
    if not raw_path:
        raise ValueError("Dosya yolu gerekli")
    resolved = pathlib.Path(raw_path).expanduser().resolve()
    if not resolved.is_file() or resolved.suffix.lower() not in allowed_suffixes:
        raise ValueError(f"Geçersiz veya bulunamayan dosya ({', '.join(allowed_suffixes)})")
    allowed_roots = [pathlib.Path(tempfile.gettempdir()).resolve(), (pathlib.Path(__file__).resolve().parent / "data").resolve()]
    if data_root:
        allowed_roots.append(pathlib.Path(data_root).resolve().parent)
    if not any(resolved == root or root in resolved.parents for root in allowed_roots):
        raise ValueError("HTTP üzerinden yalnızca veri/geçici dizin dosyalarına izin verilir")
    return resolved


def handle_apex_http_request(
    method: str,
    path: str,
    query_params: Dict[str, List[str]],
    db_path: str = "data/leads.sqlite3",
) -> Optional[Tuple[int, str, bytes]]:
    """
    Mount inside `app.py`'s `do_GET`:
        res = handle_apex_http_request("GET", parsed.path, qs, DB_PATH)
        if res:
            status, ctype, body = res
            ...
    """
    if method != "GET":
        return None

    def _json_resp(code: int, payload: Dict[str, Any]) -> Tuple[int, str, bytes]:
        return code, "application/json; charset=utf-8", json.dumps(payload, ensure_ascii=False).encode("utf-8")

    if path == "/api/v8/health":
        sidecar_url = os.environ.get("APEX_AFTERSHIP_URL", "http://127.0.0.1:8089")
        sidecar_up = LiveDeliverabilityEngine(aftership_sidecar_url=sidecar_url).sidecar_healthy(timeout=0.6)
        payload = {
            "engine": "Apex-V8-Enterprise",
            "duckdb": duckdb is not None,
            "crawl4ai": AsyncWebCrawler is not None,
            "scrapling": HAS_SCRAPLING,
            "patchright": HAS_PATCHRIGHT,
            "libpostal": _has_libpostal_available(),
            "usearch_hnsw": USearchIndex is not None,
            "fastembed": HAS_FASTEMBED,
            "model2vec": HAS_MODEL2VEC,
            "potion_multilingual_cached": bool(_find_cached_hf_snapshot("minishlab/potion-multilingual-128M")),
            "quackosm": HAS_QUACKOSM,
            "overture_schema": HAS_OVERTURE_SCHEMA,
            "pyosmium": osmium is not None,
            "docling": HAS_DOCLING,
            "mlx_lm": HAS_MLX_LM,
            "mlx_model_cached": bool(_find_cached_hf_snapshot("mlx-community/Qwen2.5-7B-Instruct-4bit")),
            "mlx_loaded_in_memory": bool(_MLX_MODEL_CACHE),
            "prewarm": get_prewarm_state(),
            "xlsxwriter": xlsxwriter is not None,
            "aftership_sidecar_running": sidecar_up,
            "projectdiscovery": {
                "dnsx": bool(resolve_external_binary("dnsx")),
                "httpx": bool(resolve_external_binary("httpx")),
                "katana": bool(resolve_external_binary("katana")),
            },
        }
        return _json_resp(200, payload)

    if path == "/api/v8/verify-email":
        raw_email = (query_params.get("email") or [""])[0].strip()
        if not raw_email or "@" not in raw_email:
            return _json_resp(400, {"error": "Geçerli bir e-posta parametresi (?email=...) gerekli"})
        sidecar_url = os.environ.get("APEX_AFTERSHIP_URL", "http://127.0.0.1:8089")
        deliv = LiveDeliverabilityEngine(aftership_sidecar_url=sidecar_url)
        res = asyncio.run(deliv.verify_email(raw_email))
        return _json_resp(200, dataclasses.asdict(res))

    if path == "/api/v8/classify-nace":
        name = (query_params.get("name") or [""])[0].strip()
        summary = (query_params.get("summary") or [""])[0].strip()
        use_llm = (query_params.get("llm") or ["1"])[0] not in ("0", "false", "no")
        if not name and not summary:
            return _json_resp(400, {"error": "Sınıflandırma için ?name= veya ?summary= gerekli"})
        clf = SemanticNaceClassifier()
        nace = clf.classify(name, summary)
        qual_obj = LocalStructuredQualifier()
        qual = qual_obj.qualify_text_with_mlx(f"{name} {summary}") if use_llm else qual_obj.qualify_text(f"{name} {summary}")
        return _json_resp(200, {"nace": nace, "qualification": qual})

    if path == "/api/v8/tech-probe":
        target = (query_params.get("domain") or query_params.get("url") or [""])[0].strip()
        deep = (query_params.get("deep") or ["0"])[0] in ("1", "true", "yes")
        try:
            return _json_resp(200, probe_domain_projectdiscovery(target, deep_crawl=deep))
        except ValueError as exc:
            return _json_resp(400, {"error": str(exc)})

    if path == "/api/v8/discover":
        source = (query_params.get("source") or ["commoncrawl"])[0].strip().lower()
        limit = max(1, min(5000, int((query_params.get("limit") or ["100"])[0])))
        eng = GlobalDiscoveryEngine()
        try:
            if source == "commoncrawl":
                tld = (query_params.get("tld") or ["com.tr"])[0]
                kw = (query_params.get("kw") or ["iletisim|hakkimizda|contact"])[0]
                items = eng.query_commoncrawl_corporate_hosts(tld_suffix=tld, url_keyword_regex=kw, limit=limit)
            elif source == "gleif":
                csv_path = (query_params.get("csv_path") or [""])[0].strip()
                p_csv = assert_safe_http_local_file(csv_path, (".csv",), db_path)
                country = (query_params.get("country") or ["TR"])[0].upper()
                city = (query_params.get("city") or [""])[0]
                with p_csv.open("r", encoding="utf-8", errors="ignore") as f_csv:
                    items = eng.parse_gleif_golden_copy_csv(f_csv, country_codes={country} if country else None, city_filter=city or None, limit=limit)
            elif source in ("osm_pbf", "quackosm"):
                pbf_path = (query_params.get("pbf_path") or [""])[0].strip()
                p_pbf = assert_safe_http_local_file(pbf_path, (".pbf",), db_path)
                items = eng.scan_osm_pbf_via_quackosm(str(p_pbf), limit=limit) if source == "quackosm" else eng.scan_osm_industrial_pbf(str(p_pbf), limit=limit)
            else:
                return _json_resp(400, {"error": "Desteklenmeyen keşif kaynağı (commoncrawl|gleif|osm_pbf|quackosm)"})
            return _json_resp(200, {"source": source, "count": len(items), "records": [dataclasses.asdict(x) for x in items]})
        except ValueError as exc:
            return _json_resp(400, {"error": str(exc)})
        except Exception as exc:
            return _json_resp(502, {"error": f"{type(exc).__name__}: {exc}"})

    if path == "/api/v8/pdf-extract":
        pdf_src = (query_params.get("url") or query_params.get("path") or [""])[0].strip()
        try:
            if pdf_src and not pdf_src.startswith(("http://", "https://")):
                pdf_src = str(assert_safe_http_local_file(pdf_src, (".pdf",), db_path))
            return _json_resp(200, parse_corporate_pdf_with_docling(pdf_src))
        except ValueError as exc:
            return _json_resp(400, {"error": str(exc)})
        except Exception as exc:
            return _json_resp(502, {"error": f"{type(exc).__name__}: {exc}"})

    if path == "/api/v8/export-crm.html":
        quota = max(1, min(10000, int((query_params.get("quota") or ["1000"])[0])))
        city = (query_params.get("city") or [""])[0]
        sector = (query_params.get("sector") or [""])[0]
        title = (query_params.get("title") or ["Kurumsal Firma Paketi"])[0]
        packager = VeriBankasiFulfillmentPackager(db_path=db_path)
        with tempfile.TemporaryDirectory(prefix="vb_crm_") as tmp:
            bundle = packager.export_full_bundle(tmp, title, quota=quota, city_filter=city, sector_query=sector)
            crm_bytes = pathlib.Path(bundle["files"]["crm_html"]).read_bytes()
        return 200, "text/html; charset=utf-8", crm_bytes

    return None


# ===========================================================================
# CLI ENTRYPOINT
# ===========================================================================


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Apex V8 Industrial Engine & Veri Bankası Fulfillment CLI for sagiarvil/map"
    )
    parser.add_argument("--db", default="data/leads.sqlite3", help="SQLite veritabanı yolu")
    parser.add_argument("--export-dir", default="", help="4'lü Veri Bankası paket çıktı klasörü")
    parser.add_argument("--title", default="İzmir & Ege Üretici Paketi", help="CRM ve paket başlığı")
    parser.add_argument("--quota", type=int, default=1000, help="Paket kotası (100/500/1000/5000)")
    parser.add_argument("--city", default="", help="İl / Şehir filtresi")
    parser.add_argument("--sector", default="", help="Sektör / NACE arama filtresi")
    parser.add_argument("--write-sidecars", default="", help="Go SMTP ve Crawl4AI yan servis şablonlarını yaz")
    args = parser.parse_args(argv)

    if args.write_sidecars:
        paths = write_sidecar_templates(args.write_sidecars)
        print(json.dumps({"sidecars_written": paths}, ensure_ascii=False, indent=2))

    if args.export_dir:
        packager = VeriBankasiFulfillmentPackager(db_path=args.db)
        summary = packager.export_full_bundle(
            output_dir=args.export_dir,
            package_title=args.title,
            quota=args.quota,
            city_filter=args.city,
            sector_query=args.sector,
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
