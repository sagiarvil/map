"""Steel-Solid Tier-0 High-Speed B2B Contact & Decision-Maker Harvester (Turkey & Worldwide).

Two-Phase Streaming Waterfall Architecture:
  Phase 1 (<1.5s Instant Yield):
    - Queries 1.73M+ SQLite FTS5 catalog (with email-prefix + keyword + B2B supplier matching)
    - Simultaneously runs fast multi-engine OSINT snippet extraction (SearXNG + DDGS)
    - Returns up to 1,000+ rich companies with phones, WhatsApp & emails immediately!

  Phase 2 (3-4s Progressive Streaming Batches):
    - `discover_external_targets(...)`: Multi-page SearXNG (pageno 1..3) + DDGS + GitHub + CT
    - `enrich_target_batch(...)`: 24-coroutine `curl_cffi` HTTP/2 + `Lexbor C` + `PyMuPDF` PDF +
      Cloudflare `cfemail` XOR + Decision-Maker NER + 16-pattern Email Permutation +
      Live Go AfterShip / Rust ReacherHQ SMTP `RCPT TO` verification
"""
from __future__ import annotations

import logging

import asyncio
import concurrent.futures
import csv
import datetime as dt
import html as _html
import importlib.util
import io
import ipaddress
import json
import os
import pathlib
import random
import re
import socket
import sqlite3
import string
import subprocess
import tempfile
import threading
import time
import unicodedata
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import quote_plus, unquote, urljoin, urlsplit

try:
    import orjson as _orjson
except ImportError:  # pragma: no cover
    _orjson = None  # type: ignore[assignment]

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]

try:
    from curl_cffi import requests as _curl_requests
except ImportError:  # pragma: no cover
    _curl_requests = None  # type: ignore[assignment]

try:
    from ddgs import DDGS as _DDGS
except ImportError:  # pragma: no cover
    try:
        from duckduckgo_search import DDGS as _DDGS  # type: ignore[no-redef]
    except ImportError:  # pragma: no cover
        _DDGS = None  # type: ignore[assignment]

try:
    import phonenumbers as _phonenumbers
    from phonenumbers import PhoneNumberFormat as _PhoneNumberFormat
    from phonenumbers import PhoneNumberType as _PhoneNumberType
except ImportError:  # pragma: no cover
    _phonenumbers = None  # type: ignore[assignment]
    _PhoneNumberFormat = None  # type: ignore[assignment]
    _PhoneNumberType = None  # type: ignore[assignment]

try:
    import dns.resolver as _dns_resolver
except ImportError:  # pragma: no cover
    _dns_resolver = None  # type: ignore[assignment]

try:
    from selectolax.lexbor import LexborHTMLParser as _LexborHTMLParser
except ImportError:  # pragma: no cover
    _LexborHTMLParser = None  # type: ignore[assignment]

try:
    import pymupdf as _pymupdf
except ImportError:  # pragma: no cover
    _pymupdf = None  # type: ignore[assignment]

try:
    import pdfplumber as _pdfplumber
except ImportError:  # pragma: no cover
    _pdfplumber = None  # type: ignore[assignment]

try:
    import xlsxwriter as _xlsxwriter
except ImportError:  # pragma: no cover
    _xlsxwriter = None  # type: ignore[assignment]

try:
    from rapidfuzz import fuzz as _rapidfuzz
except ImportError:  # pragma: no cover
    _rapidfuzz = None  # type: ignore[assignment]

try:
    import tier0_enterprise as _ent
except ImportError:  # pragma: no cover
    _ent = None  # type: ignore[assignment]

try:
    import marketplace_engine as _mkt
except ImportError:  # pragma: no cover
    _mkt = None  # type: ignore[assignment]

try:
    import pharma_health_engine as _pharma
except ImportError:  # pragma: no cover
    _pharma = None  # type: ignore[assignment]

try:
    import catalog as _cat
except ImportError:  # pragma: no cover
    _cat = None  # type: ignore[assignment]

HAS_GLINER = importlib.util.find_spec("gliner") is not None

ROOT = pathlib.Path(__file__).resolve().parent
_SIDECAR_LOCK = threading.Lock()
_SIDECAR_PROC: Optional[subprocess.Popen[Any]] = None
_PORT25_LOCK = threading.Lock()
_PORT25_CACHE: Optional[Tuple[float, bool]] = None

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_TR_TRANS = str.maketrans("çğıöşüÇĞIİÖŞÜ", "cgiosuCGIIOSU")

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_BAD_EMAIL_DOMAINS = frozenset({
    "example.com", "example.org", "example.net", "example.com.tr", "test.com", "domain.com", "email.com",
    "yourdomain.com", "sentry.io", "wixpress.com", "sentry-next.wixpress.com",
    "schema.org", "w3.org", "creativecommons.org", "placeholder.com", "noreply.github.com",
    "users.noreply.github.com", "company.com", "firma.com", "firma.com.tr", "sirket.com",
    "yilmaz.com", "soyad.com", "isim.com", "ornek.com", "ornek.com.tr", "ornekfirma.com",
    "alanadi.com", "domain.com.tr", "siteadi.com", "websiteniz.com",
    "destek.yandex.com.tr", "support.yandex.ru", "yandex-team.ru", "support.google.com",
    "trendyol.com", "hepsiburada.com", "n11.com", "sahibinden.com", "pazarama.com",
    "pttavm.com", "ciceksepeti.com", "idefix.com", "koctas.com.tr", "teknosa.com",
    "amazon.com", "amazon.de", "amazon.co.uk", "amazon.com.tr", "amazon.fr", "amazon.it", "amazon.es",
    "alibaba.com", "alibaba-inc.com", "aliexpress.com", "made-in-china.com", "indiamart.com",
    "ebay.com", "ebay.de", "ebay.co.uk", "etsy.com", "mercadolibre.com", "mercadolibre.com.mx",
    "mercadolivre.com.br", "allegro.pl", "otto.de", "walmart.com", "rakuten.co.jp", "rakuten.com",
    "europages.com", "kompass.com", "globalsources.com",
})

_BAD_EMAIL_TLDS = frozenset({
    "png", "jpg", "jpeg", "gif", "webp", "svg", "ico", "css", "js", "woff", "woff2",
    "ttf", "eot", "map", "pdf", "zip", "mp4", "mp3", "webm", "avif",
})

_FREE_MAIL_DOMAINS = frozenset({
    "gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "yandex.com", "yandex.com.tr",
    "mynet.com", "icloud.com", "live.com", "msn.com", "aol.com", "mail.ru", "proton.me",
    "protonmail.com", "gmx.de", "web.de", "hotmail.com.tr", "yahoo.co.uk",
})

_SKIP_CRAWL_DOMAINS = frozenset({
    "facebook.com", "www.facebook.com", "instagram.com", "www.instagram.com",
    "twitter.com", "x.com", "linkedin.com", "www.linkedin.com", "tr.linkedin.com",
    "de.linkedin.com", "uk.linkedin.com", "youtube.com", "www.youtube.com",
    "tiktok.com", "pinterest.com", "wikipedia.org", "en.wikipedia.org", "tr.wikipedia.org",
    "play.google.com", "apps.apple.com", "amazon.com", "amazon.com.tr", "trendyol.com",
    "hepsiburada.com", "n11.com", "sahibinden.com", "kariyer.net", "secretcv.com",
    "eleman.net", "iskur.gov.tr", "indeed.com", "glassdoor.com", "yenibiris.com",
    "dolap.com", "bulurum.com", "www.bulurum.com", "firmaekle.com", "kompass.com",
    "dnb.com", "yellowpages.com", "zoominfo.com", "apollo.io", "lusha.com", "rocketreach.co",
    "lakeb2b.com", "www.lakeb2b.com", "frescodata.com", "www.frescodata.com",
    "contactmetrix.com", "www.contactmetrix.com",
    "mailbat.com", "www.mailbat.com", "bookyourdata.com", "www.bookyourdata.com",
    "yandex.com.tr", "yandex.com", "harita.yandex.com.tr", "yandex.ru",
    "google.com", "www.google.com", "maps.google.com", "bing.com", "www.bing.com",
    "duckduckgo.com", "openstreetmap.org", "www.openstreetmap.org", "foursquare.com",
    "yemeksepeti.com", "www.yemeksepeti.com",
    "careerjet.com.tr", "careerjet.com", "jooble.org", "sikayetvar.com",
    "eksisozluk.com", "medium.com", "reddit.com", "quora.com",
    "tripadvisor.com", "tripadvisor.com.tr", "hepsiemlak.com", "zingat.com", "arabam.com",
})

_DNS_ALIVE_CACHE: Dict[str, bool] = {}


def _is_skipped_crawl_host(host: str) -> bool:
    """Return True if host or any parent domain is a non-corporate social/job/search/marketplace portal."""
    h = (host or "").strip().lower().lstrip("www.")
    if not h:
        return True
    if h.endswith((".edu.tr", ".gov.tr", ".k12.tr", ".bel.tr", ".pol.tr", ".tsk.tr", ".edu")):
        return True
    if h in _SKIP_CRAWL_DOMAINS:
        return True
    if _mkt is not None and _mkt.is_marketplace_domain(h):
        return True
    return any(h.endswith("." + sd) for sd in _SKIP_CRAWL_DOMAINS)


_SSRF_HOST_CACHE: Dict[str, Tuple[bool, str]] = {}


def _resolve_host_ips_fast(host: str, lifetime: float = 1.1) -> Set[str]:
    """Fast bounded DNS A/AAAA lookup (<1.1s even on sluggish/NXDOMAIN nameservers)."""
    ips: Set[str] = set()
    if _dns_resolver is not None:
        res = _dns_resolver.Resolver()
        res.timeout = min(0.7, lifetime)
        res.lifetime = lifetime
        for rtype in ("A", "AAAA"):
            try:
                ans = res.resolve(host, rtype)
                for rr in ans:
                    ip_txt = getattr(rr, "address", "") or str(rr).strip()
                    if ip_txt:
                        ips.add(ip_txt)
                if ips and rtype == "A":
                    break
            except Exception:
                continue
        return ips
    try:
        infos = socket.getaddrinfo(host, 80, type=socket.SOCK_STREAM)
        ips = {info[4][0] for info in infos if info and info[4]}
    except OSError:
        return set()
    return ips


def _domain_resolves_fast(host: str) -> bool:
    """Cached fast DNS A/AAAA pre-check (<1.1s cap on NXDOMAIN) to avoid queuing dead synthesized domains."""
    h = (host or "").strip().lower().lstrip("www.")
    if not h or "." not in h:
        return False
    if h.endswith(".example.com") or h.endswith(".example.com.tr") or h.endswith(".example.org"):
        return True
    cached = _DNS_ALIVE_CACHE.get(h)
    if cached is not None:
        return cached
    ok = bool(_resolve_host_ips_fast(h, lifetime=1.1))
    if len(_DNS_ALIVE_CACHE) < 4096:
        _DNS_ALIVE_CACHE[h] = ok
    return ok

_GENERIC_ROLE_PREFIXES = frozenset({
    "info", "iletisim", "contact", "bilgi", "office", "merkez", "hello", "support",
    "destek", "help", "admin", "webmaster", "mail", "post", "kurumsal", "genel",
    "satinalma", "purchasing", "procurement", "tedarik", "sourcing", "einkauf", "achats",
    "satis", "sales", "ihracat", "export", "import", "ithalat", "ik", "hr", "kariyer",
    "muhasebe", "finans", "finance", "accounting", "efatura", "kep", "lojistik", "logistics",
    "uretim", "production", "kalite", "quality", "teklif", "rfq", "quote",
})

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,14}")
_OBFUSCATED_EMAIL_RE = re.compile(
    r"([a-zA-Z0-9._%+\-]+)\s*(?:\[at\]|\(at\)|\{at\}|\bat\b|&#64;|&commat;)\s*"
    r"([a-zA-Z0-9.\-]+)\s*(?:\[dot\]|\(dot\)|\{dot\}|\bdot\b|&#46;)\s*([a-zA-Z]{2,12})",
    re.IGNORECASE,
)
_CF_EMAIL_RE = re.compile(r'data-cfemail=["\']([0-9a-fA-F]{4,})["\']')
_PHONE_CONTEXT_RE = re.compile(r"(?:\+|00)?\d[\d\s().\-/]{6,20}\d")
_TR_444_0850_RE = re.compile(r"\b(?:444[\s\-]?\d[\s\-]?\d{3}|0\s?850[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2})\b")
_KEP_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]*\.kep\.tr\b", re.IGNORECASE)
_MERSIS_RE = re.compile(r"\b(0\d{15})\b")
_VKN_CTX_RE = re.compile(r"(?:vkn|vergi\s*(?:no|numaras[ıi]|kimlik))[:\s.#\-]*([0-9]{10})\b", re.IGNORECASE)
_EUVAT_RE = re.compile(r"\b((?:DE|FR|IT|NL|ES|AT|BE|PL|RO|BG|GB)\d{8,12})\b")

KEYWORD_KNOWLEDGE_GRAPH: Dict[str, Dict[str, Any]] = {
    "satın alma": {
        "synonyms": [
            "satın alma", "satinalma", "satınalma", "purchasing", "procurement",
            "supply chain", "tedarik", "tedarikçi", "sourcing", "buyer", "einkauf",
            "beschaffung", "achats", "approvisionnement", "acquisti", "compras", "inkoop",
        ],
        "b2b_expansion": ["toptan", "wholesaler", "manufacturer", "imalat", "sanayi", "fabrika", "distribütör", "endüstriyel"],
        "decision_maker_titles": [
            "Satın Alma Müdürü", "Satınalma Müdürü", "Satın Alma Yöneticisi",
            "Tedarik Zinciri Müdürü", "Purchasing Manager", "Procurement Manager",
            "Head of Procurement", "Supply Chain Manager", "Einkaufsleiter", "Directeur des Achats",
        ],
        "email_prefixes": [
            "satinalma", "satin.alma", "satin-alma", "purchasing", "procurement",
            "tedarik", "sourcing", "supply", "supplychain", "einkauf", "achats",
            "acquisti", "compras", "inkoop", "buyer", "vendor",
        ],
        "url_slugs": [
            "satinalma", "satin-alma", "purchasing", "procurement", "tedarik",
            "tedarikci", "suppliers", "sourcing", "einkauf", "achats", "ekibimiz",
            "yonetim", "team", "iletisim", "contact", "hakkimizda", "about", "impressum",
        ],
        "dork_en": "purchasing procurement",
        "dork_tr": "satın alma tedarik",
    },
    "ihracat": {
        "synonyms": ["ihracat", "dış ticaret", "export", "international sales", "foreign trade", "global sales", "exportation"],
        "b2b_expansion": ["manufacturer", "imalat", "sanayi", "toptan", "wholesaler"],
        "decision_maker_titles": ["İhracat Müdürü", "Dış Ticaret Müdürü", "Export Manager", "International Sales Manager"],
        "email_prefixes": ["ihracat", "export", "exports", "disticaret", "foreigntrade", "global", "intl", "international"],
        "url_slugs": ["ihracat", "export", "dis-ticaret", "foreign-trade", "team", "contact", "iletisim"],
        "dork_en": "export sales",
        "dork_tr": "ihracat dış ticaret",
    },
    "ithalat": {
        "synonyms": ["ithalat", "import", "dış ticaret", "foreign trade", "importation"],
        "b2b_expansion": ["toptan", "wholesaler", "distributor"],
        "decision_maker_titles": ["İthalat Müdürü", "Dış Ticaret Müdürü", "Import Manager", "Sourcing Director"],
        "email_prefixes": ["ithalat", "import", "imports", "disticaret", "purchasing", "procurement"],
        "url_slugs": ["ithalat", "import", "dis-ticaret", "contact", "iletisim"],
        "dork_en": "import trade",
        "dork_tr": "ithalat dış ticaret",
    },
    "insan kaynakları": {
        "synonyms": ["insan kaynakları", "ik", "human resources", "hr", "talent", "recruitment", "kariyer", "personel"],
        "b2b_expansion": [],
        "decision_maker_titles": ["İnsan Kaynakları Müdürü", "İK Müdürü", "HR Manager", "Head of HR"],
        "email_prefixes": ["ik", "hr", "insankaynaklari", "kariyer", "career", "careers", "jobs", "talent", "personel"],
        "url_slugs": ["insan-kaynaklari", "kariyer", "hr", "careers", "team", "iletisim", "contact"],
        "dork_en": "human resources",
        "dork_tr": "insan kaynakları ik",
    },
    "idari işler": {
        "synonyms": [
            "idari işler", "idari isler", "tesis yönetimi", "tesis yonetimi", "bina yönetimi",
            "facility management", "workplace", "ofis yönetimi", "administrative affairs", "teknik hizmetler",
        ],
        "b2b_expansion": ["holding", "fabrika", "sanayi", "plaza", "hastane", "genel müdürlük"],
        "decision_maker_titles": [
            "İdari İşler Müdürü", "Tesis Yönetimi Müdürü", "İdari İşler ve Satın Alma Müdürü",
            "Workplace Manager", "Facility Manager", "Teknik ve İdari İşler Müdürü",
        ],
        "email_prefixes": [
            "idariisler", "idari.isler", "idari", "tesis", "facility", "facilities",
            "workplace", "teknik", "operasyon", "satinalma",
        ],
        "url_slugs": ["idari-isler", "kurumsal", "yonetim", "ekibimiz", "hakkimizda", "iletisim", "contact"],
        "dork_en": "facility management administrative affairs",
        "dork_tr": "idari işler tesis yönetimi",
    },
    "kongre": {
        "synonyms": [
            "kongre", "sempozyum", "etkinlik", "kurumsal iletişim", "lansman",
            "congress", "event management", "corporate communications", "medical affairs",
        ],
        "b2b_expansion": ["ilaç", "pharma", "medikal", "otel", "organizasyon"],
        "decision_maker_titles": [
            "Kongre ve Etkinlik Yöneticisi", "Kurumsal İletişim Müdürü", "Pazarlama Müdürü",
            "Medikal Direktör", "Event Manager", " Ürün Müdürü",
        ],
        "email_prefixes": [
            "kongre", "etkinlik", "event", "events", "kurumsaliletisim",
            "pazarlama", "marketing", "medikal", "iletisim",
        ],
        "url_slugs": ["etkinlik", "kongre", "kurumsal-iletisim", "medikal", "iletisim", "contact"],
        "dork_en": "congress event manager pharma",
        "dork_tr": "kongre etkinlik kurumsal iletişim",
    },
    "mimari proje": {
        "synonyms": [
            "mimari proje", "inşaat emlak", "yatırım", "şube açılış", "konsept",
            "store development", "construction", "fit out", "uygulama projesi",
        ],
        "b2b_expansion": ["banka", "perakende", "zincir", "otel", "hastane", "mimarlık"],
        "decision_maker_titles": [
            "Mimari Proje Müdürü", "İnşaat ve Emlak Müdürü", "Yatırımlar Direktörü",
            "Mağaza Geliştirme Müdürü", "Teknik Müdür",
        ],
        "email_prefixes": ["mimari", "proje", "yatirim", "insaat", "emlak", "teknik", "satinalma"],
        "url_slugs": ["projeler", "yatirimci-iliskileri", "kurumsal", "iletisim", "contact"],
        "dork_en": "architecture construction project manager",
        "dork_tr": "mimari proje inşaat emlak yatırım",
    },
    "muhasebe": {
        "synonyms": ["muhasebe", "finans", "mali işler", "accounting", "finance", "billing", "efatura", "e-fatura"],
        "b2b_expansion": [],
        "decision_maker_titles": ["Muhasebe Müdürü", "Finans Müdürü", "CFO", "Finance Manager", "Accounting Manager"],
        "email_prefixes": ["muhasebe", "finans", "finance", "accounting", "billing", "accounts", "efatura", "fatura", "cari"],
        "url_slugs": ["muhasebe", "finans", "finance", "iletisim", "contact", "kunye"],
        "dork_en": "accounting finance",
        "dork_tr": "muhasebe finans",
    },
    "satış": {
        "synonyms": ["satış", "satis", "pazarlama", "sales", "business development", "toptan", "wholesale", "b2b"],
        "b2b_expansion": ["toptan", "wholesaler", "bayi"],
        "decision_maker_titles": ["Satış Müdürü", "Ticari Direktör", "Sales Manager", "Sales Director"],
        "email_prefixes": ["satis", "sales", "pazarlama", "marketing", "b2b", "toptan", "ticaret"],
        "url_slugs": ["satis", "sales", "teklif", "quote", "ekibimiz", "team", "iletisim", "contact"],
        "dork_en": "sales b2b",
        "dork_tr": "satış pazarlama",
    },
    "lojistik": {
        "synonyms": ["lojistik", "nakliye", "nakliyat", "sevkiyat", "logistics", "freight", "shipping", "transport", "cargo"],
        "b2b_expansion": ["kargo", "antrepo", "spedition"],
        "decision_maker_titles": ["Lojistik Müdürü", "Sevkiyat Müdürü", "Logistics Manager", "Operations Director"],
        "email_prefixes": ["lojistik", "logistics", "sevkiyat", "nakliye", "shipping", "freight", "dispatch", "operasyon"],
        "url_slugs": ["lojistik", "logistics", "shipping", "iletisim", "contact"],
        "dork_en": "logistics freight",
        "dork_tr": "lojistik nakliye",
    },
    "üretim": {
        "synonyms": ["üretim", "uretim", "imalat", "fabrika", "fason", "cnc", "manufacturing", "production", "factory"],
        "b2b_expansion": ["sanayi", "metal", "makina", "plastik"],
        "decision_maker_titles": ["Üretim Müdürü", "Fabrika Müdürü", "Production Manager", "Plant Manager"],
        "email_prefixes": ["uretim", "imalat", "production", "manufacturing", "factory", "plant", "teknik", "proje"],
        "url_slugs": ["uretim", "production", "fabrika", "factory", "iletisim", "contact"],
        "dork_en": "manufacturing factory",
        "dork_tr": "üretim imalat",
    },
    "teklif": {
        "synonyms": ["teklif", "ihale", "rfq", "quotation", "tender", "bid"],
        "b2b_expansion": ["satinalma", "tedarik"],
        "decision_maker_titles": ["İhale Müdürü", "Teklif Müdürü", "Satın Alma Müdürü", "Tender Manager"],
        "email_prefixes": ["teklif", "ihale", "rfq", "quote", "quotes", "tender", "satis", "proje"],
        "url_slugs": ["teklif", "teklif-al", "quote", "rfq", "iletisim", "contact"],
        "dork_en": "rfq tender",
        "dork_tr": "teklif ihale",
    },
    "bilgi işlem": {
        "synonyms": ["bilgi işlem", "bilgiislem", "bilişim", "it", "bt", "information technology", "yazılım"],
        "b2b_expansion": [],
        "decision_maker_titles": ["Bilgi İşlem Müdürü", "BT Müdürü", "IT Manager", "CTO", "CIO"],
        "email_prefixes": ["bt", "it", "bilgiislem", "sistem", "teknoloji", "cto"],
        "url_slugs": ["bilgi-islem", "it", "iletisim", "contact"],
        "dork_en": "it department cto",
        "dork_tr": "bilgi işlem müdürü",
    },
    "pazarlama": {
        "synonyms": ["pazarlama", "kurumsal iletişim", "marketing", "brand", "pr"],
        "b2b_expansion": [],
        "decision_maker_titles": ["Pazarlama Müdürü", "Kurumsal İletişim Müdürü", "Marketing Manager", "CMO"],
        "email_prefixes": ["pazarlama", "marketing", "kurumsaliletisim", "pr", "medya"],
        "url_slugs": ["pazarlama", "kurumsal-iletisim", "marketing", "iletisim", "contact"],
        "dork_en": "marketing communications",
        "dork_tr": "pazarlama kurumsal iletişim",
    },
    "yönetim": {
        "synonyms": ["üst yönetim", "genel müdürlük", "genel müdür", "ceo", "management", "executive"],
        "b2b_expansion": [],
        "decision_maker_titles": ["Genel Müdür", "CEO", "Yönetim Kurulu Başkanı", "Managing Director"],
        "email_prefixes": ["yonetim", "genelmudur", "ceo", "gm", "md", "sekreterya"],
        "url_slugs": ["yonetim", "yonetim-kurulu", "leadership", "management", "iletisim", "contact"],
        "dork_en": "ceo executive management",
        "dork_tr": "genel müdür yönetim",
    },
}

COUNTRY_SPECS: Dict[str, Dict[str, Any]] = {
    "turkiye": {"iso": "TR", "dial": "+90", "tld": ".com.tr", "cc_tld": "com.tr", "lang": "tr", "ddg_region": "tr-tr", "name": "Türkiye"},
    "almanya": {"iso": "DE", "dial": "+49", "tld": ".de", "cc_tld": "de", "lang": "de", "ddg_region": "de-de", "name": "Almanya"},
    "ingiltere": {"iso": "GB", "dial": "+44", "tld": ".co.uk", "cc_tld": "co.uk", "lang": "en", "ddg_region": "uk-en", "name": "İngiltere"},
    "abd": {"iso": "US", "dial": "+1", "tld": ".com", "cc_tld": "com", "lang": "en", "ddg_region": "us-en", "name": "ABD"},
    "hollanda": {"iso": "NL", "dial": "+31", "tld": ".nl", "cc_tld": "nl", "lang": "nl", "ddg_region": "nl-nl", "name": "Hollanda"},
    "fransa": {"iso": "FR", "dial": "+33", "tld": ".fr", "cc_tld": "fr", "lang": "fr", "ddg_region": "fr-fr", "name": "Fransa"},
    "italya": {"iso": "IT", "dial": "+39", "tld": ".it", "cc_tld": "it", "lang": "it", "ddg_region": "it-it", "name": "İtalya"},
    "ispanya": {"iso": "ES", "dial": "+34", "tld": ".es", "cc_tld": "es", "lang": "es", "ddg_region": "es-es", "name": "İspanya"},
    "bae": {"iso": "AE", "dial": "+971", "tld": ".ae", "cc_tld": "ae", "lang": "en", "ddg_region": "xa-en", "name": "BAE"},
    "suudi arabistan": {"iso": "SA", "dial": "+966", "tld": ".sa", "cc_tld": "sa", "lang": "en", "ddg_region": "sa-ar", "name": "Suudi Arabistan"},
    "polonya": {"iso": "PL", "dial": "+48", "tld": ".pl", "cc_tld": "pl", "lang": "pl", "ddg_region": "pl-pl", "name": "Polonya"},
    "romanya": {"iso": "RO", "dial": "+40", "tld": ".ro", "cc_tld": "ro", "lang": "ro", "ddg_region": "ro-ro", "name": "Romanya"},
    "avusturya": {"iso": "AT", "dial": "+43", "tld": ".at", "cc_tld": "at", "lang": "de", "ddg_region": "at-de", "name": "Avusturya"},
    "isvicre": {"iso": "CH", "dial": "+41", "tld": ".ch", "cc_tld": "ch", "lang": "de", "ddg_region": "ch-de", "name": "İsviçre"},
    "belcika": {"iso": "BE", "dial": "+32", "tld": ".be", "cc_tld": "be", "lang": "fr", "ddg_region": "be-fr", "name": "Belçika"},
    "azerbaycan": {"iso": "AZ", "dial": "+994", "tld": ".az", "cc_tld": "az", "lang": "az", "ddg_region": "wt-wt", "name": "Azerbaycan"},
    "kanada": {"iso": "CA", "dial": "+1", "tld": ".ca", "cc_tld": "ca", "lang": "en", "ddg_region": "ca-en", "name": "Kanada"},
    "rusya": {"iso": "RU", "dial": "+7", "tld": ".ru", "cc_tld": "ru", "lang": "ru", "ddg_region": "ru-ru", "name": "Rusya"},
    "cin": {"iso": "CN", "dial": "+86", "tld": ".cn", "cc_tld": "cn", "lang": "en", "ddg_region": "wt-wt", "name": "Çin"},
    "hindistan": {"iso": "IN", "dial": "+91", "tld": ".in", "cc_tld": "in", "lang": "en", "ddg_region": "in-en", "name": "Hindistan"},
}

_GENERIC_GTLDS: Set[str] = {"com", "net", "org", "info", "biz", "co", "io", "ai", "dev", "app", "xyz"}

_CLOUDFLARE_IPV4_NETS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22",
        "141.101.64.0/18", "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20",
        "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
        "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    )
)

_TR_CITY_TOKENS: Tuple[str, ...] = (
    "turkiye", "istanbul", "ankara", "izmir", "bursa", "antalya", "adana", "konya",
    "gaziantep", "mersin", "kocaeli", "kayseri", "eskisehir", "samsun", "denizli",
    "mugla", "aydin", "manisa", "balikesir", "tekirdag", "trabzon", "sakarya",
    "buca", "bornova", "karsiyaka", "konak", "cesme", "alacati", "urla", "narlidere",
    "guzelbahce", "kadikoy", "besiktas", "sisli", "cankaya", "nilufer", "bodrum",
)


def is_cloudflare_proxy_ip(ip_str: str) -> bool:
    """Return True if ip_str belongs to Cloudflare Anycast proxy ranges (never treat as origin country)."""
    raw = (ip_str or "").strip()
    if not raw:
        return False
    try:
        addr = ipaddress.ip_address(raw)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv4Address):
        return any(addr in net for net in _CLOUDFLARE_IPV4_NETS)
    return False


def _has_strong_tr_signal(
    host: str,
    html_text: str = "",
    visible_text: str = "",
    phones: Optional[Sequence[Dict[str, Any]]] = None,
    city: str = "",
    district: str = "",
    address: str = "",
) -> bool:
    """Deterministic Turkey signal detector immune to .com gTLD, /en/ og:locale=en_US, and Cloudflare US proxy IPs."""
    if host and host.lower().endswith(".tr"):
        return True
    if phones:
        has_tr_ph = any((p.get("e164") or "").startswith("+90") or p.get("country") == "TR" for p in phones)
        has_us_ph = any((p.get("e164") or "").startswith("+1") or p.get("country") == "US" for p in phones)
        if has_tr_ph and not has_us_ph:
            return True
    low_html = (html_text or "").lower()
    if low_html:
        if (
            re.search(r'<html[^>]+lang=["\']?tr\b', low_html)
            or re.search(r'name=["\']geo\.region["\'][^>]+content=["\']tr(?:-[a-z0-9]+)?["\']', low_html)
            or re.search(r'content=["\']tr(?:-[a-z0-9]+)?["\'][^>]+name=["\']geo\.region["\']', low_html)
            or re.search(r'"addresscountry"\s*:\s*"(?:tr|tur|türkiye|turkiye|turkey)"', low_html)
            or re.search(r'property=["\']og:locale(?::alternate)?["\'][^>]+content=["\']tr_tr["\']', low_html)
            or re.search(r'hreflang=["\']tr(?:-tr)?["\']', low_html)
            or "wa.me/90" in low_html
            or "phone=90" in low_html
            or "tel:+90" in low_html
            or "tel:0090" in low_html
            or ".kep.tr" in low_html
            or re.search(r'"currenciesaccepted"\s*:\s*"[^"]*\btry\b', low_html)
        ):
            return True
    blob = fold_text(" ".join([visible_text or "", city or "", district or "", address or ""]))
    if "+90" in (visible_text or "") or re.search(r"\b00\s*90\s*[\d\s\-()]{8,}", visible_text or ""):
        return True
    loc_blob = fold_text(" ".join([city or "", district or "", address or ""]))
    if loc_blob and any(tok in loc_blob for tok in _TR_CITY_TOKENS):
        return True
    tr_hits = sum(1 for tok in (*_TR_CITY_TOKENS[:18], "iletisim", "mersis", "vkn", "mah.", "cad.", "sok.", "osb", "tic. ltd", "a.s.") if tok in blob)
    return tr_hits >= 2


def normalize_lead_country(
    raw_country: str,
    domain: str = "",
    phones: Optional[Sequence[Dict[str, Any]]] = None,
    city: str = "",
    district: str = "",
    address: str = "",
    scope_country: str = "",
) -> str:
    """Resolve authoritative lead country giving +90, .tr, and Turkish geo/address priority over ABD/US/empty fallbacks."""
    c_out = (raw_country or "").strip()
    c_fold = fold_text(c_out)
    is_ambiguous_or_us = (not c_fold) or c_fold in (
        "abd", "us", "usa", "united states", "united states of america",
        "global", "dunya geneli", "world", "bilinmiyor", "unknown",
    )
    if _has_strong_tr_signal(domain, "", address, phones=phones, city=city, district=district, address=address):
        if is_ambiguous_or_us or c_fold in ("turkiye", "turkey", "tr"):
            return "Türkiye"
    if c_out:
        return c_out
    sc_fold = fold_text(scope_country)
    if sc_fold in ("abd", "us", "usa", "united states"):
        # Never stamp ABD onto an unverified generic .com domain with zero US phone/location proof
        has_us_ph = bool(phones) and any((p.get("e164") or "").startswith("+1") for p in phones)
        if not has_us_ph and not (domain or "").lower().endswith((".us", ".gov", ".edu")):
            return "—"
    return scope_country or "—"


# ---------------------------------------------------------------------------
# Hygiene, Security & Identifier Primitives
# ---------------------------------------------------------------------------
def fold_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    s = unicodedata.normalize("NFKD", value.translate(_TR_TRANS))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^a-zA-Z0-9\s@.+_\-]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def ascii_slug_token(value: str) -> str:
    s = unicodedata.normalize("NFKD", (value or "").translate(_TR_TRANS))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z]", "", s.lower())


def csv_safe(value: Any) -> str:
    s = str(value or "")
    if s and s[0] in _FORMULA_PREFIXES:
        return "'" + s
    return s


def _json_loads(raw: bytes | str) -> Any:
    if _orjson is not None:
        return _orjson.loads(raw)
    return json.loads(raw)


def verify_gib_vkn_checksum(vkn: str) -> bool:
    s = re.sub(r"\D", "", str(vkn or ""))
    if len(s) != 10 or len(set(s)) == 1:
        return False
    total = 0
    for i in range(9):
        d = int(s[i])
        tmp = (d + (9 - i)) % 10
        val = 9 if tmp == 9 else ((tmp * (2 ** (9 - i))) % 9)
        total += val
    return ((10 - (total % 10)) % 10) == int(s[9])


def extract_corporate_tax_and_kep(text: str) -> Dict[str, Any]:
    if not text:
        return {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""}
    vkn_hit = ""
    for m in _VKN_CTX_RE.findall(text):
        if verify_gib_vkn_checksum(m):
            vkn_hit = m
            break
    if not vkn_hit:
        for m in re.findall(r"\b([1-9][0-9]{9})\b", text[:30000]):
            if verify_gib_vkn_checksum(m):
                vkn_hit = m
                break
    mersis_hit = ""
    for m in _MERSIS_RE.findall(text):
        if verify_gib_vkn_checksum(m[1:11]):
            mersis_hit = m
            break
    keps = _KEP_RE.findall(text)
    vats = _EUVAT_RE.findall(text)
    return {
        "vkn": vkn_hit,
        "mersis": mersis_hit,
        "kep": keps[0].lower() if keps else "",
        "eu_vat": vats[0].upper() if vats else "",
    }


def _is_public_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
        return not (
            ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_multicast or ip.is_reserved or ip.is_unspecified
        )
    except ValueError:
        return False


def is_ssrf_safe_url(url: str) -> Tuple[bool, str]:
    try:
        parsed = urlsplit(str(url or "").strip())
    except Exception:
        return False, "Geçersiz URL"
    if parsed.scheme not in ("http", "https"):
        return False, "Yalnızca HTTP/HTTPS desteklenir"
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        return False, "Yerel adres engellendi"
    if re.fullmatch(r"[\d.]+|[\da-fA-F:]+", host):
        if not _is_public_ip(host):
            return False, "Özel IP aralığı engellendi"
        return True, host
    if host.endswith((".example.com", ".example.com.tr", ".example.org")):
        return True, host
    cached_ssrf = _SSRF_HOST_CACHE.get(host)
    if cached_ssrf is not None:
        return cached_ssrf
    ips = _resolve_host_ips_fast(host, lifetime=1.2)
    if ips:
        if not all(_is_public_ip(ip) for ip in ips):
            res_t = (False, "DNS özel/yerel IP çözdü")
            _SSRF_HOST_CACHE[host] = res_t
            return res_t
        if len(_DNS_ALIVE_CACHE) < 4096:
            _DNS_ALIVE_CACHE[host] = True
    res_ok = (True, host)
    if len(_SSRF_HOST_CACHE) < 4096:
        _SSRF_HOST_CACHE[host] = res_ok
    return res_ok


def decode_cfemail(hex_payload: str) -> str:
    s = re.sub(r"[^0-9a-fA-F]", "", hex_payload or "")
    if len(s) < 4 or len(s) % 2 != 0:
        return ""
    try:
        key = int(s[:2], 16)
        return "".join(chr(int(s[i : i + 2], 16) ^ key) for i in range(2, len(s), 2))
    except Exception:
        return ""


def clean_email(raw: Any) -> Optional[str]:
    if not isinstance(raw, str):
        return None
    s = _html.unescape(raw).strip().strip(".,;:<>\"'()[]{}")
    s = re.sub(r"^mailto:", "", s, flags=re.IGNORECASE).split("?")[0].strip().lower()
    if not s or "@" not in s or len(s) > 120:
        return None
    local, _, dom = s.rpartition("@")
    if dom == "kep.tr" or dom.endswith(".kep.tr"):
        return None
    if not engine_mod_usable_email(s):
        return None
    if dom in _BAD_EMAIL_DOMAINS or dom == "kep.tr" or dom.endswith(".kep.tr"):
        return None
    tld = dom.rsplit(".", 1)[-1]
    if tld in _BAD_EMAIL_TLDS:
        return None
    return s


def engine_mod_usable_email(s: str) -> bool:
    """Apply unified commercial email gate (with engine.is_usable_commercial_email when importable)."""
    try:
        from engine import is_usable_commercial_email as _eng_usable
        return _eng_usable(s)
    except Exception:
        local, _, dom = s.rpartition("@")
        if not local or not dom or "." not in dom or ".." in s or len(local) < 2 or local.isdigit():
            return False
        if local.startswith(".") or local.endswith(".") or dom.startswith("-") or dom.endswith("-"):
            return False
        if not re.fullmatch(r"[a-zA-Z0-9._%+\-]+", local) or not re.fullmatch(r"[a-zA-Z0-9.\-]+", dom):
            return False
        return not re.fullmatch(r"[0-9a-f]{16,}", local)


_KW_PROCUREMENT_TOKENS: Tuple[str, ...] = (
    "satinalma", "tedarik", "purchasing", "procurement", "sourcing", "supplychain",
    "supply", "buyer", "vendor", "einkauf", "beschaffung", "achats", "acquisti",
    "compras", "inkoop", "ihale", "dogrudantemin", "teklif", "rfq", "tender",
)


def _is_procurement_mailbox(email: str) -> bool:
    try:
        from engine import is_procurement_email as _eng_is_proc
        return _eng_is_proc(email)
    except Exception:
        loc = re.sub(r"[^a-z0-9]", "", str(email or "").lower().partition("@")[0])
        return any(tok in loc for tok in _KW_PROCUREMENT_TOKENS)


def _prioritize_procurement_list(emails: Sequence[str], domain_hint: str = "") -> List[str]:
    try:
        from engine import prioritize_procurement_emails as _eng_prio
        return _eng_prio(emails, domain_hint)
    except Exception:
        root = domain_hint.lower().lstrip("www.")
        return sorted(
            dict.fromkeys(emails),
            key=lambda em: (
                0 if _is_procurement_mailbox(em) else 1,
                0 if (root and (em.endswith("@" + root) or ("." + root) in em)) else 1,
                em,
            ),
        )


def extract_emails_from_text(raw_text: str, domain_hint: str = "") -> List[str]:
    if not raw_text:
        return []
    found: List[str] = []
    seen: Set[str] = set()

    def _add(cand: str) -> None:
        cleaned = clean_email(cand)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            found.append(cleaned)

    for hx in _CF_EMAIL_RE.findall(raw_text):
        _add(decode_cfemail(hx))

    unescaped = _html.unescape(raw_text)
    for m in _EMAIL_RE.findall(unescaped):
        _add(m)

    for local, dom, tld in _OBFUSCATED_EMAIL_RE.findall(unescaped):
        _add(f"{local}@{dom}.{tld}")

    return _prioritize_procurement_list(found, domain_hint)


def normalize_phone(raw: Any, default_country: str = "TR") -> Optional[Dict[str, Any]]:
    if raw is None:
        return None
    s = _html.unescape(str(raw)).strip()
    if not s:
        return None
    s = re.sub(r"^(?:tel|callto|whatsapp):", "", s, flags=re.IGNORECASE).strip()
    if s.startswith("+0") and len(re.sub(r"\D", "", s)) == 11:
        s = "0" + re.sub(r"\D", "", s)[1:]

    if re.search(r"\d{4}[-/]\d{2}[-/]\d{2}", s) or re.search(r"\d+\.\d+\.\d+\.\d+", s):
        return None
    digits = re.sub(r"\D", "", s)
    if len(digits) < 7 or len(digits) > 15:
        return None
    if len(set(digits)) <= 2 or digits in ("1234567890", "0123456789", "123456789", "987654321"):
        return None

    iso = (default_country or "TR").upper()
    if iso == "WORLD":
        iso = "TR"

    if digits.startswith("444") and len(digits) == 7:
        return {"e164": f"+90{digits}", "country": "TR", "line_type": "toll_free", "whatsapp_eligible": False, "whatsapp_url": ""}
    if digits.startswith("0850") and len(digits) == 11:
        return {"e164": f"+90{digits[1:]}", "country": "TR", "line_type": "voip", "whatsapp_eligible": False, "whatsapp_url": ""}

    if _phonenumbers is not None:
        try:
            cand = s
            if iso == "TR" and digits.startswith("15") and len(digits) == 11 and cand.startswith("+"):
                cand = "+90" + digits[1:]
            parsed = _phonenumbers.parse(cand, iso)
            if not _phonenumbers.is_valid_number(parsed):
                if iso == "TR" and len(digits) == 10 and digits.startswith(("5", "2", "3", "4")):
                    parsed = _phonenumbers.parse("+90" + digits, "TR")
            if _phonenumbers.is_valid_number(parsed):
                e164 = _phonenumbers.format_number(parsed, _PhoneNumberFormat.E164)
                ntype = _phonenumbers.number_type(parsed)
                is_mob = ntype in (_PhoneNumberType.MOBILE, _PhoneNumberType.FIXED_LINE_OR_MOBILE)
                ltype = "mobile" if is_mob else ("fixed_line" if ntype == _PhoneNumberType.FIXED_LINE else "voip_or_other")
                reg = _phonenumbers.region_code_for_number(parsed) or iso
                return {
                    "e164": e164,
                    "country": reg,
                    "line_type": ltype,
                    "whatsapp_eligible": is_mob,
                    "whatsapp_url": f"https://wa.me/{e164.lstrip('+')}" if is_mob else "",
                }
            # When Google libphonenumber explicitly rejects the number as invalid, do NOT fall back to naive digit regex
            return None
        except Exception:
            return None

    if s.startswith("+") and not digits.startswith("0") and 8 <= len(digits) <= 15:
        e164 = "+" + digits
        is_tr_mob = e164.startswith("+905") and len(digits) == 12
        is_intl_mob = is_tr_mob or e164.startswith(("+4915", "+4916", "+4917", "+447", "+336", "+337", "+316", "+9715"))
        return {
            "e164": e164,
            "country": "TR" if e164.startswith("+90") else iso,
            "line_type": "mobile" if is_intl_mob else "fixed_or_intl",
            "whatsapp_eligible": is_intl_mob,
            "whatsapp_url": f"https://wa.me/{digits}" if is_intl_mob else "",
        }
    if digits.startswith("00") and 10 <= len(digits) <= 17:
        e164 = "+" + digits[2:]
        return {"e164": e164, "country": "TR" if e164.startswith("+90") else iso, "line_type": "fixed_or_intl", "whatsapp_eligible": False, "whatsapp_url": ""}
    if iso == "TR":
        if len(digits) == 11 and digits.startswith("0") and digits[1] in "23458":
            is_mob = digits[1] == "5"
            return {"e164": "+90" + digits[1:], "country": "TR", "line_type": "mobile" if is_mob else "fixed_line", "whatsapp_eligible": is_mob, "whatsapp_url": f"https://wa.me/90{digits[1:]}" if is_mob else ""}
        if len(digits) == 10 and digits[0] in "23458":
            is_mob = digits[0] == "5"
            return {"e164": "+90" + digits, "country": "TR", "line_type": "mobile" if is_mob else "fixed_line", "whatsapp_eligible": is_mob, "whatsapp_url": f"https://wa.me/90{digits}" if is_mob else ""}
    return None


class _ContactHTMLParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.title = ""
        self._in_title = False
        self._in_jsonld = False
        self._skip_depth = 0
        self.links: List[Tuple[str, str]] = []
        self.mailto: List[str] = []
        self.tel: List[str] = []
        self.whatsapp: List[str] = []
        self.text_parts: List[str] = []
        self.jsonld_blobs: List[str] = []
        self._cur_href: Optional[str] = None
        self._cur_link_text: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t == "title":
            self._in_title = True
        elif t == "script":
            if "ld+json" in attr_map.get("type", "").lower():
                self._in_jsonld = True
            else:
                self._skip_depth += 1
        elif t in ("style", "noscript", "svg"):
            self._skip_depth += 1
        elif t == "a":
            href = attr_map.get("href", "").strip()
            if href:
                low = href.lower()
                if low.startswith("mailto:"):
                    self.mailto.append(href[7:].split("?")[0])
                elif low.startswith("tel:"):
                    self.tel.append(href[4:])
                elif "wa.me/" in low or "api.whatsapp.com" in low:
                    self.whatsapp.append(href)
                elif not low.startswith(("javascript:", "#", "data:")):
                    self._cur_href = urljoin(self.base_url, href)
                    self._cur_link_text = []
        if "data-cfemail" in attr_map:
            decoded = decode_cfemail(attr_map["data-cfemail"])
            if decoded:
                self.mailto.append(decoded)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
        elif t == "script":
            if self._in_jsonld:
                self._in_jsonld = False
            elif self._skip_depth > 0:
                self._skip_depth -= 1
        elif t in ("style", "noscript", "svg") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "a" and self._cur_href is not None:
            self.links.append((self._cur_href, " ".join(self._cur_link_text).strip()))
            self._cur_href = None
            self._cur_link_text = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        if self._in_jsonld:
            self.jsonld_blobs.append(data)
            return
        if self._skip_depth > 0:
            return
        txt = data.strip()
        if txt:
            self.text_parts.append(txt)
            if self._cur_href is not None:
                self._cur_link_text.append(txt)


def _parse_dom_fast(raw_html: str, base_url: str) -> _ContactHTMLParser:
    """Compiled C Lexbor DOM extraction with stdlib HTMLParser fallback."""
    out = _ContactHTMLParser(base_url)
    if _LexborHTMLParser is not None and raw_html:
        try:
            tree = _LexborHTMLParser(raw_html)
            t_node = tree.css_first("title")
            if t_node:
                out.title = t_node.text(strip=True) or ""
            for sc in tree.css('script[type*="ld+json"]'):
                jb = sc.text(strip=True)
                if jb:
                    out.jsonld_blobs.append(jb)
            for cf in tree.css("[data-cfemail]"):
                dec = decode_cfemail(cf.attributes.get("data-cfemail") or "")
                if dec:
                    out.mailto.append(dec)
            for a in tree.css("a[href]"):
                href = (a.attributes.get("href") or "").strip()
                if not href:
                    continue
                low = href.lower()
                if low.startswith("mailto:"):
                    out.mailto.append(href[7:].split("?")[0])
                elif low.startswith("tel:"):
                    out.tel.append(href[4:])
                elif "wa.me/" in low or "api.whatsapp.com" in low:
                    out.whatsapp.append(href)
                elif not low.startswith(("javascript:", "#", "data:")):
                    out.links.append((urljoin(base_url, href), (a.text(strip=True) or "")[:120]))
            for bad in tree.css("script, style, noscript, svg"):
                bad.decompose()
            if tree.body is not None:
                body_txt = tree.body.text(separator="\n", strip=True)
                if body_txt:
                    out.text_parts.append(body_txt)
            return out
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    try:
        out.feed(raw_html)
    except Exception:
        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    return out


def extract_phones_from_html_and_text(
    raw_html: str, visible_text: str, tel_hrefs: Sequence[str], wa_hrefs: Sequence[str], default_country: str = "TR"
) -> Tuple[List[Dict[str, Any]], List[str]]:
    results: List[Dict[str, Any]] = []
    seen_e164: Set[str] = set()
    wa_urls: List[str] = []
    seen_wa: Set[str] = set()

    def _add_phone(raw_val: str, force_wa: bool = False) -> None:
        norm = normalize_phone(raw_val, default_country=default_country)
        if not norm:
            return
        e164 = norm["e164"]
        if force_wa:
            norm["whatsapp_eligible"] = True
            norm["whatsapp_url"] = f"https://wa.me/{e164.lstrip('+')}"
        if norm.get("whatsapp_url") and norm["whatsapp_url"] not in seen_wa:
            seen_wa.add(norm["whatsapp_url"])
            wa_urls.append(norm["whatsapp_url"])
        if e164 not in seen_e164:
            seen_e164.add(e164)
            results.append(norm)

    for t in tel_hrefs:
        _add_phone(unquote(t))
    for w in wa_hrefs:
        m = re.search(r"(?:wa\.me/|phone=)(\+?\d{7,15})", w)
        if m:
            _add_phone("+" + m.group(1).lstrip("+"), force_wa=True)
    for m in _TR_444_0850_RE.findall(visible_text):
        _add_phone(m)
    for m in _PHONE_CONTEXT_RE.finditer(visible_text):
        raw_match = m.group(0).strip()
        start = max(0, m.start() - 40)
        ctx = visible_text[start : m.start()].lower()
        has_intl_plus = raw_match.startswith(("+", "00"))
        has_tr_prefix = bool(re.match(r"^(?:0\s?(?:2|3|4|5|8)\d{2}|\(0\s?\d{3}\))", raw_match))
        has_label = any(
            k in ctx
            for k in ("tel", "telefon", "phone", "gsm", "cep", "mobil", "fax", "faks", "whatsapp", "iletişim", "iletisim", "call", "dahili", "ext", "t:", "p:", "m:")
        )
        if has_intl_plus or has_tr_prefix or has_label:
            _add_phone(raw_match)
    for m in re.finditer(r'"telephone"\s*:\s*"([^"]{7,30})"', raw_html, re.IGNORECASE):
        _add_phone(m.group(1))
    return results, wa_urls


def _tr_title(text: Any) -> str:
    """Turkish-aware title casing: maps İ->i, I->ı, and capitalizes initial i->İ cleanly."""
    parts: List[str] = []
    for word in str(text or "").strip().split():
        low = word.replace("İ", "i").replace("I", "ı").lower()
        if not low:
            continue
        first = "İ" if low[0] == "i" else ("I" if low[0] == "ı" else low[0].upper())
        parts.append(first + low[1:])
    return " ".join(parts)


_DEPT_QUALIFIER_STOP_TOKENS: frozenset[str] = frozenset({
    "departman", "departmani", "birim", "birimi", "mudurluk", "mudurlugu",
    "mudur", "muduru", "yonetici", "yoneticisi", "sef", "sefi", "uzman",
    "uzmani", "sorumlu", "sorumlusu", "bolum", "bolumu", "iletisim",
    "telefon", "mail", "eposta", "adres", "bilgi", "bilgileri", "ve", "ile",
})


def expand_keyword_profile(keyword: str) -> Dict[str, Any]:
    raw = str(keyword or "").strip()
    folded = fold_text(raw)
    synonyms: List[str] = [raw, folded] if raw else []
    b2b_expansion: List[str] = []
    decision_maker_titles: List[str] = []
    email_prefixes: List[str] = []
    url_slugs: List[str] = []
    dept_syns_only: List[str] = []
    dork_en = raw
    dork_tr = raw

    matched_keys: List[str] = []
    for k, spec in KEYWORD_KNOWLEDGE_GRAPH.items():
        fk = fold_text(k)
        syns_folded = [fold_text(s) for s in spec["synonyms"]]
        if (
            fk == folded
            or re.search(rf"\b{re.escape(fk)}\b", folded)
            or folded in syns_folded
            or any(re.search(rf"\b{re.escape(sf)}\b", folded) for sf in syns_folded if len(sf) >= 4)
        ):
            matched_keys.append(k)

    # Extract Stage-1 target company/entity/sector terms when query combines <Entity/Sector> + <Department>
    # Example: "holding satın alma" -> entity_terms=["holding"], matched_profiles=["satın alma"]
    dept_strip_text = f" {folded} "
    dept_token_vocab: Set[str] = set(_DEPT_QUALIFIER_STOP_TOKENS)
    for mk in matched_keys:
        spec = KEYWORD_KNOWLEDGE_GRAPH[mk]
        dept_syns_only.extend(spec["synonyms"])
        synonyms.extend(spec["synonyms"])
        b2b_expansion.extend(spec.get("b2b_expansion") or [])
        decision_maker_titles.extend(spec.get("decision_maker_titles") or [])
        email_prefixes.extend(spec["email_prefixes"])
        url_slugs.extend(spec["url_slugs"])
        dork_en = spec["dork_en"]
        dork_tr = spec["dork_tr"]
        for phrase in sorted([mk, *spec["synonyms"], *spec["email_prefixes"]], key=len, reverse=True):
            pf = fold_text(phrase)
            if len(pf) >= 2:
                dept_strip_text = re.sub(rf"\b{re.escape(pf)}\b", " ", dept_strip_text)
                for ptok in pf.split():
                    if len(ptok) >= 2:
                        dept_token_vocab.add(ptok)

    _B2B_NOISE_QUALIFIERS = frozenset({
        "firma", "firmasi", "firmalar", "firmalari", "sirket", "sirketi", "sirketler", "sirketleri",
        "sektor", "sektoru", "sektorleri", "uretici", "ureticileri", "fabrika", "fabrikalari",
        "tedarikci", "tedarikcileri", "kurum", "kurumlari", "kurulus", "kuruluslari",
        "merkezi", "merkezleri", "depolari", "company", "companies", "manufacturer", "manufacturers",
        "sector", "industry", "suppliers",
    })
    entity_terms: List[str] = []
    if matched_keys:
        for rem_tok in re.findall(r"[a-z0-9]{3,}", dept_strip_text):
            if rem_tok not in dept_token_vocab and rem_tok not in _B2B_NOISE_QUALIFIERS and rem_tok not in entity_terms:
                entity_terms.append(rem_tok)
    is_compound_entity_dept = bool(matched_keys and entity_terms)
    entity_phrase = " ".join(entity_terms)
    if is_compound_entity_dept:
        # Never pollute Stage-1 entity filter with generic factory/wholesaler fallback words
        b2b_expansion = []

    raw_tokens = [t for t in folded.split() if len(t) >= 2]
    core_sector_tokens = [t for t in raw_tokens if t not in _B2B_NOISE_QUALIFIERS]
    tokens = core_sector_tokens if core_sector_tokens else raw_tokens
    core_lookup = " ".join(core_sector_tokens) if core_sector_tokens else folded
    if core_sector_tokens and len(core_sector_tokens) < len(raw_tokens):
        core_phrase = " ".join(core_sector_tokens)
        if core_phrase not in synonyms:
            synonyms.insert(0, core_phrase)

    # Sector-level vertical expansion (Pharma, Biotech, Medical Device, Hospital & High-Purchasing-Power B2B Sectors)
    if not is_compound_entity_dept:
        tok_set = set(tokens)
        is_pest_q = bool(tok_set & {"ilaclama", "bocek", "hasere", "kemirgen", "zirai", "tarim", "veteriner"})
        if not is_pest_q and (tok_set & {"ilac", "farma", "pharma", "pharmaceutical", "biofarma", "biyoteknoloji", "biotech", "ecza"}):
            synonyms.extend([
                "ilaç", "ilac sanayi", "pharma", "pharmaceutical", "farma", "biofarma",
                "biyoteknoloji", "biotech", "ecza deposu", "pharmaceuticals",
            ])
            email_prefixes.extend(["info", "medikal", "medical", "satinalma", "ruhsatlandirma", "pv", "ihracat", "kurumsal"])
            decision_maker_titles.extend([
                "Medikal Direktör", "Satın Alma Müdürü", "Ruhsatlandırma Müdürü",
                "Fabrika Müdürü", "Klinik Araştırma Müdürü", "İş Geliştirme Müdürü", "Genel Müdür",
            ])
            dork_tr = "ilaç sanayi farma iletişim"
            dork_en = "pharmaceutical company biotech"
        elif tok_set & {"saglik", "hastane", "hastanesi", "hospital", "klinik", "clinic", "medikal", "medical", "tibbi", "healthcare", "laboratuvar"}:
            if tok_set & {"medikal", "medical", "tibbi"} and not (tok_set & {"saglik", "hastane", "hospital"}):
                synonyms.extend(["medikal", "tıbbi cihaz", "medical", "medical device", "biyomedikal", "dental", "ortopedi"])
            else:
                synonyms.extend([
                    "sağlık grubu", "özel hastane", "hastane", "hospital", "tıp merkezi",
                    "klinik", "medikal", "tıbbi cihaz", "healthcare", "medical center", "laboratuvar", "ilaç", "pharma",
                ])
            email_prefixes.extend(["info", "satinalma", "kurumsal", "bashekimlik", "medikal", "biyomedikal", "iletisim"])
            decision_maker_titles.extend([
                "Başhekim", "Hastane Müdürü", "Satın Alma Müdürü",
                "Biyomedikal Müdürü", "Medikal Direktör", "Genel Müdür",
            ])
            dork_tr = "özel hastane sağlık grubu medikal iletişim"
            dork_en = "hospital healthcare medical group"
        elif tok_set & {
            "holding", "osb", "organize", "savunma", "havacilik", "tersane", "petrokimya", "rafineri",
            "demir", "celik", "cimento", "beton", "madencilik", "enerji", "taahhut", "gyo", "avm",
            "fmcg", "antrepo", "veri", "datacenter", "telekom", "finans", "leasing", "faktoring",
            "beyaz", "trafo", "kablo", "jenerator", "kagit", "mukavva", "kompozit", "gubre",
        }:
            email_prefixes.extend(["satinalma", "tedarik", "purchasing", "procurement", "ihale", "teklif", "kurumsal", "info", "ihracat"])
            decision_maker_titles.extend([
                "Satın Alma Müdürü", "Tedarik Zinciri Direktörü", "Fabrika Müdürü",
                "İhale ve Teklif Müdürü", "Teknik Müdür", "Genel Müdür",
            ])

        # Universal 115+ Sector Ontology Bridge from catalog.py (TR + 6 Export Languages)
        if _cat is not None and core_lookup:
            cat_syns = [
                ct for ct in _cat.terms(core_lookup)
                if len(ct) >= 3 and ct not in _B2B_NOISE_QUALIFIERS
            ]
            if is_pest_q:
                cat_syns = [
                    ct for ct in cat_syns
                    if ct not in ("ilac", "pharma", "pharmaceutical", "farma", "biofarma", "biyoteknoloji", "biotech")
                ]
            if len(cat_syns) > 2:
                synonyms.extend(cat_syns[:16])
    joined_nospace = "".join(tokens)
    joined_dash = "-".join(tokens)
    if joined_nospace and len(joined_nospace) >= 3:
        synonyms.append(joined_nospace)
        if joined_dash not in url_slugs:
            url_slugs.append(joined_dash)
        if joined_nospace not in url_slugs:
            url_slugs.append(joined_nospace)
    for tok in tokens:
        if len(tok) >= 4 and tok not in url_slugs:
            url_slugs.append(tok)

    # Turkish typo/fuzzy sector normalization (e.g. "mütaahit" -> "müteahhit", "insat" -> "inşaat")
    _TR_TYPO_ALIASES = {
        "mutaahit": ["müteahhit", "müteahhitlik", "inşaat"],
        "muteahit": ["müteahhit", "müteahhitlik", "inşaat"],
        "muthait": ["müteahhit", "müteahhitlik", "inşaat"],
        "insat": ["inşaat", "yapı"],
        "moblya": ["mobilya", "dekorasyon"],
        "elektirk": ["elektrik", "elektronik"],
        "lojstik": ["lojistik", "nakliyat"],
        "otomotif": ["otomotiv", "oto"],
        "mimari": ["mimarlık", "mimar"],
    }
    _TR_FUZZY_VOCAB = (
        "muteahhit", "mimarlik", "muhendislik", "mobilya", "insaat", "tekstil", "makina",
        "lojistik", "otomotiv", "elektronik", "medikal", "yazilim", "danismanlik", "emlak",
        "kimya", "plastik", "aluminyum", "mermer", "seramik", "tesisat", "elektrik",
        "nakliyat", "sigorta", "reklam", "matbaa", "temizlik", "guvenlik", "peyzaj",
        "dekorasyon", "aydinlatma", "asansor", "iklimlendirme", "sogutma", "jenerator",
        "ambalaj", "madencilik", "tarim", "restoran", "eczane", "hastane", "avukat",
    )
    if not is_compound_entity_dept:
        import difflib
        for tok in tokens:
            if tok in _TR_TYPO_ALIASES:
                synonyms.extend(_TR_TYPO_ALIASES[tok])
            elif len(tok) >= 5 and tok not in _TR_FUZZY_VOCAB:
                for cm in difflib.get_close_matches(tok, _TR_FUZZY_VOCAB, n=2, cutoff=0.78):
                    synonyms.append(cm)

    if not decision_maker_titles and raw:
        title_cap = _tr_title(raw)
        decision_maker_titles.extend([f"{title_cap} Müdürü", f"{title_cap} Yöneticisi", "Satın Alma Müdürü", "Genel Müdür"])

    # Universal Procurement Priority: on ANY general sector/company/marketplace search, always probe & crawl Satın Alma + fallback contact endpoints
    if not matched_keys and not email_prefixes:
        email_prefixes.extend(["satinalma", "tedarik", "purchasing", "procurement", "ihale", "teklif"])

    for base_slug in (
        "satinalma", "satin-alma", "tedarik", "tedarikci", "purchasing", "procurement", "sourcing", "ihale",
        "iletisim", "contact", "contact-us", "ekibimiz", "team", "yonetim", "hakkimizda", "about", "impressum",
    ):
        if base_slug not in url_slugs:
            url_slugs.append(base_slug)

    raw_tokens_folded = [t for t in re.findall(r"[a-z0-9]+", folded) if len(t) >= 3]
    dept_synonyms_folded = list(dict.fromkeys(fold_text(s) for s in dept_syns_only if fold_text(s)))
    return {
        "keyword": raw,
        "folded": folded,
        "matched_profiles": matched_keys,
        "is_compound_entity_dept": is_compound_entity_dept,
        "entity_terms": entity_terms,
        "entity_phrase": entity_phrase,
        "dept_synonyms_folded": dept_synonyms_folded,
        "synonyms": list(dict.fromkeys(s for s in synonyms if s)),
        "synonyms_folded": list(dict.fromkeys(fold_text(s) for s in synonyms if fold_text(s))),
        "b2b_expansion": list(dict.fromkeys(fold_text(x) for x in b2b_expansion if fold_text(x))),
        "decision_maker_titles": list(dict.fromkeys(t for t in decision_maker_titles if t)),
        "email_prefixes": list(dict.fromkeys(p.lower() for p in email_prefixes if p)),
        "url_slugs": list(dict.fromkeys(u.lower() for u in url_slugs if u)),
        "raw_tokens_folded": raw_tokens_folded,
        "joined_nospace": joined_nospace,
        "joined_dash": joined_dash,
        "dork_en": dork_en,
        "dork_tr": dork_tr,
    }


def _matches_stage1_entity(lead: Dict[str, Any], profile: Dict[str, Any]) -> bool:
    """Stage-1 gate for compound queries (e.g. 'holding satın alma' -> company MUST match 'holding')."""
    if not profile.get("is_compound_entity_dept"):
        return True
    ent_terms = profile.get("entity_terms") or []
    if not ent_terms:
        return True
    comp_name_f = fold_text(str(lead.get("company_name") or ""))
    if "profesyonel profil" in comp_name_f or comp_name_f in ("turkiye", "turkey", "linkedin"):
        return False
    cat_val = str(lead.get("category") or "").strip()
    if fold_text(cat_val) == profile.get("folded"):
        cat_val = ""
    company_core = fold_text(
        f"{lead.get('company_name', '')} {cat_val} {lead.get('domain', '')} {lead.get('website', '')}"
    )
    snip_core = fold_text(f"{lead.get('snippet', '')}")
    # Require primary entity term (e.g. 'holding', 'demir celik', 'petrokimya', 'savunma sanayi') in company name / category / domain,
    # or explicitly "<Brand> <Entity>" in snippet when domain is a corporate/procurement portal
    _STAGE1_GENERIC_WORDS = frozenset({
        "sanayi", "ticaret", "sirketi", "firma", "merkezi", "grubu", "sistemleri",
        "urunleri", "hizmetleri", "industry", "company", "services", "systems",
    })
    ent_phrase = str(profile.get("entity_phrase") or " ".join(ent_terms)).strip()
    if len(ent_terms) == 1:
        et = ent_terms[0]
        equivs: List[str] = [et]
        if et in ("ilac", "farma", "pharma"):
            equivs = ["ilac", "farma", "pharma", "pharmaceutical", "biofarma", "biyoteknoloji", "biotech", "ecza"]
        elif et in ("saglik", "hastane"):
            equivs = ["saglik", "hastane", "hospital", "klinik", "clinic", "tip merkezi", "medikal", "healthcare"]
        elif et != "holding" and _cat is not None:
            cat_eq = [ct for ct in _cat.terms(et)[:14] if len(ct) >= 4 and ct not in _STAGE1_GENERIC_WORDS]
            if len(cat_eq) > 1:
                equivs = list(dict.fromkeys([et, *cat_eq]))
        if any(eq in company_core for eq in equivs):
            return True
        return any(bool(re.search(rf"\b[a-z0-9]{{3,}}\s+{re.escape(eq)}\b", snip_core)) for eq in equivs)

    if _cat is not None and ent_phrase:
        cat_phrase_eq = [ct for ct in _cat.terms(ent_phrase)[:16] if len(ct) >= 4 and ct not in _STAGE1_GENERIC_WORDS]
        if len(cat_phrase_eq) > 2 and any(eq in company_core for eq in cat_phrase_eq):
            return True
    spec_ent = [t for t in ent_terms if t not in _STAGE1_GENERIC_WORDS]
    if len(spec_ent) == 1:
        se = spec_ent[0]
        if se in company_core:
            return True
        return bool(re.search(rf"\b[a-z0-9]{{3,}}\s+{re.escape(se)}\b", snip_core))
    return sum(1 for et in ent_terms if et in f"{company_core} {snip_core}") >= max(1, len(ent_terms) - 1)


def _matches_stage2_department(record: Dict[str, Any], profile: Dict[str, Any]) -> bool:
    """Stage-2 gate for compound queries (e.g. 'holding satın alma' -> record MUST have purchasing dept email, person, or unit contact)."""
    if not profile.get("is_compound_entity_dept"):
        return True
    dept_prefixes = [p.lower().replace(".", "").replace("-", "") for p in (profile.get("email_prefixes") or []) if len(p) >= 2]
    dept_syns = [s for s in (profile.get("dept_synonyms_folded") or []) if len(s) >= 2]
    dm_titles_f = [fold_text(t) for t in (profile.get("decision_maker_titles") or []) if t]

    # 1. Verified or observed department mailbox (e.g. satinalma@..., tedarik@..., purchasing@..., procurement@...)
    for ed in (record.get("email_details") or []):
        role_s = str(ed.get("role") or "")
        if role_s.startswith("🎯"):
            return True
    for em in (record.get("emails") or []):
        local_clean = str(em).lower().partition("@")[0].replace(".", "").replace("-", "").replace("_", "")
        if any(local_clean == px or (len(px) >= 4 and px in local_clean) for px in dept_prefixes):
            return True

    # 2. Target-department decision-maker (e.g. Satın Alma Müdürü, Tedarik Zinciri Direktörü, Purchasing Manager)
    for dm in (record.get("decision_makers") or []):
        if dm.get("is_target_role"):
            return True
        dm_t = fold_text(dm.get("title") or "")
        if dm_t and (any(ds in dm_t for ds in dept_syns) or any(dt in dm_t for dt in dm_titles_f)):
            return True

    # 3. Department-labelled contact block extracted from the entity's own crawled pages
    dept_ctx = record.get("dept_contacts") or {}
    if dept_ctx.get("emails") or dept_ctx.get("phones"):
        return True

    # 4. Dedicated department URL path or explicit department contact snippet on that entity
    ws_path_f = fold_text(urlsplit(str(record.get("website") or "")).path)
    snip_f = fold_text(str(record.get("snippet") or ""))
    has_direct_contact = bool((record.get("emails") or []) or (record.get("phone_numbers") or []) or (record.get("phones") or []))
    if has_direct_contact and any(len(ds) >= 4 and (ds in ws_path_f or re.search(rf"\b{re.escape(ds)}\b", snip_f)) for ds in dept_syns):
        return True
    return False


_TR_LETTER_CLASS: Dict[str, str] = {
    "c": "[cçCÇ]", "g": "[gğGĞ]", "i": "[iıİI]", "o": "[oöOÖ]", "s": "[sşSŞ]", "u": "[uüUÜ]",
}

_DEPT_BLOCK_JUNK_LOCALS = frozenset({
    "kvkk", "privacy", "gizlilik", "kisiselveri", "kisiselveriler", "cerez", "cookie",
    "noreply", "no-reply", "webmaster", "basvuru", "etik", "ethics", "yatirimci", "ir",
})

_DEPT_BLOCK_STOP_PHRASES: Tuple[str, ...] = (
    "kisisel veri", "kvkk", "cerez", "cookie", "gizlilik", "aydinlatma metni",
    "insan kaynaklari", "muhasebe", "genel mudurluk", "musteri hizmetleri", "kurumsal iletisim",
    "yatirimci iliskileri", "ihracat", "fabrika", "sube", "bolge mudurlugu", "teknik servis",
)


def _build_tr_insensitive_regex(folded_phrase: str) -> str:
    """Compile a Turkish-diacritic-insensitive regex from an ASCII-folded phrase ("satin alma" -> s[a]t[iıİI]n[\\s-]*alma)."""
    parts: List[str] = []
    for ch in folded_phrase:
        if ch == " ":
            parts.append(r"[\s\-_./]*")
        elif ch in _TR_LETTER_CLASS:
            parts.append(_TR_LETTER_CLASS[ch])
        else:
            parts.append(re.escape(ch))
    return "".join(parts)


def _extract_department_contact_blocks(raw_text: str, profile: Dict[str, Any], default_country: str = "TR") -> Dict[str, Any]:
    """Find department-labelled contact blocks on crawled pages (e.g. 'Satın Alma Birimi: Tel ... satinalma@...').

    Only emails/phones located inside a tight window right after an explicit department label are kept,
    so generic switchboard numbers and KVKK/cookie footers are never promoted to department contacts.
    """
    out: Dict[str, Any] = {"emails": [], "phones": [], "evidence": ""}
    dept_syns = sorted(
        {s for s in (profile.get("dept_synonyms_folded") or []) if len(s) >= 5 and not s.isdigit()},
        key=len,
        reverse=True,
    )[:14]
    if not dept_syns or not raw_text:
        return out
    txt = str(raw_text)[:400_000]
    rx = re.compile(r"(?<![A-Za-zÇĞİÖŞÜçğıöşü@.])(?:" + "|".join(_build_tr_insensitive_regex(s) for s in dept_syns) + r")(?![\w.\-]*@)", re.IGNORECASE)
    stop_rx = re.compile(
        r"(?:" + "|".join(_build_tr_insensitive_regex(s) for s in _DEPT_BLOCK_STOP_PHRASES) + r")",
        re.IGNORECASE,
    )
    seen_e: Set[str] = set()
    seen_p: Set[str] = set()
    for idx, m in enumerate(rx.finditer(txt)):
        if idx >= 24:
            break
        # Contacts must follow the department label; cut the block at the next unrelated header / legal footer
        window = txt[m.end(): m.end() + 260]
        stop_m = stop_rx.search(window)
        if stop_m:
            window = window[: stop_m.start()]
        if len(window.strip()) < 6:
            continue
        found_any = False
        for em_raw in _EMAIL_RE.findall(window):
            ce = clean_email(em_raw)
            if not ce or ce in seen_e:
                continue
            if ce.partition("@")[0].replace(".", "").replace("-", "") in _DEPT_BLOCK_JUNK_LOCALS:
                continue
            seen_e.add(ce)
            out["emails"].append(ce)
            found_any = True
        w_phones, _ = extract_phones_from_html_and_text("", window, [], [], default_country=default_country)
        for ph in w_phones:
            e164 = ph.get("e164")
            if e164 and e164 not in seen_p:
                seen_p.add(e164)
                out["phones"].append(ph)
                found_any = True
        if found_any and not out["evidence"]:
            out["evidence"] = re.sub(r"\s+", " ", window).strip()[:200]
    out["emails"] = out["emails"][:6]
    out["phones"] = out["phones"][:6]
    return out


def _passes_compound_two_stage_gate(record: Dict[str, Any], profile: Dict[str, Any]) -> bool:
    """Enforce Stage-1 (Target Entity/Sector) AND Stage-2 (Target Department/Unit Info) on compound queries."""
    if not profile.get("is_compound_entity_dept"):
        return True
    return _matches_stage1_entity(record, profile) and _matches_stage2_department(record, profile)


def resolve_country_scope(scope: str = "hybrid", country: str = "Türkiye", city: str = "") -> Dict[str, Any]:
    sc = (scope or "hybrid").strip().lower()
    c_clean = (country or "Türkiye").strip()
    c_fold = fold_text(c_clean)
    city_clean = (city or "").strip()
    if city_clean in ("__all__", "__all_country__", "Tüm Şehirler"):
        city_clean = ""

    if sc in ("world", "global", "dunya", "dünya", "__world__") or c_fold in ("dunya", "dunya geneli", "global", "world"):
        return {"scope": "world", "country": "Dünya Geneli", "iso": "WORLD", "dial": "", "cc_tld": "com", "ddg_region": "wt-wt", "city": city_clean, "is_tr": False, "is_world": True}
    if sc in ("hybrid", "tr+world", "tr_world", "all"):
        return {"scope": "hybrid", "country": "Türkiye & Dünya", "iso": "TR", "dial": "+90", "cc_tld": "com.tr", "ddg_region": "wt-wt", "city": city_clean, "is_tr": True, "is_world": True}
    if sc in ("tr", "turkiye", "turkey") and c_fold in ("", "turkiye", "turkey"):
        sp_tr = COUNTRY_SPECS["turkiye"]
        return {
            "scope": "tr",
            "country": sp_tr["name"],
            "iso": "TR",
            "dial": sp_tr["dial"],
            "cc_tld": sp_tr["cc_tld"],
            "ddg_region": sp_tr["ddg_region"],
            "city": city_clean,
            "is_tr": True,
            "is_world": False,
        }
    spec = COUNTRY_SPECS.get(c_fold) or next(
        (v for k, v in COUNTRY_SPECS.items() if fold_text(k) == c_fold or fold_text(v["name"]) == c_fold),
        None,
    )
    if spec:
        return {
            "scope": "tr" if spec["iso"] == "TR" else "country",
            "country": spec["name"],
            "iso": spec["iso"],
            "dial": spec["dial"],
            "cc_tld": spec["cc_tld"],
            "ddg_region": spec["ddg_region"],
            "city": city_clean,
            "is_tr": spec["iso"] == "TR",
            "is_world": spec["iso"] != "TR",
        }
    return {"scope": "country", "country": c_clean or "Global", "iso": "", "dial": "", "cc_tld": "", "ddg_region": "wt-wt", "city": city_clean, "is_tr": False, "is_world": True}


# ---------------------------------------------------------------------------
# Decision-Maker NER + Email Permutation + Live SMTP
# ---------------------------------------------------------------------------
_NON_PERSON_STOPWORDS = frozenset({
    "sirket", "sirketi", "sanayi", "ticaret", "anonim", "limited", "holding", "grup",
    "group", "iletisim", "contact", "hakkimizda", "about", "merkez", "sube", "fabrika",
    "satinalma", "satin", "alma", "tedarik", "zinciri", "departmani", "mudurlugu",
    "muduru", "direktoru", "direktorlugu", "baskani", "baskaniniz", "baskanimiz", "baskanligi",
    "mutevelli", "heyeti", "yonetim", "kurulu", "komitesi", "bilgi", "islem", "ekibi", "ekibimiz",
    "sefi", "uzman", "uzmani", "genel", "koordinator", "koordinatoru", "baskan",
    "universitesi", "belediyesi", "vakfi", "dernegi", "bakanligi", "mudur",
    "purchasing", "procurement", "department", "manager", "director", "board", "committee",
    "chairman", "president", "foundation", "turkiye", "turkey",
    "istanbul", "ankara", "izmir", "bursa", "kocaeli", "almanya", "germany", "gmbh", "inc",
    "llc", "ltd", "corp", "as", "sti", "san", "tic", "ith", "ihr", "paz", "portal",
    "kariyer", "linkedin", "anasayfa", "home", "kurumsal", "hizmetler", "urunler",
    "kalite", "gizlilik", "kvkk", "politikasi", "metal", "makina", "makine",
    "endustri", "endustriyel", "teknoloji", "yazilim", "lojistik", "insaat",
    "yapi", "tekstil", "gida", "plastik", "kimya", "enerji", "elektrik", "elektronik",
    "otomotiv", "mobilya", "ambalaj", "mimarlik", "muhendislik", "danismanlik", "vergi",
})

_NAME_TOKEN_RE = re.compile(r"^[A-ZÇĞİÖŞÜÄÖÜÉÈÀÂ][a-zçğıöşüäöüßéèàâîôû]{1,22}$")
_ALLCAPS_TOKEN_RE = re.compile(r"^[A-ZÇĞİÖŞÜÄÖÜ]{2,20}$")


def _validate_person_name(raw_name: str) -> Optional[Tuple[str, str, str]]:
    cleaned = re.sub(r"\b(?:Sn\.?|Sayın|Dr\.?|Prof\.?|Müh\.?|Mr\.?|Mrs\.?|Ms\.?|Ing\.?)\b", "", raw_name, flags=re.IGNORECASE)
    cleaned = re.sub(r"[^A-Za-zÇĞİÖŞÜçğıöşüÄÖÜäöüßÉÈéè\s\-]", " ", cleaned)
    parts = [p.strip("-") for p in cleaned.split() if len(p.strip("-")) >= 2]
    if not (2 <= len(parts) <= 3):
        return None
    for p in parts:
        if fold_text(p) in _NON_PERSON_STOPWORDS:
            return None
        if not (_NAME_TOKEN_RE.match(p) or _ALLCAPS_TOKEN_RE.match(p)):
            return None
    first_slug = ascii_slug_token(parts[0])
    last_slug = ascii_slug_token(parts[-1])
    if len(first_slug) < 2 or len(last_slug) < 2:
        return None
    formatted = " ".join(p.capitalize() if _ALLCAPS_TOKEN_RE.match(p) else p for p in parts)
    return formatted, first_slug, last_slug


def extract_decision_makers_tier0(
    html_or_text: str,
    jsonld_blobs: Sequence[str] = (),
    profile: Optional[Dict[str, Any]] = None,
    source_label: str = "Web NER",
    use_transformer: bool = False,
) -> List[Dict[str, Any]]:
    people: List[Dict[str, Any]] = []
    seen_names: Set[str] = set()
    target_titles = (profile or {}).get("decision_maker_titles") or [
        "Satın Alma Müdürü", "Purchasing Manager", "Procurement Manager", "Genel Müdür", "Managing Director",
    ]
    all_titles = list(dict.fromkeys([
        *target_titles,
        "Satın Alma Müdürü", "Satınalma Müdürü", "Satın Alma Yöneticisi", "Tedarik Zinciri Müdürü",
        "Purchasing Manager", "Procurement Manager", "Head of Procurement", "Supply Chain Manager",
        "Einkaufsleiter", "Directeur des Achats", "İhracat Müdürü", "Export Manager",
        "Satış Müdürü", "Sales Manager", "Genel Müdür", "CEO", "Managing Director", "Kurucu",
    ]))

    def _register(raw_name: str, raw_title: str, company_hint: str = "", src: str = source_label) -> None:
        valid = _validate_person_name(raw_name)
        if not valid:
            return
        full_name, first_slug, last_slug = valid
        key = f"{first_slug}.{last_slug}"
        if key in seen_names:
            return
        seen_names.add(key)
        t_clean = re.sub(r"\s+", " ", (raw_title or "").strip(" -–|:,."))[:90]
        t_fold = fold_text(t_clean)
        is_target = any(fold_text(tt) in t_fold for tt in target_titles[:12]) if t_fold else False
        people.append({
            "name": full_name,
            "first_slug": first_slug,
            "last_slug": last_slug,
            "title": t_clean or target_titles[0],
            "company_hint": company_hint.strip(" -–|,.")[:100],
            "is_target_role": is_target,
            "source": src,
        })

    for blob in jsonld_blobs:
        try:
            data = json.loads(blob)
            stack = data if isinstance(data, list) else [data]
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    if "Person" in str(node.get("@type") or "") and node.get("name"):
                        _register(str(node["name"]), str(node.get("jobTitle") or ""), src="JSON-LD Schema")
                    for sub_k in ("founder", "founders", "employee", "employees", "member", "members", "@graph"):
                        val = node.get(sub_k)
                        if isinstance(val, dict):
                            stack.append(val)
                        elif isinstance(val, list):
                            stack.extend(val)
        except Exception:
            continue

    if not html_or_text:
        return people

    clean_txt = re.sub(r"<[^>]+>", "\n", _html.unescape(html_or_text))
    for line in clean_txt.splitlines():
        line_s = line.strip()
        if not (10 <= len(line_s) <= 220):
            continue
        if any(sep in line_s for sep in (" - ", " – ", " | ", " — ")):
            core = re.sub(r"\s*[|\-–]\s*LinkedIn.*$", "", line_s, flags=re.IGNORECASE)
            segs = [s.strip() for s in re.split(r"\s+(?:[-–—|])\s+", core) if s.strip()]
            if len(segs) >= 2:
                seg1_fold = fold_text(segs[1])
                if any(fold_text(tt) in seg1_fold for tt in all_titles):
                    _register(segs[0], segs[1], company_hint=segs[2] if len(segs) >= 3 else "", src=source_label)

    all_title_variants = list(dict.fromkeys([*all_titles, *(t.translate(_TR_TRANS) for t in all_titles)]))
    title_alt = "|".join(re.escape(t) for t in sorted(all_title_variants, key=len, reverse=True))
    rx_title_first = re.compile(
        rf"(?P<title>{title_alt})[ \t]*:[ \t]*(?P<name>[A-ZÇĞİÖŞÜ][a-zçğıöşü]+(?:[ \t]+[A-ZÇĞİÖŞÜ][a-zçğıöşü]+){{1,2}})",
        re.UNICODE,
    )
    rx_name_first = re.compile(
        rf"(?P<name>[A-ZÇĞİÖŞÜ][a-zçğıöşü]+(?:[ \t]+[A-ZÇĞİÖŞÜ][a-zçğıöşü]+){{1,2}})[ \t]*\([ \t]*(?P<title>{title_alt})[ \t]*\)",
        re.UNICODE,
    )
    for m in rx_title_first.finditer(clean_txt[:50000]):
        _register(m.group("name"), m.group("title"), src=source_label)
    for m in rx_name_first.finditer(clean_txt[:50000]):
        _register(m.group("name"), m.group("title"), src=source_label)

    # Extract Next/Nuxt/SPA hydration embedded people + GLiNER Transformer NER
    if _ent is not None:
        if "<script" in html_or_text or "window.__" in html_or_text:
            hyd = _ent.extract_spa_hydration_state(html_or_text)
            for hp in hyd.get("people") or []:
                _register(hp.get("name", ""), hp.get("title", ""), src="SPA-Hydration")
        if use_transformer:
            for tp in _ent.extract_decision_makers_transformer(clean_txt, _validate_person_name, profile=profile):
                _register(tp["name"], tp.get("title", ""), src=tp.get("source", "Transformer:GLiNER-v2.1"))

    people.sort(key=lambda p: (0 if p["is_target_role"] else 1))
    return people[:8]


def ensure_aftership_sidecar_running() -> str:
    global _SIDECAR_PROC
    url = os.environ.get("APEX_AFTERSHIP_URL", "http://127.0.0.1:8089").rstrip("/")
    hp = urlsplit(url)
    host, port = hp.hostname or "127.0.0.1", hp.port or 8089
    try:
        with socket.create_connection((host, port), timeout=0.2):
            return url
    except OSError:
        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    if os.environ.get("LEAD_AUTO_SIDECAR", "1") == "0":
        return ""
    bin_path = ROOT / "sidecars" / "aftership_verifier"
    if not bin_path.is_file() or not os.access(bin_path, os.X_OK):
        return ""
    with _SIDECAR_LOCK:
        try:
            with socket.create_connection((host, port), timeout=0.15):
                return url
        except OSError:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
        try:
            _SIDECAR_PROC = subprocess.Popen([str(bin_path)], cwd=str(ROOT / "sidecars"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(10):
                time.sleep(0.1)
                try:
                    with socket.create_connection((host, port), timeout=0.15):
                        return url
                except OSError:
                    continue
        except Exception:
            return ""
    return ""


def _resolve_active_reacher_url() -> str:
    cand = os.environ.get("REACHER_URL", "http://127.0.0.1:8080").strip().rstrip("/")
    if not cand:
        return ""
    try:
        hp = urlsplit(cand)
        with socket.create_connection((hp.hostname or "127.0.0.1", hp.port or 8080), timeout=0.15):
            return cand
    except OSError:
        return ""


def _resolve_active_searxng_url() -> str:
    cand = os.environ.get("SEARXNG_URL", "http://127.0.0.1:8088").strip().rstrip("/")
    if not cand:
        return ""
    try:
        hp = urlsplit(cand)
        with socket.create_connection((hp.hostname or "127.0.0.1", hp.port or 8088), timeout=0.15):
            return cand
    except OSError:
        return ""


def is_outbound_port25_reachable(ttl: float = 600.0) -> bool:
    global _PORT25_CACHE
    if os.environ.get("APEX_SMTP_PROXY") or os.environ.get("APEX_FORCE_SMTP_PROBE") == "1":
        return True
    now_t = time.monotonic()
    if _PORT25_CACHE is not None and (now_t - _PORT25_CACHE[0]) < ttl:
        return _PORT25_CACHE[1]
    with _PORT25_LOCK:
        if _PORT25_CACHE is not None and (now_t - _PORT25_CACHE[0]) < ttl:
            return _PORT25_CACHE[1]
        ok = False
        for probe_host in ("gmail-smtp-in.l.google.com", "outlook-com.olc.protection.outlook.com"):
            try:
                with socket.create_connection((probe_host, 25), timeout=0.8):
                    ok = True
                    break
            except OSError:
                continue
        _PORT25_CACHE = (now_t, ok)
        return ok


def infer_corporate_email_pattern(observed_emails: Sequence[str], domain: str) -> Optional[str]:
    dom = domain.lower().lstrip("www.")
    for em in observed_emails:
        local, _, d = em.lower().partition("@")
        if d != dom or local in _GENERIC_ROLE_PREFIXES or any(ch.isdigit() for ch in local):
            continue
        if "." in local:
            a, _, b = local.partition(".")
            if len(a) == 1 and len(b) >= 2:
                return "{f}.{last}"
            if len(a) >= 2 and len(b) >= 2:
                return "{first}.{last}"
        if "_" in local:
            a, _, b = local.partition("_")
            if len(a) >= 2 and len(b) >= 2:
                return "{first}_{last}"
    return None


def generate_email_permutations(
    domain: str,
    decision_makers: Sequence[Dict[str, Any]],
    profile: Dict[str, Any],
    inferred_pattern: Optional[str] = None,
) -> List[Dict[str, str]]:
    dom = (domain or "").lower().strip().lstrip("www.")
    if not dom or "." not in dom or dom in _FREE_MAIL_DOMAINS or dom in _BAD_EMAIL_DOMAINS:
        return []
    if any(dom == sd or dom.endswith("." + sd) for sd in _SKIP_CRAWL_DOMAINS):
        return []

    candidates: List[Dict[str, str]] = []
    seen: Set[str] = set()

    def _push(local: str, label: str, person_name: str = "") -> None:
        addr = clean_email(f"{local}@{dom}")
        if addr and addr not in seen:
            seen.add(addr)
            candidates.append({"email": addr, "pattern": label, "person": person_name})

    for dm in decision_makers[:3]:
        first, last = dm.get("first_slug") or "", dm.get("last_slug") or ""
        pname = f"{dm.get('name', '')} ({dm.get('title', '')})".strip()
        if len(first) < 2 or len(last) < 2:
            continue
        f, l = first[0], last[0]
        patterns = [
            ("{first}.{last}", f"{first}.{last}"),
            ("{f}{last}", f"{f}{last}"),
            ("{first}", first),
            ("{f}.{last}", f"{f}.{last}"),
            ("{first}{last}", f"{first}{last}"),
            ("{first}_{last}", f"{first}_{last}"),
            ("{last}.{first}", f"{last}.{first}"),
            ("{first}{l}", f"{first}{l}"),
        ]
        if inferred_pattern:
            patterns.sort(key=lambda item: 0 if item[0] == inferred_pattern else 1)
        for pat_key, loc in patterns[:4]:
            _push(loc, f"person:{pat_key}", person_name=pname)
            if len(candidates) >= 10:
                break
        if len(candidates) >= 10:
            break

    dept_prefs = (profile.get("email_prefixes") or [])[:6] or ["info", "iletisim", "satis"]
    for pref in dept_prefs:
        p_clean = re.sub(r"[^a-z0-9._\-]", "", pref.lower())
        if len(p_clean) >= 2:
            _push(p_clean, f"dept:{p_clean}")

    return candidates[:16]


def verify_domain_mx_fast(domain: str, timeout: float = 2.0) -> Dict[str, Any]:
    dom = domain.strip().lower().lstrip("www.")
    if not dom or "." not in dom:
        return {"has_mx": False, "provider": "Geçersiz", "mx_host": ""}
    if dom in _FREE_MAIL_DOMAINS:
        return {"has_mx": True, "provider": "Ücretsiz Sağlayıcı", "mx_host": dom}
    mx_hosts: List[str] = []
    if _dns_resolver is not None:
        try:
            res = _dns_resolver.Resolver()
            res.lifetime = timeout
            res.timeout = timeout
            ans = res.resolve(dom, "MX")
            pairs = sorted([(int(r.preference), str(r.exchange).rstrip(".").lower()) for r in ans], key=lambda x: x[0])
            mx_hosts = [h for _, h in pairs if h]
        except Exception:
            mx_hosts = []
    elif httpx is not None:
        try:
            r = httpx.get(f"https://dns.google/resolve?name={quote_plus(dom)}&type=MX", timeout=timeout)
            if r.status_code == 200:
                for ans in (r.json().get("Answer") or []):
                    if ans.get("type") == 15:
                        parts = str(ans.get("data", "")).split()
                        if parts:
                            mx_hosts.append(parts[-1].rstrip(".").lower())
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    if not mx_hosts:
        return {"has_mx": False, "provider": "MX Yok", "mx_host": ""}
    joined = " ".join(mx_hosts)
    prov = (
        "Microsoft 365" if ("outlook" in joined or "protection.outlook" in joined)
        else ("Google Workspace" if "google" in joined else ("Yandex Mail" if "yandex" in joined else "Kurumsal MX"))
    )
    return {"has_mx": True, "provider": prov, "mx_host": mx_hosts[0]}


async def verify_email_via_sidecars_or_smtp(
    email: str,
    sidecar_url: str = "",
    reacher_url: str = "",
    mx_host: str = "",
    mx_provider: str = "",
) -> Tuple[str, float, str]:
    hello_name = os.environ.get("REACHER_HELLO_NAME", "vmi3819588.contaboserver.net").strip() or "localhost"
    from_email = os.environ.get("REACHER_FROM_EMAIL", f"verify@{hello_name}").strip()

    raw_status = "mx_valid"
    raw_conf = 0.68
    raw_eng = "dns-mx-verified"

    reacher_checked = False
    if httpx is not None and reacher_url:
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                # Reacher v0.8.22 uses POST / with {to_emails: [...]}, newer versions expose POST /v0/check_email
                r = await client.post(
                    f"{reacher_url}/",
                    json={"to_emails": [email], "from_email": from_email, "hello_name": hello_name},
                )
                if r.status_code == 404:
                    r = await client.post(
                        f"{reacher_url}/v0/check_email",
                        json={"to_email": email, "from_email": from_email, "hello_name": hello_name},
                    )
                if r.status_code == 200:
                    reacher_checked = True
                    raw_data = r.json()
                    data = raw_data[0] if isinstance(raw_data, list) and raw_data else (raw_data if isinstance(raw_data, dict) else {})
                    reach = data.get("is_reachable", "unknown")
                    smtp_obj = data.get("smtp") or {}
                    mx_obj = data.get("mx") or {}
                    is_catch_all = bool(smtp_obj.get("is_catch_all"))
                    is_deliv = smtp_obj.get("is_deliverable")
                    can_conn = smtp_obj.get("can_connect_smtp")
                    if mx_obj.get("accepts_mail") is False:
                        return "undeliverable", 0.0, "reacher-no-mx"
                    if reach == "safe" or (is_deliv is True and not is_catch_all):
                        return "deliverable", 0.98, f"reacher-fcrdns ({hello_name})"
                    if is_catch_all:
                        raw_status, raw_conf, raw_eng = "catch_all", 0.76, "reacher-catch-all"
                    elif reach == "invalid" or (can_conn is True and is_deliv is False and not is_catch_all):
                        return "undeliverable", 0.0, "reacher-smtp-rejected"
                    else:
                        raw_status, raw_conf, raw_eng = "mx_valid", 0.72, "reacher-rust-vps"
        except Exception as exc:
            logging.getLogger(__name__).debug("reacher probe failed: %s", exc)
            raw_status, raw_conf, raw_eng = "mx_valid", 0.68, "reacher-timeout"

    if not reacher_checked:
        port25_open = await asyncio.to_thread(is_outbound_port25_reachable)
        if not port25_open:
            raw_status, raw_conf, raw_eng = "mx_valid", 0.72, "dns-mx-port25-blocked"
        elif httpx is not None and sidecar_url:
            try:
                async with httpx.AsyncClient(timeout=4.5) as client:
                    r = await client.get(f"{sidecar_url}/v1/verify", params={"email": email})
                    if r.status_code == 200:
                        data = r.json()
                        if not bool(data.get("has_mx_records", True)):
                            return "undeliverable", 0.0, "aftership-go"
                        if bool((data.get("smtp") or {}).get("catch_all", False)):
                            raw_status, raw_conf, raw_eng = "catch_all", 0.74, "aftership-catch-all"
                        elif data.get("reachable") == "yes" or bool((data.get("smtp") or {}).get("deliverable", False)):
                            return "deliverable", 0.98, "aftership-go"
                        elif data.get("reachable") == "no":
                            return "undeliverable", 0.02, "aftership-go"
            except Exception:
                logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    # Enterprise Catch-All Cross-Signal Resolver (M365 Azure AD + Gravatar + OpenPGP VKS)
    if _ent is not None and raw_status in ("catch_all", "mx_valid"):
        ca_status, ca_conf, ca_proof = await _ent.resolve_catch_all_mailbox(email, mx_provider=mx_provider)
        if ca_status in ("resolved_verified", "undeliverable"):
            return ca_status, ca_conf, f"{raw_eng}+{ca_proof}"
        if ca_status == "catch_all":
            return "catch_all", ca_conf, raw_eng

    return raw_status, raw_conf, raw_eng


async def permute_and_verify_missing_contacts(
    lead: Dict[str, Any],
    profile: Dict[str, Any],
    sidecar_url: str,
    reacher_url: str,
    mx_cache: Dict[str, Dict[str, Any]],
) -> None:
    dom = str(lead.get("domain") or "").lower().lstrip("www.")
    if not dom or "." not in dom or dom in _FREE_MAIL_DOMAINS or dom in _SKIP_CRAWL_DOMAINS:
        return

    existing_emails: List[str] = lead.get("emails") or []
    dms: List[Dict[str, Any]] = lead.get("decision_makers") or []
    prefixes = profile.get("email_prefixes") or []

    if dom in mx_cache:
        mx_info = mx_cache[dom]
    else:
        mx_info = await asyncio.to_thread(verify_domain_mx_fast, dom, 1.8)
        mx_cache[dom] = mx_info
    if not mx_info.get("has_mx"):
        return

    # Always verify up to 2 discovered corporate emails live (Reacher + Catch-All Resolver) FIRST!
    verify_targets: List[Dict[str, str]] = []
    seen_verify: Set[str] = set()
    sorted_existing = sorted(
        existing_emails,
        key=lambda e: 0 if any(e.lower().startswith(px) for px in prefixes[:8]) else 1,
    )
    for ex_em in sorted_existing[:2]:
        if ex_em.lower() not in seen_verify:
            seen_verify.add(ex_em.lower())
            verify_targets.append({"email": ex_em, "pattern": "observed", "person": ""})

    has_dept_already = any(any(em.lower().startswith(px) for px in prefixes[:8]) for em in existing_emails)
    if (not has_dept_already) or dms:
        inferred_pat = infer_corporate_email_pattern(existing_emails, dom)
        for c in generate_email_permutations(dom, dms, profile, inferred_pattern=inferred_pat):
            if c["email"].lower() not in seen_verify:
                seen_verify.add(c["email"].lower())
                verify_targets.append(c)
                if len(verify_targets) >= 5:
                    break
    candidates = verify_targets[:5]
    if not candidates:
        return

    async def _probe(c: Dict[str, str]) -> Tuple[Dict[str, str], str, float, str]:
        try:
            st, conf, eng = await asyncio.wait_for(
                verify_email_via_sidecars_or_smtp(
                    c["email"],
                    sidecar_url=sidecar_url,
                    reacher_url=reacher_url,
                    mx_host=mx_info.get("mx_host", ""),
                    mx_provider=mx_info.get("provider", ""),
                ),
                timeout=5.5,
            )
            return c, st, conf, eng
        except Exception:
            return c, "mx_valid", 0.68, "smtp-timeout"

    outcomes = await asyncio.gather(*[_probe(c) for c in candidates], return_exceptions=True)
    perm_results: List[Dict[str, Any]] = []
    verified_added = 0
    for item in outcomes:
        if not isinstance(item, tuple):
            continue
        c, st, conf, eng = item
        em = c["email"]
        if st == "undeliverable":
            continue
        if st in ("deliverable", "resolved_verified"):
            if em not in existing_emails:
                existing_emails.append(em)
            perm_results.append({**c, "smtp_status": st, "confidence": conf, "engine": eng})
            verified_added += 1
        elif c.get("pattern") == "observed" and st in ("catch_all", "mx_valid") and len(perm_results) < 2:
            perm_results.append({**c, "smtp_status": "catch_all" if st == "catch_all" else "pattern_mx_active", "confidence": conf, "engine": eng})

    if perm_results:
        lead["emails"] = list(dict.fromkeys(existing_emails))
        lead["permuted_emails"] = perm_results
        stages = lead.setdefault("waterfall_stages", [])
        tag = "L6:CatchAll-Çözüldü" if any(p.get("smtp_status") == "resolved_verified" for p in perm_results) else "L6:Permütasyon+SMTP"
        if tag not in stages:
            stages.append(tag)


# ---------------------------------------------------------------------------
# Phase 1: Ultra-Fast SQLite FTS5 + B2B Catalog Miner (<100ms across 1.73M rows)
# ---------------------------------------------------------------------------
def search_local_sqlite_by_keyword(
    db_path: pathlib.Path | str,
    profile: Dict[str, Any],
    scope_info: Dict[str, Any],
    limit: int = 400,
) -> List[Dict[str, Any]]:
    """Query indexed 1.73M SQLite FTS5 catalog (names, categories, emails, domains) in <60ms."""
    p = pathlib.Path(db_path)
    if not p.is_file() or p.stat().st_size == 0:
        return []

    syns = [s for s in profile["synonyms_folded"] if len(s) >= 3][:12]
    prefixes = [px for px in profile["email_prefixes"] if len(px) >= 2][:10]
    b2b_terms = profile.get("b2b_expansion") or []
    if not syns and not prefixes:
        return []

    con = sqlite3.connect(str(p), timeout=6.0)
    con.row_factory = sqlite3.Row
    results: List[Dict[str, Any]] = []
    seen_ids: Set[str] = set()
    try:
        has_fts = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name='places_fts'").fetchone())
        has_meta = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name='place_meta'").fetchone())
        if not has_meta:
            return []
        place_cols = {r[1] for r in con.execute("PRAGMA table_info(places)").fetchall()}
        has_search_text = "search_text" in place_cols

        reg_clause = ""
        reg_params: List[Any] = []
        if scope_info["scope"] == "tr":
            if has_search_text:
                reg_clause = " AND (p.search_text LIKE '%turkiye%' OR p.region LIKE '%Türkiye%' OR p.region LIKE '%Turkey%')"
            else:
                reg_clause = " AND (p.region LIKE '%Türkiye%' OR p.region LIKE '%Turkey%')"
        elif scope_info["scope"] == "country" and scope_info["country"]:
            c_fold = fold_text(scope_info["country"])
            if has_search_text and c_fold:
                reg_clause = " AND (p.search_text LIKE ? OR p.region LIKE ?)"
                reg_params.extend([f"%{c_fold}%", f"%{scope_info['country']}%"])
            else:
                reg_clause = " AND p.region LIKE ?"
                reg_params.append(f"%{scope_info['country']}%")
        if scope_info.get("city"):
            city_raw = scope_info["city"]
            city_fold = fold_text(city_raw)
            city_tr_cap = _tr_title(city_raw)
            if has_search_text and city_fold:
                reg_clause += " AND (p.search_text LIKE ? OR m.province LIKE ? OR p.region LIKE ?)"
                reg_params.extend([f"%{city_fold}%", f"%{city_tr_cap}%", f"%{city_tr_cap}%"])
            else:
                reg_clause += " AND (m.province LIKE ? OR p.region LIKE ? OR m.province LIKE ? OR p.region LIKE ?)"
                reg_params.extend([f"%{city_raw}%", f"%{city_raw}%", f"%{city_tr_cap}%", f"%{city_tr_cap}%"])

        city_fts = ""
        if scope_info.get("city"):
            c_words = [w for w in re.findall(r"[a-z0-9]+", fold_text(scope_info["city"])) if len(w) >= 2]
            if c_words and has_search_text:
                city_fts = " AND ".join(f'"{w}"*' for w in c_words[:3])

        joined_ns = str(profile.get("joined_nospace") or "")
        if has_fts and not profile.get("matched_profiles") and len(joined_ns) >= 5:
            brand_expr = f'"{joined_ns}"*'
            if city_fts:
                brand_expr = f"({brand_expr}) AND {city_fts}"
            sql_dom = f"""
                SELECT p.id, p.name, p.category, p.region, p.address, p.website, p.confidence,
                       m.province, m.district, m.emails, m.phones
                FROM places_fts f
                JOIN places p ON p.rowid = f.rowid
                JOIN place_meta m ON m.place_id = p.id
                WHERE places_fts MATCH ?
                  AND (m.emails != '[]' OR m.phones != '[]')
                  {reg_clause}
                LIMIT 25
            """
            for row in con.execute(sql_dom, (brand_expr, *reg_params)).fetchall():
                if row["id"] not in seen_ids:
                    seen_ids.add(row["id"])
                    results.append(_sqlite_row_to_lead(row, "1.73M Katalog (Birebir Marka)", profile, scope_info))

        # 0b. Two-Stage Compound Query Mode (<Entity/Sector> + <Department>, e.g. "holding satın alma"):
        # Stage 1 strictly restricts to matching Entity/Sector firms; Stage 2 prioritizes department emails & queues websites.
        if profile.get("is_compound_entity_dept"):
            ent_terms = [t for t in (profile.get("entity_terms") or []) if len(t) >= 3]
            if has_fts and ent_terms:
                ent_fts = " AND ".join(f'"{t}"*' for t in ent_terms[:3])
                dept_fts_parts = [f'"{re.sub(r"[^a-z0-9]", "", px)}"' for px in prefixes[:8] if len(re.sub(r"[^a-z0-9]", "", px)) >= 2]
                for ds in (profile.get("dept_synonyms_folded") or [])[:6]:
                    d_words = [w for w in re.findall(r"[a-z0-9]+", ds) if len(w) >= 3]
                    if len(d_words) == 1:
                        dept_fts_parts.append(f'"{d_words[0]}"*')
                    elif len(d_words) >= 2:
                        dept_fts_parts.append('"' + " ".join(d_words[:2]) + '"')
                # Pass A: Exact Stage-1 Entity AND Stage-2 Department intersection in 1.73M FTS5
                if dept_fts_parts:
                    inter_expr = f"({ent_fts}) AND ({' OR '.join(dict.fromkeys(dept_fts_parts))})"
                    if city_fts:
                        inter_expr = f"({inter_expr}) AND {city_fts}"
                    sql_inter = f"""
                        SELECT p.id, p.name, p.category, p.region, p.address, p.website, p.confidence,
                               m.province, m.district, m.emails, m.phones
                        FROM places_fts f
                        JOIN places p ON p.rowid = f.rowid
                        JOIN place_meta m ON m.place_id = p.id
                        WHERE places_fts MATCH ?
                          AND (m.emails != '[]' OR m.phones != '[]')
                          {reg_clause}
                        LIMIT ?
                    """
                    for row in con.execute(sql_inter, (inter_expr, *reg_params, min(limit, 120))).fetchall():
                        if row["id"] not in seen_ids:
                            ld_cand = _sqlite_row_to_lead(row, "1.73M Katalog (Kademe 1+2 Doğrudan)", profile, scope_info)
                            if _matches_stage1_entity(ld_cand, profile):
                                seen_ids.add(row["id"])
                                results.append(ld_cand)
                # Pass B: Stage-1 Entity firms with websites so Phase-1/2 probes their purchasing/target department
                ent_only_expr = f"({ent_fts}) AND {city_fts}" if city_fts else ent_fts
                sql_ent = f"""
                    SELECT p.id, p.name, p.category, p.region, p.address, p.website, p.confidence,
                           m.province, m.district, m.emails, m.phones
                    FROM places_fts f
                    JOIN places p ON p.rowid = f.rowid
                    JOIN place_meta m ON m.place_id = p.id
                    WHERE places_fts MATCH ?
                      AND (p.website != '' OR m.emails != '[]')
                      {reg_clause}
                    LIMIT ?
                """
                for row in con.execute(sql_ent, (ent_only_expr, *reg_params, max(150, limit))).fetchall():
                    if row["id"] not in seen_ids:
                        ld_cand = _sqlite_row_to_lead(row, "1.73M Katalog (Kademe-1 Hedef Kurum)", profile, scope_info)
                        if _matches_stage1_entity(ld_cand, profile):
                            seen_ids.add(row["id"])
                            results.append(ld_cand)
            return results

        # 1. Exact FTS5 Match across Name + Category + Email Tokens + Domain (<15ms on 1.73M rows!)
        if has_fts:
            _GENERIC_FTS_PREFIXES = frozenset({
                "info", "iletisim", "contact", "mail", "email", "office", "admin",
                "hello", "kurumsal", "destek", "support", "sales", "satis", "merkez",
            })
            fts_tokens: List[str] = []
            if profile.get("matched_profiles"):
                for px in prefixes[:8]:
                    clean_px = re.sub(r"[^a-z0-9]", "", px)
                    if len(clean_px) >= 3 and clean_px not in _GENERIC_FTS_PREFIXES:
                        fts_tokens.append(f'"{clean_px}"')
            for s in syns[:14]:
                words = [w for w in re.findall(r"[a-z0-9]+", s) if len(w) >= 3]
                if len(words) == 1:
                    fts_tokens.append(f'"{words[0]}"*')
                elif len(words) >= 2:
                    fts_tokens.append('"' + " ".join(words[:3]) + '"')

            if fts_tokens:
                match_expr = " OR ".join(dict.fromkeys(fts_tokens))
                if city_fts:
                    match_expr = f"({match_expr}) AND {city_fts}"
                sql_fts = f"""
                    SELECT p.id, p.name, p.category, p.region, p.address, p.website, p.confidence,
                           m.province, m.district, m.emails, m.phones
                    FROM places_fts f
                    JOIN places p ON p.rowid = f.rowid
                    JOIN place_meta m ON m.place_id = p.id
                    WHERE places_fts MATCH ?
                      AND (m.emails != '[]' OR m.phones != '[]')
                      {reg_clause}
                    LIMIT ?
                """
                for row in con.execute(sql_fts, (match_expr, *reg_params, limit)).fetchall():
                    if row["id"] not in seen_ids:
                        seen_ids.add(row["id"])
                        results.append(_sqlite_row_to_lead(row, "1.73M Katalog (Doğrudan)", profile, scope_info))

            # 1b. Multi-word custom brand/sector fallback (e.g. "YEŞİLAY MUTFAK" -> AND/OR token expansion across İzmir Mutfak)
            _STEP1B_NOISE = frozenset({
                "firma", "firmasi", "firmalar", "firmalari", "sirket", "sirketi", "sirketler", "sirketleri",
                "sektor", "sektoru", "sektorleri", "kurum", "kurumlari", "kurulus", "kuruluslari",
                "sanayi", "ticaret", "merkezi", "merkezleri", "deposu", "depolari", "demir", "dis", "beyaz", "ozel", "soguk",
            })
            raw_toks = [t for t in (profile.get("raw_tokens_folded") or []) if len(t) >= 3 and t not in _STEP1B_NOISE]
            if not profile.get("matched_profiles") and len(raw_toks) >= 2 and len(results) < limit:
                tok_or_expr = " OR ".join(f'"{t}"*' for t in dict.fromkeys(raw_toks[:5]))
                if tok_or_expr:
                    if city_fts:
                        tok_or_expr = f"({tok_or_expr}) AND {city_fts}"
                    sql_tok = f"""
                        SELECT p.id, p.name, p.category, p.region, p.address, p.website, p.confidence,
                               m.province, m.district, m.emails, m.phones
                        FROM places_fts f
                        JOIN places p ON p.rowid = f.rowid
                        JOIN place_meta m ON m.place_id = p.id
                        WHERE places_fts MATCH ?
                          AND (m.emails != '[]' OR m.phones != '[]')
                          {reg_clause}
                        LIMIT ?
                    """
                    for row in con.execute(sql_tok, (tok_or_expr, *reg_params, limit - len(results))).fetchall():
                        if row["id"] not in seen_ids:
                            seen_ids.add(row["id"])
                            results.append(_sqlite_row_to_lead(row, "1.73M Katalog (Sektör/Bölge)", profile, scope_info))

        # 2. Fallback LIKE on place_meta.emails ONLY for explicit department queries (never generic info@/iletisim@)
        _GENERIC_EM_PREFIXES = frozenset({
            "info", "iletisim", "contact", "mail", "email", "office", "admin",
            "hello", "kurumsal", "destek", "support", "sales", "satis", "merkez",
        })
        dept_only_prefixes = [px for px in prefixes if len(px) >= 3 and px not in _GENERIC_EM_PREFIXES]
        if profile.get("matched_profiles") and len(results) < min(limit, 80) and dept_only_prefixes:
            like_parts = ["m.emails LIKE ?" for _ in dept_only_prefixes[:5]]
            like_params = [f'%"{px}@%' for px in dept_only_prefixes[:5]]
            sql_em = f"""
                SELECT p.id, p.name, p.category, p.region, p.address, p.website, p.confidence,
                       m.province, m.district, m.emails, m.phones
                FROM place_meta m
                JOIN places p ON p.id = m.place_id
                WHERE m.emails != '[]' AND ({' OR '.join(like_parts)}) {reg_clause}
                LIMIT ?
            """
            for row in con.execute(sql_em, (*like_params, *reg_params, limit - len(results))).fetchall():
                if row["id"] not in seen_ids:
                    seen_ids.add(row["id"])
                    results.append(_sqlite_row_to_lead(row, "1.73M Katalog (Departman Mail)", profile, scope_info))

        # 3. High-Yield B2B Corporate Expansion (if user asks for 250-1000+ targets for departments like satın alma)
        rem = limit - len(results)
        if rem > 0 and has_fts and b2b_terms:
            b2b_expr = " OR ".join(f'"{t}"*' for t in b2b_terms[:6] if len(t) >= 4)
            if b2b_expr:
                sql_b2b = f"""
                    SELECT p.id, p.name, p.category, p.region, p.address, p.website, p.confidence,
                           m.province, m.district, m.emails, m.phones
                    FROM places_fts f
                    JOIN places p ON p.rowid = f.rowid
                    JOIN place_meta m ON m.place_id = p.id
                    WHERE places_fts MATCH ?
                      AND m.emails != '[]' AND m.phones != '[]'
                      {reg_clause}
                    LIMIT ?
                """
                for row in con.execute(sql_b2b, (b2b_expr, *reg_params, rem)).fetchall():
                    if row["id"] not in seen_ids:
                        seen_ids.add(row["id"])
                        results.append(_sqlite_row_to_lead(row, "1.73M Katalog (B2B Kurumsal)", profile, scope_info))
    except sqlite3.Error:
        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    finally:
        con.close()
    return results


def _sqlite_row_to_lead(
    row: sqlite3.Row, source_label: str, profile: Dict[str, Any], scope_info: Dict[str, Any]
) -> Dict[str, Any]:
    try:
        raw_emails = _json_loads(row["emails"] or "[]")
    except Exception:
        raw_emails = []
    try:
        raw_phones = _json_loads(row["phones"] or "[]")
    except Exception:
        raw_phones = []

    emails = [e for e in (clean_email(x) for x in raw_emails) if e]
    reg = str(row["region"] or "")
    def_iso = "TR" if ("türkiye" in reg.lower() or "turkey" in reg.lower()) else (scope_info["iso"] if scope_info["iso"] != "WORLD" else "TR")
    phones = [np_obj for ph in raw_phones if (np_obj := normalize_phone(ph, default_country=def_iso))]
    ws = str(row["website"] or "").strip()
    dom = (urlsplit(ws).hostname or "").lower().lstrip("www.")
    raw_country_out = reg.split(",")[-1].strip() if "," in reg else reg
    city_out = str(row["province"] or "").strip()
    dist_out = str(row["district"] or "").strip()
    addr_out = str(row["address"] or "").strip()
    country_out = normalize_lead_country(
        raw_country_out,
        domain=dom,
        phones=phones,
        city=city_out,
        district=dist_out,
        address=addr_out,
        scope_country=scope_info["country"],
    )
    return {
        "company_name": str(row["name"] or "").strip(),
        "website": ws,
        "domain": dom,
        "country": country_out,
        "city": city_out,
        "district": dist_out,
        "address": addr_out,
        "category": str(row["category"] or "").strip(),
        "emails": emails,
        "phones": phones,
        "decision_makers": [],
        "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""},
        "source_channel": source_label,
        "waterfall_stages": ["L1:1.73M-FTS5"],
        "snippet": "",
        "matched_keyword": profile["keyword"],
    }


# ---------------------------------------------------------------------------
# Multi-Page Live Web OSINT (SearXNG Pages 1..2 + DDGS + GitHub + CT)
# ---------------------------------------------------------------------------
def build_osint_dorks(profile: Dict[str, Any], scope_info: Dict[str, Any], include_execs: bool = True, include_pdfs: bool = True) -> List[Tuple[str, str, str]]:
    kw = profile["keyword"].strip()
    en_primary = (profile["dork_en"].split()[0] if profile.get("dork_en") else kw)
    prefixes = profile.get("email_prefixes") or ["info"]
    tr_pref = prefixes[0]
    en_pref = next((p for p in prefixes if p in ("purchasing", "procurement", "export", "sales", "hr", "finance", "logistics")), prefixes[0])
    titles = profile.get("decision_maker_titles") or []
    tr_titles = [t for t in titles if any(w in t.lower() for w in ("müdür", "yönetici", "şef", "uzman", "kurucu"))]
    en_titles = [t for t in titles if t not in tr_titles]
    city = scope_info.get("city", "")
    city_part = f" {city}" if city else ""
    queries: List[Tuple[str, str, str]] = []

    is_comp = bool(profile.get("is_compound_entity_dept"))
    ent_phrase = str(profile.get("entity_phrase") or "").strip()
    dept_tr = (profile.get("matched_profiles") or [""])[0]
    joined_ns = str(profile.get("joined_nospace") or "")
    if scope_info["is_tr"]:
        if is_comp and ent_phrase:
            queries.append(("web", f'{ent_phrase} "{dept_tr}" e-posta telefon{city_part}', "tr-tr"))
            queries.append(("web", f'"{ent_phrase}" "{tr_pref}@"{city_part}', "tr-tr"))
            queries.append(("web", f'{ent_phrase} tedarikçi başvuru "{dept_tr}" iletişim{city_part}', "tr-tr"))
            queries.append(("web", f'site:com.tr "{ent_phrase}" "{dept_tr.replace(" ", "")}" iletişim{city_part}', "tr-tr"))
            if include_execs and tr_titles:
                queries.append(("exec", f'site:linkedin.com/in {ent_phrase} "{tr_titles[0]}"{city_part}', "tr-tr"))
                if len(tr_titles) >= 2:
                    queries.append(("exec", f'site:linkedin.com/in {ent_phrase} "{tr_titles[1]}"{city_part}', "tr-tr"))
            if include_pdfs:
                queries.append(("pdf", f'filetype:pdf "{ent_phrase}" "{dept_tr}" e-posta telefon{city_part}', "tr-tr"))
        else:
            queries.append(("web", f"{kw}{city_part}", "tr-tr"))
            queries.append(("web", f"{kw}{city_part} iletişim telefon", "tr-tr"))
            if not profile.get("matched_profiles") and len(joined_ns) >= 5:
                queries.append(("web", f"{joined_ns}.com OR {joined_ns}.com.tr OR {kw}{city_part}", "tr-tr"))
            queries.append(("web", f'"{kw}" iletişim telefon e-posta{city_part}', "tr-tr"))
            queries.append(("web", f'"{tr_pref}@" telefon iletişim{city_part}', "tr-tr"))
            queries.append(("web", f'site:com.tr "{kw}" iletişim telefon{city_part}', "tr-tr"))
            if include_execs and tr_titles:
                queries.append(("exec", f'site:linkedin.com/in "{tr_titles[0]}"{city_part or " Türkiye"}', "tr-tr"))
            if include_pdfs:
                queries.append(("pdf", f'filetype:pdf "{kw}" telefon e-posta{city_part}', "tr-tr"))

    if scope_info["is_world"]:
        c_hint = "" if scope_info["scope"] in ("world", "hybrid") else f' {scope_info["country"]}'
        tld_hint = ""
        c_spec = COUNTRY_SPECS.get(fold_text(scope_info["country"]))
        if c_spec and c_spec["tld"] and scope_info["scope"] == "country":
            tld_clean = c_spec["tld"].lstrip(".").lower()
            if tld_clean not in _GENERIC_GTLDS:
                tld_hint = f"site:{tld_clean} "
        reg = scope_info.get("ddg_region", "wt-wt")
        if is_comp and ent_phrase:
            queries.append(("web", f'{tld_hint}"{ent_phrase}" "{en_primary}" contact email phone{c_hint}{city_part}', reg))
            queries.append(("web", f'{tld_hint}"{ent_phrase}" "{en_pref}@" phone contact{c_hint}{city_part}', reg))
            if include_execs and en_titles:
                queries.append(("exec", f'site:linkedin.com/in "{ent_phrase}" "{en_titles[0]}"{c_hint}{city_part}', reg))
            if include_pdfs:
                queries.append(("pdf", f'filetype:pdf "{ent_phrase}" "{en_primary}" email phone{c_hint}', reg))
        else:
            if not profile.get("matched_profiles"):
                queries.append(("web", f"{tld_hint}{en_primary}{c_hint}{city_part} contact phone email", reg))
            queries.append(("web", f'{tld_hint}"{en_primary}" contact email phone{c_hint}{city_part}', reg))
            queries.append(("web", f'{tld_hint}"{en_pref}@" phone contact{c_hint}{city_part}', reg))
            if include_execs and en_titles:
                queries.append(("exec", f'site:linkedin.com/in "{en_titles[0]}"{c_hint}{city_part}', reg))
            if include_pdfs:
                queries.append(("pdf", f'filetype:pdf "{en_primary}" email phone{c_hint}', reg))

    return queries


def _query_searxng_json(
    query: str, searxng_url: str, max_results: int = 20, language: str = "all", pageno: int = 1, timeout: float = 3.8
) -> List[Dict[str, str]]:
    if not searxng_url or httpx is None:
        return []
    try:
        r = httpx.get(
            f"{searxng_url.rstrip('/')}/search",
            params={"q": query, "format": "json", "categories": "general", "language": language or "all", "pageno": pageno},
            timeout=max(2.0, float(timeout)),
        )
        if r.status_code != 200:
            return []
        rows = (r.json() or {}).get("results") or []
        return [
            {
                "href": str(it.get("url") or ""),
                "title": str(it.get("title") or ""),
                "body": str(it.get("content") or ""),
                "engine": f"SearXNG({','.join(it.get('engines') or [])})",
            }
            for it in rows[:max_results]
            if it.get("url")
        ]
    except Exception:
        return []


def search_web_osint_dorks(
    profile: Dict[str, Any],
    scope_info: Dict[str, Any],
    max_results_per_dork: int = 20,
    include_execs: bool = True,
    include_pdfs: bool = True,
    pages: int = 1,
    timeout_sec: float = 5.5,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    dorks = build_osint_dorks(profile, scope_info, include_execs=include_execs, include_pdfs=include_pdfs)
    searx_url = _resolve_active_searxng_url()
    searx_alive = bool(searx_url)
    if not searx_alive and _DDGS is None:
        return [], []

    hits: List[Dict[str, Any]] = []
    seen_urls: Set[str] = set()

    tasks_args: List[Tuple[str, str, str, int]] = []
    for pg in range(1, max(1, min(3, pages)) + 1):
        for k, q, reg in dorks[:8]:
            tasks_args.append((k, q, reg, pg))

    def _run_one(kind: str, query: str, region: str, pg: int) -> List[Tuple[str, Dict[str, Any]]]:
        out: List[Tuple[str, Dict[str, Any]]] = []
        if searx_alive:
            lang = "tr-TR" if region == "tr-tr" else ("de-DE" if region == "de-de" else ("en-US" if region in ("us-en", "uk-en") else "all"))
            sx_timeout = max(2.2, min(4.2, timeout_sec - 0.8))
            for item in _query_searxng_json(query, searx_url, max_results=max_results_per_dork, language=lang, pageno=pg, timeout=sx_timeout):
                out.append((kind, item))
        if not out and pg == 1 and _DDGS is not None and not searx_alive:
            try:
                with _DDGS(timeout=3.0) as ddgs:
                    for r in (ddgs.text(query, region=region, safesearch="off", max_results=max_results_per_dork, backend="bing") or []):
                        out.append((kind, r))
            except Exception:
                logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
        return out

    dork_pool = concurrent.futures.ThreadPoolExecutor(max_workers=min(12, max(1, len(tasks_args))))
    try:
        futs = [dork_pool.submit(_run_one, k, q, r, pg) for k, q, r, pg in tasks_args]
        for fut in concurrent.futures.as_completed(futs, timeout=timeout_sec):
            try:
                for kind, item in fut.result():
                    href = str(item.get("href") or item.get("link") or "").strip()
                    if not href or href in seen_urls:
                        continue
                    host = (urlsplit(href).hostname or "").lower().lstrip("www.")
                    if not host or (kind != "exec" and _is_skipped_crawl_host(host)):
                        continue
                    seen_urls.add(href)
                    is_pdf = kind == "pdf" or href.lower().split("?")[0].endswith(".pdf")
                    hits.append({
                        "kind": "pdf" if is_pdf else kind,
                        "url": href,
                        "domain": host,
                        "title": str(item.get("title") or "").strip(),
                        "snippet": str(item.get("body") or item.get("snippet") or "").strip(),
                        "source_channel": item.get("engine") or ("SearXNG Meta" if searx_alive else "Web OSINT Dork"),
                    })
            except Exception:
                continue
    except concurrent.futures.TimeoutError:
        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    finally:
        dork_pool.shutdown(wait=False, cancel_futures=True)

    return hits, [h["url"] for h in hits if h["kind"] == "web"]


def search_github_osint(profile: Dict[str, Any], scope_info: Dict[str, Any], limit: int = 12) -> List[Dict[str, Any]]:
    if httpx is None:
        return []
    headers = {"Accept": "application/vnd.github+json", "User-Agent": _USER_AGENT}
    gh_token = os.environ.get("GITHUB_TOKEN", "").strip()
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"

    en_term = (profile["dork_en"].split()[0] if profile.get("dork_en") else profile["keyword"]).strip()
    loc_q = " location:Turkey" if scope_info["scope"] == "tr" else (f" location:{scope_info['country']}" if scope_info["scope"] == "country" else "")
    leads: List[Dict[str, Any]] = []
    seen_domains: Set[str] = set()
    try:
        with httpx.Client(headers=headers, timeout=4.0, follow_redirects=True) as client:
            ro = client.get("https://api.github.com/search/users", params={"q": f"{en_term} type:org{loc_q}".strip(), "per_page": 6})
            org_items = (ro.json().get("items") or []) if ro.status_code == 200 else []
            for org in org_items[:5]:
                login = org.get("login")
                if not login:
                    continue
                od = client.get(f"https://api.github.com/users/{login}", timeout=3.0)
                if od.status_code != 200:
                    continue
                odata = od.json()
                em = clean_email(odata.get("email") or "")
                blog = str(odata.get("blog") or "").strip()
                if blog and not blog.startswith(("http://", "https://")):
                    blog = "https://" + blog
                bio = str(odata.get("bio") or "").strip()
                emails = [em] if em else extract_emails_from_text(bio)
                def_gh_iso = "TR" if scope_info["is_tr"] else (scope_info["iso"] if scope_info["iso"] not in ("WORLD", "") else "TR")
                phones, _ = extract_phones_from_html_and_text("", bio, [], [], default_country=def_gh_iso)
                if not emails and not phones:
                    continue
                dom = (urlsplit(blog).hostname or f"github.com/{login}").lstrip("www.")
                if dom in seen_domains:
                    continue
                seen_domains.add(dom)
                leads.append({
                    "company_name": str(odata.get("name") or login).strip(),
                    "website": blog or str(odata.get("html_url") or ""),
                    "domain": dom,
                    "country": str(odata.get("location") or scope_info["country"]),
                    "city": "",
                    "district": "",
                    "address": "",
                    "category": f"GitHub Org ({login})",
                    "emails": emails,
                    "phones": phones,
                    "decision_makers": [],
                    "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""},
                    "source_channel": "GitHub Org OSINT",
                    "waterfall_stages": ["L2:GitHub-Org"],
                    "snippet": bio[:220],
                    "matched_keyword": profile["keyword"],
                })
    except Exception:
        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    return leads


def search_ct_domains_by_keyword(profile: Dict[str, Any], scope_info: Dict[str, Any], limit: int = 12) -> List[str]:
    ent_terms = profile.get("entity_terms") or []
    if profile.get("is_compound_entity_dept") and ent_terms:
        slug = str(ent_terms[0]).strip().lower()[:24]
    else:
        tokens = [t for t in profile["folded"].split() if len(t) >= 4]
        slug = "".join(tokens)[:24] or profile["folded"].replace(" ", "")[:24]
    if len(slug) < 4:
        return []
    urls: List[str] = []
    seen: Set[str] = set()
    try:
        import engine as _core_eng
        ct_res = asyncio.run(asyncio.wait_for(_core_eng.fetch_ct_logs_with_meta(slug, min(limit * 2, 30)), timeout=3.2))
        for rec in (ct_res.get("records") or []):
            dom = str(rec.get("domain") if isinstance(rec, dict) else rec).strip().lower().lstrip("*.")
            if not dom or "." not in dom or dom in seen:
                continue
            if scope_info["scope"] == "tr" and not (dom.endswith(".tr") or "turk" in dom):
                continue
            if any(bad in dom for bad in ("cpanel.", "webmail.", "mail.", "autodiscover.", "localhost")):
                continue
            seen.add(dom)
            urls.append(f"https://{dom}")
            if len(urls) >= limit:
                return urls
    except Exception:
        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    return urls


# ---------------------------------------------------------------------------
# Async Deep Contact Crawler + PDF Miner
# ---------------------------------------------------------------------------
async def _fetch_page_fast(url: str, timeout: float = 4.5) -> Tuple[int, str]:
    host_chk = (urlsplit(str(url or "")).hostname or "").strip().lower()
    if host_chk in _SSRF_HOST_CACHE:
        ok, _ = _SSRF_HOST_CACHE[host_chk]
    else:
        ok, _ = await asyncio.to_thread(is_ssrf_safe_url, url)
    if not ok:
        return 0, ""
    if _curl_requests is not None and hasattr(_curl_requests, "AsyncSession"):
        try:
            async with _curl_requests.AsyncSession(impersonate="chrome") as sess:
                r = await sess.get(
                    url,
                    timeout=timeout,
                    allow_redirects=True,
                    headers={"Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7"},
                )
                ctype = (r.headers.get("content-type") or "").lower()
                if ctype and not any(x in ctype for x in ("html", "text", "xml", "json")):
                    return r.status_code, ""
                return r.status_code, (r.text or "")[:650_000]
        except Exception:
            return 0, ""
    if _curl_requests is not None:
        def _sync_curl() -> Tuple[int, str]:
            try:
                r = _curl_requests.get(
                    url, impersonate="chrome", timeout=timeout, allow_redirects=True,
                    headers={"Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7"},
                )
                ctype = (r.headers.get("content-type") or "").lower()
                if ctype and not any(x in ctype for x in ("html", "text", "xml", "json")):
                    return r.status_code, ""
                return r.status_code, (r.text or "")[:650_000]
            except Exception:
                return 0, ""
        return await asyncio.to_thread(_sync_curl)
    if httpx is not None:
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=timeout, headers={"User-Agent": _USER_AGENT}) as client:
                r = await client.get(url)
                ctype = (r.headers.get("content-type") or "").lower()
                if ctype and not any(x in ctype for x in ("html", "text")):
                    return r.status_code, ""
                return r.status_code, (r.text or "")[:650_000]
        except Exception:
            return 0, ""
    return 0, ""


def extract_contacts_from_pdf_bytes(
    pdf_bytes: bytes, source_url: str, profile: Dict[str, Any], default_country: str = "TR"
) -> Optional[Dict[str, Any]]:
    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF-"):
        return None
    text_chunks: List[str] = []
    engine_used = ""
    if _pymupdf is not None:
        try:
            doc = _pymupdf.open(stream=pdf_bytes, filetype="pdf")
            for idx in range(min(20, len(doc))):
                text_chunks.append(doc[idx].get_text("text"))
            doc.close()
            if "".join(text_chunks).strip():
                engine_used = "pymupdf-cpp"
        except Exception:
            text_chunks = []
    if not "".join(text_chunks).strip() and _pdfplumber is not None:
        try:
            with _pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                for page in pdf.pages[:15]:
                    t = page.extract_text() or ""
                    if t:
                        text_chunks.append(t)
            if "".join(text_chunks).strip():
                engine_used = "pdfplumber"
        except Exception:
            text_chunks = []

    full_text = "\n".join(text_chunks)
    if not full_text.strip():
        return None
    host = (urlsplit(source_url).hostname or "").lower().lstrip("www.")
    emails = extract_emails_from_text(full_text, domain_hint=host)
    phones, wa_urls = extract_phones_from_html_and_text("", full_text, [], [], default_country=default_country)
    if not emails and not phones:
        return None
    dms = extract_decision_makers_tier0(full_text, profile=profile, source_label=f"PDF ({engine_used})")
    ids = extract_corporate_tax_and_kep(full_text)
    first_line = next((ln.strip() for ln in full_text.splitlines() if len(ln.strip()) >= 4), "")
    pdf_is_tr = _has_strong_tr_signal(host, "", full_text, phones=phones)
    pdf_country = "Türkiye" if (pdf_is_tr or default_country == "TR") else (next((sp["name"] for sp in COUNTRY_SPECS.values() if sp["iso"] == default_country), default_country) or "—")
    return {
        "company_name": (first_line[:100] if first_line else host) or "PDF Katalog",
        "website": source_url,
        "domain": host,
        "country": pdf_country,
        "city": "",
        "district": "",
        "address": "",
        "category": f"PDF ({engine_used})",
        "emails": emails[:20],
        "phones": phones[:15],
        "whatsapp_urls": wa_urls,
        "decision_makers": dms,
        "corporate_ids": ids,
        "source_channel": f"PDF ({engine_used})",
        "waterfall_stages": [f"L4:PDF({engine_used})"],
        "snippet": re.sub(r"\s+", " ", full_text[:220]).strip(),
        "matched_keyword": profile["keyword"],
        "text_blob": fold_text(full_text[:12000]),
    }


async def mine_pdf_url_contacts(
    url: str, profile: Dict[str, Any], default_country: str = "TR", max_bytes: int = 8_000_000
) -> Optional[Dict[str, Any]]:
    ok, _ = is_ssrf_safe_url(url)
    if not ok or httpx is None:
        return None
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=6.0, headers={"User-Agent": _USER_AGENT}) as client:
            r = await client.get(url)
            if r.status_code != 200 or len(r.content) > max_bytes:
                return None
            if not (r.content.lstrip().startswith(b"%PDF-") or "pdf" in (r.headers.get("content-type") or "").lower()):
                return None
            return await asyncio.to_thread(extract_contacts_from_pdf_bytes, r.content, url, profile, default_country)
    except Exception:
        return None


def _rank_subpages(base_url: str, links: Sequence[Tuple[str, str]], profile: Dict[str, Any]) -> List[str]:
    base_host = (urlsplit(base_url).hostname or "").lower().lstrip("www.")
    slugs = profile["url_slugs"]
    proc_hints = ("satinalma", "satin-alma", "satin alma", "tedarik", "purchasing", "procurement", "sourcing", "ihale", "einkauf", "achats")
    contact_hints = ("iletisim", "contact", "bize-ulas", "ulasim", "kurumsal", "impressum")
    proc_scored: List[Tuple[int, str]] = []
    other_scored: List[Tuple[int, str]] = []
    seen: Set[str] = {base_url.rstrip("/")}

    for href, label in links:
        parsed = urlsplit(href)
        if parsed.scheme not in ("http", "https"):
            continue
        if (parsed.hostname or "").lower().lstrip("www.") != base_host:
            continue
        clean_u = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        if clean_u.rstrip("/") in seen:
            continue
        seen.add(clean_u.rstrip("/"))
        low_path = parsed.path.lower()
        low_label = fold_text(label)
        hay = f"{low_path} {low_label}"
        score = sum(max(10, 85 - idx * 4) for idx, sl in enumerate(slugs) if sl in low_path or sl in low_label)
        if any(ph in hay for ph in proc_hints):
            proc_scored.append((score + 120, clean_u))
        elif score > 0 or any(ch in hay for ch in contact_hints):
            other_scored.append((max(score, 25), clean_u))

    proc_scored.sort(key=lambda x: -x[0])
    other_scored.sort(key=lambda x: -x[0])
    # Guarantee BOTH procurement subpage(s) AND general reachable contact subpage(s) are crawled together!
    out: List[str] = []
    for _, u in proc_scored[:2]:
        out.append(u)
    for _, u in other_scored[:3]:
        if u not in out:
            out.append(u)
        if len(out) >= 4:
            break
    if not out:
        parsed_b = urlsplit(base_url)
        root_b = f"{parsed_b.scheme}://{parsed_b.netloc}"
        out = [root_b + "/iletisim", root_b + "/contact"]
    return out[:4]


_GENERIC_PAGE_TITLE_TOKENS = (
    "iletisim", "contact", "yol tarifi", "bize ulasin", "ana sayfa", "anasayfa",
    "hakkimizda", "about us", "kunye", "privacy", "kullanim kosullari",
)


def _infer_country_from_signals(host: str, html_text: str, visible_text: str, default_iso: str) -> str:
    """Infer true ISO country giving .tr, +90, geo.region=TR, addressCountry=TR and Turkish signals strict priority over en_US / .com / Cloudflare proxy IP."""
    for tld_sfx, iso_code in (
        (".tr", "TR"), (".de", "DE"), (".uk", "GB"), (".fr", "FR"),
        (".nl", "NL"), (".ae", "AE"), (".it", "IT"), (".es", "ES"),
        (".us", "US"),
    ):
        if host.endswith(tld_sfx):
            return iso_code
    if host.endswith((".edu", ".gov")):
        return "US"
    # Scan full document (head + JSON-LD + footer), never truncating TR address/meta or falling for /en/ og:locale=en_US
    if _has_strong_tr_signal(host, html_text, visible_text):
        return "TR"
    low_html = html_text.lower()
    if (
        re.search(r'"addresscountry"\s*:\s*"(?:us|usa|united states)"', low_html)
        or (re.search(r'<html[^>]+lang=["\']?en-us\b', low_html) and re.search(r"\b[A-Z]{2}\s+\d{5}(?:-\d{4})?\b", visible_text))
    ):
        return "US"
    return "TR" if default_iso in ("WORLD", "") else default_iso


def _extract_brand_company_name(raw_html: str, page_title: str, jsonld_blobs: Sequence[str], host: str) -> str:
    """Prefer og:site_name / JSON-LD org name / brand title segment over generic '/iletisim' page titles."""
    og_m = re.search(r'property=["\']og:site_name["\'][^>]+content=["\']([^"\']{2,100})["\']', raw_html[:25000], re.I) or re.search(
        r'content=["\']([^"\']{2,100})["\'][^>]+property=["\']og:site_name["\']', raw_html[:25000], re.I
    )
    og_name = _html.unescape(og_m.group(1)).strip() if og_m else ""
    if og_name and not any(tok in fold_text(og_name) for tok in _GENERIC_PAGE_TITLE_TOKENS):
        return og_name[:140]

    for blob in jsonld_blobs[:5]:
        try:
            obj = json.loads(blob)
            cand_list = obj if isinstance(obj, list) else (obj.get("@graph") or [obj] if isinstance(obj, dict) else [])
            for item in cand_list:
                if not isinstance(item, dict):
                    continue
                t = str(item.get("@type") or "").lower()
                nm = str(item.get("name") or "").strip()
                if nm and any(k in t for k in ("organization", "localbusiness", "corporation", "store", "homeandconstructionbusiness", "website")):
                    if not any(tok in fold_text(nm) for tok in _GENERIC_PAGE_TITLE_TOKENS):
                        return nm[:140]
        except Exception:
            continue

    if page_title:
        segs = [s.strip() for s in re.split(r"\s*[|–—]\s*|\s+-\s+", page_title) if s.strip()]
        host_stem = host.split(".")[0].replace("-", "").lower()
        non_generic = [s for s in segs if not any(tok in fold_text(s) for tok in _GENERIC_PAGE_TITLE_TOKENS)]
        for s in non_generic:
            if host_stem and len(host_stem) >= 4 and fold_text(s).replace(" ", "") in host_stem or host_stem in fold_text(s).replace(" ", ""):
                return s[:140]
        if non_generic:
            return non_generic[0][:140]
        if segs:
            return segs[-1][:140]
    return _tr_title(host.split(".")[0])


    # End helpers
async def crawl_site_for_contacts(
    url: str,
    profile: Dict[str, Any],
    default_country: str = "TR",
    source_channel: str = "Derin Web Tarama",
    snippet: str = "",
    use_katana: bool = False,
    use_spa: bool = False,
    fast_mode: bool = False,
) -> Optional[Dict[str, Any]]:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower().lstrip("www.")
    if not host or _is_skipped_crawl_host(host):
        return None
    if url.lower().split("?")[0].endswith(".pdf"):
        return await mine_pdf_url_contacts(url, profile, default_country=default_country)

    stages = ["L3:Lexbor-C+HTTP2" if _LexborHTMLParser is not None else "L3:HTTP2-Crawler"]
    status, html_text = await _fetch_page_fast(url, timeout=3.0 if fast_mode else 3.8)
    if status == 0 and not html_text and not await asyncio.to_thread(_domain_resolves_fast, host):
        return None
    all_html: List[str] = []
    all_text: List[str] = []
    all_jsonld: List[str] = []
    all_mailto: List[str] = []
    all_tel: List[str] = []
    all_wa: List[str] = []
    title = ""
    subpages: List[str] = []

    if html_text:
        all_html.append(html_text)
        parser = await asyncio.to_thread(_parse_dom_fast, html_text, url)
        title = re.sub(r"\s+", " ", parser.title).strip()[:160]
        all_mailto.extend(parser.mailto)
        all_tel.extend(parser.tel)
        all_wa.extend(parser.whatsapp)
        all_text.extend(parser.text_parts)
        all_jsonld.extend(parser.jsonld_blobs)
        subpages = _rank_subpages(url, parser.links, profile)

    # Headless Chromium SPA Fallback (Crawl4AI :11235) for JS-rendered or challenge/403 sites
    need_spa = (status >= 400 or not html_text) if fast_mode else (status >= 400 or not html_text or (_ent is not None and _ent.looks_like_js_spa_or_challenge(html_text)))
    if _ent is not None and need_spa:
        spa_html = await _ent.fetch_with_crawl4ai_spa(url, timeout=3.8 if fast_mode else 6.8)
        if spa_html and (status >= 400 or len(spa_html) > len(html_text or "")):
            stages.append("L3:Crawl4AI-SPA")
            all_html.append(spa_html)
            sp_spa = await asyncio.to_thread(_parse_dom_fast, spa_html, url)
            if not title and sp_spa.title:
                title = re.sub(r"\s+", " ", sp_spa.title).strip()[:160]
            all_mailto.extend(sp_spa.mailto)
            all_tel.extend(sp_spa.tel)
            all_wa.extend(sp_spa.whatsapp)
            all_text.extend(sp_spa.text_parts)
            all_jsonld.extend(sp_spa.jsonld_blobs)
            if not subpages:
                subpages = _rank_subpages(url, sp_spa.links, profile)

    if fast_mode:
        if not subpages and (all_html or status in (200, 301, 302)):
            root_base = f"{parsed.scheme or 'https'}://{parsed.netloc}"
            if host.endswith(".tr") or default_country == "TR":
                subpages = [f"{root_base}/iletisim", f"{root_base}/contact"]
            else:
                subpages = [f"{root_base}/contact", f"{root_base}/contact-us"]
    elif _ent is not None and len(subpages) < 2:
        try:
            sm_urls = await _ent.discover_sitemap_priority_urls(url, extra_tokens=profile.get("synonyms_folded") or [], limit=3)
            for su in sm_urls:
                if su not in subpages:
                    subpages.append(su)
            if sm_urls:
                stages.append("L3:Sitemap-Tree")
            elif not subpages:
                cc_urls = await _ent.fetch_commoncrawl_urls(host, limit=3)
                subpages.extend(cc_urls)
                if cc_urls:
                    stages.append("L3:CommonCrawl")
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    if subpages:
        max_subs = 3 if fast_mode else 4
        sub_to = 2.6 if fast_mode else 3.5
        sub_results = await asyncio.gather(*[_fetch_page_fast(su, timeout=sub_to) for su in subpages[:max_subs]], return_exceptions=True)
        for res in sub_results:
            if isinstance(res, tuple) and res[0] < 400 and res[1]:
                sh = res[1]
                all_html.append(sh)
                sp = await asyncio.to_thread(_parse_dom_fast, sh, url)
                all_mailto.extend(sp.mailto)
                all_tel.extend(sp.tel)
                all_wa.extend(sp.whatsapp)
                all_text.extend(sp.text_parts)
                all_jsonld.extend(sp.jsonld_blobs)

    def _distill_contacts_sync() -> Tuple[str, str, List[str], str, List[Dict[str, Any]], List[str], List[Dict[str, Any]], Dict[str, str], str]:
        c_html = "\n".join(all_html)
        s_hyd = ""
        if _ent is not None and c_html:
            hyd = _ent.extract_spa_hydration_state(c_html[:350_000] if fast_mode else c_html)
            s_hyd = hyd.get("text") or ""
        c_text = "\n".join(all_text) + ("\n" + "\n".join(all_jsonld)) + ("\n" + s_hyd if s_hyd else "") + ("\n" + snippet if snippet else "")
        em_blob = (c_html[:350_000] if fast_mode else c_html) + "\n" + s_hyd + "\n" + " ".join(all_mailto) + "\n" + snippet
        ems = extract_emails_from_text(em_blob, domain_hint=host)
        for m_raw in all_mailto:
            ce = clean_email(m_raw)
            if ce and ce not in ems:
                ems.append(ce)
        eff_c = _infer_country_from_signals(host, c_html[:120_000], c_text, default_country)
        phs, w_urls = extract_phones_from_html_and_text(c_html[:140_000], c_text, all_tel, all_wa, default_country=eff_c)
        if eff_c != "TR" and phs and any((p.get("e164") or "").startswith("+90") for p in phs) and not any((p.get("e164") or "").startswith("+1") for p in phs):
            eff_c = "TR"
        dm_list = [] if fast_mode else extract_decision_makers_tier0(
            c_text, jsonld_blobs=all_jsonld, profile=profile, source_label="Kurumsal Site NER", use_transformer=False
        )
        c_ids = extract_corporate_tax_and_kep(c_text)
        comp = _extract_brand_company_name(c_html[:120_000], title, all_jsonld, host)
        return c_html, c_text, ems, eff_c, phs, w_urls, dm_list, c_ids, comp

    combined_html, combined_text, emails, eff_country, phones, wa_urls, dms, corp_ids, company = await asyncio.to_thread(_distill_contacts_sync)
    if dms:
        stages.append("L5:NER-Kişi")

    dept_ctx: Dict[str, Any] = {}
    if profile.get("dept_synonyms_folded") and combined_text:
        dept_ctx = await asyncio.to_thread(_extract_department_contact_blocks, combined_text, profile, eff_country)
        if dept_ctx.get("emails") or dept_ctx.get("phones"):
            for d_em in reversed(dept_ctx.get("emails") or []):
                if d_em in emails:
                    emails.remove(d_em)
                emails.insert(0, d_em)
            have_p = {p.get("e164") for p in phones}
            for d_ph in reversed(dept_ctx.get("phones") or []):
                if d_ph.get("e164") not in have_p:
                    phones.insert(0, d_ph)
            stages.append("L5:Birim-İletişim-Bloğu")

    # RDAP Domain Registry Intelligence (only when direct crawl found no commercial email in full mode)
    if _ent is not None and not emails and not fast_mode:
        try:
            rdap = await _ent.fetch_rdap_domain_intel(host)
            for re_mail in (rdap.get("rdap_emails") or []):
                ce = clean_email(re_mail)
                if ce and ce not in emails:
                    emails.append(ce)
            if rdap.get("org") or rdap.get("registrar"):
                corp_ids["rdap_org"] = rdap.get("org") or rdap.get("registrar") or ""
                if rdap.get("created_at"):
                    corp_ids["domain_age"] = rdap["created_at"]
                stages.append("L2:RDAP")
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

    if not emails and not phones and not dms:
        return None

    c_name_out = "Türkiye" if eff_country == "TR" else next((sp["name"] for sp in COUNTRY_SPECS.values() if sp["iso"] == eff_country), eff_country)

    return {
        "company_name": (company or host)[:140],
        "website": f"{parsed.scheme}://{parsed.netloc}",
        "domain": host,
        "country": c_name_out,
        "city": "",
        "district": "",
        "address": "",
        "category": profile["keyword"],
        "emails": emails[:16],
        "phones": phones[:12],
        "whatsapp_urls": wa_urls,
        "decision_makers": dms,
        "corporate_ids": corp_ids,
        "source_channel": source_channel,
        "waterfall_stages": stages,
        "snippet": (snippet or re.sub(r"\s+", " ", combined_text[:220])).strip()[:220],
        "matched_keyword": profile["keyword"],
        "text_blob": fold_text(combined_text[:10000]),
        "_ner_blob": combined_text[:2400],
        "dept_contacts": dept_ctx,
    }


# ---------------------------------------------------------------------------
# Scoring, Fusion & Phase 1 / Phase 2 Endpoints
# ---------------------------------------------------------------------------
def classify_email_role(email: str, profile: Dict[str, Any], permuted_map: Optional[Dict[str, Dict[str, Any]]] = None) -> str:
    low = email.lower()
    local, _, dom = low.partition("@")
    matched_profs = profile.get("matched_profiles") or []
    non_generic_prefs = [
        p for p in (profile.get("email_prefixes") or [])[:12]
        if p not in ("info", "iletisim", "contact", "bilgi", "office", "merkez", "kurumsal", "hello", "support")
    ]
    is_dept_pref = any(local == pref or pref in local for pref in non_generic_prefs)
    if permuted_map and low in permuted_map:
        pm = permuted_map[low]
        if pm.get("pattern") != "observed" or pm.get("person") or is_dept_pref:
            st = pm.get("smtp_status", "")
            if st == "deliverable":
                badge = "✅ SMTP Doğrulandı"
            elif st == "resolved_verified":
                badge = f"⚡ Catch-All Çözüldü ({pm.get('engine', 'OSINT').split('+')[-1]})"
            elif st == "catch_all":
                badge = "🛡️ Catch-All"
            else:
                badge = "⚡ Permütasyon"
            if pm.get("person"):
                return f"👤 {badge}"
            if matched_profs and "satın alma" not in matched_profs and _is_procurement_mailbox(low) and not any(
                local == mp or mp in local for mp in (KEYWORD_KNOWLEDGE_GRAPH.get(matched_profs[0], {}).get("email_prefixes") or [])
            ):
                return f"🛒 Satın Alma ({badge})"
            return f"🎯 {badge}"
    if dom.endswith(".kep.tr"):
        return "🏛️ Resmi KEP"
    if matched_profs:
        for pref in non_generic_prefs:
            if local == pref or pref in local:
                return f"🎯 {matched_profs[0].title()}"
        if _is_procurement_mailbox(low):
            return "🛒 Satın Alma"
    else:
        if _is_procurement_mailbox(low):
            return "🎯 Satın Alma"
        for pref in non_generic_prefs:
            if local == pref or pref in local:
                kw_label = (profile.get("keyword") or "Hedef").title()
                return f"🎯 {kw_label}"
    if local in ("ceo", "founder", "genelmudur", "yonetim", "director", "md"):
        return "👔 Yönetim"
    if local in ("idariisler", "idari.isler", "idari", "tesis", "facility", "teknik", "teknikofis"):
        return "🏭 İdari / Teknik"
    if local in ("satis", "sales", "export", "ihracat", "b2b", "ticaret", "pazarlama", "marketing"):
        return "💼 Satış / İhracat"
    if local in ("ik", "hr", "kariyer", "insankaynaklari"):
        return "👥 İK"
    if local in ("muhasebe", "finans", "finance", "accounting", "efatura"):
        return "🧾 Muhasebe"
    if dom in _FREE_MAIL_DOMAINS:
        return "✉️ Free Mail"
    if local in ("info", "iletisim", "contact", "bilgi", "office", "merkez", "hello", "support", "kurumsal"):
        return "🏢 Kurumsal"
    return "👤 Kişisel / Doğrudan"


def _score_and_enrich_lead(
    lead: Dict[str, Any], profile: Dict[str, Any], verify_mx: bool = False, mx_cache: Optional[Dict[str, Dict[str, Any]]] = None
) -> Dict[str, Any]:
    score = 0
    reasons: List[str] = []
    emails: List[str] = _prioritize_procurement_list(
        [ce for e in (lead.get("emails") or []) if (ce := clean_email(e))],
        str(lead.get("domain") or lead.get("website") or ""),
    )
    phones_raw: List[Any] = lead.get("phones") or []
    dms: List[Dict[str, Any]] = lead.get("decision_makers") or []
    perm_list: List[Dict[str, Any]] = lead.get("permuted_emails") or []
    perm_map = {p["email"].lower(): p for p in perm_list if p.get("email")}
    prev_ed_map = {
        str(ed.get("email", "")).lower(): ed
        for ed in (lead.get("email_details") or [])
        if ed.get("email")
    }
    corp_ids = lead.get("corporate_ids") or {}

    phones: List[Dict[str, Any]] = []
    seen_p: Set[str] = set()
    for p in phones_raw:
        e164 = p.get("e164") if isinstance(p, dict) else str(p)
        if e164 and e164 not in seen_p:
            seen_p.add(e164)
            phones.append(p if isinstance(p, dict) else (normalize_phone(e164) or {"e164": e164, "line_type": "unknown", "whatsapp_eligible": False, "whatsapp_url": ""}))

    if emails:
        score += 22
        reasons.append("E-posta")
    if phones:
        score += 22
        reasons.append("Telefon")
    if emails and phones:
        score += 10

    blob = fold_text(f"{lead.get('company_name', '')} {lead.get('category', '')} {lead.get('snippet', '')} {lead.get('text_blob', '')}")
    name_dom_blob = fold_text(f"{lead.get('company_name', '')} {lead.get('domain', '')} {lead.get('website', '')}")
    raw_toks = [t for t in (profile.get("raw_tokens_folded") or []) if len(t) >= 3]
    joined_ns = str(profile.get("joined_nospace") or "")
    if (joined_ns and len(joined_ns) >= 5 and joined_ns in name_dom_blob.replace(" ", "")) or (
        len(raw_toks) >= 2 and all(tk in name_dom_blob for tk in raw_toks)
    ):
        score += 32
        reasons.append("Birebir Marka Eşleşmesi")

    if any(s in blob for s in (profile.get("synonyms_folded") or [])):
        score += 14
        reasons.append("Anahtar Kelime")
    elif raw_toks and any(tk in blob for tk in raw_toks):
        score += 8
    elif _rapidfuzz is not None and blob and _rapidfuzz.partial_ratio(profile["folded"], blob[:800]) >= 82:
        score += 10

    email_details: List[Dict[str, Any]] = []
    usable_emails: List[str] = []
    has_dept_or_exec_email = False
    has_smtp_deliverable = False
    has_active_mx = False

    dept_ctx_emails = {str(e).lower() for e in ((lead.get("dept_contacts") or {}).get("emails") or [])}
    dept_label = (profile.get("matched_profiles") or ["Hedef"])[0].title()
    for em in emails:
        role = classify_email_role(em, profile, permuted_map=perm_map)
        if em.lower() in dept_ctx_emails and not role.startswith("🎯"):
            role = f"🎯 {dept_label} (Birim Sayfası)"
        pm = perm_map.get(em.lower()) or prev_ed_map.get(em.lower())
        smtp_st = pm.get("smtp_status", "") if pm else ""
        if smtp_st in ("invalid", "undeliverable", "bounce"):
            continue
        dom = em.partition("@")[2]
        mx_info = {"has_mx": None, "provider": "", "mx_host": ""}
        if verify_mx and dom:
            if mx_cache is not None and dom in mx_cache:
                mx_info = mx_cache[dom]
            else:
                mx_info = verify_domain_mx_fast(dom)
                if _ent is not None and mx_info.get("has_mx"):
                    mx_info.update(_ent.inspect_domain_auth_hygiene(dom))
                if mx_cache is not None:
                    mx_cache[dom] = mx_info
            if mx_info.get("has_mx") is False:
                continue
            if mx_info.get("has_mx"):
                has_active_mx = True
        if role.startswith(("🎯", "👤")):
            has_dept_or_exec_email = True
        if smtp_st in ("deliverable", "resolved_verified"):
            has_smtp_deliverable = True
        usable_emails.append(em)
        email_details.append({
            "email": em,
            "role": role,
            "smtp_status": smtp_st or ("mx_valid" if mx_info.get("has_mx") else ""),
            "confidence": pm.get("confidence", 0.9) if pm else 0.92,
            "person": pm.get("person", "") if pm else "",
            "has_mx": mx_info.get("has_mx"),
            "provider": mx_info.get("provider", ""),
            "auth_grade": mx_info.get("auth_grade", ""),
        })
    emails = usable_emails
    if not emails and any("E-posta" == r for r in reasons):
        score = max(0, score - 22)
        reasons = [r for r in reasons if r != "E-posta"]
        if phones:
            score = max(0, score - 10)

    if dms:
        score += 12
    if has_dept_or_exec_email:
        score += 10
    if has_smtp_deliverable:
        score += 12
    elif has_active_mx:
        score += 5
    if any(p.get("whatsapp_eligible") for p in phones):
        score += 5
    if corp_ids.get("vkn") or corp_ids.get("mersis") or corp_ids.get("kep") or corp_ids.get("eu_vat") or corp_ids.get("lei"):
        score += 5
    if lead.get("storefront_url"):
        score += 8

    # Corporate Purchasing & Payment Power Tier-1 Signal Bonus
    _corp_power_blob = f"{lead.get('company_name', '')} {lead.get('category', '')}"
    _has_corp_mail = any((em.partition("@")[2].lower() not in _FREE_MAIL_DOMAINS) for em in emails if "@" in em)
    if (
        _has_corp_mail or corp_ids.get("vkn") or corp_ids.get("mersis") or corp_ids.get("lei") or corp_ids.get("eu_vat")
    ) and re.search(
        r"\b(holding|a\.?\s*ş\.?|a\.?\s*s\.?|anonim|san\.?\s*ve\s*tic|sanayi|fabrika|entegre|osb|"
        r"organize\s+sanayi|petrokimya|rafineri|tersane|savunma|havac[ıi]l[ıi]k|enerji|demir\s*çelik|"
        r"çimento|madencilik|pharma|pharmaceutical|ilaç|biotech|ecza\s+deposu|hastane|hospital|"
        r"banka|leasing|faktoring|gyo|veri\s+merkezi|data\s*center|gmbh|ag|inc|corp|plc|nv|bv)\b",
        _corp_power_blob,
        re.IGNORECASE,
    ):
        score += 12
        reasons.append("Kurumsal Alım Gücü")

    lead.pop("text_blob", None)
    lead.pop("_include_bare_store", None)
    lead["emails"] = emails
    lead["email_details"] = email_details
    lead["phones"] = phones
    lead["phone_numbers"] = [p["e164"] for p in phones]
    lead["phone_details"] = [
        {
            "e164": p["e164"],
            "channel": "direct_mobile" if p.get("line_type") in ("mobile", "fixed_or_mobile") else "switchboard",
            "whatsapp_eligible": bool(p.get("whatsapp_eligible")),
        }
        for p in phones
    ]
    lead["whatsapp_urls"] = [p["whatsapp_url"] for p in phones if p.get("whatsapp_url")]
    lead["decision_makers"] = dms[:6]
    lead["corporate_ids"] = corp_ids
    lead["waterfall_stages"] = list(dict.fromkeys(lead.get("waterfall_stages") or []))
    lead["relevance_score"] = min(100, score)
    lead["match_reasons"] = reasons
    return lead


def _extract_lead_phone_e164s(phones: Sequence[Any]) -> List[str]:
    out: List[str] = []
    for ph in (phones or []):
        v = ph.get("e164") if isinstance(ph, dict) else str(ph)
        if v and v not in out:
            out.append(v)
    return out


def _merge_leads(leads: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Graph-merge leads sharing canonical domain, normalized E.164 phone, or direct email."""
    by_key: Dict[str, Dict[str, Any]] = {}
    alias_to_key: Dict[str, str] = {}
    order: List[str] = []

    def _dedup_phones(existing: List[Any], incoming: List[Any]) -> List[Any]:
        merged_p: List[Any] = []
        seen_e164: Set[str] = set()
        for ph in [*existing, *incoming]:
            e164 = ph.get("e164") if isinstance(ph, dict) else str(ph)
            if e164 and e164 not in seen_e164:
                seen_e164.add(e164)
                merged_p.append(ph)
        return merged_p

    for ld in leads:
        dom = str(ld.get("domain") or "").lower().lstrip("www.")
        emails = [str(e).strip().lower() for e in (ld.get("emails") or []) if e]
        phones = ld.get("phones") or []
        phone_e164s = _extract_lead_phone_e164s(phones)
        dms = ld.get("decision_makers") or []
        cids = ld.get("corporate_ids") or {}
        has_mkt_intel = bool(ld.get("storefront_url") and (cids.get("vkn") or cids.get("mersis") or cids.get("eu_vat") or ld.get("_include_bare_store")))
        if not emails and not phones and not dms and not has_mkt_intel:
            continue

        is_real_dom = bool(dom) and not dom.startswith(("github.com", "linkedin.com")) and not (_mkt is not None and _mkt.is_marketplace_domain(dom))
        cand_aliases: List[str] = []
        if is_real_dom:
            cand_aliases.append(f"dom:{dom}")
        for ph in phone_e164s:
            cand_aliases.append(f"ph:{ph}")
        for em in emails:
            cand_aliases.append(f"em:{em}")
        if ld.get("storefront_url"):
            cand_aliases.append(f"mkt:{fold_text(ld.get('marketplace_platform', ''))}:{fold_text(ld.get('company_name', ''))[:64]}")

        canon_key = next((alias_to_key[a] for a in cand_aliases if a in alias_to_key), "")
        if not canon_key:
            canon_key = (
                f"dom:{dom}" if is_real_dom
                else (
                    f"em:{emails[0]}" if emails
                    else (
                        f"ph:{phone_e164s[0]}" if phone_e164s
                        else (
                            f"mkt:{fold_text(ld.get('marketplace_platform', ''))}:{fold_text(ld.get('company_name', ''))[:64]}"
                            if ld.get("storefront_url")
                            else f"dm:{fold_text(ld.get('company_name', ''))}:{dms[0]['name']}"
                        )
                    )
                )
            )

        if canon_key not in by_key:
            by_key[canon_key] = dict(ld)
            by_key[canon_key]["phones"] = _dedup_phones([], phones)
            order.append(canon_key)
        else:
            ex = by_key[canon_key]
            ex["emails"] = list(dict.fromkeys([*(ex.get("emails") or []), *emails]))
            ex["phones"] = _dedup_phones(ex.get("phones") or [], phones)
            ex["whatsapp_urls"] = list(dict.fromkeys([*(ex.get("whatsapp_urls") or []), *(ld.get("whatsapp_urls") or [])]))
            ex_dms = ex.get("decision_makers") or []
            seen_dm = {d.get("name") for d in ex_dms}
            for d in dms:
                if d.get("name") not in seen_dm:
                    seen_dm.add(d.get("name"))
                    ex_dms.append(d)
            ex["decision_makers"] = ex_dms
            ex["waterfall_stages"] = list(dict.fromkeys([*(ex.get("waterfall_stages") or []), *(ld.get("waterfall_stages") or [])]))
            ex_ids = ex.get("corporate_ids") or {}
            for ik, iv in (ld.get("corporate_ids") or {}).items():
                if iv and not ex_ids.get(ik):
                    ex_ids[ik] = iv
            ex["corporate_ids"] = ex_ids
            if not ex.get("domain") and dom and is_real_dom:
                ex["domain"] = dom
            if not ex.get("website") and ld.get("website"):
                ex["website"] = ld["website"]
            if not ex.get("storefront_url") and ld.get("storefront_url"):
                ex["storefront_url"] = ld["storefront_url"]
            if not ex.get("marketplace_platform") and ld.get("marketplace_platform"):
                ex["marketplace_platform"] = ld["marketplace_platform"]
            if not ex.get("marketplace_region") and ld.get("marketplace_region"):
                ex["marketplace_region"] = ld["marketplace_region"]
            if not ex.get("address") and ld.get("address"):
                ex["address"] = ld["address"]
            if not ex.get("city") and ld.get("city"):
                ex["city"] = ld["city"]
            if not ex.get("district") and ld.get("district"):
                ex["district"] = ld["district"]
            in_dc = ld.get("dept_contacts") or {}
            if in_dc.get("emails") or in_dc.get("phones"):
                ex_dc = dict(ex.get("dept_contacts") or {"emails": [], "phones": [], "evidence": ""})
                ex_dc["emails"] = list(dict.fromkeys([*(ex_dc.get("emails") or []), *(in_dc.get("emails") or [])]))[:6]
                ex_ph_keys = {p.get("e164") for p in (ex_dc.get("phones") or []) if isinstance(p, dict)}
                ex_dc["phones"] = [*(ex_dc.get("phones") or []), *[p for p in (in_dc.get("phones") or []) if isinstance(p, dict) and p.get("e164") not in ex_ph_keys]][:6]
                ex_dc["evidence"] = ex_dc.get("evidence") or in_dc.get("evidence") or ""
                ex["dept_contacts"] = ex_dc
            if ld.get("source_channel") and ld["source_channel"] not in ex.get("source_channel", ""):
                ex["source_channel"] = f"{ex.get('source_channel', '')} + {ld['source_channel']}".strip(" +")

        for a in cand_aliases:
            alias_to_key[a] = canon_key
    return [by_key[k] for k in order]


def _parse_linkedin_exec_hit(eh: Dict[str, Any], profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract clean (person_name, role_title, company_hint) from LinkedIn OSINT title + snippet."""
    raw_t = re.sub(r"\s*[-–|]\s*LinkedIn.*$", "", str(eh.get("title") or ""), flags=re.I).strip()
    snip = str(eh.get("snippet") or "").strip()
    out_dms: List[Dict[str, Any]] = []
    dept_syns = [s for s in (profile.get("dept_synonyms_folded") or profile.get("synonyms_folded") or []) if len(s) >= 2]
    def_role = (profile.get("decision_maker_titles") or ["Yönetici"])[0]

    # Format: "<Person Name> - <Role &/or Company>"
    if " - " in raw_t or " – " in raw_t:
        parts = [p.strip() for p in re.split(r"\s+[-–]\s+", raw_t, maxsplit=1)]
        v_person = _validate_person_name(parts[0])
        if v_person and len(parts) == 2:
            rest = parts[1]
            role_txt = ""
            comp_txt = ""
            # Sub-patterns: "<Role> @ <Company>" or "<Role> / <Company>" or "<Role> at <Company>"
            m_sep = re.split(r"\s+(?:@|/|at|-\s*)\s+", rest, maxsplit=1)
            if len(m_sep) == 2:
                role_txt, comp_txt = m_sep[0].strip(), m_sep[1].strip()
            else:
                # Sub-pattern: "Satın Alma Müdürü Azersun Holding"
                for dt in sorted(profile.get("decision_maker_titles") or [], key=len, reverse=True):
                    if fold_text(rest).startswith(fold_text(dt)):
                        role_txt = rest[:len(dt)].strip()
                        comp_txt = rest[len(dt):].strip(" -@/,:")
                        break
                if not comp_txt:
                    comp_txt = rest
            if not comp_txt or fold_text(comp_txt) in dept_syns or any(k in fold_text(comp_txt) for k in ("mudur", "yonetici", "uzman", "sef", "direktor")):
                m_exp = re.search(r"(?:Deneyim|Experience)\s*:\s*([^·|\n]{3,70})", snip, re.I)
                if m_exp:
                    comp_txt = m_exp.group(1).strip()
                else:
                    comp_txt = ""
            if not role_txt:
                for dt in (profile.get("decision_maker_titles") or []):
                    if fold_text(dt) in fold_text(f"{rest} {snip}"):
                        role_txt = dt
                        break
            role_final = role_txt or def_role
            clean_name = unicodedata.normalize("NFC", v_person[0]).replace("i\u0307", "i")
            is_tgt = any(ds in fold_text(f"{role_final} {snip}") for ds in dept_syns)
            if is_tgt or not profile.get("is_compound_entity_dept"):
                out_dms.append({
                    "name": clean_name,
                    "first_slug": v_person[1],
                    "last_slug": v_person[2],
                    "title": role_final[:90],
                    "company_hint": comp_txt[:100],
                    "is_target_role": True if is_tgt else False,
                    "source": "LinkedIn-OSINT",
                })
    return out_dms


def _match_exec_hits_to_domains(
    exec_hits: Sequence[Dict[str, Any]],
    leads: List[Dict[str, Any]],
    profile: Dict[str, Any],
    effective_db: Optional[pathlib.Path] = None,
    searxng_url: str = "",
    scope_info: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    extra_leads: List[Dict[str, Any]] = []
    generic_comp_stops = frozenset({
        "san", "tic", "ltd", "sti", "anonim", "sirketi", "gmbh", "inc",
        "holding", "grup", "group", "yatirim", "endustri", "sanayi", "ticaret",
    })
    to_resolve_execs: List[Tuple[Dict[str, Any], Dict[str, Any], str]] = []

    for eh in exec_hits:
        blob = f"{eh.get('title', '')}\n{eh.get('snippet', '')}"
        dms = _parse_linkedin_exec_hit(eh, profile) or extract_decision_makers_tier0(blob, profile=profile, source_label="Açık Profil OSINT")
        for dm in dms:
            raw_comp = str(dm.get("company_hint") or "").strip()
            comp_hint = fold_text(raw_comp)
            attached = False
            comp_toks = [t for t in comp_hint.split() if len(t) >= 3 and t not in generic_comp_stops]
            if comp_toks:
                for ld in leads:
                    ld_fold = fold_text(f"{ld.get('company_name', '')} {ld.get('domain', '')}")
                    if all(ct in ld_fold for ct in comp_toks[:2]) or (len(comp_toks[0]) >= 5 and comp_toks[0] in ld_fold):
                        ld.setdefault("decision_makers", []).append(dm)
                        ld.setdefault("waterfall_stages", []).append("L5:Profil-Kişi-Eşleşme")
                        attached = True
                        break
            if not attached:
                s_emails = extract_emails_from_text(blob)
                s_phones, _ = extract_phones_from_html_and_text("", blob, [], [], default_country="TR")
                if s_emails or s_phones:
                    extra_leads.append({
                        "company_name": raw_comp or dm["name"],
                        "website": eh["url"],
                        "domain": "",
                        "country": "Türkiye",
                        "city": "",
                        "district": "",
                        "address": "",
                        "category": dm["title"],
                        "emails": s_emails,
                        "phones": s_phones,
                        "decision_makers": [dm],
                        "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""},
                        "source_channel": "Karar Verici OSINT",
                        "waterfall_stages": ["L5:Karar-Verici-OSINT"],
                        "snippet": eh.get("snippet", "")[:220],
                        "matched_keyword": profile["keyword"],
                    })
                elif raw_comp and comp_toks and len(to_resolve_execs) < 10:
                    to_resolve_execs.append((eh, dm, raw_comp))

    if to_resolve_execs and scope_info is not None:
        ex_pool = concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(to_resolve_execs)))
        try:
            fmap = {
                ex_pool.submit(
                    _resolve_brand_website_for_merchant,
                    rc,
                    effective_db,
                    searxng_url,
                    scope_info,
                    "",
                    scope_info.get("country", "Türkiye"),
                ): (eh_item, dm_item, rc)
                for eh_item, dm_item, rc in to_resolve_execs
            }
            for fut in concurrent.futures.as_completed(fmap, timeout=4.2):
                eh_item, dm_item, rc = fmap[fut]
                try:
                    r_info = fut.result() or {}
                except Exception:
                    r_info = {}
                ws_u = str(r_info.get("website") or "").strip()
                dom_u = str(r_info.get("domain") or "").strip()
                phs_norm = [np_o for p in (r_info.get("phones") or []) if p and (np_o := normalize_phone(p, default_country="TR"))]
                ems_clean = [ce for e in (r_info.get("emails") or []) if e and (ce := clean_email(e))]
                if dom_u and ems_clean is not None and dm_item.get("first_slug") and dm_item.get("last_slug"):
                    # Attach verified corporate website + purchasing executive lead
                    pass_lead = {
                        "company_name": _tr_title(rc) if rc == rc.lower() else rc,
                        "website": ws_u or eh_item["url"],
                        "domain": dom_u,
                        "country": "Türkiye",
                        "city": scope_info.get("city", ""),
                        "district": "",
                        "address": "",
                        "category": dm_item["title"],
                        "emails": ems_clean,
                        "phones": phs_norm,
                        "decision_makers": [dm_item],
                        "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""},
                        "source_channel": "Karar Verici OSINT + Resmi Web",
                        "waterfall_stages": ["L5:Karar-Verici-OSINT", "L2:Marka-Resmi-Web"],
                        "snippet": eh_item.get("snippet", "")[:220],
                        "matched_keyword": profile["keyword"],
                    }
                    extra_leads.append(pass_lead)
        except concurrent.futures.TimeoutError:
            logging.getLogger(__name__).debug("exec domain bridge timeout", exc_info=True)
        finally:
            ex_pool.shutdown(wait=False, cancel_futures=True)
    return extra_leads


def _summarize_payload(
    keyword: str,
    scope_info: Dict[str, Any],
    profile: Dict[str, Any],
    scored: List[Dict[str, Any]],
    sources_used: List[str],
    elapsed_ms: float,
    crawl_queue: Optional[List[Dict[str, Any]]] = None,
    reacher_url: str = "",
    searxng_url: str = "",
    sidecar_url: str = "",
) -> Dict[str, Any]:
    all_emails = list(dict.fromkeys(em for r in scored for em in r["emails"]))
    all_phones = list(dict.fromkeys(ph for r in scored for ph in r["phone_numbers"]))
    all_whatsapp = list(dict.fromkeys(wa for r in scored for wa in r["whatsapp_urls"]))
    total_dms = sum(len(r.get("decision_makers") or []) for r in scored)
    smtp_verified_count = sum(1 for r in scored for ed in r["email_details"] if ed.get("smtp_status") in ("deliverable", "resolved_verified"))
    dept_emails = sum(1 for r in scored for ed in r["email_details"] if str(ed.get("role", "")).startswith(("🎯", "👤")))
    tr_count = sum(1 for r in scored if "türkiye" in str(r.get("country", "")).lower() or any(p.startswith("+90") for p in r["phone_numbers"]))
    return {
        "engine_tier": "Tier-0-Enterprise-v11",
        "keyword": keyword,
        "scope": scope_info["scope"],
        "country": scope_info["country"],
        "city": scope_info.get("city", ""),
        "aftership_sidecar_active": bool(sidecar_url),
        "reacher_vps_active": bool(reacher_url),
        "searxng_meta_active": bool(searxng_url),
        "outbound_port25_open": bool(reacher_url) or is_outbound_port25_reachable(),
        "enterprise": _ent.get_enterprise_capabilities() if _ent is not None else {},
        "flywheel": _ent.get_flywheel_stats() if _ent is not None else {},
        "dlq": _ent.get_dlq_summary(limit=5) if _ent is not None else {"total": 0, "recent": []},
        "profile": {
            "matched_profiles": profile["matched_profiles"],
            "synonyms": profile["synonyms"][:14],
            "decision_maker_titles": profile["decision_maker_titles"][:10],
            "email_prefixes": profile["email_prefixes"][:14],
        },
        "sources_used": sources_used,
        "elapsed_ms": elapsed_ms,
        "summary": {
            "total_companies": len(scored),
            "total_emails": len(all_emails),
            "total_phones": len(all_phones),
            "total_whatsapp": len(all_whatsapp),
            "total_decision_makers": total_dms,
            "smtp_verified_emails": smtp_verified_count,
            "dept_matched_emails": dept_emails,
            "tr_companies": tr_count,
            "intl_companies": len(scored) - tr_count,
        },
        "all_emails": all_emails,
        "all_phones": all_phones,
        "crawl_queue": crawl_queue or [],
        "records": scored,
    }


def _ensure_harvest_schema(db_path: pathlib.Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path), timeout=8.0)
    try:
        con.execute("""
            CREATE TABLE IF NOT EXISTS keyword_harvests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword TEXT NOT NULL,
                scope TEXT NOT NULL,
                country TEXT NOT NULL,
                city TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                total_companies INTEGER NOT NULL,
                total_emails INTEGER NOT NULL,
                total_phones INTEGER NOT NULL,
                results_json TEXT NOT NULL
            )
        """)
        con.commit()
    finally:
        con.close()


def save_harvest_run(db_path: pathlib.Path | str, payload: Dict[str, Any]) -> int:
    p = pathlib.Path(db_path)
    _ensure_harvest_schema(p)
    con = sqlite3.connect(str(p), timeout=8.0)
    try:
        cur = con.execute(
            "INSERT INTO keyword_harvests (keyword, scope, country, city, created_at, total_companies, total_emails, total_phones, results_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                payload["keyword"],
                payload["scope"],
                payload["country"],
                payload.get("city", ""),
                dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                payload["summary"]["total_companies"],
                payload["summary"]["total_emails"],
                payload["summary"]["total_phones"],
                json.dumps(payload["records"], ensure_ascii=False),
            ),
        )
        con.commit()
        return int(cur.lastrowid or 0)
    finally:
        con.close()


def load_latest_harvest_run(db_path: pathlib.Path | str, run_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    p = pathlib.Path(db_path)
    if not p.is_file():
        return None
    con = sqlite3.connect(str(p), timeout=8.0)
    con.row_factory = sqlite3.Row
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='keyword_harvests'").fetchone():
            return None
        row = (
            con.execute("SELECT * FROM keyword_harvests WHERE id=?", (run_id,)).fetchone()
            if run_id
            else con.execute("SELECT * FROM keyword_harvests ORDER BY id DESC LIMIT 1").fetchone()
        )
        if not row:
            return None
        return {
            "run_id": row["id"],
            "keyword": row["keyword"],
            "scope": row["scope"],
            "country": row["country"],
            "city": row["city"],
            "created_at": row["created_at"],
            "records": json.loads(row["results_json"]),
        }
    finally:
        con.close()


def _map_pois_to_leads(
    pois: Sequence[Dict[str, Any]],
    keyword: str,
    scope_info: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Convert raw Map POIs (Yandex/Bing/Nominatim/Photon/SearXNG) into normalized leads & crawl queue items."""
    def_iso = scope_info["iso"] if scope_info["iso"] != "WORLD" else "TR"
    kw_fold = fold_text(keyword)
    kw_toks = [t for t in re.findall(r"[a-z0-9]+", kw_fold) if len(t) >= 3]
    is_ngo_query = any(w in kw_fold for w in ("dernek", "vakif", "sivil toplum", "ngo"))
    leads_out: List[Dict[str, Any]] = []
    queue_out: List[Dict[str, Any]] = []
    for row in (pois or []):
        src = str(row.get("source") or "OSM-Harita").strip()
        row_cat_fold = fold_text(row.get("category") or "")
        row_name_fold = fold_text(row.get("name") or "")
        if not is_ngo_query and any(n in row_cat_fold for n in ("sivil toplum", "non-governmental", "charity", "association")):
            continue
        if len(kw_toks) >= 2 and kw_toks[-1] not in row_name_fold and not any(t in row_cat_fold for t in kw_toks):
            if row_name_fold in kw_toks:
                continue
        ws = str(row.get("website") or "").strip()
        if not ws and (row.get("websites") or []):
            ws = str((row.get("websites") or [""])[0] or "").strip()
        dom = (urlsplit(ws).hostname or "").lower().lstrip("www.") if ws else ""
        raw_phs: List[str] = list(row.get("phones") or [])
        if row.get("phone") and row.get("phone") not in raw_phs:
            raw_phs.insert(0, str(row["phone"]))
        phones_norm = [np_obj for p in raw_phs if p and (np_obj := normalize_phone(p, default_country=def_iso))]
        raw_ems: List[str] = [str(row.get("email"))] if row.get("email") else []
        emails_clean = [ce for e in raw_ems if e and (ce := clean_email(e))]
        addr = str(row.get("address") or "").strip()
        city_val = str(row.get("city") or "").strip()
        if not city_val and scope_info.get("city") and fold_text(scope_info["city"]) in fold_text(f"{row.get('name', '')} {addr}"):
            city_val = _tr_title(scope_info["city"])

        cids: Dict[str, Any] = {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""}
        if row.get("lat") is not None and row.get("lon") is not None:
            cids["gps"] = f"{round(float(row['lat']), 5)},{round(float(row['lon']), 5)}"

        if phones_norm or emails_clean:
            leads_out.append({
                "company_name": str(row.get("name") or keyword)[:140],
                "website": ws,
                "domain": dom,
                "country": str(row.get("country") or scope_info["country"]),
                "city": city_val or scope_info.get("city", ""),
                "district": str(row.get("district") or ""),
                "address": addr[:220],
                "category": str(row.get("category") or keyword)[:80],
                "emails": emails_clean,
                "phones": phones_norm,
                "decision_makers": [],
                "corporate_ids": cids,
                "source_channel": src,
                "waterfall_stages": [f"L2:{src}"],
                "snippet": addr[:220],
                "matched_keyword": keyword,
            })
        if ws and dom and dom not in _SKIP_CRAWL_DOMAINS:
            queue_out.append({"url": ws, "source": src, "snippet": addr[:180]})
    return leads_out, queue_out


def list_marketplace_platforms() -> List[Dict[str, str]]:
    """Return declarative metadata for all supported Turkish and Global marketplaces."""
    if _mkt is None:
        return []
    return [
        {"key": str(p["key"]), "name": str(p["name"]), "region": str(p["region"]), "country": str(p["country"])}
        for p in _mkt.MARKETPLACE_PLATFORMS
    ]


def _query_marketplaces_sync(
    query: str,
    scope_info: Dict[str, Any],
    searxng_url: str = "",
    regions: Sequence[str] = ("tr", "global"),
    platform_keys: Optional[Sequence[str]] = None,
    include_live_storefront: bool = True,
    limit: int = 32,
    timeout: float = 9.0,
) -> Dict[str, Any]:
    """Execute unified Turkish & Global Marketplace intelligence across asyncio contexts."""
    if _mkt is None or not query:
        return {"merchants": [], "platforms_used": [], "direct_stores_parsed": 0}

    async def _run() -> Dict[str, Any]:
        return await _mkt.fetch_marketplace_merchants_intelligence(
            query=query,
            scope=scope_info.get("scope", "hybrid"),
            country=scope_info.get("country", "Türkiye"),
            city=scope_info.get("city", ""),
            regions=regions,
            platform_keys=platform_keys,
            searxng_url=searxng_url,
            include_live_storefront=include_live_storefront,
            limit=limit,
            timeout=timeout,
        )

    try:
        return asyncio.run(_run())
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(_run())
        finally:
            loop.close()


_BRAND_STOP_WORDS = frozenset({
    "ltd", "sti", "ltd.", "sti.", "a.s", "a.s.", "llc", "inc", "corp", "gmbh", "co",
    "limited", "sirketi", "anonim", "sanayi", "ticaret", "pazarlama", "ithalat",
    "ihracat", "magaza", "magazasi", "online", "store", "shop", "official",
    "turkiye", "turkey", "dis", "ic", "ve", "ile", "urunleri", "urun",
    "company", "overview", "profile", "manufacturer", "supplier", "factory",
    "pvt", "industrial", "technology", "enterprise", "trading", "group",
})

_GENERIC_BRAND_STEM_WORDS = frozenset({
    "mutfak", "mobilya", "makina", "makine", "tekstil", "insaat", "elektrik",
    "otomotiv", "medikal", "plastik", "metal", "celik", "dekorasyon", "gerecleri",
    "makineleri", "kampanya", "sahane", "kitchen", "cabinet", "cabinets",
    "furniture", "wooden", "modular", "custom", "center", "stuff", "things",
    "finds", "supply", "material", "materials", "products", "home", "bath",
})

_DIRECTORY_AGGREGATOR_SUFFIXES: Tuple[str, ...] = (
    "infobel.com.tr", "infobel.com", "find.com.tr", "mekanlar.com", "makinaturkiye.com",
    "bizapedia.com", "dnb.com", "kompass.com", "europages.com", "europages.co.uk",
    "europages.com.tr", "europages.de", "yellowpages.com", "yelp.com", "firmasec.com",
    "bulurum.com", "turkcebilgi.com", "sikayetvar.com", "zoominfo.com", "rocketreach.co",
    "crunchbase.com", "trustpilot.com", "glassdoor.com", "opencorporates.com",
    "endole.co.uk", "companieshouse.gov.uk", "northdata.com", "northdata.de",
    "companyoverview.com", "migros.com.tr", "findglocal.com", "exporthub.com",
    "madeinchina.com", "importgenius.com", "panjiva.com", "volza.com", "zauba.com",
    "trademap.org", "tradeindia.com", "thomasnet.com", "manta.com", "globalsources.com",
    "ec21.com", "diytrade.com", "verif.com", "cnverify.com", "freshdi.com", "tendata.com",
    "tumisyeri.com", "gunaydingazetesi.com.tr", "hurriyet.com.tr", "milliyet.com.tr",
    "sabah.com.tr", "sozcu.com.tr", "haberturk.com", "yenisafak.com",
    "benimisyerim.net", "servisrehberim.com.tr", "sektor.gen.tr", "rehberi.tr",
    "ikas.com", "masen.com.tr", "mobirise.com",
)


def _is_directory_aggregator_host(host: str) -> bool:
    h = (host or "").lower().strip().lstrip("www.")
    if h.endswith((".edu.tr", ".gov.tr", ".k12.tr", ".bel.tr", ".pol.tr", ".tsk.tr", ".edu")):
        return True
    return any(h == sfx or h.endswith("." + sfx) for sfx in _DIRECTORY_AGGREGATOR_SUFFIXES)


def _resolve_brand_website_for_merchant(
    seller_name: str,
    effective_db: Optional[pathlib.Path],
    searxng_url: str,
    scope_info: Dict[str, Any],
    keyword: str = "",
    country_hint: str = "",
    city_hint: str = "",
    store_slug: str = "",
) -> Dict[str, Any]:
    """5-Vector Waterfall resolving a marketplace/Sahibinden business name to official website + contacts."""
    out: Dict[str, Any] = {"website": "", "domain": "", "emails": [], "phones": []}
    if _mkt is not None:
        spaced_name, raw_split_toks = _mkt.split_merchant_brand_words(seller_name, keyword=keyword)
    else:
        spaced_name = seller_name
        raw_split_toks = re.findall(r"[a-z0-9]{2,}", fold_text(seller_name))

    slug_clean = re.sub(r"[^a-z0-9]", "", fold_text(store_slug))
    kw_toks = set(re.findall(r"[a-z0-9]{3,}", fold_text(keyword)))
    clean_toks = [t for t in raw_split_toks if len(t) >= 3 and t not in _BRAND_STOP_WORDS]
    distinctive_toks = [t for t in clean_toks if t not in _GENERIC_BRAND_STEM_WORDS and t not in kw_toks]
    if not distinctive_toks and len(slug_clean) >= 5 and slug_clean not in _GENERIC_BRAND_STEM_WORDS:
        distinctive_toks = [slug_clean]
        if not clean_toks:
            clean_toks = [slug_clean]
    if not clean_toks or not distinctive_toks:
        return out

    city_f = fold_text(city_hint or scope_info.get("city") or "")

    # Vector 1: Fast L1 1.73M SQLite FTS5 match with province/city preference (zero network latency)
    if effective_db is not None and effective_db.is_file():
        try:
            con = sqlite3.connect(str(effective_db), timeout=2.0)
            con.row_factory = sqlite3.Row
            try:
                has_fts = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name='places_fts'").fetchone())
                if has_fts:
                    fts_toks = (distinctive_toks + [t for t in clean_toks if t not in distinctive_toks])[:3]
                    fts_expr = " AND ".join(f'"{t}"*' for t in fts_toks)
                    rows = list(con.execute(
                        """
                        SELECT p.name, p.website, m.province, m.emails, m.phones
                        FROM places_fts f
                        JOIN places p ON p.rowid = f.rowid
                        JOIN place_meta m ON m.place_id = p.id
                        WHERE places_fts MATCH ? AND (p.website != '' OR m.phones != '[]' OR m.emails != '[]')
                        LIMIT 14
                        """,
                        (fts_expr,),
                    ).fetchall())
                    if city_f and rows:
                        rows.sort(key=lambda r: 0 if city_f in fold_text(r["province"] or "") else 1)
                    for rw in rows:
                        if city_f and rw["province"] and city_f not in fold_text(rw["province"] or "") and len(clean_toks) < 3:
                            continue
                        ws = str(rw["website"] or "").strip()
                        dom = (urlsplit(ws).hostname or "").lower().lstrip("www.") if ws else ""
                        if dom and (_is_skipped_crawl_host(dom) or _is_directory_aggregator_host(dom)):
                            dom = ""
                            ws = ""
                        nm_f = fold_text(rw["name"] or "")
                        if distinctive_toks[0] in nm_f and sum(1 for t in clean_toks[:3] if t in nm_f) >= min(2, len(clean_toks)):
                            out["website"] = ws
                            out["domain"] = dom
                            try:
                                out["emails"] = [ce for e in json.loads(rw["emails"] or "[]") if (ce := clean_email(e))]
                            except Exception:
                                out["emails"] = []
                            try:
                                out["phones"] = list(json.loads(rw["phones"] or "[]"))
                            except Exception:
                                out["phones"] = []
                            if out["website"] or out["emails"] or out["phones"]:
                                return out
            finally:
                con.close()
        except Exception:
            logging.getLogger(__name__).debug("merchant local resolution skip", exc_info=True)

    c_low = str(country_hint or "").lower()
    is_tr = "türkiye" in c_low or (not c_low and scope_info.get("is_tr", False))
    def_iso = (
        "TR" if is_tr else
        "CN" if "çin" in c_low else
        "IN" if "hindistan" in c_low else
        "DE" if "almanya" in c_low else
        "GB" if "ingiltere" in c_low else
        (scope_info.get("iso") if scope_info.get("iso") not in ("WORLD", "TR", None) else "US")
    )

    # Vector 2: City-aware Live SearXNG brand-to-official-website + inline contact snippet extraction
    if searxng_url:
        brand_q = " ".join(clean_toks[:3])
        city_q = f" {city_hint.strip()}" if (is_tr and city_hint and city_hint.strip()) else ""
        hint = f"{city_q} iletişim telefon".strip() if is_tr else "official website contact email phone"
        q_str = (
            f'"{brand_q}" {hint} '
            "-site:trendyol.com -site:hepsiburada.com -site:n11.com -site:sahibinden.com "
            "-site:pazarama.com -site:pttavm.com -site:ciceksepeti.com "
            "-site:amazon.com -site:amazon.de -site:alibaba.com -site:made-in-china.com "
            "-site:indiamart.com -site:ebay.com -site:ebay.de -site:ebay.co.uk -site:etsy.com"
        )
        for item in _query_searxng_json(q_str, searxng_url, max_results=8, language="tr-TR" if is_tr else "all"):
            href = str(item.get("href") or "").strip()
            dom = (urlsplit(href).hostname or "").lower().lstrip("www.")
            if not dom or _is_skipped_crawl_host(dom):
                continue
            title_s = item.get("title", "")
            body_s = item.get("body", "")
            snip_txt = f"{title_s} {body_s}"
            is_dir = _is_directory_aggregator_host(dom)
            dom_stem_f = fold_text(dom.split(".")[0]).replace("-", "")
            title_f = fold_text(title_s)
            # Extract inline contacts even from business directory snippets if the snippet mentions the distinctive brand
            if any(dt in title_f or dt in fold_text(body_s) for dt in distinctive_toks[:2]):
                for em in extract_emails_from_text(snip_txt, domain_hint="" if is_dir else dom):
                    if (not is_dir or not em.endswith("@" + dom)) and em not in out["emails"]:
                        out["emails"].append(em)
                phs, _ = extract_phones_from_html_and_text("", snip_txt, [], [], default_country=def_iso)
                for p in phs:
                    if p.get("e164") and p["e164"] not in out["phones"]:
                        out["phones"].append(p["e164"])
            # Official corporate domain requires non-directory host whose domain stem or multi-token brand matches distinctive token
            if not is_dir and (
                (slug_clean and len(slug_clean) >= 5 and (slug_clean in dom_stem_f or dom_stem_f in slug_clean))
                or any(dt in dom_stem_f for dt in distinctive_toks[:2])
                or (len(clean_toks) >= 2 and all(t in title_f for t in clean_toks[:2]) and distinctive_toks[0] in title_f)
            ):
                if not out["website"]:
                    out["website"] = f"{urlsplit(href).scheme or 'https'}://{dom}"
                    out["domain"] = dom
                if out["website"]:
                    return out

    # Vector 3: Subdomain Store Slug (<sahibinden_slug>.com.tr/.com) + Brand Stem Direct DNS Probe
    joined_all = "".join(clean_toks[:3])
    joined_two = "".join(clean_toks[:2]) if len(clean_toks) >= 2 else ""
    dist_first = distinctive_toks[0] if len(distinctive_toks[0]) >= 6 else ""
    raw_stems = [slug_clean] if (len(slug_clean) >= 5 and slug_clean not in _GENERIC_BRAND_STEM_WORDS) else []
    raw_stems.extend([joined_all, joined_two, dist_first])
    stems = [
        s for s in dict.fromkeys(raw_stems)
        if len(s) >= 5 and s not in _GENERIC_BRAND_STEM_WORDS and (s == slug_clean or any(dt in s for dt in distinctive_toks))
    ]
    tlds = (
        (".com.tr", ".com") if is_tr else
        (".de", ".com") if "almanya" in c_low else
        (".co.uk", ".com") if "ingiltere" in c_low else
        (".com", ".cn") if "çin" in c_low else
        (".com", ".in") if "hindistan" in c_low else
        (".com",)
    )
    for st in stems[:3]:
        for tld in tlds:
            cand_dom = st + tld
            if not _is_skipped_crawl_host(cand_dom) and not _is_directory_aggregator_host(cand_dom) and _domain_resolves_fast(cand_dom):
                out["website"] = f"https://{cand_dom}"
                out["domain"] = cand_dom
                return out
    return out


def _marketplace_merchants_to_leads(
    merchants: Sequence[Dict[str, Any]],
    keyword: str,
    scope_info: Dict[str, Any],
    effective_db: Optional[pathlib.Path] = None,
    searxng_url: str = "",
    resolve_domains: bool = True,
    include_bare_stores: bool = False,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Convert raw marketplace seller objects into leads & Phase-2 website crawl targets."""
    leads_out: List[Dict[str, Any]] = []
    queue_out: List[Dict[str, Any]] = []
    seen_q: Set[str] = set()
    def_iso = scope_info["iso"] if scope_info["iso"] != "WORLD" else "TR"

    resolved_map: Dict[int, Dict[str, Any]] = {}
    if resolve_domains and merchants:
        to_resolve = [
            (i, m) for i, m in enumerate(merchants[:24])
            if not m.get("external_website") and (m.get("legal_company_name") or m.get("seller_name"))
        ]
        if to_resolve:
            r_pool = concurrent.futures.ThreadPoolExecutor(max_workers=min(16, len(to_resolve)))
            try:
                futs = {
                    r_pool.submit(
                        _resolve_brand_website_for_merchant,
                        str(m.get("legal_company_name") or m.get("seller_name") or ""),
                        effective_db,
                        searxng_url,
                        scope_info,
                        keyword,
                        str(m.get("country") or ""),
                        str(m.get("city") or ""),
                        str(m.get("store_slug") or ""),
                    ): i
                    for i, m in to_resolve
                }
                for fut in concurrent.futures.as_completed(futs, timeout=7.5):
                    idx = futs[fut]
                    try:
                        resolved_map[idx] = fut.result()
                    except Exception:
                        continue
            except concurrent.futures.TimeoutError:
                logging.getLogger(__name__).debug("marketplace domain resolution timeout", exc_info=True)
            finally:
                r_pool.shutdown(wait=False, cancel_futures=True)

    for idx, m in enumerate(merchants):
        seller_nm = str(m.get("legal_company_name") or m.get("seller_name") or "").strip()
        if not seller_nm:
            continue
        pname = str(m.get("platform_name") or "Pazaryeri")
        store_u = str(m.get("storefront_url") or "").strip()
        res_info = resolved_map.get(idx) or {}
        ext_ws = str(m.get("external_website") or res_info.get("website") or "").strip()
        ext_dom = (urlsplit(ext_ws).hostname or "").lower().lstrip("www.") if ext_ws else ""

        country_val = str(m.get("country") or scope_info.get("country") or "Türkiye")
        iso_hint = "TR" if "türkiye" in country_val.lower() else def_iso
        raw_phs = [*(m.get("phones") or []), *(res_info.get("phones") or [])]
        phones_norm = [np_obj for p in raw_phs if p and (np_obj := normalize_phone(p, default_country=iso_hint))]
        emails_clean = list(dict.fromkeys(
            ce for e in [*(m.get("emails") or []), *(res_info.get("emails") or [])]
            if e and (ce := clean_email(e)) and not _is_directory_aggregator_host(ce.partition("@")[2])
        ))

        cids = dict(m.get("corporate_ids") or {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""})
        m_dms: List[Dict[str, Any]] = []
        raw_owner = str(m.get("owner_name") or "").strip()
        if raw_owner:
            v_ow = _validate_person_name(raw_owner)
            if v_ow:
                m_dms.append({
                    "name": v_ow[0],
                    "first_slug": v_ow[1],
                    "last_slug": v_ow[2],
                    "title": "İşletme Sahibi / Yetkili",
                    "company_hint": seller_nm[:100],
                    "is_target_role": True,
                    "source": pname,
                })
        cat_label = (
            f"Sahibinden Hizmetler · {keyword}" if pname == "Sahibinden Hizmetler"
            else (f"Sahibinden Kurumsal İşletme · {keyword}" if pname == "Sahibinden" else f"{pname} Satıcısı · {keyword}")
        )
        lead_obj: Dict[str, Any] = {
            "company_name": seller_nm[:150],
            "website": ext_ws or store_u,
            "domain": ext_dom,
            "storefront_url": store_u,
            "marketplace_platform": pname,
            "marketplace_region": str(m.get("marketplace_region") or "tr"),
            "country": country_val,
            "city": str(m.get("city") or scope_info.get("city") or ""),
            "district": str(m.get("district") or ""),
            "address": str(m.get("address") or "")[:200],
            "category": cat_label[:80],
            "emails": emails_clean,
            "phones": phones_norm,
            "decision_makers": m_dms,
            "corporate_ids": cids,
            "source_channel": f"Pazaryeri ({pname})",
            "waterfall_stages": [f"L2:Pazaryeri-{pname}"],
            "snippet": str(m.get("address") or store_u)[:200],
            "matched_keyword": keyword,
            "_include_bare_store": include_bare_stores,
        }
        if ext_ws and ext_dom and not _is_skipped_crawl_host(ext_dom):
            lead_obj["waterfall_stages"].append("L2:Marka-Resmi-Web")
            if ext_dom not in seen_q:
                seen_q.add(ext_dom)
                queue_out.append({"url": ext_ws, "source": f"Pazaryeri ({pname}) -> Resmi Web", "snippet": seller_nm})
        leads_out.append(lead_obj)
    return leads_out, queue_out


def _query_smart_maps_sync(
    query: str,
    is_tr: bool,
    searxng_url: str = "",
    include_browser_engines: bool = True,
    limit: int = 20,
    timeout: float = 9.0,
) -> Dict[str, Any]:
    """Run unified 5-engine Smart Multi-Map Intelligence synchronously across asyncio contexts."""
    if _ent is None or not query:
        return {"merged_pois": [], "engines_used": []}

    async def _run() -> Dict[str, Any]:
        return await _ent.fetch_smart_multi_map_intelligence(
            query, is_tr=is_tr, searxng_url=searxng_url,
            include_browser_engines=include_browser_engines, limit=limit, timeout=timeout,
        )

    try:
        return asyncio.run(_run())
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(_run())
        finally:
            loop.close()


def _query_legal_registries_sync(keyword: str, scope_info: Dict[str, Any]) -> Dict[str, Any]:
    """Query free global legal registries (GLEIF LEI + Wikidata P856/CEO) in parallel (<3.2s)."""
    if _ent is None:
        return {"gleif": [], "wikidata": []}

    async def _run() -> Dict[str, Any]:
        g_task = asyncio.create_task(_ent.fetch_gleif_legal_entities(keyword, limit=5))
        w_task = asyncio.create_task(_ent.fetch_wikidata_executives_and_site(keyword, limit=4))
        g_res, w_res = await asyncio.gather(g_task, w_task, return_exceptions=True)
        return {
            "gleif": g_res if isinstance(g_res, list) else [],
            "wikidata": w_res if isinstance(w_res, list) else [],
        }

    try:
        return asyncio.run(_run())
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(_run())
        finally:
            loop.close()


async def _phase1_micro_crawl_async(
    targets: Sequence[Dict[str, Any]],
    profile: Dict[str, Any],
    default_country: str,
    max_targets: int = 6,
    total_timeout: float = 4.6,
) -> List[Dict[str, Any]]:
    """Fast bounded synchronous crawl on top exact-brand URLs when Phase 1/Marketplace needs direct contacts."""
    sem = asyncio.Semaphore(min(14, max(4, max_targets)))

    async def _one(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        u = str(item.get("url") or "").strip()
        if not u:
            return None
        host_u = (urlsplit(u).hostname or "").lower()
        site_iso = (
            "TR" if host_u.endswith(".tr") else
            "DE" if host_u.endswith(".de") else
            "GB" if host_u.endswith((".co.uk", ".uk")) else
            "CN" if host_u.endswith(".cn") else
            "IN" if host_u.endswith(".in") else
            default_country
        )
        async with sem:
            try:
                res = await asyncio.wait_for(
                    crawl_site_for_contacts(
                        u, profile, default_country=site_iso,
                        source_channel=str(item.get("source") or "Faz-1 Canlı Doğrulama"),
                        snippet=str(item.get("snippet") or ""),
                        fast_mode=True,
                    ),
                    timeout=min(8.0, max(4.2, total_timeout - 0.3)),
                )
                if isinstance(res, dict):
                    res.setdefault("waterfall_stages", []).insert(0, "L1:Canlı-Mikro-Tarama")
                return res
            except Exception:
                return None

    tasks = [asyncio.create_task(_one(t)) for t in targets[:max_targets]]
    if tasks:
        await asyncio.wait(tasks, timeout=total_timeout)
    out = [t.result() for t in tasks if t.done() and not t.cancelled() and not t.exception() and isinstance(t.result(), dict)]
    for t in tasks:
        if not t.done():
            t.cancel()
    return out


def harvest_phase1_instant(
    keyword: str,
    scope: str = "hybrid",
    country: str = "Türkiye",
    city: str = "",
    db_path: Optional[pathlib.Path | str] = None,
    target_limit: int = 400,
    use_local_db: bool = True,
    use_web: bool = True,
    use_github: bool = True,
    use_ct: bool = False,
    use_registries: bool = True,
    use_maps: bool = True,
    use_marketplaces: bool = True,
    marketplace_regions: Sequence[str] = ("tr", "global"),
    marketplace_platforms: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Phase 1 (<1.5-8s): 1.73M FTS5 + Flywheel + Smart Multi-Map + TR/Global Marketplaces + Meta-OSINT."""
    t0 = time.perf_counter()
    kw_clean = str(keyword or "").strip()[:160]
    if len(kw_clean) < 2:
        raise ValueError("En az 2 karakterlik bir anahtar kelime girin (örn: satın alma)")

    profile = expand_keyword_profile(kw_clean)
    scope_info = resolve_country_scope(scope, country, city)
    effective_db = pathlib.Path(db_path) if db_path else (ROOT / "data" / "leads.sqlite3")
    searx_url = _resolve_active_searxng_url()
    reacher_url = _resolve_active_reacher_url()

    local_leads: List[Dict[str, Any]] = []
    web_hits: List[Dict[str, Any]] = []
    github_leads: List[Dict[str, Any]] = []
    ct_urls: List[str] = []
    legal_data: Dict[str, Any] = {"gleif": [], "wikidata": []}
    maps_data: Dict[str, Any] = {"merged_pois": [], "engines_used": []}
    mkt_data: Dict[str, Any] = {"merchants": [], "platforms_used": [], "direct_stores_parsed": 0}
    pharma_data: Dict[str, Any] = {"active": False, "leads": [], "crawl_targets": [], "sources_used": []}
    sources_used: List[str] = []

    is_comp_q = bool(profile.get("is_compound_entity_dept"))
    entity_lookup_q = profile["entity_phrase"] if is_comp_q else kw_clean
    pharma_intent = _pharma.classify_pharma_health_intent(entity_lookup_q) if _pharma is not None else {"is_active": False, "allow_pest_control": True}
    use_browser_maps = bool(use_maps and (not profile.get("matched_profiles") or bool(scope_info.get("city"))))
    map_query = f"{entity_lookup_q} {scope_info.get('city') or ''}".strip()
    phase1_pool_timeout = 8.5 if use_browser_maps else (7.2 if is_comp_q else 5.8)

    pool = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    try:
        futs: Dict[concurrent.futures.Future[Any], str] = {}
        local_fut: Optional[concurrent.futures.Future[Any]] = None
        if use_local_db and effective_db.is_file():
            loc_lim = max(150, min(1500, target_limit))
            local_fut = pool.submit(search_local_sqlite_by_keyword, effective_db, profile, scope_info, loc_lim)
            futs[local_fut] = "local"
        if use_web:
            web_pgs = 1 if is_comp_q else 2
            web_to = 6.5 if is_comp_q else 5.4
            futs[pool.submit(search_web_osint_dorks, profile, scope_info, 20, True, True, web_pgs, web_to)] = "web"
        if use_github:
            futs[pool.submit(search_github_osint, profile, scope_info, 10)] = "github"
        if use_ct:
            futs[pool.submit(search_ct_domains_by_keyword, profile, scope_info, 12)] = "ct"
        if use_registries:
            futs[pool.submit(_query_legal_registries_sync, entity_lookup_q, scope_info)] = "legal"
        if _pharma is not None and pharma_intent.get("is_active"):
            futs[pool.submit(_pharma.harvest_pharma_health_vertical, entity_lookup_q, scope, country, city, min(180, target_limit))] = "pharma_vertical"
        if use_maps:
            futs[pool.submit(_query_smart_maps_sync, map_query, scope_info["is_tr"], searx_url, use_browser_maps, 20, 10.5 if use_browser_maps else 3.5)] = "maps"
        if use_marketplaces and _mkt is not None and (not is_comp_q or bool(marketplace_platforms)):
            futs[pool.submit(
                _query_marketplaces_sync,
                entity_lookup_q,
                scope_info,
                searx_url,
                marketplace_regions,
                marketplace_platforms,
                bool(use_browser_maps),
                24,
                9.0 if use_browser_maps else 3.2,
            )] = "marketplaces"

        for fut in concurrent.futures.as_completed(futs, timeout=phase1_pool_timeout):
            name = futs[fut]
            try:
                res = fut.result()
                if name == "local" and res:
                    local_leads = res
                    sources_used.append(f"L1:1.73M FTS5 ({len(res)})")
                elif name == "web" and res:
                    web_hits, _ = res
                    if web_hits:
                        sources_used.append(f"L2:Meta-OSINT ({len(web_hits)} URL)")
                elif name == "github" and res:
                    github_leads = res
                    sources_used.append(f"L2:GitHub ({len(res)})")
                elif name == "ct" and res:
                    ct_urls = res
                    sources_used.append(f"L2:CT-SSL ({len(res)})")
                elif name == "legal" and isinstance(res, dict):
                    legal_data = res
                    cnt_leg = len(res.get("gleif") or []) + len(res.get("wikidata") or [])
                    if cnt_leg:
                        sources_used.append(f"L2:GLEIF/Wikidata ({cnt_leg})")
                elif name == "maps" and isinstance(res, dict):
                    maps_data = res
                    for eng_badge in (res.get("engines_used") or []):
                        sources_used.append(eng_badge)
                elif name == "marketplaces" and isinstance(res, dict):
                    mkt_data = res
                    for m_badge in (res.get("platforms_used") or []):
                        sources_used.append(m_badge)
                elif name == "pharma_vertical" and isinstance(res, dict) and res.get("active"):
                    pharma_data = res
                    for p_badge in (res.get("sources_used") or []):
                        sources_used.append(p_badge)
            except Exception:
                continue
    except concurrent.futures.TimeoutError:
        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
    finally:
        if use_local_db and local_fut is not None and not local_leads:
            try:
                loc_res = local_fut.result(timeout=8.0)
                if loc_res:
                    local_leads = loc_res
                    sources_used.append(f"L1:1.73M FTS5 ({len(loc_res)})")
            except Exception:
                logging.getLogger(__name__).debug("local_fut fallback wait skip", exc_info=True)
        pool.shutdown(wait=False, cancel_futures=True)

    # Extract instant contacts from OSINT snippets + build high-value crawl queue for Phase 2 streaming
    snippet_leads: List[Dict[str, Any]] = []
    crawl_queue: List[Dict[str, Any]] = []
    seen_q_hosts: Set[str] = set()
    def_iso = scope_info["iso"] if scope_info["iso"] != "WORLD" else "TR"

    for wh in web_hits:
        kind = wh.get("kind", "web")
        h = wh["domain"]
        snip_blob = f"{wh.get('title', '')} {wh.get('snippet', '')}"
        s_emails = extract_emails_from_text(snip_blob, domain_hint=h)
        s_phones, _ = extract_phones_from_html_and_text("", snip_blob, [], [], default_country=def_iso)
        s_dms = extract_decision_makers_tier0(snip_blob, profile=profile, source_label="Arama Snippet NER")
        if s_emails or s_phones or s_dms:
            snippet_leads.append({
                "company_name": wh.get("title", "").split("|")[0].split(" - ")[0].strip()[:120] or h,
                "website": wh["url"],
                "domain": h,
                "country": "Türkiye" if h.endswith(".tr") else scope_info["country"],
                "city": scope_info.get("city", ""),
                "district": "",
                "address": "",
                "category": kw_clean,
                "emails": s_emails,
                "phones": s_phones,
                "decision_makers": s_dms,
                "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""},
                "source_channel": wh.get("source_channel") or "Arama Snippet",
                "waterfall_stages": ["L2:Snippet"],
                "snippet": wh.get("snippet", "")[:220],
                "matched_keyword": kw_clean,
            })
        if kind in ("web", "pdf") and h and h not in seen_q_hosts:
            if not is_comp_q or any(et in fold_text(f"{h} {wh.get('title', '')} {wh.get('snippet', '')}") for et in (profile.get("entity_terms") or [])):
                seen_q_hosts.add(h)
                crawl_queue.append({"url": wh["url"], "source": wh.get("source_channel") or "Meta-OSINT", "snippet": wh.get("snippet", "")})

    for cu in ct_urls:
        h = (urlsplit(cu).hostname or "").lower().lstrip("www.")
        if h and h not in seen_q_hosts:
            seen_q_hosts.add(h)
            crawl_queue.append({"url": cu, "source": "CT-SSL", "snippet": ""})

    # Attach Wikidata official websites + CEOs + GLEIF LEI records to leads & queue
    for wd in (legal_data.get("wikidata") or []):
        wd_dms: List[Dict[str, Any]] = []
        for ex in (wd.get("executives") or []):
            v = _validate_person_name(ex.get("name", ""))
            if v:
                wd_dms.append({
                    "name": v[0], "first_slug": v[1], "last_slug": v[2],
                    "title": ex.get("title", "Yönetici"), "company_hint": wd.get("name", ""),
                    "is_target_role": False, "source": ex.get("source", "Wikidata"),
                })
        for w_url in (wd.get("websites") or [])[:1]:
            wh = (urlsplit(w_url).hostname or "").lower().lstrip("www.")
            if wh and wh not in seen_q_hosts:
                seen_q_hosts.add(wh)
                crawl_queue.insert(0, {"url": w_url, "source": f"Wikidata ({wd.get('qid')})", "snippet": ""})
        if wd_dms:
            snippet_leads.append({
                "company_name": wd.get("name") or kw_clean,
                "website": (wd.get("websites") or [""])[0],
                "domain": (urlsplit((wd.get("websites") or [""])[0]).hostname or "").lower().lstrip("www."),
                "country": scope_info["country"],
                "city": "", "district": "", "address": "",
                "category": kw_clean, "emails": [], "phones": [],
                "decision_makers": wd_dms,
                "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": "", "wikidata_qid": wd.get("qid", "")},
                "source_channel": "Wikidata Graph",
                "waterfall_stages": ["L2:Wikidata-Graph"],
                "snippet": "", "matched_keyword": kw_clean,
            })

    # Attach GLEIF LEI codes to matching company names
    gleif_list = legal_data.get("gleif") or []
    if gleif_list:
        for ld in [*local_leads[:80], *snippet_leads]:
            ld_fold = fold_text(ld.get("company_name") or "")
            for gl in gleif_list:
                gl_toks = [t for t in fold_text(gl.get("legal_name", "")).split() if len(t) >= 4]
                if gl_toks and all(tk in ld_fold for tk in gl_toks[:2]):
                    ld.setdefault("corporate_ids", {})["lei"] = gl["lei"]
                    ld.setdefault("waterfall_stages", []).append("L2:GLEIF-LEI")
                    break

    # Attach 5-Engine Smart Map POIs (Yandex Harita + Bing Maps + Nominatim + Photon + SearXNG-Map)
    map_leads, map_q_items = _map_pois_to_leads(maps_data.get("merged_pois") or [], kw_clean, scope_info)
    snippet_leads.extend(map_leads)
    for mq in map_q_items:
        m_dom = (urlsplit(mq["url"]).hostname or "").lower().lstrip("www.")
        if m_dom and m_dom not in seen_q_hosts:
            seen_q_hosts.add(m_dom)
            crawl_queue.append(mq)

    # Attach Turkish + Global Marketplace Sellers & resolve their official websites into crawl_queue
    if mkt_data.get("merchants"):
        mkt_leads, mkt_q_items = _marketplace_merchants_to_leads(
            mkt_data["merchants"],
            kw_clean,
            scope_info,
            effective_db=effective_db,
            searxng_url=searx_url,
            resolve_domains=bool(use_web),
            include_bare_stores=False,
        )
        snippet_leads.extend(mkt_leads)
        for mkq in mkt_q_items:
            mk_dom = (urlsplit(mkq["url"]).hostname or "").lower().lstrip("www.")
            if mk_dom and mk_dom not in seen_q_hosts:
                seen_q_hosts.add(mk_dom)
                crawl_queue.insert(0, mkq)

    # Attach Authoritative Pharma & Healthcare Vertical Registries (İEİS, AİFD, TİTCK ilaclardb, NIH ClinicalTrials.gov v2, CMS NPPES NPI)
    if pharma_data.get("leads"):
        snippet_leads = [*pharma_data["leads"], *snippet_leads]
    for pq in (pharma_data.get("crawl_targets") or []):
        p_dom = (urlsplit(pq["url"]).hostname or "").lower().lstrip("www.")
        if p_dom and p_dom not in seen_q_hosts:
            seen_q_hosts.add(p_dom)
            crawl_queue.insert(0, pq)

    # Queue local B2B websites that don't yet have target department email for Phase 2 deep crawling!
    prefixes = profile.get("email_prefixes") or []
    for ld in local_leads[:60]:
        ws = ld.get("website") or ""
        h = ld.get("domain") or ""
        has_dept = any(any(e.startswith(px) for px in prefixes[:6]) for e in (ld.get("emails") or []))
        if ws and h and not has_dept and h not in seen_q_hosts:
            seen_q_hosts.add(h)
            crawl_queue.append({"url": ws, "source": "1.73M Havuz -> Canlı Tarama", "snippet": ld.get("company_name", "") if is_comp_q else ""})

    # Synthesize direct candidate brand domains when user searches a specific company/brand name
    raw_toks = [t for t in (profile.get("raw_tokens_folded") or []) if len(t) >= 3]
    joined_ns = str(profile.get("joined_nospace") or "")
    joined_dash = str(profile.get("joined_dash") or "")
    if use_web and not profile.get("matched_profiles") and len(joined_ns) >= 5:
        cand_doms = [f"{joined_ns}.com", f"{joined_ns}.com.tr"]
        if joined_dash and joined_dash != joined_ns:
            cand_doms.append(f"{joined_dash}.com")
        for c_dom in cand_doms:
            if c_dom not in seen_q_hosts and _domain_resolves_fast(c_dom):
                seen_q_hosts.add(c_dom)
                crawl_queue.append({"url": f"https://{c_dom}", "source": "Doğrudan Marka Alan Adı", "snippet": ""})

    def _queue_priority(item: Dict[str, Any]) -> Tuple[int, int]:
        u_fold = fold_text(item.get("url") or "")
        src = str(item.get("source") or "")
        is_brand_dom = bool(
            (joined_ns and len(joined_ns) >= 5 and joined_ns in u_fold.replace("-", ""))
            or (len(raw_toks) >= 2 and all(tk in u_fold for tk in raw_toks))
        )
        p0 = 0 if is_brand_dom else (1 if "1.73M" not in src else 2)
        p1 = 0 if ("SearXNG" in src or "DDGS" in src or "Meta-OSINT" in src or "Wikidata" in src) else 1
        return (p0, p1)

    crawl_queue.sort(key=_queue_priority)

    merged = _merge_leads([*snippet_leads, *github_leads, *local_leads])
    exact_brand_hits = [
        ld for ld in merged
        if (joined_ns and len(joined_ns) >= 5 and joined_ns in fold_text(f"{ld.get('company_name', '')} {ld.get('domain', '')}").replace(" ", ""))
        or (len(raw_toks) >= 2 and all(tk in fold_text(f"{ld.get('company_name', '')} {ld.get('domain', '')}") for tk in raw_toks))
    ]
    if use_web and crawl_queue and (is_comp_q or (not profile.get("matched_profiles") and len(exact_brand_hits) < 3) or len(merged) < 12):
        mc_call = (
            (lambda: _phase1_micro_crawl_async(crawl_queue[:6], profile, def_iso, max_targets=6, total_timeout=3.8))
            if is_comp_q
            else (lambda: _phase1_micro_crawl_async(crawl_queue[:6], profile, def_iso))
        )
        try:
            micro_leads = asyncio.run(mc_call())
        except RuntimeError:
            m_loop = asyncio.new_event_loop()
            try:
                micro_leads = m_loop.run_until_complete(mc_call())
            finally:
                m_loop.close()
        except Exception:
            logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
            micro_leads = []
        if micro_leads:
            city_disp = _tr_title(scope_info["city"]) if scope_info.get("city") else ""
            city_f = fold_text(scope_info.get("city") or "")
            for ml in micro_leads:
                if city_disp and not ml.get("city") and city_f and city_f in fold_text(f"{ml.get('company_name', '')} {ml.get('text_blob', '')}"):
                    ml["city"] = city_disp
            sources_used.append(f"L1:Canlı-Mikro-Tarama ({len(micro_leads)})")
            crawled_hosts = {
                (urlsplit(str(ml.get("website") or "")).hostname or "").lower().lstrip("www.")
                for ml in micro_leads
            }
            crawl_queue = [
                q for q in crawl_queue
                if (urlsplit(str(q.get("url") or "")).hostname or "").lower().lstrip("www.") not in crawled_hosts
            ]
            merged = _merge_leads([*micro_leads, *merged])

    exec_hits = [h for h in web_hits if h.get("kind") == "exec"]
    if exec_hits:
        extra_exec = _match_exec_hits_to_domains(
            exec_hits, merged, profile, effective_db=effective_db, searxng_url=searx_url, scope_info=scope_info
        )
        if extra_exec:
            for ex_ld in extra_exec:
                ex_d = str(ex_ld.get("domain") or "").strip()
                if ex_d and ex_d not in seen_q_hosts:
                    seen_q_hosts.add(ex_d)
                    crawl_queue.insert(0, {"url": ex_ld["website"], "source": "Karar Verici -> Resmi Web", "snippet": ex_ld.get("company_name", "")})
            merged = _merge_leads([*extra_exec, *merged])

    # Stage-1 + Stage-2 Fast Department Mailbox Verification for Compound Queries (deduped by domain, up to 35 holdings!)
    if is_comp_q and merged:
        stage1_leads = [ld for ld in merged if _matches_stage1_entity(ld, profile)]
        need_dept_probe: List[Dict[str, Any]] = []
        seen_probe_doms: Set[str] = set()
        for ld in stage1_leads:
            dom_c = str(ld.get("domain") or "").lower().lstrip("www.")
            if not dom_c or dom_c in _FREE_MAIL_DOMAINS or dom_c in seen_probe_doms:
                continue
            if not _matches_stage2_department(ld, profile) or (ld.get("decision_makers") and not ld.get("emails")):
                seen_probe_doms.add(dom_c)
                need_dept_probe.append(ld)
                if len(need_dept_probe) >= 45:
                    break
        if need_dept_probe:
            sidecar_p1 = ensure_aftership_sidecar_running()
            probe_prefs = [p for p in dict.fromkeys(
                [p.replace(".", "").replace("-", "") for p in (profile.get("email_prefixes") or [])[:6] if p]
            )][:4] or ["satinalma", "purchasing", "procurement", "tedarik"]

            async def _probe_compound_dept() -> None:
                p_sem = asyncio.Semaphore(24)

                async def _one_p(item_ld: Dict[str, Any]) -> None:
                    dom_p = str(item_ld.get("domain") or "").lower().lstrip("www.")
                    if not dom_p:
                        return
                    async with p_sem:
                        try:
                            mx_i = await asyncio.to_thread(verify_domain_mx_fast, dom_p, 1.3)
                            if not mx_i.get("has_mx"):
                                return
                            cand_ems: List[Dict[str, str]] = [
                                {"email": f"{px}@{dom_p}", "pattern": "dept_role", "person": ""}
                                for px in probe_prefs
                            ]
                            dms_p = item_ld.get("decision_makers") or []
                            if dms_p and dms_p[0].get("first_slug") and dms_p[0].get("last_slug"):
                                cand_ems.insert(0, {
                                    "email": f"{dms_p[0]['first_slug']}.{dms_p[0]['last_slug']}@{dom_p}",
                                    "pattern": "first.last",
                                    "person": dms_p[0]["name"],
                                })
                            for ce_obj in cand_ems[:4]:
                                st, conf, eng = await asyncio.wait_for(
                                    verify_email_via_sidecars_or_smtp(
                                        ce_obj["email"],
                                        sidecar_url=sidecar_p1,
                                        reacher_url="" if sidecar_p1 else reacher_url,
                                        mx_host=mx_i.get("mx_host", ""),
                                        mx_provider=mx_i.get("provider", ""),
                                    ),
                                    timeout=2.8,
                                )
                                if st in ("deliverable", "resolved_verified"):
                                    cur_e = item_ld.setdefault("emails", [])
                                    if ce_obj["email"] not in cur_e:
                                        cur_e.insert(0, ce_obj["email"])
                                    item_ld.setdefault("permuted_emails", []).append(
                                        {**ce_obj, "smtp_status": st, "confidence": conf, "engine": eng}
                                    )
                                    if "L6:Kademeli-SMTP-Doğrulandı" not in item_ld.setdefault("waterfall_stages", []):
                                        item_ld["waterfall_stages"].append("L6:Kademeli-SMTP-Doğrulandı")
                                    break
                                if st == "catch_all":
                                    cur_e = item_ld.setdefault("emails", [])
                                    if ce_obj["email"] not in cur_e:
                                        cur_e.insert(0, ce_obj["email"])
                                    item_ld.setdefault("permuted_emails", []).append(
                                        {**ce_obj, "smtp_status": "catch_all", "confidence": conf, "engine": eng}
                                    )
                                    if "L6:Kademeli-MX-CatchAll" not in item_ld.setdefault("waterfall_stages", []):
                                        item_ld["waterfall_stages"].append("L6:Kademeli-MX-CatchAll")
                                    break
                        except Exception:
                            return

                pts = [asyncio.create_task(_one_p(x)) for x in need_dept_probe]
                if pts:
                    await asyncio.wait(pts, timeout=6.8)
                for pt in pts:
                    if not pt.done():
                        pt.cancel()
                if pts:
                    await asyncio.gather(*pts, return_exceptions=True)

            try:
                asyncio.run(_probe_compound_dept())
            except RuntimeError:
                p_loop = asyncio.new_event_loop()
                try:
                    p_loop.run_until_complete(_probe_compound_dept())
                finally:
                    p_loop.close()
            except Exception:
                logging.getLogger(__name__).debug("compound stage-2 probe skip", exc_info=True)
            sources_used.append(f"L6:Kademeli-Departman-Doğrulama ({len(need_dept_probe)})")
        merged = stage1_leads

    scored_all = [_score_and_enrich_lead(ld, profile, verify_mx=False) for ld in merged]
    scored_valid = [
        r for r in scored_all
        if (
            r["emails"] or r["phone_numbers"] or r["decision_makers"]
            or (r.get("storefront_url") and ((r.get("corporate_ids") or {}).get("vkn") or (r.get("corporate_ids") or {}).get("mersis") or (r.get("corporate_ids") or {}).get("eu_vat")))
        )
    ]
    if _pharma is not None and pharma_intent.get("is_active") and not pharma_intent.get("allow_pest_control"):
        scored_valid = [
            r for r in scored_valid
            if not _pharma.is_pest_or_agro_noise(r.get("company_name"), r.get("category"), r.get("snippet"), r.get("domain"))
        ]
    if is_comp_q:
        tier1_comp = [r for r in scored_valid if _passes_compound_two_stage_gate(r, profile)]
        tier2_comp = [r for r in scored_valid if r not in tier1_comp and _matches_stage1_entity(r, profile)]
        scored = [*tier1_comp, *tier2_comp]
    else:
        scored = scored_valid
    city_sort_f = fold_text(scope_info.get("city") or "")
    is_pharma_sort = bool(_pharma is not None and pharma_intent.get("is_active"))
    def _pharma_tier(rec: Dict[str, Any]) -> int:
        if not is_pharma_sort:
            return 0
        sts = rec.get("waterfall_stages") or []
        if any(("İEİS" in st or "AİFD" in st or "TİTCK" in st or "Sağlık-Endeksi" in st) for st in sts):
            return 0
        if any(("ClinicalTrials" in st or "NPI" in st) for st in sts):
            return 1
        return 2

    scored.sort(
        key=lambda r: (
            0 if (not is_comp_q or _passes_compound_two_stage_gate(r, profile)) else 1,
            1 if (is_pharma_sort and _pharma.is_low_value_public_asm(r.get("company_name"), r.get("emails") or [], r.get("website") or "")) else 0,
            _pharma_tier(r),
            0 if "Birebir Marka Eşleşmesi" in (r.get("match_reasons") or []) else 1,
            0 if (city_sort_f and city_sort_f in fold_text(f"{r.get('city', '')} {r.get('address', '')} {r.get('company_name', '')}")) else 1,
            -r["relevance_score"],
            -(len(r["emails"]) + len(r["phones"])),
            r["company_name"],
        )
    )
    scored = scored[:target_limit]

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    if is_comp_q:
        stage1_q = [
            q for q in crawl_queue
            if any(et in fold_text(f"{q.get('url', '')} {q.get('snippet', '')} {q.get('source', '')}") for et in (profile.get("entity_terms") or []))
            or "1.73M" in str(q.get("source") or "") or "Karar Verici" in str(q.get("source") or "")
        ]
        crawl_queue = stage1_q or crawl_queue
    payload = _summarize_payload(
        kw_clean, scope_info, profile, scored, sources_used, elapsed_ms,
        crawl_queue=crawl_queue[:120], reacher_url=reacher_url, searxng_url=searx_url,
    )
    if is_comp_q:
        payload["compound_query"] = {
            "stage1_entity": profile.get("entity_phrase") or "",
            "stage2_department": (profile.get("matched_profiles") or [""])[0],
            "stage2_verified_records": len(scored),
        }
    try:
        payload["run_id"] = save_harvest_run(effective_db, payload)
    except Exception:
        payload["run_id"] = 0
    return payload


def enrich_target_batch(
    keyword: str,
    targets: Sequence[Dict[str, Any]],
    scope: str = "hybrid",
    country: str = "Türkiye",
    use_permutation_smtp: bool = True,
    verify_mx: bool = True,
    db_path: Optional[pathlib.Path | str] = None,
) -> Dict[str, Any]:
    """Phase 2 Streaming Batch: Crawl4AI SPA + Sitemap + GLiNER NER + Reacher + Catch-All + Flywheel."""
    t0 = time.perf_counter()
    kw_clean = str(keyword or "").strip()[:160]
    profile = expand_keyword_profile(kw_clean or "satın alma")
    scope_info = resolve_country_scope(scope, country, "")
    def_iso = scope_info["iso"] if scope_info["iso"] != "WORLD" else "TR"

    sidecar_url = ensure_aftership_sidecar_running() if use_permutation_smtp else ""
    reacher_url = _resolve_active_reacher_url() if use_permutation_smtp else ""

    async def _run_batch() -> List[Dict[str, Any]]:
        sem = asyncio.Semaphore(14)

        async def _crawl_one(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            u = str(item.get("url") or "").strip()
            if not u:
                return None
            async with sem:
                try:
                    return await asyncio.wait_for(
                        crawl_site_for_contacts(
                            u, profile, default_country=def_iso,
                            source_channel=str(item.get("source") or "Canlı Web Tarama"),
                            snippet=str(item.get("snippet") or ""),
                        ),
                        timeout=16.0,
                    )
                except Exception as exc:
                    if _ent is not None:
                        err_txt = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
                        _ent.record_dlq_entry("PHASE2-CRAWL", urlsplit(u).hostname or u, err_txt, payload={"url": u}, sqlite_path=db_path)
                    return None

        c_tasks = [asyncio.create_task(_crawl_one(t)) for t in targets[:20]]
        if c_tasks:
            await asyncio.wait(c_tasks, timeout=17.5)
        crawled = [t.result() for t in c_tasks if t.done() and not t.cancelled() and not t.exception() and isinstance(t.result(), dict)]
        for t in c_tasks:
            if not t.done():
                t.cancel()

        mx_cache: Dict[str, Dict[str, Any]] = {}
        if use_permutation_smtp and crawled:
            is_comp_b = bool(profile.get("is_compound_entity_dept"))
            p_sem = asyncio.Semaphore(14 if is_comp_b else 10)
            p_reacher = "" if (is_comp_b and sidecar_url) else reacher_url

            async def _perm_one(ld: Dict[str, Any]) -> None:
                async with p_sem:
                    try:
                        await asyncio.wait_for(
                            permute_and_verify_missing_contacts(ld, profile, sidecar_url, p_reacher, mx_cache),
                            timeout=6.0,
                        )
                    except Exception:
                        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

            p_tasks = [asyncio.create_task(_perm_one(ld)) for ld in (crawled if is_comp_b else crawled[:12])]
            await asyncio.wait(p_tasks, timeout=8.5 if is_comp_b else 6.5)
            for pt in p_tasks:
                if not pt.done():
                    pt.cancel()
            await asyncio.gather(*p_tasks, return_exceptions=True)

        return crawled

    try:
        crawled = asyncio.run(_run_batch())
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            crawled = loop.run_until_complete(_run_batch())
        finally:
            loop.close()

    # Run synchronous Transformer GLiNER NER cleanly on thread pool OUTSIDE asyncio event loop!
    if _ent is not None and crawled:
        def _enrich_gliner_one(ld: Dict[str, Any]) -> None:
            nb = str(ld.pop("_ner_blob", "") or "").strip()
            if not nb:
                return
            try:
                t_dms = _ent.extract_decision_makers_transformer(nb, _validate_person_name, profile=profile)
                if t_dms:
                    cur = ld.setdefault("decision_makers", [])
                    seen = {f"{d.get('first_slug')}.{d.get('last_slug')}" for d in cur}
                    added = False
                    for td in t_dms:
                        sk = f"{td.get('first_slug')}.{td.get('last_slug')}"
                        if sk not in seen:
                            seen.add(sk)
                            cur.append(td)
                            added = True
                    if added and "L5:GLiNER-Transformer" not in (ld.get("waterfall_stages") or []):
                        ld.setdefault("waterfall_stages", []).append("L5:GLiNER-Transformer")
            except Exception:
                logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)

        for ld in crawled[:12]:
            _enrich_gliner_one(ld)
        for ld in crawled[12:]:
            ld.pop("_ner_blob", None)

    mx_cache: Dict[str, Dict[str, Any]] = {}
    if verify_mx and crawled:
        rem_doms = list(dict.fromkeys(
            em.partition("@")[2] for ld in crawled for em in (ld.get("emails") or [])
            if "@" in em and em.partition("@")[2] not in _FREE_MAIL_DOMAINS
        ))[:20]
        if rem_doms:
            mx_pool = concurrent.futures.ThreadPoolExecutor(max_workers=10)
            try:
                fmap = {mx_pool.submit(verify_domain_mx_fast, d, 1.5): d for d in rem_doms}
                for fut in concurrent.futures.as_completed(fmap, timeout=2.0):
                    try:
                        mx_cache[fmap[fut]] = fut.result()
                    except Exception:
                        logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
            except concurrent.futures.TimeoutError:
                logging.getLogger(__name__).debug("handled non-fatal exception", exc_info=True)
            finally:
                mx_pool.shutdown(wait=False, cancel_futures=True)

    scored = [_score_and_enrich_lead(ld, profile, verify_mx=verify_mx, mx_cache=mx_cache) for ld in crawled]
    scored = [
        r for r in scored
        if (r["emails"] or r["phone_numbers"] or r["decision_makers"])
        and _passes_compound_two_stage_gate(r, profile)
    ]
    scored.sort(key=lambda r: (-r["relevance_score"], -(len(r["emails"]) + len(r["phones"]))))

    flywheel_res = {"sqlite_upserted": 0, "postgres_upserted": 0}
    if _ent is not None and scored:
        flywheel_res = _ent.persist_flywheel_records(scored, kw_clean, sqlite_path=db_path or (ROOT / "data" / "leads.sqlite3"))

    return {
        "count": len(scored),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "reacher_vps_active": bool(reacher_url),
        "flywheel": flywheel_res,
        "dlq": _ent.get_dlq_summary(limit=5) if _ent is not None else {"total": 0},
        "records": scored,
    }


def start_persistent_stream_job(
    keyword: str,
    phase1_payload: Dict[str, Any],
    scope: str = "hybrid",
    country: str = "Türkiye",
    city: str = "",
    db_path: Optional[pathlib.Path | str] = None,
    use_web: bool = True,
    use_permutation_smtp: bool = True,
    verify_mx: bool = True,
    use_maps: bool = True,
    use_marketplaces: bool = True,
    marketplace_regions: Sequence[str] = ("tr", "global"),
    marketplace_platforms: Optional[Sequence[str]] = None,
) -> str:
    """Launch durable Redis+n8n background streaming job emitting live SSE events + Smart Map expansion."""
    if _ent is None:
        return ""
    job_id = _ent.create_stream_job(keyword, scope, country)
    effective_db = pathlib.Path(db_path) if db_path else (ROOT / "data" / "leads.sqlite3")
    _ent.emit_job_event(job_id, "phase1", {
        "job_id": job_id,
        "keyword": keyword,
        "summary": phase1_payload.get("summary") or {},
        "sources_used": phase1_payload.get("sources_used") or [],
        "enterprise": phase1_payload.get("enterprise") or {},
        "queue_len": len(phase1_payload.get("crawl_queue") or []),
    })

    def _worker() -> None:
        total_flywheel = {"sqlite_upserted": 0, "postgres_upserted": 0}
        total_enriched = 0
        avg_score_accum = 75.0
        try:
            queue_items = list(phase1_payload.get("crawl_queue") or [])
            profile = expand_keyword_profile(keyword)
            scope_info = resolve_country_scope(scope, country, city)
            searx_u = _resolve_active_searxng_url()

            if use_maps and not _ent.is_job_cancelled(job_id):
                map_sub_queries: List[str] = []
                city_clean = scope_info.get("city") or ""
                if city_clean:
                    map_sub_queries.append(f"{keyword} {city_clean} iletişim telefon")
                    if fold_text(city_clean) == "izmir":
                        map_sub_queries.extend([f"{keyword} Bornova İzmir", f"{keyword} Buca İzmir"])
                    elif fold_text(city_clean) == "istanbul":
                        map_sub_queries.extend([f"{keyword} Başakşehir İstanbul", f"{keyword} Tuzla İstanbul"])
                elif scope_info.get("is_tr"):
                    map_sub_queries.extend([f"{keyword} İstanbul", f"{keyword} Ankara", f"{keyword} İzmir"])
                else:
                    map_sub_queries.append(f"{keyword} {scope_info.get('country') or ''}".strip())

                _ent.emit_job_event(job_id, "progress", {"pct": 22, "message": "Harita Motorları (Yandex Harita + Bing Maps + OSM) akıllı bölgesel kazıma yürütüyor…"})
                map_leads_all: List[Dict[str, Any]] = []
                seen_u = {x["url"] for x in queue_items}
                for mq in map_sub_queries[:2]:
                    if _ent.is_job_cancelled(job_id):
                        break
                    mres = _query_smart_maps_sync(mq, scope_info["is_tr"], searx_u, include_browser_engines=True, limit=18, timeout=9.0)
                    m_lds, m_qs = _map_pois_to_leads(mres.get("merged_pois") or [], keyword, scope_info)
                    map_leads_all.extend(m_lds)
                    for qi in m_qs:
                        if qi["url"] not in seen_u:
                            seen_u.add(qi["url"])
                            queue_items.insert(0, qi)

                if map_leads_all:
                    merged_maps = _merge_leads(map_leads_all)
                    scored_maps = [_score_and_enrich_lead(ld, profile, verify_mx=verify_mx) for ld in merged_maps]
                    scored_maps = [r for r in scored_maps if (r["emails"] or r["phone_numbers"]) and _passes_compound_two_stage_gate(r, profile)]
                    if scored_maps:
                        fw_m = _ent.persist_flywheel_records(scored_maps, keyword, sqlite_path=effective_db)
                        total_flywheel["sqlite_upserted"] += int(fw_m.get("sqlite_upserted", 0))
                        total_flywheel["postgres_upserted"] += int(fw_m.get("postgres_upserted", 0))
                        total_enriched += len(scored_maps)
                        _ent.emit_job_event(job_id, "batch", {
                            "batch": 0,
                            "total_batches": 3,
                            "count": len(scored_maps),
                            "elapsed_ms": 0,
                            "flywheel": total_flywheel,
                            "dlq": _ent.get_dlq_summary(limit=5),
                            "records": scored_maps,
                        })

            if use_marketplaces and _mkt is not None and not _ent.is_job_cancelled(job_id):
                _ent.emit_job_event(job_id, "progress", {"pct": 25, "message": "Türkiye & Global Pazaryerleri (Trendyol · HB · N11 · Amazon · Alibaba · Made-in-China) taranıyor…"})
                mkt_res = _query_marketplaces_sync(
                    keyword,
                    scope_info,
                    searxng_url=searx_u,
                    regions=marketplace_regions,
                    platform_keys=marketplace_platforms,
                    include_live_storefront=True,
                    limit=36,
                    timeout=11.0,
                )
                if mkt_res.get("merchants"):
                    m_lds, m_qs = _marketplace_merchants_to_leads(
                        mkt_res["merchants"],
                        keyword,
                        scope_info,
                        effective_db=effective_db,
                        searxng_url=searx_u,
                        resolve_domains=bool(use_web),
                        include_bare_stores=True,
                    )
                    seen_u = {x["url"] for x in queue_items}
                    for qi in m_qs:
                        if qi["url"] not in seen_u:
                            seen_u.add(qi["url"])
                            queue_items.insert(0, qi)
                    if m_lds:
                        merged_mkts = _merge_leads(m_lds)
                        scored_mkts = [_score_and_enrich_lead(ld, profile, verify_mx=verify_mx) for ld in merged_mkts]
                        scored_mkts = [
                            r for r in scored_mkts
                            if (r["emails"] or r["phone_numbers"] or (r.get("corporate_ids") or {}).get("vkn") or (r.get("corporate_ids") or {}).get("mersis") or (r.get("corporate_ids") or {}).get("eu_vat"))
                            and _passes_compound_two_stage_gate(r, profile)
                        ]
                        if scored_mkts:
                            fw_mk = _ent.persist_flywheel_records(scored_mkts, keyword, sqlite_path=effective_db)
                            total_flywheel["sqlite_upserted"] += int(fw_mk.get("sqlite_upserted", 0))
                            total_flywheel["postgres_upserted"] += int(fw_mk.get("postgres_upserted", 0))
                            total_enriched += len(scored_mkts)
                            _ent.emit_job_event(job_id, "batch", {
                                "batch": 0,
                                "total_batches": 3,
                                "count": len(scored_mkts),
                                "elapsed_ms": 0,
                                "flywheel": total_flywheel,
                                "dlq": _ent.get_dlq_summary(limit=5),
                                "records": scored_mkts,
                            })

            if len(queue_items) < 24 and use_web and not _ent.is_job_cancelled(job_id):
                _ent.emit_job_event(job_id, "progress", {"pct": 28, "message": "Ek canlı web, PDF & CT-SSL hedefleri keşfediliyor…"})
                hits, _ = search_web_osint_dorks(profile, scope_info, max_results_per_dork=20, include_execs=True, include_pdfs=True, pages=2, timeout_sec=5.5)
                seen_u = {x["url"] for x in queue_items}
                for wh in hits:
                    if wh.get("kind") in ("web", "pdf") and wh.get("url") and wh["url"] not in seen_u:
                        seen_u.add(wh["url"])
                        queue_items.append({"url": wh["url"], "source": wh.get("source_channel") or "Meta-OSINT", "snippet": wh.get("snippet", "")})

            slice_targets = queue_items[:36]
            batch_size = 12
            total_batches = max(1, (len(slice_targets) + batch_size - 1) // batch_size) if slice_targets else 0
            for idx in range(total_batches):
                if _ent.is_job_cancelled(job_id):
                    break
                chunk = slice_targets[idx * batch_size : (idx + 1) * batch_size]
                pct = 35 + int(((idx + 0.5) / total_batches) * 58)
                _ent.emit_job_event(job_id, "progress", {
                    "pct": pct,
                    "batch": idx + 1,
                    "total_batches": total_batches,
                    "message": f"Parti {idx + 1}/{total_batches}: Crawl4AI SPA + GLiNER Transformer + Reacher + Catch-All ({len(chunk)} site)…",
                })
                b_res = enrich_target_batch(
                    keyword=keyword,
                    targets=chunk,
                    scope=scope,
                    country=country,
                    use_permutation_smtp=use_permutation_smtp,
                    verify_mx=verify_mx,
                    db_path=effective_db,
                )
                recs = b_res.get("records") or []
                total_enriched += len(recs)
                if recs:
                    avg_score_accum = sum(r.get("relevance_score", 70) for r in recs) / len(recs)
                fw = b_res.get("flywheel") or {}
                total_flywheel["sqlite_upserted"] += int(fw.get("sqlite_upserted", 0))
                total_flywheel["postgres_upserted"] += int(fw.get("postgres_upserted", 0))
                _ent.emit_job_event(job_id, "batch", {
                    "batch": idx + 1,
                    "total_batches": total_batches,
                    "count": len(recs),
                    "elapsed_ms": b_res.get("elapsed_ms", 0),
                    "flywheel": total_flywheel,
                    "dlq": b_res.get("dlq") or {},
                    "records": recs,
                })

            dag_res = _ent.dispatch_n8n_dag_event({
                "job_id": job_id,
                "keyword": keyword,
                "stage": "complete",
                "avg_score": round(avg_score_accum, 1),
                "records_count": total_enriched + len(phase1_payload.get("records") or []),
                "flywheel_upserted": total_flywheel["sqlite_upserted"] + total_flywheel["postgres_upserted"],
            })
            _ent.emit_job_event(job_id, "complete", {
                "job_id": job_id,
                "enriched_count": total_enriched,
                "flywheel": total_flywheel,
                "n8n_dag": dag_res,
                "dlq": _ent.get_dlq_summary(limit=5),
                "flywheel_stats": _ent.get_flywheel_stats(),
            })
        except Exception as exc:
            _ent.record_dlq_entry("SSE-JOB", "orchestrator", str(exc), payload={"job_id": job_id, "keyword": keyword}, sqlite_path=effective_db)
            _ent.emit_job_event(job_id, "error", {"job_id": job_id, "error": str(exc)[:200]})

    threading.Thread(target=_worker, name=f"tier0-sse-{job_id[:6]}", daemon=True).start()
    return job_id


def harvest_contacts_by_keyword(
    keyword: str,
    scope: str = "hybrid",
    country: str = "Türkiye",
    city: str = "",
    db_path: Optional[pathlib.Path | str] = None,
    max_sites: int = 20,
    use_local_db: bool = True,
    use_web: bool = True,
    use_github: bool = True,
    use_ct: bool = False,
    use_permutation_smtp: bool = True,
    verify_mx: bool = True,
    use_maps: bool = True,
    use_marketplaces: bool = True,
    marketplace_regions: Sequence[str] = ("tr", "global"),
    marketplace_platforms: Optional[Sequence[str]] = None,
    **_: Any,
) -> Dict[str, Any]:
    """Unified synchronous wrapper combining Phase 1 + 1 fast Phase 2 batch (<10s)."""
    t0 = time.perf_counter()
    p1 = harvest_phase1_instant(
        keyword=keyword, scope=scope, country=country, city=city,
        db_path=db_path, target_limit=400,
        use_local_db=use_local_db, use_web=use_web, use_github=use_github, use_ct=use_ct,
        use_maps=use_maps, use_marketplaces=use_marketplaces,
        marketplace_regions=marketplace_regions, marketplace_platforms=marketplace_platforms,
    )
    queue = p1.get("crawl_queue") or []
    records = list(p1.get("records") or [])
    sources_used = list(p1.get("sources_used") or [])
    if queue and max_sites > 0:
        b = enrich_target_batch(
            keyword=keyword, targets=queue[:max_sites], scope=scope, country=country,
            use_permutation_smtp=use_permutation_smtp, verify_mx=verify_mx,
        )
        if b.get("records"):
            profile = expand_keyword_profile(keyword)
            merged = _merge_leads([*b["records"], *records])
            records = [_score_and_enrich_lead(ld, profile, verify_mx=False) for ld in merged]
            records.sort(key=lambda r: (-r["relevance_score"], -(len(r["emails"]) + len(r["phones"]))))
            sources_used.append(f"L3+L6:Canlı Tarama ({b['count']})")

    profile = expand_keyword_profile(keyword)
    scope_info = resolve_country_scope(scope, country, city)
    res = _summarize_payload(
        keyword.strip(), scope_info, profile, records, sources_used,
        round((time.perf_counter() - t0) * 1000.0, 1),
        crawl_queue=queue[max_sites:],
        reacher_url=_resolve_active_reacher_url(),
        searxng_url=_resolve_active_searxng_url(),
        sidecar_url=ensure_aftership_sidecar_running() if use_permutation_smtp else "",
    )
    res["run_id"] = p1.get("run_id", 0)
    return res


def search_live_marketplaces_direct(
    query: str,
    scope: str = "hybrid",
    country: str = "Türkiye",
    city: str = "",
    regions: Sequence[str] = ("tr", "global"),
    platforms: Optional[Sequence[str]] = None,
    include_live_storefront: bool = True,
    crawl_sites: bool = True,
    limit: int = 36,
    db_path: Optional[pathlib.Path | str] = None,
) -> Dict[str, Any]:
    """Dedicated Turkish & Global Marketplace Merchant Discovery + Legal ID + Brand Website Intelligence."""
    t0 = time.perf_counter()
    q_clean = str(query or "").strip()[:160]
    if len(q_clean) < 2:
        raise ValueError("Pazaryeri araması için en az 2 karakterlik terim girin")

    reg_set = {str(r).lower() for r in (regions or ("tr", "global"))}
    eff_scope = "world" if ("global" in reg_set and "tr" not in reg_set and scope == "hybrid") else scope
    eff_country = "" if eff_scope == "world" else country
    scope_info = resolve_country_scope(eff_scope, eff_country, city)
    profile = expand_keyword_profile(q_clean)
    effective_db = pathlib.Path(db_path) if db_path else (ROOT / "data" / "leads.sqlite3")
    searx_url = _resolve_active_searxng_url()
    def_iso = "US" if ("global" in reg_set and "tr" not in reg_set) else (scope_info["iso"] if scope_info["iso"] != "WORLD" else "TR")

    mkt_data = _query_marketplaces_sync(
        q_clean,
        scope_info,
        searxng_url=searx_url,
        regions=regions,
        platform_keys=platforms,
        include_live_storefront=include_live_storefront,
        limit=limit,
        timeout=11.5,
    )
    mkt_leads, mkt_q_items = _marketplace_merchants_to_leads(
        mkt_data.get("merchants") or [],
        q_clean,
        scope_info,
        effective_db=effective_db,
        searxng_url=searx_url,
        resolve_domains=True,
        include_bare_stores=True,
    )
    sources_used = list(mkt_data.get("platforms_used") or [])
    if mkt_data.get("direct_stores_parsed"):
        sources_used.append(f"L3:Canlı-Mağaza ({mkt_data['direct_stores_parsed']})")

    micro_leads: List[Dict[str, Any]] = []
    if crawl_sites and mkt_q_items:
        try:
            micro_leads = asyncio.run(_phase1_micro_crawl_async(mkt_q_items[:18], profile, def_iso, max_targets=18, total_timeout=9.2))
        except RuntimeError:
            loop = asyncio.new_event_loop()
            try:
                micro_leads = loop.run_until_complete(_phase1_micro_crawl_async(mkt_q_items[:18], profile, def_iso, max_targets=18, total_timeout=9.2))
            finally:
                loop.close()
        except Exception:
            logging.getLogger(__name__).debug("marketplace brand micro-crawl skip", exc_info=True)
        if micro_leads:
            sources_used.append(f"L2:Resmi-Marka-Tarama ({len(micro_leads)})")

    merged = _merge_leads([*mkt_leads, *micro_leads])
    scored = [_score_and_enrich_lead(ld, profile, verify_mx=False) for ld in merged]
    pharma_intent = _pharma.classify_pharma_health_intent(q_clean) if _pharma is not None else {"is_active": False, "allow_pest_control": False}
    if pharma_intent.get("is_active") and not pharma_intent.get("allow_pest_control") and _pharma is not None:
        scored = [
            r for r in scored
            if not _pharma.is_pest_or_agro_noise(
                str(r.get("company_name") or ""),
                str(r.get("category") or ""),
                str(r.get("snippet") or ""),
                str(r.get("domain") or ""),
            )
        ]
    _rel_terms = [t for t in (profile.get("synonyms_folded") or []) if len(t) >= 3]
    scored = [
        r for r in scored
        if (r["emails"] or r["phone_numbers"] or r["decision_makers"])
        or (
            r.get("storefront_url")
            and any(rt in fold_text(f"{r.get('company_name', '')} {r.get('snippet', '')} {r.get('category', '')}") for rt in _rel_terms)
        )
    ]
    if len(scored) < limit:
        try:
            local_fallback = search_local_sqlite_by_keyword(effective_db, profile, scope_info, limit=max(100, limit))
            if local_fallback and pharma_intent.get("is_active") and not pharma_intent.get("allow_pest_control") and _pharma is not None:
                local_fallback = [
                    ld for ld in local_fallback
                    if not _pharma.is_pest_or_agro_noise(
                        str(ld.get("company_name") or ""),
                        str(ld.get("category") or ""),
                        str(ld.get("snippet") or ""),
                        str(ld.get("domain") or ""),
                    )
                ]
            if local_fallback:
                if eff_scope == "world":
                    non_tr = [ld for ld in local_fallback if str(ld.get("country") or "").strip().lower() not in ("türkiye", "turkey", "tr")]
                    if non_tr:
                        local_fallback = non_tr
                local_scored = [
                    r for r in (_score_and_enrich_lead(ld, profile, verify_mx=False) for ld in local_fallback[:limit])
                    if r["emails"] or r["phone_numbers"] or r["decision_makers"]
                ]
                if local_scored:
                    seen_n = {str(x.get("company_name") or "").lower() for x in scored}
                    added_loc = 0
                    for lr in local_scored:
                        if str(lr.get("company_name") or "").lower() not in seen_n:
                            scored.append(lr)
                            seen_n.add(str(lr.get("company_name") or "").lower())
                            added_loc += 1
                            if len(scored) >= limit:
                                break
                    if added_loc:
                        sources_used.append(f"L1:Yerel-Havuz ({added_loc})")
        except Exception:
            logging.getLogger(__name__).debug("marketplace local fallback skip", exc_info=True)
    scored.sort(
        key=lambda r: (
            -int(bool(r.get("storefront_url") or r.get("marketplace_platforms"))),
            -(len(r["emails"]) + len(r["phone_numbers"])),
            -int(bool((r.get("corporate_ids") or {}).get("vkn") or (r.get("corporate_ids") or {}).get("eu_vat"))),
            -r["relevance_score"],
            r["company_name"],
        )
    )
    scored = scored[:limit]

    if _ent is not None and scored:
        persistable = [
            r for r in scored
            if (r["emails"] or r["phone_numbers"])
            and "1.73M" not in str(r.get("source_channel") or "")
        ]
        if persistable:
            try:
                _ent.persist_flywheel_records(persistable, q_clean, sqlite_path=effective_db)
            except Exception:
                logging.getLogger(__name__).debug("marketplace flywheel skip", exc_info=True)

    return _summarize_payload(
        q_clean,
        scope_info,
        profile,
        scored,
        sources_used,
        round((time.perf_counter() - t0) * 1000.0, 1),
        crawl_queue=mkt_q_items,
        reacher_url=_resolve_active_reacher_url(),
        searxng_url=searx_url,
        sidecar_url=ensure_aftership_sidecar_running(),
    )


def search_live_maps_direct(
    query: str,
    country: str = "Türkiye",
    city: str = "",
    include_browser_engines: bool = True,
    crawl_sites: bool = True,
    limit: int = 30,
) -> Dict[str, Any]:
    """Dedicated 5-Engine Live Maps Search (Yandex Harita + Bing Maps + OSM Nominatim/Photon + SearXNG-Map)
    compatible with both Tab 1 (Firma Arama + MapLibre pins) and Tab 7/8 (Harita Avcısı)."""
    t0 = time.perf_counter()
    q_clean = str(query or "").strip()[:160]
    if len(q_clean) < 2:
        raise ValueError("Canlı harita araması için en az 2 karakterlik terim girin")

    country_clean = str(country or "Türkiye").strip() or "Türkiye"
    city_clean = "" if city in ("__all__", "__all_country__", "Tüm Şehirler") else str(city or "").strip()[:100]
    scope_val = "tr" if fold_text(country_clean) in ("turkiye", "turkey") else "country"
    scope_info = resolve_country_scope(scope_val, country_clean, city_clean)
    profile = expand_keyword_profile(q_clean)
    def_iso = scope_info["iso"] if scope_info["iso"] != "WORLD" else "TR"

    map_query = f"{q_clean} {city_clean}".strip()
    maps_data = _query_smart_maps_sync(
        map_query,
        is_tr=scope_info["is_tr"],
        searxng_url=_resolve_active_searxng_url(),
        include_browser_engines=include_browser_engines,
        limit=limit,
        timeout=11.0,
    )
    map_leads, map_q_items = _map_pois_to_leads(maps_data.get("merged_pois") or [], q_clean, scope_info)
    sources_used = list(maps_data.get("engines_used") or [])

    micro_leads: List[Dict[str, Any]] = []
    if crawl_sites and map_q_items:
        try:
            micro_leads = asyncio.run(_phase1_micro_crawl_async(map_q_items[:6], profile, def_iso))
        except RuntimeError:
            loop = asyncio.new_event_loop()
            try:
                micro_leads = loop.run_until_complete(_phase1_micro_crawl_async(map_q_items[:6], profile, def_iso))
            finally:
                loop.close()
        except Exception:
            logging.getLogger(__name__).debug("live maps micro-crawl skip", exc_info=True)
        if micro_leads:
            city_disp = _tr_title(city_clean) if city_clean else ""
            city_f = fold_text(city_clean)
            for ml in micro_leads:
                if city_disp and not ml.get("city") and city_f and city_f in fold_text(f"{ml.get('company_name', '')} {ml.get('text_blob', '')}"):
                    ml["city"] = city_disp
            sources_used.append(f"L1:Canlı-Mikro-Tarama ({len(micro_leads)})")

    merged = _merge_leads([*micro_leads, *map_leads])
    scored = [_score_and_enrich_lead(ld, profile, verify_mx=False) for ld in merged]
    scored = [
        r for r in scored
        if r["emails"] or r["phone_numbers"] or r["decision_makers"]
        or (r.get("storefront_url") and ((r.get("corporate_ids") or {}).get("vkn") or (r.get("corporate_ids") or {}).get("mersis") or (r.get("corporate_ids") or {}).get("eu_vat")))
    ]
    city_sort_f = fold_text(city_clean)
    scored.sort(
        key=lambda r: (
            0 if "Birebir Marka Eşleşmesi" in (r.get("match_reasons") or []) else 1,
            0 if (city_sort_f and city_sort_f in fold_text(f"{r.get('city', '')} {r.get('address', '')} {r.get('company_name', '')}")) else 1,
            -r["relevance_score"],
            -(len(r["emails"]) + len(r["phones"])),
        )
    )
    scored = scored[:limit]

    try:
        import catalog as _cat_mod
    except Exception:
        _cat_mod = None  # type: ignore[assignment]

    tab1_rows: List[Dict[str, Any]] = []
    w_web = w_em = w_ph = w_both = w_wa = w_efat = 0
    for idx, r in enumerate(scored, start=1):
        cids = r.get("corporate_ids") or {}
        lat_v: Any = None
        lon_v: Any = None
        if isinstance(cids.get("gps"), str) and "," in cids["gps"]:
            parts = cids["gps"].split(",", 1)
            try:
                lat_v, lon_v = float(parts[0]), float(parts[1])
            except ValueError:
                lat_v = lon_v = None
        ems = list(r.get("emails") or [])
        phs = list(r.get("phone_numbers") or [])
        wa_urls = list(r.get("whatsapp_urls") or [])
        wa_url = wa_urls[0] if wa_urls else ""
        wa_num = next((p for p in phs if f"https://wa.me/{p.lstrip('+')}" == wa_url), phs[0] if (wa_url and phs) else "")
        nace_code = ""
        nace_title = ""
        is_efat = False
        if _cat_mod is not None:
            nace_code, nace_title = _cat_mod.resolve_nace(r.get("category") or "", r.get("company_name") or "")
            is_efat = _cat_mod.is_efatura_company(r.get("company_name") or "", ems)
        if r.get("website"):
            w_web += 1
        if ems:
            w_em += 1
        if phs:
            w_ph += 1
        if ems and phs:
            w_both += 1
        if wa_url:
            w_wa += 1
        if is_efat:
            w_efat += 1
        tab1_rows.append({
            "id": f"map-{idx}-{r.get('domain') or idx}",
            "name": r.get("company_name") or q_clean,
            "category": r.get("category") or q_clean,
            "city": r.get("city") or city_clean or country_clean,
            "district": r.get("district") or "",
            "website": r.get("website") or "",
            "emails": ems,
            "phones": phs,
            "address": r.get("address") or r.get("snippet") or "",
            "lat": lat_v,
            "lon": lon_v,
            "confidence": round(min(1.0, (r.get("relevance_score") or 75) / 100.0), 2),
            "source": " + ".join(r.get("waterfall_stages") or [r.get("source_channel") or "Canlı Harita"]),
            "nace_code": nace_code,
            "nace_title": nace_title,
            "efatura": is_efat,
            "whatsapp": wa_url,
            "whatsapp_num": wa_num,
            "tech": "",
            "decision_makers": r.get("decision_makers") or [],
            "waterfall_stages": r.get("waterfall_stages") or [],
        })

    if _ent is not None and scored:
        try:
            _ent.persist_flywheel_records(scored, q_clean, sqlite_path=ROOT / "data" / "leads.sqlite3")
        except Exception:
            logging.getLogger(__name__).debug("live maps flywheel skip", exc_info=True)

    return {
        "query": q_clean,
        "country": scope_info["country"],
        "city": city_clean,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "sources_used": sources_used,
        "engines_used": maps_data.get("engines_used") or [],
        "total": len(tab1_rows),
        "websites": w_web,
        "with_email": w_em,
        "with_phone": w_ph,
        "with_both": w_both,
        "with_whatsapp": w_wa,
        "with_efatura": w_efat,
        "with_tech": w_em,
        "districts": [],
        "rows": tab1_rows,
        "records": scored,
    }


def export_harvest_xlsx(records: List[Dict[str, Any]], keyword: str, dest_path: pathlib.Path | str) -> pathlib.Path:
    dest = pathlib.Path(dest_path)
    if _xlsxwriter is None:
        raise RuntimeError("XlsxWriter yüklü değil")
    wb = _xlsxwriter.Workbook(str(dest), {"strings_to_urls": False})
    ws = wb.add_worksheet("Tier0 İletişim İstihbaratı")
    hdr_fmt = wb.add_format({"bold": True, "bg_color": "#7C3532", "font_color": "#FFFFFF", "border": 1})
    txt_fmt = wb.add_format({"valign": "top", "border": 1})

    headers = [
        "Firma / Kurum", "Anahtar Kelime", "Skor", "Karar Verici Kişiler & Ünvan",
        "Ülke", "Şehir", "Telefonlar (E.164)", "WhatsApp Linkleri",
        "E-postalar", "Departman / SMTP Durumu", "MX Altyapısı",
        "VKN / MERSİS / KEP", "Web Sitesi", "Şelale Katmanları", "Pazaryeri / Mağaza",
    ]
    for col, h in enumerate(headers):
        ws.write(0, col, h, hdr_fmt)

    for idx, r in enumerate(records, start=1):
        ed_list = r.get("email_details") or []
        roles = ", ".join(dict.fromkeys(str(ed.get("role", "")) for ed in ed_list if ed.get("role")))
        provs = ", ".join(dict.fromkeys(str(ed.get("provider", "")) for ed in ed_list if ed.get("provider")))
        dms = "; ".join(f"{d.get('name', '')} ({d.get('title', '')})" for d in (r.get("decision_makers") or []))
        cids = r.get("corporate_ids") or {}
        cid_str = " | ".join(f"{k.upper()}:{v}" for k, v in cids.items() if v and k != "kep")
        clean_ems = [ce for em in (r.get("emails") or []) if (ce := clean_email(em))]
        stages = " -> ".join(r.get("waterfall_stages") or [r.get("source_channel", "")])
        mkt_label = " | ".join(x for x in (r.get("marketplace_platform"), r.get("storefront_url")) if x)
        vals = [
            csv_safe(r.get("company_name", "")), csv_safe(r.get("matched_keyword", keyword)),
            r.get("relevance_score", 0), csv_safe(dms), csv_safe(r.get("country", "")),
            csv_safe(r.get("city", "")), csv_safe("; ".join(r.get("phone_numbers") or [])),
            csv_safe("; ".join(r.get("whatsapp_urls") or [])), csv_safe("; ".join(clean_ems)),
            csv_safe(roles), csv_safe(provs), csv_safe(cid_str), csv_safe(r.get("website", "")),
            csv_safe(stages), csv_safe(mkt_label),
        ]
        for col, val in enumerate(vals):
            ws.write(idx, col, val, txt_fmt)

    for col, w in enumerate([28, 16, 8, 34, 14, 14, 26, 26, 36, 24, 18, 24, 28, 28, 30]):
        ws.set_column(col, col, w)
    ws.freeze_panes(1, 0)
    wb.close()
    return dest


def export_harvest_csv_bytes(records: List[Dict[str, Any]], keyword: str) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Firma / Kurum", "Anahtar Kelime", "Skor", "Karar Verici Kişiler", "Ülke", "Şehir", "Telefonlar", "WhatsApp", "E-postalar", "VKN / KEP", "Web Sitesi", "Şelale Katmanları", "Pazaryeri / Mağaza"])
    for r in records:
        dms = "; ".join(f"{d.get('name', '')} ({d.get('title', '')})" for d in (r.get("decision_makers") or []))
        cids = r.get("corporate_ids") or {}
        cid_str = " | ".join(f"{k.upper()}:{v}" for k, v in cids.items() if v and k != "kep")
        clean_ems = [ce for em in (r.get("emails") or []) if (ce := clean_email(em))]
        mkt_label = " | ".join(x for x in (r.get("marketplace_platform"), r.get("storefront_url")) if x)
        writer.writerow([
            csv_safe(r.get("company_name", "")), csv_safe(r.get("matched_keyword", keyword)),
            r.get("relevance_score", 0), csv_safe(dms), csv_safe(r.get("country", "")),
            csv_safe(r.get("city", "")), csv_safe("; ".join(r.get("phone_numbers") or [])),
            csv_safe("; ".join(r.get("whatsapp_urls") or [])), csv_safe("; ".join(clean_ems)),
            csv_safe(cid_str), csv_safe(r.get("website", "")), csv_safe(" -> ".join(r.get("waterfall_stages") or [r.get("source_channel", "")])),
            csv_safe(mkt_label),
        ])
    return buf.getvalue().encode("utf-8")
