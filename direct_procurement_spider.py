"""Tier-0 81-Province Deep Spider for 'Direkt Alım & Doğrudan Temin' (Kamu + Yarı-Kamu + Özel Sektör & Holdingler).

High-precision multi-engine spider combining:
  1. curl_cffi (C-bound Chrome 124 TLS/JA3/HTTP2 transport)
  2. selectolax.lexbor (C Lexbor HTML5 DOM engine — 30x faster than BeautifulSoup)
  3. trafilatura (Boilerplate-free announcement & table text extractor)
  4. PyMuPDF / pymupdf (C++ MuPDF in-memory PDF 'Doğrudan Temin Teklif Mektubu' & '26DT' spec parser)
  5. Local SearXNG Meta-Dork Spider (18 precision dorks across .meb.gov.tr, .saglik.gov.tr, .bel.tr, .edu.tr, .gov.tr, .org.tr, .k12.tr, .com.tr)
  6. 3-Tier 81-Province Direct Purchasing Web:
     - Resmi Kamu (4734 Md. 22/d Doğrudan Temin — İl Sağlık, Şehir Hastaneleri, Belediyeler, Üniversiteler, MEB)
     - Yarı-Kamu / Özerk (OSB Müdürlükleri, Ticaret/Sanayi Odaları, Teknopark A.Ş.'ler, Belediye İştirak A.Ş.'ler, Vakıf Üniv., Kalkınma Ajansları)
     - Özel İşletmeler, Fabrikalar & Holdingler (Koç/Sabancı-Pratis/Zorlu/Eczacıbaşı/Borusan/Anadolu/Sanko/Arkas/Yaşar, Savunma Kampüsleri, Özel Hastane & Otel Zincirleri + 81 İl BIST/Sanayi Satın Alma Masaları)
  7. Strict Freshness & Zero-Expired Gate: Rejects all past-deadline (< today), concluded ('Sonuçlanan', 'İhale Sonucu'), cancelled, or old-month notices.

Zero n8n, zero CAPTCHA bypass, zero paid API, zero silent except-pass blocks.
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import hashlib
import html as html_mod
import io
import json
import logging
import os
import re
import sqlite3
import ssl
import threading
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import urlencode, urljoin, urlsplit

import catalog
from engine import (
    decode_cfemail,
    is_procurement_email,
    is_usable_commercial_email,
    phone_normalize,
    prioritize_procurement_emails,
)

LOGGER = logging.getLogger(__name__)

try:
    from curl_cffi import requests as _curl_requests
except ImportError:  # pragma: no cover
    _curl_requests = None  # type: ignore[assignment]

try:
    from selectolax.lexbor import LexborHTMLParser as _LexborParser
except ImportError:  # pragma: no cover
    _LexborParser = None  # type: ignore[assignment]

try:
    import trafilatura as _trafilatura
except ImportError:  # pragma: no cover
    _trafilatura = None  # type: ignore[assignment]

try:
    import pymupdf as _pymupdf
except ImportError:  # pragma: no cover
    try:
        import fitz as _pymupdf  # type: ignore[no-redef]
    except ImportError:
        _pymupdf = None  # type: ignore[assignment]

if _pymupdf is not None and hasattr(_pymupdf, "TOOLS"):
    try:
        _pymupdf.TOOLS.mupdf_display_errors(False)
    except Exception as _mupdf_exc:  # pragma: no cover
        LOGGER.debug("MuPDF error display toggle skipped: %s", _mupdf_exc)

_TR_FOLD_MAP = str.maketrans({
    "Ç": "c", "Ğ": "g", "İ": "i", "I": "i", "Ö": "o", "Ş": "s", "Ü": "u",
    "ç": "c", "ğ": "g", "ı": "i", "i": "i", "ö": "o", "ş": "s", "ü": "u",
})

ALL_81_PROVINCES: Tuple[Tuple[str, str], ...] = (
    ("adana", "Adana"), ("adiyaman", "Adıyaman"), ("afyonkarahisar", "Afyonkarahisar"),
    ("agri", "Ağrı"), ("amasya", "Amasya"), ("ankara", "Ankara"), ("antalya", "Antalya"),
    ("artvin", "Artvin"), ("aydin", "Aydın"), ("balikesir", "Balıkesir"),
    ("bilecik", "Bilecik"), ("bingol", "Bingöl"), ("bitlis", "Bitlis"), ("bolu", "Bolu"),
    ("burdur", "Burdur"), ("bursa", "Bursa"), ("canakkale", "Çanakkale"),
    ("cankiri", "Çankırı"), ("corum", "Çorum"), ("denizli", "Denizli"),
    ("diyarbakir", "Diyarbakır"), ("edirne", "Edirne"), ("elazig", "Elazığ"),
    ("erzincan", "Erzincan"), ("erzurum", "Erzurum"), ("eskisehir", "Eskişehir"),
    ("gaziantep", "Gaziantep"), ("giresun", "Giresun"), ("gumushane", "Gümüşhane"),
    ("hakkari", "Hakkari"), ("hatay", "Hatay"), ("isparta", "Isparta"),
    ("mersin", "Mersin"), ("istanbul", "İstanbul"), ("izmir", "İzmir"),
    ("kars", "Kars"), ("kastamonu", "Kastamonu"), ("kayseri", "Kayseri"),
    ("kirklareli", "Kırklareli"), ("kirsehir", "Kırşehir"), ("kocaeli", "Kocaeli"),
    ("konya", "Konya"), ("kutahya", "Kütahya"), ("malatya", "Malatya"),
    ("manisa", "Manisa"), ("kahramanmaras", "Kahramanmaraş"), ("mardin", "Mardin"),
    ("mugla", "Muğla"), ("mus", "Muş"), ("nevsehir", "Nevşehir"), ("nigde", "Niğde"),
    ("ordu", "Ordu"), ("rize", "Rize"), ("sakarya", "Sakarya"), ("samsun", "Samsun"),
    ("siirt", "Siirt"), ("sinop", "Sinop"), ("sivas", "Sivas"), ("tekirdag", "Tekirdağ"),
    ("tokat", "Tokat"), ("trabzon", "Trabzon"), ("tunceli", "Tunceli"),
    ("sanliurfa", "Şanlıurfa"), ("usak", "Uşak"), ("van", "Van"), ("yozgat", "Yozgat"),
    ("zonguldak", "Zonguldak"), ("aksaray", "Aksaray"), ("bayburt", "Bayburt"),
    ("karaman", "Karaman"), ("kirikkale", "Kırıkkale"), ("batman", "Batman"),
    ("sirnak", "Şırnak"), ("bartin", "Bartın"), ("ardahan", "Ardahan"),
    ("igdir", "Iğdır"), ("yalova", "Yalova"), ("karabuk", "Karabük"),
    ("kilis", "Kilis"), ("osmaniye", "Osmaniye"), ("duzce", "Düzce"),
)

_SLUG_TO_PROVINCE: Dict[str, str] = dict(ALL_81_PROVINCES)
_SLUG_TO_PROVINCE.update({
    "afyon": "Afyonkarahisar",
    "maras": "Kahramanmaraş",
    "urfa": "Şanlıurfa",
    "antep": "Gaziantep",
    "icel": "Mersin",
    "izmit": "Kocaeli",
    "adapazari": "Sakarya",
})

_DISTRICT_HOST_TO_PROVINCE: Dict[str, str] = {
    "cinar": "Diyarbakır", "bismil": "Diyarbakır", "hani": "Diyarbakır", "egil": "Diyarbakır",
    "cermik": "Diyarbakır", "sur": "Diyarbakır", "baglar": "Diyarbakır", "kayapinar": "Diyarbakır",
    "ergani": "Diyarbakır", "silvan": "Diyarbakır", "cankaya": "Ankara", "yenimahalle": "Ankara",
    "kecioren": "Ankara", "mamak": "Ankara", "etimesgut": "Ankara", "sincan": "Ankara",
    "altindag": "Ankara", "golbasi": "Ankara", "polatli": "Ankara", "kadikoy": "İstanbul",
    "besiktas": "İstanbul", "sisli": "İstanbul", "uskudar": "İstanbul", "umraniye": "İstanbul",
    "pendik": "İstanbul", "kartal": "İstanbul", "maltepe": "İstanbul", "atasehir": "İstanbul",
    "basaksehir": "İstanbul", "bagcilar": "İstanbul", "kucukcekmece": "İstanbul",
    "buyukcekmece": "İstanbul", "beylikduzu": "İstanbul", "esenyurt": "İstanbul",
    "sariyer": "İstanbul", "fatih": "İstanbul", "beyoglu": "İstanbul", "bakirkoy": "İstanbul",
    "cekmekoy": "İstanbul", "sancaktepe": "İstanbul", "tuzla": "İstanbul", "zeytinburnu": "İstanbul",
    "eyupsultan": "İstanbul", "gaziosmanpasa": "İstanbul", "avcilar": "İstanbul",
    "bornova": "İzmir", "karsiyaka": "İzmir", "konak": "İzmir", "buca": "İzmir",
    "bayrakli": "İzmir", "cigli": "İzmir", "gaziemir": "İzmir", "torbali": "İzmir",
    "menemen": "İzmir", "aliaga": "İzmir", "odemis": "İzmir",
    "nilufer": "Bursa", "osmangazi": "Bursa", "yildirim": "Bursa", "inegol": "Bursa",
    "gemlik": "Bursa", "mudanya": "Bursa", "muratpasa": "Antalya", "kepez": "Antalya",
    "konyaalti": "Antalya", "alanya": "Antalya", "manavgat": "Antalya",
    "selcuklu": "Konya", "meram": "Konya", "karatay": "Konya", "eregli": "Konya",
    "seyhan": "Adana", "cukurova": "Adana", "yuregir": "Adana", "saricam": "Adana",
    "sahinbey": "Gaziantep", "sehitkamil": "Gaziantep", "nizip": "Gaziantep",
    "melikgazi": "Kayseri", "kocasinan": "Kayseri", "talas": "Kayseri",
    "gebze": "Kocaeli", "darica": "Kocaeli", "korfez": "Kocaeli",
    "kartepe": "Kocaeli", "basiskele": "Kocaeli", "cayirova": "Kocaeli",
    "akdeniz": "Mersin", "yenisehir": "Mersin", "toroslar": "Mersin", "mezitli": "Mersin", "tarsus": "Mersin",
    "odunpazari": "Eskişehir", "tepebasi": "Eskişehir",
    "ilkadim": "Samsun", "atakum": "Samsun", "canik": "Samsun", "bafra": "Samsun",
    "ortahisar": "Trabzon", "akcaabat": "Trabzon",
    "pamukkale": "Denizli", "merkezefendi": "Denizli",
    "serdivan": "Sakarya", "erenler": "Sakarya",
    "haliliye": "Şanlıurfa", "eyyubiye": "Şanlıurfa", "karakopru": "Şanlıurfa", "siverek": "Şanlıurfa",
    "antakya": "Hatay", "iskenderun": "Hatay", "defne": "Hatay",
    "yunusemre": "Manisa", "sehzadeler": "Manisa", "akhisar": "Manisa", "turgutlu": "Manisa",
    "karesi": "Balıkesir", "altieylul": "Balıkesir", "bandirma": "Balıkesir", "edremit": "Balıkesir",
    "corlu": "Tekirdağ", "cerkezkoy": "Tekirdağ", "suleymanpasa": "Tekirdağ",
    "bodrum": "Muğla", "fethiye": "Muğla", "marmaris": "Muğla", "mentese": "Muğla", "milas": "Muğla",
    "efeler": "Aydın", "nazilli": "Aydın", "kusadasi": "Aydın", "soke": "Aydın",
    "battalgazi": "Malatya", "yesilyurt": "Malatya",
    "onikisubat": "Kahramanmaraş", "dulkadiroglu": "Kahramanmaraş",
    "yakutiye": "Erzurum", "palandoken": "Erzurum", "aziziye": "Erzurum",
    "ipekyolu": "Van", "tusba": "Van", "ipsala": "Edirne", "kesan": "Edirne",
    "fatsa": "Ordu", "unye": "Ordu", "altinordu": "Ordu",
    "caycuma": "Zonguldak", "kdzeregli": "Zonguldak", "yuksekova": "Hakkari",
}

_TR_MONTH_MAP: Dict[str, int] = {
    "ocak": 1, "oca": 1,
    "subat": 2, "sub": 2,
    "mart": 3, "mar": 3,
    "nisan": 4, "nis": 4,
    "mayis": 5, "may": 5,
    "haziran": 6, "haz": 6,
    "temmuz": 7, "tem": 7,
    "agustos": 8, "agu": 8,
    "eylul": 9, "eyl": 9,
    "ekim": 10, "eki": 10,
    "kasim": 11, "kas": 11,
    "aralik": 12, "ara": 12,
}


def _fold(text: Any) -> str:
    raw = str(text or "").translate(_TR_FOLD_MAP).lower()
    norm = unicodedata.normalize("NFKD", raw)
    asc = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", asc).strip()


def _clean_text(raw: Any) -> str:
    if not raw:
        return ""
    s = html_mod.unescape(str(raw))
    s = re.sub(r"<(script|style)[^>]*>[\s\S]*?</\1>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_any_tr_date_iso(raw_text: Any) -> str:
    """Extracts YYYY-MM-DD from Turkish date formats including '28.12.2026', '2027-01-15',
    '30 Aralık 2026', compact tokens like '14May 2026', AND glued HTML cell dates like 'İŞİ08.12.2026Teklif'.
    """
    s = str(raw_text or "").strip()
    if not s:
        return ""
    # 1) DD.MM.YYYY or DD/MM/YYYY (including glued boundaries)
    for m in re.finditer(r"(?<!\d)(\d{1,2})[./](\d{1,2})[./](20\d{2})(?!\d)", s):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError as exc:
            LOGGER.debug("Invalid DD.MM.YYYY token %s: %s", m.group(0), exc)
    # 2) YYYY-MM-DD
    for m_iso in re.finditer(r"(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)", s):
        y, mo, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError as exc:
            LOGGER.debug("Invalid ISO date token %s: %s", m_iso.group(0), exc)
    # 3) Turkish month name (spaced or compact: '30 Aralık 2026' / '14May 2026' / '7Nis 2026')
    f = _fold(s)
    for m_tr in re.finditer(r"(?<!\d)(\d{1,2})\s*([a-z]{3,8})\s+(20\d{2})(?!\d)", f):
        d = int(m_tr.group(1))
        mo = _TR_MONTH_MAP.get(m_tr.group(2), 0)
        y = int(m_tr.group(3))
        if mo:
            try:
                return dt.date(y, mo, d).isoformat()
            except ValueError as exc:
                LOGGER.debug("Invalid TR month date token %s: %s", m_tr.group(0), exc)
    return ""


def is_expired_or_concluded(
    *,
    tender_date_iso: str = "",
    tender_date_raw: str = "",
    title: str = "",
    body_text: str = "",
    url: str = "",
    today: Optional[dt.date] = None,
) -> bool:
    """STRICT ZERO-EXPIRED GATE:
    Returns True if a tender/RFQ/Doğrudan Temin deadline has passed (< today),
    is concluded/cancelled ('İhale Sonucu', 'Sonuçlanan', 'İptal', 'Süresi Doldu'),
    or comes from an archival/old-month upload folder.
    """
    ref_today = today or dt.date.today()

    # 1. Explicit parsed date check (< today => EXPIRED!)
    iso_cand = tender_date_iso or parse_any_tr_date_iso(tender_date_raw) or parse_any_tr_date_iso(title)
    if iso_cand:
        try:
            parsed_d = dt.date.fromisoformat(iso_cand[:10])
            if parsed_d < ref_today:
                return True
        except ValueError as exc:
            LOGGER.debug("Date ISO check warning for %s: %s", iso_cand, exc)

    # 2. Concluded / Cancelled / Closed announcement markers
    f_head = _fold(f"{title} {body_text[:260]}")
    if any(
        closed_kw in f_head
        for closed_kw in (
            "ihale sonucu", "sonuclanan dogrudan temin", "sonuc ilani",
            "ihale iptal", "iptal ilani", "iptal edilmistir", "suresi doldu",
            "teklif suresi sona", "tamamlanan ihale", "sonuclandi",
        )
    ):
        return True

    # 3. URL archival year or stale month folder check (e.g., /2025/, /2026_07/, /2026/08/, 25DT...)
    url_low = str(url or "").lower()
    for m_ym in re.finditer(r"/(20\d{2})[_/\-](0[1-9]|1[0-2])(?:[_/\-]|$)", url_low):
        y_u, m_u = int(m_ym.group(1)), int(m_ym.group(2))
        # Last day of that upload month: if > 26 days older than ref_today and no future iso_cand, reject!
        month_end = dt.date(y_u, m_u, 28)
        if (ref_today - month_end).days > 26 and not iso_cand:
            return True

    for m_yr in re.finditer(r"/(20(?:1\d|2[0-9]))/", url_low):
        y_only = int(m_yr.group(1))
        if y_only < ref_today.year and not iso_cand:
            return True

    if re.search(r"\b2[0-5]dt\d{5,9}\b", f_head):
        return True
    for m_arch in re.finditer(r"(?:^|[/_\-])(20(?:1\d|2[0-5]))(?:[/_\-]\d{2,4})", url_low):
        if int(m_arch.group(1)) < ref_today.year and not iso_cand:
            return True

    # 4. Month-Year text without day (e.g. 'Haziran 2026', 'Mayıs 2026') older than current month
    if not iso_cand:
        for m_my in re.finditer(r"\b([a-z]{4,8})\s+(20\d{2})\b", _fold(title)):
            mo = _TR_MONTH_MAP.get(m_my.group(1), 0)
            yr = int(m_my.group(2))
            if mo and (yr < ref_today.year or (yr == ref_today.year and mo < ref_today.month)):
                return True

    return False


# ---------------------------------------------------------------------------
# Ownership / Sector Tier Classifier: Resmi Kamu vs Yarı-Kamu vs Özel & Holding
# ---------------------------------------------------------------------------
_VAKIF_UNIVERSITY_MARKERS: Tuple[str, ...] = (
    "gedik universitesi", "ted universitesi", "tedu.edu.tr", "koc universitesi", "ku.edu.tr",
    "sabanci universitesi", "sabanciuniv", "bilkent universitesi", "bilkent.edu.tr",
    "baskent universitesi", "baskent.edu.tr", "medipol universitesi", "medipol.edu.tr",
    "acibadem universitesi", "acibadem.edu.tr", "bahcesehir universitesi", "bau.edu.tr",
    "yeditepe universitesi", "yeditepe.edu.tr", "ozyegin universitesi", "ozyegin.edu.tr",
    "bilgi universitesi", "bilgi.edu.tr", "kadir has universitesi", "khas.edu.tr",
    "okan universitesi", "okan.edu.tr", "istinye universitesi", "istinye.edu.tr",
    "biruni universitesi", "biruni.edu.tr", "uskudar universitesi", "uskudar.edu.tr",
    "beykent universitesi", "beykent.edu.tr", "arel universitesi", "arel.edu.tr",
    "gelisim universitesi", "gelisim.edu.tr", "nisantasi universitesi", "nisantasi.edu.tr",
    "karatay universitesi", "karatay.edu.tr", "atilim universitesi", "atilim.edu.tr",
    "cankaya universitesi", "cankaya.edu.tr", "tobb ekonomi", "etu.edu.tr",
    "izmir ekonomi universitesi", "ieu.edu.tr", "yasar universitesi", "yasar.edu.tr",
    "hasan kalyoncu", "hku.edu.tr", "bezmialem", "maltepe universitesi", "maltepe.edu.tr",
    "kultur universitesi", "iku.edu.tr", "isik universitesi", "isikun.edu.tr",
    "dogus universitesi", "dogus.edu.tr", "halic universitesi", "halic.edu.tr",
    "piri reis universitesi", "fenerbahce universitesi", "atlas universitesi",
    "lokman hekim universitesi", "ufuk universitesi", "toros universitesi",
    "cag universitesi", "kapadokya universitesi", "antalya bilim universitesi",
    "sanko universitesi", "avrasya universitesi", "vakif yuksekogretim",
)


def classify_buyer_ownership_tier(org_name: str, url: str = "", source_key: str = "") -> Tuple[str, str]:
    """Classifies a Direct Procurement / Doğrudan Temin buyer into:
      - ('ozel_holding', '💼 Özel Sektör / Holding Direkt Alım')
      - ('yari_kamu', '🏢 Yarı-Kamu / OSB / Vakıf / İştirak A.Ş.')
      - ('kamu', '🏛 Resmi Kamu (4734 Md. 22/d)')
    """
    f_org = _fold(org_name)
    u_low = str(url or "").lower()

    if source_key == "private_holding_direct":
        return ("ozel_holding", "💼 Özel Sektör / Holding Direkt Alım")
    if source_key == "semi_public_direct":
        return ("yari_kamu", "🏢 Yarı-Kamu / OSB / Vakıf / İştirak A.Ş.")

    if any(vu in f_org or vu in u_low for vu in _VAKIF_UNIVERSITY_MARKERS):
        return ("yari_kamu", "🏢 Yarı-Kamu / OSB / Vakıf / İştirak A.Ş.")

    # Yarı-Kamu: OSB, TSO/Ticaret Odası/Sanayi Odası/Borsa, Teknopark/Teknokent, Kalkınma Ajansı, Vakıf Üniv., Belediye İştirak A.Ş.
    if any(
        yk in f_org or yk in u_low
        for yk in (
            "organize sanayi", "osb", "ticaret odasi", "sanayi odasi", "ticaret ve sanayi odasi",
            "ticaret borsasi", "ihracatci birlik", "teknopark", "teknokent", "cyberpark",
            "kalkinma ajansi", "istka", "izka", "ankaraka", "bebka", "mevka", "vakif", "vakfi",
            "beltur", "burfas", "iston", "kiptas", "ekdag", "izfas", "anfa", "kizilay", "darussafaka",
        )
    ):
        return ("yari_kamu", "🏢 Yarı-Kamu / OSB / Vakıf / İştirak A.Ş.")

    # Özel Sektör & Holdingler
    if any(
        oz in f_org
        for oz in (
            "holding", "anonim sirketi", "a.s.", " a s", "ltd", "limited", "sanayi ve ticaret",
            "ozel hastane", "saglik grubu", "koleji", "otel", "hotel", "resort", "plaza", "avm",
            "fabrika", "endustri", "gyo",
        )
    ) and not u_low.endswith((".gov.tr", ".bel.tr")):
        return ("ozel_holding", "💼 Özel Sektör / Holding Direkt Alım")

    if u_low.endswith(".com.tr") or (".com" in u_low and not any(g in u_low for g in (".gov.tr", ".bel.tr", ".edu.tr"))):
        if not any(pub in f_org for pub in ("bakanligi", "mudurlugu", "belediyesi", "valiligi", "kaymakamligi")):
            return ("ozel_holding", "💼 Özel Sektör / Holding Direkt Alım")

    return ("kamu", "🏛 Resmi Kamu (4734 Md. 22/d)")


# ---------------------------------------------------------------------------
# Curated Verified Private Holdings, Enterprises & Semi-Public Direct-Buy Hubs
# ---------------------------------------------------------------------------
VERIFIED_PRIVATE_AND_SEMIPUBLIC_DIRECT_HUBS: Tuple[Dict[str, str], ...] = (
    # --- ÖZEL SEKTÖR & HOLDİNGLER (Merkez Satın Alma, e-RFQ & Direkt Tedarik Masaları) ---
    {
        "name": "Sabancı Holding & Grup Şirketleri — Pratis Kurumsal e-Satınalma & Direkt Teklif Platformu",
        "lookup": "Sabancı Holding",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.sabanci.com",
        "portal_url": "https://www.pratis.net",
        "scope": "Sabancı topluluk şirketleri, üretim fabrikaları ve genel müdürlük plazaları için kurumsal kahve hücresi, lobi karşılama bankosu ve ofis tefrişat direkt teklif platformu",
    },
    {
        "name": "Koç Holding & KoçZer / Promena Kurumsal Satın Alma ve Tedarik Zinciri Merkezi",
        "lookup": "KoçZer",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.koczer.com",
        "portal_url": "https://www.koczer.com",
        "scope": "100+ kurumsal şirket, fabrika ve genel merkez yerleşkesi için modüler kahve köşesi, ziyaretçi kabul bankosu, kongre/etkinlik standı ve sabit mobilya direkt satın alma havuzu",
    },
    {
        "name": "Zorlu Holding & Vestel City Tedarikçi ve İdari İşler Direkt Satın Alma Masası",
        "lookup": "Zorlu Holding",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.zorlu.com.tr",
        "portal_url": "https://www.zorlu.com.tr/tr/bize-ulasin/zorlu-holding-tedarikcileri/",
        "scope": "Zorlu Center kurumsal plazalar ve Manisa Vestel City endüstriyel tesisleri için personel/müşteri kahve hücreleri, resepsiyon bankoları ve showroom üniteleri",
    },
    {
        "name": "Eczacıbaşı Topluluğu Merkez & Üretim Tesisleri Direkt Satın Alma Birimi",
        "lookup": "Eczacıbaşı Holding",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.eczacibasi.com.tr",
        "portal_url": "https://www.eczacibasi.com.tr/tr/iletisim",
        "scope": "İlaç/tüketim/yapı grubu fabrikaları, Kanyon ofis katları ve tıp kongreleri için fuaye kahve/ikram barı, karşılama bankosu ve kurumsal iç mekan modülleri",
    },
    {
        "name": "Borusan Holding & Borusan Otomotiv Plazaları Tedarik ve Tesis Satın Alma",
        "lookup": "Borusan Holding",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.borusan.com",
        "portal_url": "https://www.borusan.com/tr/iletisim",
        "scope": "Üretim tesisleri, lojistik liman idari binaları ve premium otomotiv showroomları için müşteri bekleme kahve adası ve karşılama/servis kabul bankoları",
    },
    {
        "name": "Anadolu Grubu (Migros · Coca-Cola İçecek · Anadolu Efes · Çelik Motor) Satın Alma",
        "lookup": "Anadolu Grubu",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.anadolugrubu.com.tr",
        "portal_url": "https://www.anadolugrubu.com.tr/iletisim",
        "scope": "Türkiye geneli bölge müdürlükleri, fabrikalar ve genel merkez katları için self-servis kahve hücreleri, giriş bankoları ve kurumsal tefrişat direkt alımları",
    },
    {
        "name": "Sanko Holding & Sanko Tekstil/Enerji/Çimento Fabrikaları Merkez Satın Alma",
        "lookup": "Sanko Holding",
        "tier": "ozel_holding",
        "city": "Gaziantep",
        "website": "https://www.sanko.com.tr",
        "portal_url": "https://www.sanko.com.tr/iletisim",
        "scope": "Gaziantep ve Güneydoğu/Anadolu üretim tesisleri, Sanko Park AVM ve özel hastane/okul yatırımları için karşılama bankosu ve personel/VIP kahve köşesi alımları",
    },
    {
        "name": "Erciyes Anadolu Holding (Bellona · İstikbal · Hes Kablo) Tesis & İdari Satın Alma",
        "lookup": "Erciyes Anadolu Holding",
        "tier": "ozel_holding",
        "city": "Kayseri",
        "website": "https://www.erciyesanadolu.com",
        "portal_url": "https://www.erciyesanadolu.com/iletisim",
        "scope": "Kayseri sanayi kampüsleri, idari binalar ve showroom merkezleri için kurumsal karşılama bankosu, kahve hücresi ve kongre/fuar teşhir sistemleri",
    },
    {
        "name": "Arkas Holding & Lojistik / Denizcilik Bölge Müdürlükleri Satın Alma Direktörlüğü",
        "lookup": "Arkas Holding",
        "tier": "ozel_holding",
        "city": "İzmir",
        "website": "https://www.arkas.com.tr",
        "portal_url": "https://www.arkas.com.tr/iletisim/",
        "scope": "İzmir, İstanbul, Mersin ve liman bölge müdürlükleri ofis binaları için lobi karşılama bankosu, kat kahve hücreleri ve toplantı/lounge tefrişatı",
    },
    {
        "name": "Yaşar Holding (Pınar · DYO · Altın Yunus Çeşme Resort) Yatırım & Satın Alma",
        "lookup": "Yaşar Holding",
        "tier": "ozel_holding",
        "city": "İzmir",
        "website": "https://www.yasar.com.tr",
        "portal_url": "https://www.yasar.com.tr/tr/iletisim",
        "scope": "Ege üretim fabrikaları, genel müdürlük ve turizm tesisleri için resepsiyon bankoları, personel/misafir kahve istasyonları ve sabit ahşap mobilya alımları",
    },
    {
        "name": "Kibar Holding (Assan Alüminyum · Hyundai Assan · İspak) Endüstriyel Tesis Satın Alma",
        "lookup": "Kibar Holding",
        "tier": "ozel_holding",
        "city": "Kocaeli",
        "website": "https://www.kibar.com",
        "portal_url": "https://www.kibar.com/tr/iletisim",
        "scope": "Kocaeli/Tuzla dev üretim yerleşkeleri ziyaretçi kabul lobileri, karşılama bankoları ve idari/mühendislik ofisleri kahve hücreleri direkt tedariki",
    },
    {
        "name": "TUSAŞ — Türk Havacılık ve Uzay Sanayii A.Ş. Onaylı Tedarikçi & Kampüs Satın Alma",
        "lookup": "TUSAŞ",
        "tier": "ozel_holding",
        "city": "Ankara",
        "website": "https://www.tusas.com",
        "portal_url": "https://www.tusas.com/kurumsal/tedarik-musteri",
        "scope": "15.000+ çalışanlı Kahramankazan havacılık kampüsü ve Ar-Ge binaları için güvenlik/ziyaretçi karşılama bankoları, mühendislik katları kahve hücreleri ve tefrişat",
    },
    {
        "name": "Medicana Sağlık Grubu (16+ Özel Hastane) Merkez Satın Alma & Tedarikçi Portalı",
        "lookup": "Medicana",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.medicana.com.tr",
        "portal_url": "https://www.medicana.com.tr/sizi-dinliyoruz/tedarikcimiz-olun",
        "scope": "Yeni açılan ve yenilenen özel hastaneler için uluslararası hasta kabul/resepsiyon bankoları, kat hemşire bankoları ve VIP refakatçi kahve köşeleri",
    },
    {
        "name": "MLP Care (Medical Park & Liv Hospital Zinciri — 30+ Hastane) Yatırım Satın Alma",
        "lookup": "Medical Park",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.mlpcare.com",
        "portal_url": "https://www.mlpcare.com/iletisim",
        "scope": "Türkiye geneli 30+ özel hastane şubesi için lobi hasta karşılama bankoları, poliklinik danışma üniteleri ve doktor/misafir kahve hücreleri direkt alımı",
    },
    {
        "name": "Memorial Sağlık Grubu Merkez Satın Alma & Mimari Yatırım Direktörlüğü",
        "lookup": "Memorial Hastanesi",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.memorial.com.tr",
        "portal_url": "https://www.memorial.com.tr/iletisim",
        "scope": "A+ özel hastane lobileri, VIP check-up ve yabancı hasta salonları için özel tasarım karşılama bankosu ve self-servis kahve/ikram adaları",
    },
    {
        "name": "Acıbadem Sağlık Grubu (24+ Hastane & Tıp Merkezi) Yatırım ve Satın Alma Direktörlüğü",
        "lookup": "Acıbadem Hastanesi",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.acibadem.com.tr",
        "portal_url": "https://www.acibadem.com.tr/iletisim/",
        "scope": "Özel hastane kampüsleri lobi karşılama/hasta kabul bankoları, kat hemşire masaları, doktor lounge kahve hücreleri ve sabit mobilya tefrişatı",
    },
    {
        "name": "Divan Grubu (Koç Topluluğu — Divan Otelleri, Kongre & Pastane/Kafeterya Zinciri) Satın Alma",
        "lookup": "Divan Oteli",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.divan.com.tr",
        "portal_url": "https://www.divan.com.tr/iletisim",
        "scope": "5★ Divan otelleri renovasyon projeleri, resepsiyon/concierge karşılama bankoları, balo/kongre fuaye kahve barları ve lobi sabit ahşap mobilyaları",
    },
    {
        "name": "Dedeman Hotels & Resorts International (Otel Yatırım, Renovasyon & Teknik Satın Alma)",
        "lookup": "Dedeman Otel",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.dedeman.com",
        "portal_url": "https://www.dedeman.com/iletisim",
        "scope": "Türkiye geneli yeni açılan ve tadilata giren Dedeman otelleri için lobi resepsiyon bankoları, self-servis kahve köşeleri, vestiyer ve sabit oda/genel mekan mobilyaları",
    },
    {
        "name": "Rixos Hotels Türkiye (5★ Resort & Kongre Otelleri Mimari Tefrişat ve Satın Alma)",
        "lookup": "Rixos Hotels",
        "tier": "ozel_holding",
        "city": "Antalya",
        "website": "https://www.rixos.com",
        "portal_url": "https://www.rixos.com/tr/contact-us",
        "scope": "5★ resort ve şehir/kongre otelleri VIP check-in karşılama bankoları, lobi/fuaye kahve istasyonları, bölme duvar ve özel tasarım sabit mobilya alımları",
    },
    {
        "name": "Titanic Hotels Group (5★ Kongre, Golf & Şehir Otelleri Merkez Satın Alma)",
        "lookup": "Titanic Hotels",
        "tier": "ozel_holding",
        "city": "İstanbul",
        "website": "https://www.titanichotels.com",
        "portal_url": "https://www.titanichotels.com/tr/iletisim",
        "scope": "Antalya, Bodrum ve İstanbul 5★ kongre otelleri resepsiyon/danışma bankosu, kongre fuaye kahve/ikram üniteleri, kafeterya ve sabit mobilya tefrişatı",
    },
    {
        "name": "Barut Hotels & Bayou Villas (5★ Otel Renovasyon, Tefrişat & Satın Alma Müdürlüğü)",
        "lookup": "Barut Hotels",
        "tier": "ozel_holding",
        "city": "Antalya",
        "website": "https://www.baruthotels.com",
        "portal_url": "https://www.baruthotels.com/tr/contact",
        "scope": "5★ otel lobi tadilatları, karşılama/danışma masaları, kahve & patisserie servis bankoları, vestiyer ve sabit ahşap tefrişat doğrudan alımları",
    },
    # --- YARI-KAMU / ÖZERK / İŞTİRAK A.Ş. (4734 KİK İstisnası — 3 Teklifle Hızlı Direkt Alım) ---
    {
        "name": "BELTUR A.Ş. (İstanbul Büyükşehir Belediyesi Kafe, Hastane Kafeterya & Sosyal Tesis İşletmesi)",
        "lookup": "BELTUR",
        "tier": "yari_kamu",
        "city": "İstanbul",
        "website": "https://www.beltur.istanbul",
        "portal_url": "https://www.beltur.istanbul/iletisim",
        "scope": "İstanbul geneli hastane kafeteryaları, vapur/metro kahve kioskları ve sosyal tesisler için seri üretim kahve hücresi, servis bankosu ve kasa/karşılama modülleri",
    },
    {
        "name": "BURFAŞ A.Ş. (Bursa Büyükşehir Belediyesi Sosyal Tesisler & B Kafe Zinciri Satın Alma)",
        "lookup": "BURFAŞ",
        "tier": "yari_kamu",
        "city": "Bursa",
        "website": "https://www.burfas.com.tr",
        "portal_url": "https://www.burfas.com.tr/iletisim",
        "scope": "Bursa geneli B-Kafe noktaları ve sosyal tesisler için modüler kahve satış bankosu, self-servis kahve köşesi ve iç mekan ahşap tefrişat direkt alımı",
    },
    {
        "name": "İstanbul Ticaret Odası (İTO) & İstanbul Sanayi Odası (İSO) İdari İşler ve Satınalma Şubesi",
        "lookup": "İstanbul Sanayi Odası",
        "tier": "yari_kamu",
        "city": "İstanbul",
        "website": "https://www.iso.org.tr",
        "portal_url": "https://www.iso.org.tr/kurumsal/organizasyon-yapisi/idari-isler-ve-satinalma-subesi",
        "scope": "Odakule / Eminönü hizmet binaları, meclis ve konferans salonları, üye karşılama bankoları ve fuaye kahve/ikram istasyonları doğrudan teklif masası",
    },
    {
        "name": "Bursa Ticaret ve Sanayi Odası (BTSO) & Eğitim/Kongre Kampüsü Satın Alma Birimi",
        "lookup": "Bursa Ticaret ve Sanayi Odası",
        "tier": "yari_kamu",
        "city": "Bursa",
        "website": "https://www.btso.org.tr",
        "portal_url": "https://www.btso.org.tr/iletisim",
        "scope": "BTSO hizmet binası, BUTEKOM mükemmeliyet merkezleri ve kongre fuaye alanları için karşılama bankosu, kahve hücresi ve kurumsal tefrişat alımı",
    },
    {
        "name": "Ankara Sanayi Odası (ASO) & ASO 1./2. OSB Müdürlüğü Direkt Satın Alma",
        "lookup": "Ankara Sanayi Odası",
        "tier": "yari_kamu",
        "city": "Ankara",
        "website": "https://www.aso.org.tr",
        "portal_url": "https://www.aso.org.tr/iletisim",
        "scope": "ASO hizmet binası, OSB bölge müdürlükleri ve sürekli eğitim merkezleri için danışma bankoları, fuaye kahve istasyonu ve sabit ahşap mobilya alımı",
    },
    {
        "name": "İTÜ ARI Teknokent Yönetici A.Ş. (8+ Kampüs Binası Ortak Alan & Satın Alma)",
        "lookup": "İTÜ ARI Teknokent",
        "tier": "yari_kamu",
        "city": "İstanbul",
        "website": "https://www.ariteknokent.com.tr",
        "portal_url": "https://www.ariteknokent.com.tr/tr/iletisim",
        "scope": "ARI 1-8 Ar-Ge plazaları ve İTÜ Çekirdek kuluçka merkezi için lobi ziyaretçi bankoları ve 7/24 Ar-Ge çalışanı akustik self-servis kahve hücreleri",
    },
    {
        "name": "ODTÜ Teknokent Yönetim A.Ş. (İkizler, Gümüş, Silikon & Bilişim Blokları Satın Alma)",
        "lookup": "ODTÜ Teknokent",
        "tier": "yari_kamu",
        "city": "Ankara",
        "website": "https://odtuteknokent.com.tr",
        "portal_url": "https://odtuteknokent.com.tr/tr/iletisim/",
        "scope": "Teknokent Ar-Ge binaları ve CoZone ortak çalışma alanları için modüler kahve hücresi, giriş danışma bankosu ve toplantı kabinleri direkt alımı",
    },
    {
        "name": "Bilkent Cyberpark Teknoloji Geliştirme Bölgesi Yönetici A.Ş. Satın Alma",
        "lookup": "Bilkent Cyberpark",
        "tier": "yari_kamu",
        "city": "Ankara",
        "website": "https://www.cyberpark.com.tr",
        "portal_url": "https://www.cyberpark.com.tr/iletisim",
        "scope": "Cyberpark Ar-Ge plazaları ortak lobi karşılama bankoları, konferans fuaye kahve barı ve kat kahve hücreleri doğrudan teklif alımı",
    },
)

DEVELOPMENT_AGENCY_BOARDS: Tuple[Tuple[str, str, str], ...] = (
    ("İstanbul Kalkınma Ajansı (İSTKA)", "İstanbul", "https://www.istka.org.tr/proje-ihale-ilanlari"),
    ("İzmir Kalkınma Ajansı (İZKA)", "İzmir", "http://izka.org.tr/ihale-ilanlari/"),
    ("Ankara Kalkınma Ajansı", "Ankara", "https://www.ankaraka.org.tr"),
    ("Bursa Eskişehir Bilecik Kalkınma Ajansı (BEBKA)", "Bursa", "https://www.bebka.org.tr"),
    ("Mevlana Kalkınma Ajansı (MEVKA)", "Konya", "https://www.mevka.org.tr"),
    ("Çukurova Kalkınma Ajansı (ÇKA)", "Adana", "https://www.cka.org.tr"),
    ("Batı Akdeniz Kalkınma Ajansı (BAKA)", "Antalya", "https://www.baka.gov.tr"),
    ("Doğu Marmara Kalkınma Ajansı (MARKA)", "Kocaeli", "https://www.marka.org.tr"),
    ("Güney Ege Kalkınma Ajansı (GEKA)", "Denizli", "https://www.geka.gov.tr"),
    ("Orta Karadeniz Kalkınma Ajansı (OKA)", "Samsun", "https://www.oka.org.tr"),
    ("Doğu Karadeniz Kalkınma Ajansı (DOKA)", "Trabzon", "https://www.doka.org.tr"),
    ("İpekyolu Kalkınma Ajansı (İKA)", "Gaziantep", "https://www.ika.org.tr"),
)

CURATED_LIVE_DT_BOARDS: Tuple[Tuple[str, str, str], ...] = (
    ("T.C. Sağlık Bakanlığı Ankara İl Sağlık Müdürlüğü", "Ankara", "https://ankaraism.saglik.gov.tr/TR-185202/dogrudan-temin.html"),
    ("Ankara Bilkent Şehir Hastanesi Satın Alma Birimi", "Ankara", "https://ankarasehir.saglik.gov.tr/TR-408391/dogrudan-temin-ilanlari.html"),
    ("İzmir İl Sağlık Müdürlüğü Doğrudan Temin Birimi", "İzmir", "https://izmirism.saglik.gov.tr/TR-156485/dogrudan-temin-ilanlari.html"),
    ("Balıkesir İl Sağlık Müdürlüğü Doğrudan Temin", "Balıkesir", "https://balikesirism.saglik.gov.tr/TR-109482/dogrudan-temin.html"),
    ("Adıyaman İl Sağlık Müdürlüğü Satın Alma", "Adıyaman", "https://adiyamanism.saglik.gov.tr/TR-299344/ihale-ve-satin-alma.html"),
    ("Afyonkarahisar İl Sağlık Müdürlüğü Satın Alma", "Afyonkarahisar", "https://afyonkarahisarism.saglik.gov.tr/TR-53657/mali-hizmetler-satinalma-birimi.html"),
    ("Amasya İl Sağlık Müdürlüğü İhale & Doğrudan Temin", "Amasya", "https://amasyaism.saglik.gov.tr/TR-54600/ihale-ilanlarimiz.html"),
    ("Artvin İl Sağlık Müdürlüğü Satın Alma", "Artvin", "https://artvinism.saglik.gov.tr/TR-61320/ihale-duyurulari.html"),
    ("Aydın İl Sağlık Müdürlüğü İhale & Doğrudan Temin", "Aydın", "https://aydinism.saglik.gov.tr/TR-200050/ihale-ilanlari.html"),
    ("Bingöl İl Sağlık Müdürlüğü İhale & Satın Alma", "Bingöl", "https://bingolism.saglik.gov.tr/TR-398224/ihale-ve-satin-alma.html"),
    ("Denizli İl Sağlık Müdürlüğü Satın Alma", "Denizli", "https://denizliism.saglik.gov.tr/TR-64620/satinalma.html"),
    ("Edirne İl Sağlık Müdürlüğü İhale & Doğrudan Temin", "Edirne", "https://edirneism.saglik.gov.tr/TR-359676/ihale-duyurulari.html"),
    ("Erzincan İl Sağlık Müdürlüğü Satın Alma", "Erzincan", "https://erzincanism.saglik.gov.tr/TR-49377/satin-alma.html"),
    ("Hatay İl Sağlık Müdürlüğü Satın Alma", "Hatay", "https://hatayism.saglik.gov.tr/TR-19971/satin-alma.html"),
    ("Konya İl Sağlık Müdürlüğü İhale & Doğrudan Temin", "Konya", "https://konyaism.saglik.gov.tr/TR-56464/ihale-ilanlari.html"),
    ("Mersin İl Sağlık Müdürlüğü Satın Alma", "Mersin", "https://mersinism.saglik.gov.tr/TR-8345/ihale-ilani.html"),
    ("Malatya Battalgazi Devlet Hastanesi Doğrudan Temin", "Malatya", "https://battalgazidh.saglik.gov.tr/TR-860937/dogrudan-temin.html"),
    ("Konya Cihanbeyli Devlet Hastanesi Doğrudan Temin", "Konya", "https://cihanbeylidh.saglik.gov.tr/TR-811348/ihale-dogrudan-temin-ilanlari.html"),
    ("Batman İluh Devlet Hastanesi Doğrudan Temin", "Batman", "https://batmaniluhdh.saglik.gov.tr/TR,8412/dogrudan-temin.html"),
    ("Adana Karşıyaka Devlet Hastanesi Doğrudan Temin", "Adana", "https://adanakarsiyakadh.saglik.gov.tr/TR-1190556/dogrudan-temin-ilanlar.html"),
    ("Erciyes Üniversitesi Döner Sermaye & Hastane Doğrudan Temin Sistemi", "Kayseri", "https://erudsim.erciyes.edu.tr/PurchaseList"),
    ("Ağrı Valiliği İhale & Doğrudan Temin Yönetim Sistemi", "Ağrı", "https://agriihale.gov.tr/"),
    ("Şanlıurfa Büyükşehir Belediyesi Doğrudan Temin", "Şanlıurfa", "https://www.sanliurfa.bel.tr/kategori/455/0/dogrudan-temin"),
    ("Gaziantep Büyükşehir Belediyesi İhale & Doğrudan Temin", "Gaziantep", "https://www.gaziantep.bel.tr/tr/ihaleler"),
    ("Ankara Büyükşehir Belediyesi İhale Duyuruları", "Ankara", "https://www.ankara.bel.tr/ihale-duyurulari"),
    ("Antalya Büyükşehir Belediyesi İhale İlanları", "Antalya", "https://www.antalya.bel.tr/ihale-ilanlari"),
    ("Adana Büyükşehir Belediyesi Doğrudan Temin", "Adana", "https://www.adana.bel.tr/tr/dogrudan-temin"),
    ("Konya Karatay Belediyesi Doğrudan Temin e-Portal", "Konya", "https://dogrudan-temin.karatay.bel.tr/"),
    ("Kayseri Melikgazi Belediyesi Doğrudan Temin & Teklifler", "Kayseri", "https://www.melikgazi.bel.tr/bids"),
    ("İzmir Seferihisar Belediyesi Satın Alma İhaleleri", "İzmir", "https://seferihisar.bel.tr/satin-alma-ihaleleri/"),
    ("Kayseri Büyükşehir Belediyesi İhale & Alımlar", "Kayseri", "https://www.kayseri.bel.tr/ihalelerimiz"),
    ("Erzurum Büyükşehir Belediyesi İhale & Doğrudan Temin", "Erzurum", "https://www.erzurum.bel.tr/ihaleler"),
    ("Adana ASKİ Genel Müdürlüğü Doğrudan Temin", "Adana", "https://bys.adana-aski.gov.tr/public/ihaleWeb.xhtml"),
    ("OSTİM Organize Sanayi Bölgesi İhale & Duyurular", "Ankara", "https://www.ostim.org.tr/duyurular"),
    ("Çine Organize Sanayi Bölgesi İhale Duyuruları", "Aydın", "https://cineosb.org.tr/ihale-duyurulari/"),
    ("İstanbul Sanayi Odası (İSO) Satın Alma & Duyurular", "İstanbul", "https://www.iso.org.tr/duyurular/"),
)

# 20 High-Recall Flat-Syntax Multi-Engine Queries (Bing + Brave + DDG + Qwant + Startpage + Yandex)
DEEP_DOGRUDAN_TEMIN_DORKS: Tuple[str, ...] = (
    'site:meb.gov.tr "2026_12" dogrudan temin',
    'site:meb.gov.tr "2027_01" dogrudan temin',
    'site:gov.tr "26DT" mobilya OR tefrisat OR dolap OR tadilat',
    'site:gov.tr "27DT" mobilya OR tefrisat OR dolap OR tadilat',
    'site:saglik.gov.tr dogrudan temin mobilya dolap banko tadilat 2026',
    'site:saglik.gov.tr dogrudan temin tefrisat onarim 2027',
    'site:bel.tr dogrudan temin teklif mobilya ahsap tadilat 2026',
    'site:bel.tr "26DT" alim kaydi teklif',
    'site:edu.tr dogrudan temin teklif mektubu mobilya tefrisat tadilat 2026',
    'site:edu.tr birim fiyat teklif cetveli mobilya banko dolap 2026',
    'site:org.tr ihale ilani mobilya tefrisat tadilat bina 2026',
    'site:org.tr teklif isteme organize sanayi ticaret odasi tadilat mobilya 2026',
    'site:k12.tr teklif isteme satinalma mobilya tefrisat tadilat 2026',
    'site:com.tr ihale duyurusu otel hastane holding mobilya tadilat 2026',
    'site:com.tr otel resort tadilat tefrisat banko mobilya ihale teklif 2026',
    'site:com.tr holding fabrika idari bina tadilat mobilya banko teklif isteme 2026',
    'site:com.tr teklif isteme satinalma duyurusu tefrisat mobilya 2026',
    'site:com.tr teknopark teknokent ihale teklif isteme ofis tadilat 2026',
    '"Dogrudan Temin Alim Kaydi" mobilya tefrisat dolap banko 2026',
    '"Birim Fiyat Teklif Cetveli" banko mobilya mutfak dolabi vestiyer 2026',
)

# 32 Canonical High-Margin Interior / Fit-Out Spec Line-Item Patterns (Hidden Spec & BOQ Mining)
HIDDEN_SPEC_ITEM_PATTERNS: Tuple[Tuple[str, str], ...] = (
    ("karsilama banko", "Karşılama Bankosu"),
    ("danisma banko", "Danışma Bankosu"),
    ("danisma masa", "Danışma Masası"),
    ("resepsiyon banko", "Resepsiyon Bankosu"),
    ("hemsire banko", "Hemşire Bankosu"),
    ("hasta kabul banko", "Hasta Kabul Bankosu"),
    ("kayit banko", "Kayıt / Vezne Bankosu"),
    ("banko yapim", "Özel İmalat Banko"),
    ("banko alim", "Banko Alımı"),
    ("kahve kosesi", "Kahve Köşesi"),
    ("kahve hucresi", "Kahve Hücresi"),
    ("kahve unitesi", "Kahve & İkram Ünitesi"),
    ("kahve istasyon", "Kahve İstasyonu"),
    ("cay ocagi tezgah", "Çay/Kahve Ocağı Tezgahı"),
    ("servis banko", "Kafeterya Servis Bankosu"),
    ("kafeterya tefrisat", "Kafeterya Tefrişatı"),
    ("kafeterya mobilya", "Kafeterya Mobilyası"),
    ("sabit mobilya", "Sabit Mobilya"),
    ("buro mobilya", "Büro Mobilyası"),
    ("ofis mobilya", "Ofis Mobilyası"),
    ("mutfak dolab", "Mutfak Dolabı"),
    ("mutfak tezgah", "Mutfak Tezgahı"),
    ("vestiyer", "Vestiyer / Soyunma Dolabı"),
    ("soyunma dolab", "Soyunma Dolabı"),
    ("arsiv dolab", "Arşiv & Dosya Dolabı"),
    ("bolme duvar", "Bölme Duvar Sistemi"),
    ("cam bolme", "Ofis Cam Bölme"),
    ("akustik kabin", "Akustik Görüşme/Toplantı Kabini"),
    ("akustik panel", "Akustik Ahşap Panel"),
    ("konferans koltu", "Konferans / Amfi Koltuğu"),
    ("toplanti masa", "Toplantı Masası"),
    ("bekleme koltu", "Lobi & Bekleme Koltuğu"),
    ("ahsap dograma", "Ahşap Doğrama & Kaplama"),
    ("ahsap kaplama", "Mimari Ahşap Duvar Kaplama"),
    ("mefrusat", "Mefruşat & Tefrişat"),
    ("teshir ve tanzim", "Teşhir & Tanzim Üniteleri"),
    ("otel mobilya", "Otel / Misafirhane Mobilyası"),
    ("misafirhane tefrisat", "Misafirhane Tefrişatı"),
)


def extract_hidden_spec_items(title: str, spec_text: str) -> Tuple[List[str], bool]:
    """Scans a full specification / BOQ body for 38 interior, reception-desk, coffee-corner,
    and fixed-furniture line items — catching tenders whose title merely says
    'Bina Tadilatı', 'Kampüs Tefrişatı', 'Bakım Onarım' or 'Muhtelif Mal Alımı'.
    Returns (matched_item_labels, is_hidden_in_spec).
    """
    if not spec_text:
        return [], False
    f_title = _fold(title)
    f_spec = _fold(spec_text)
    found_labels: List[str] = []
    hidden_hit = False

    for needle, label in HIDDEN_SPEC_ITEM_PATTERNS:
        if needle in f_spec:
            if label not in found_labels:
                found_labels.append(label)
            if needle not in f_title:
                hidden_hit = True

    # Secondary broad check for generic 'mobilya' inside non-furniture wrapper titles
    if not found_labels and re.search(r"\b(mobilya|mobilyasi|tefrisat|tefrisati|bankosu)\b", f_spec):
        if not any(bad in f_spec[:400] for bad in ("sokak hayvan", "arac kiralama", "tibbi sarf")):
            found_labels.append("Kurumsal Mobilya & Tefrişat")
            if not any(w in f_title for w in ("mobilya", "tefrisat", "banko")):
                hidden_hit = True

    return found_labels[:6], hidden_hit

_DT_FIT_KEYWORDS: Tuple[str, ...] = (
    "mobilya", "tefrisat", "banko", "karsilama", "danisma banko", "danisma masasi",
    "resepsiyon", "kahve kosesi", "kahve hucresi", "kahve alani", "kafeterya", "ikram", "lounge",
    "ahsap", "marangoz", "dograma", "dolap", "vestiyer", "mutfak dolabi", "mutfak tezgah", "tezgah",
    "buro mobilya", "ofis mobilya", "sabit mobilya", "masa", "sandalye", "koltuk", "kitaplik",
    "konferans salonu", "kutuphane", "ogretmenler odasi", "misafirhane", "yemekhane",
    "hemsire bankosu", "hasta kabul", "bolme duvar", "akustik kabin", "toplanti kabini",
    "teshir ve tanzim", "ofis tadilat", "bina tadilat", "oda tadilat", "kat tadilat",
    "bina onarim", "ic mekan", "dekorasyon",
)

_DT_NOISE_KEYWORDS: Tuple[str, ...] = (
    "enjektor", "kateter", "serum", "ilac", "reaktif", "kan tupu", "hemogram", "ameliyathane",
    "silikon yagi", "pompa seti", "tibbi cihaz", "tibbi sarf", "laboratuvar", "rontgen",
    "mamografi", "kalibrasyon", "validasyon", "forklift", "brulor",
    "diyaliz", "ortopedi", "protez", "sterilizasyon", "ambulans", "trafik sigortasi",
    "ozel saglik sigortasi", "sigorta hizmeti",
    "kasko", "arac kiralama", "arac bakim", "asansor bakim", "jenerator", "klima bakim",
    "kiraya verilmesi", "kiraya verilecek", "kiralama ihalesi", "yeri kiralama", "kantin kiralama",
    "bufe kiralama", "isletme hakki", "kullanim hakki", "2886 sayili", "tasinmaz satisi", "irtifak hakki",
    "zeka ve akil oyunlari", "robotik", "deney malzemeleri", "oyuncak",
    "personel tasima", "ogrenci tasima", "motorin", "benzin", "kalorifer", "kazan",
    "akaryakit", "komur", "dogalgaz", "elektrik malzemesi", "kirtasiye", "toner",
    "yazilim", "sizma testi", "siber", "sunucu", "bilgisayar", "lisans", "dava takip",
    "disiplin bilgi", "somun ekmek", "gida alimi", "sebze", "meyve", "kirmizi et", "beyaz et", "yemek pisirme",
    "iase hizmeti", "temizlik malzeme", "cop toplama", "hasere", "ilaclama", "asfalt", "kanalizasyon",
    "ameliyat masasi", "kumanda tamiri", "moloz", "kati atik", "evsel atik", "atik kaldirma", "eski mobilya",
    "icme suyu", "sulama", "parke tasi", "bordur", "imar plan",
    "su sayaci", "soguk su sayac", "travers", "morg", "cenaze", "mezarlik", "hayvan", "gubre", "tohum",
    "dogrudan temin nedir", "uygulama rehberi", "yonetmelik", "genelge", "faaliyet raporu",
    "stratejik plan", "ust yoneticinin sunusu", "yardimci bilgiler", "ornek sablon",
    "bos sablon", "onay belgesi ornegi",
)


def infer_province_from_url_or_text(url: str, text: str = "") -> str:
    try:
        host = urlsplit(url).netloc.lower().replace("www.", "").split(":")[0]
    except Exception:
        host = ""
    if host:
        first_sub = host.split(".")[0]
        for suffix in ("ism", "sehir", "eah", "dh", "ads", "ozelidare", "ilozelidaresi", "aski", "iski", "izsu", "buski", "osb", "tso"):
            if first_sub.endswith(suffix) and len(first_sub) > len(suffix) + 2:
                stem = first_sub[: -len(suffix)].strip("-")
                if stem in _SLUG_TO_PROVINCE:
                    return _SLUG_TO_PROVINCE[stem]
        for part in re.split(r"[.\-_]+", host):
            if part in _SLUG_TO_PROVINCE:
                return _SLUG_TO_PROVINCE[part]
            if part in _DISTRICT_HOST_TO_PROVINCE:
                return _DISTRICT_HOST_TO_PROVINCE[part]

    f_txt = _fold(text)
    for slug, canon in ALL_81_PROVINCES:
        if len(slug) >= 4 and re.search(rf"\b{re.escape(slug)}\b", f_txt):
            return canon
    for d_slug, canon_p in _DISTRICT_HOST_TO_PROVINCE.items():
        if len(d_slug) >= 5 and re.search(rf"\b{re.escape(d_slug)}\b", f_txt):
            return canon_p
    return ""


def is_valid_direct_procurement_item(
    title: str,
    body_text: str = "",
    url: str = "",
    tender_date_raw: str = "",
    today: Optional[dt.date] = None,
) -> bool:
    """Strict Ferrari-grade relevance + ZERO-EXPIRED gate for Doğrudan Temin & Direkt Alım."""
    f_title = _fold(title)
    f_body = _fold(body_text)[:6000]
    f_url = _fold(url)
    f_all = f"{f_title} {f_body}"

    if len(f_title) < 6:
        return False

    # 1. Zero-Expired / Zero-Concluded Gate
    if is_expired_or_concluded(
        tender_date_raw=tender_date_raw,
        title=title,
        body_text=body_text,
        url=url,
        today=today,
    ):
        return False

    # 2. Noise & Instructional Guide Blocker
    if any(bad in f_title for bad in _DT_NOISE_KEYWORDS):
        return False
    if re.fullmatch(r"e[-\s]?ihale(?:\s*[-|]\s*.+)?", f_title):
        return False
    if any(bad in f_url for bad in ("dogrudan-temin-nedir", "yardimci-bilgiler", "faaliyet-rapor", "stratejik-plan", "onay_belgesi")):
        return False

    # 3. Commercial Interior / Modular Fit-Out Relevance (including full-spec hidden item mining)
    has_fit_in_title = any(k in f_title for k in _DT_FIT_KEYWORDS)
    hidden_hits, _ = extract_hidden_spec_items(title, body_text)
    has_fit_in_body = bool(hidden_hits) or any(k in f_body for k in (
        "mobilya", "tefrisat", "banko", "karsilama", "danisma masasi", "kafeterya", "kahve kosesi",
        "kahve hucresi", "mutfak dolabi", "ahsap dograma", "buro mobilya", "ofis mobilya",
        "sabit mobilya", "vestiyer", "bolme duvar", "mefrusat",
    ))
    if not (has_fit_in_title or has_fit_in_body):
        return False
    if not has_fit_in_title:
        # When fit-out terms appear ONLY inside body_text, title itself must still be a real procurement/renovation wrapper
        if not any(
            pw in f_title
            for pw in (
                "alim", "ihale", "dogrudan temin", "teklif", "tadilat", "onarim", "bakim",
                "yapim", "muhtelif", "demirbas", "donanim", "tefrisat", "mefrusat", "26dt", "27dt",
            )
        ):
            return False
        if not hidden_hits and any(bad in f_body[:700] for bad in _DT_NOISE_KEYWORDS):
            return False

    # 4. Institutional / Semi-Public / Private Corporate RFQ Signal
    is_inst_domain = any(
        ext in url.lower()
        for ext in (".gov.tr", ".edu.tr", ".bel.tr", ".org.tr", ".k12.tr", "ilan.gov.tr", ".istanbul")
    )
    has_dt_signal = any(
        s in f_all or s in f_url
        for s in (
            "dogrudan temin", "dogrudan-temin", "26dt", "27dt", "22/d", "22-d",
            "teklif mektubu", "piyasa fiyat", "teklif isteme", "mal alimi",
            "satin alma duyuru", "satinalma duyuru", "ihale duyuru", "onari", "tadilat",
        )
    )
    if is_inst_domain and has_dt_signal:
        return True

    if (".com.tr" in url.lower() or ".com" in url.lower()) and any(
        s in f_title or s in f_url
        for s in ("teklif isteme", "teklif-isteme", "ihale duyuru", "ihale-duyuru", "satinalma", "satin-alma", "tedarikci")
    ):
        if not any(seller in f_all for seller in ("sepete ekle", "fiyatlari", "modelleri", "magazamiz", "kargo bedava", "taksit")):
            return True

    return False


def _http_fetch_bytes(url: str, timeout_s: float = 4.0, max_bytes: int = 3_200_000) -> Tuple[int, bytes, str]:
    if _curl_requests is not None:
        try:
            resp = _curl_requests.get(
                url,
                impersonate="chrome124",
                timeout=timeout_s,
                verify=False,
                allow_redirects=True,
            )
            ctype = str(resp.headers.get("content-type") or "").lower()
            return int(resp.status_code), bytes(resp.content[:max_bytes]), ctype
        except Exception as exc:
            LOGGER.debug("curl_cffi fetch warning for %s: %s", url, exc)

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
            "Accept-Language": "tr-TR,tr;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s, context=ctx) as r:
            ctype = str(r.headers.get("Content-Type") or "").lower()
            return int(r.status), r.read(max_bytes), ctype
    except Exception as exc:
        LOGGER.debug("urllib fetch warning for %s: %s", url, exc)
        return 0, b"", ""


def _extract_contacts_tr(text: str, domain_hint: str = "") -> Tuple[List[str], List[str]]:
    phones: Set[str] = set()
    emails: Set[str] = set()
    if not text:
        return [], []
    for m in re.finditer(r"(?:\+?90[\s\-()]*)?0?\s*\(?([23458]\d{2})\)?[\s\-]*(\d{3})[\s\-]*(\d{2})[\s\-]*(\d{2})\b", text):
        np = phone_normalize(f"+90{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}")
        if np and np.startswith("+90") and len(np) == 13:
            phones.add(np)
    for m_em in re.finditer(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,12}", text):
        em = m_em.group(0).lower().strip(".,;:()[]<>\"'")
        if is_usable_commercial_email(em) and not em.endswith(".kep.tr"):
            emails.add(em)
    for m_ob in re.finditer(
        r"([A-Za-z0-9._%+\-]+)\s*(?:\[at\]|\(at\)|\{at\})\s*([A-Za-z0-9.\-]+\.[A-Za-z]{2,12})",
        text,
        flags=re.IGNORECASE,
    ):
        em_ob = f"{m_ob.group(1)}@{m_ob.group(2)}".lower().strip(".,;:()[]<>\"'")
        if is_usable_commercial_email(em_ob) and not em_ob.endswith(".kep.tr"):
            emails.add(em_ob)
    return sorted(phones)[:4], prioritize_procurement_emails(emails, domain_hint)[:6]


def _extract_dt_code_and_deadline(text: str) -> Tuple[str, str, str]:
    m_dt = re.search(r"\b(2[67]DT\d{5,9})\b", text, flags=re.IGNORECASE)
    dt_no = m_dt.group(1).upper() if m_dt else ""
    if not dt_no:
        m_ikn = re.search(r"\b(202[67]/\d{4,9})\b", text)
        dt_no = m_ikn.group(1) if m_ikn else ""

    deadline_raw = ""
    for pat in (
        r"(?:Son\s+Teklif\s+Verme\s+Tarihi(?:\s+ve\s+Saati)?|Teklif\s+Tarihi|Son\s+Başvuru)\s*[:\-]?\s*(\d{1,2}[./]\d{1,2}[./]202[67](?:\s+\d{1,2}:\d{2})?)",
        r"\b(\d{1,2}[./]\d{1,2}[./]202[67](?:\s+\d{1,2}:\d{2})?)\b",
    ):
        m_d = re.search(pat, text, flags=re.IGNORECASE)
        if m_d:
            deadline_raw = m_d.group(1).strip()
            break
    deadline_iso = parse_any_tr_date_iso(deadline_raw) if deadline_raw else parse_any_tr_date_iso(text)
    return dt_no, deadline_raw, deadline_iso


def parse_pdf_dogrudan_temin_bytes(pdf_bytes: bytes, url: str = "") -> Dict[str, Any]:
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF") or _pymupdf is None:
        return {}
    try:
        doc = _pymupdf.open(stream=pdf_bytes, filetype="pdf")
        try:
            pages_txt = [doc[idx].get_text("text") for idx in range(min(3, len(doc)))]
            full_txt = re.sub(r"\s+", " ", " ".join(pages_txt)).strip()
        finally:
            doc.close()
    except Exception as exc:
        LOGGER.debug("PyMuPDF parse warning for %s: %s", url, exc)
        return {}

    if not full_txt:
        return {}

    f_head = _fold(full_txt[:280])
    is_concluded = any(k in f_head for k in ("sonuclanan dogrudan temin", "ihale sonucu", "iptal ilani"))

    isin_adi = ""
    m_isin = re.search(
        r"İşin\s+Adı\s*[:\-]?\s*(.{6,180}?)(?:\s+Fiyat\s+Teklifinin|\s+Doğrudan\s+Temin|\s+İdarenin|\s+Son\s+Teklif|\s+Miktarı)",
        full_txt,
        flags=re.IGNORECASE,
    )
    if m_isin:
        isin_adi = m_isin.group(1).strip(" :-.")

    idare_adi = ""
    m_idare = re.search(
        r"(?:İdarenin\s+Adı|Kurum\s+Adı|İdare)\s*[:\-]?\s*(.{6,130}?)(?:\s+Doğrudan\s+Temin|\s+Adres|\s+Telefon|\s+İşin\s+Adı)",
        full_txt,
        flags=re.IGNORECASE,
    )
    if m_idare:
        idare_adi = m_idare.group(1).strip(" :-.")

    dt_no, deadline_raw, deadline_iso = _extract_dt_code_and_deadline(full_txt)
    phs, ems = _extract_contacts_tr(full_txt)
    hidden_items, is_hidden = extract_hidden_spec_items(isin_adi or url, full_txt)
    return {
        "isin_adi": isin_adi,
        "idare_adi": idare_adi,
        "dt_no": dt_no,
        "deadline_raw": deadline_raw,
        "deadline_iso": deadline_iso,
        "phones": phs,
        "emails": ems,
        "is_concluded": is_concluded,
        "hidden_spec_items": hidden_items,
        "is_hidden_spec": is_hidden,
        "text_excerpt": full_txt[:550],
    }


def parse_xlsx_boq_bytes(xlsx_bytes: bytes, url: str = "") -> Dict[str, Any]:
    """In-memory .xlsx ('Birim Fiyat Teklif Cetveli' & 'Malzeme Listesi' BOQ) XML parser."""
    if not xlsx_bytes or not xlsx_bytes.startswith(b"PK\x03\x04"):
        return {}
    try:
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
            names = set(zf.namelist())
            if not any(n.startswith("xl/worksheets/sheet") and n.endswith(".xml") for n in names):
                return {}
            shared_strings: List[str] = []
            if "xl/sharedStrings.xml" in names:
                ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in ss_root.iter():
                    if si.tag.endswith("}si") or si.tag == "si":
                        parts = [t.text for t in si.iter() if (t.tag.endswith("}t") or t.tag == "t") and t.text]
                        shared_strings.append("".join(parts).strip())
            row_texts: List[str] = []
            sheet_files = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))[:3]
            for sf in sheet_files:
                sh_root = ET.fromstring(zf.read(sf))
                for r_el in sh_root.iter():
                    if not (r_el.tag.endswith("}row") or r_el.tag == "row"):
                        continue
                    cells_out: List[str] = []
                    for c_el in r_el:
                        if not (c_el.tag.endswith("}c") or c_el.tag == "c"):
                            continue
                        c_type = c_el.attrib.get("t", "")
                        val_txt = ""
                        if c_type == "inlineStr":
                            t_parts = [t.text for t in c_el.iter() if (t.tag.endswith("}t") or t.tag == "t") and t.text]
                            val_txt = "".join(t_parts).strip()
                        else:
                            for v_el in c_el:
                                if (v_el.tag.endswith("}v") or v_el.tag == "v") and v_el.text:
                                    raw_v = v_el.text.strip()
                                    if c_type == "s" and raw_v.isdigit():
                                        idx = int(raw_v)
                                        if 0 <= idx < len(shared_strings):
                                            val_txt = shared_strings[idx]
                                    else:
                                        val_txt = raw_v
                                    break
                        if val_txt:
                            cells_out.append(val_txt)
                    if cells_out:
                        row_texts.append(" | ".join(cells_out))
            full_txt = re.sub(r"\s+", " ", " ; ".join(row_texts)).strip()
    except Exception as exc:
        LOGGER.debug("XLSX BOQ parse warning for %s: %s", url, exc)
        return {}

    if not full_txt:
        return {}

    f_head = _fold(full_txt[:320])
    is_concluded = any(k in f_head for k in ("sonuclanan dogrudan temin", "ihale sonucu", "iptal ilani"))
    dt_no, deadline_raw, deadline_iso = _extract_dt_code_and_deadline(full_txt)
    phs, ems = _extract_contacts_tr(full_txt)
    hidden_items, is_hidden = extract_hidden_spec_items("", full_txt)

    matched_boq_lines: List[str] = []
    for rt in row_texts:
        frt = _fold(rt)
        if any(needle in frt for needle, _ in HIDDEN_SPEC_ITEM_PATTERNS) or any(
            w in frt for w in ("mobilya", "banko", "dolap", "masa", "koltuk", "vestiyer", "tezgah", "kahve")
        ):
            matched_boq_lines.append(rt[:110])
            if len(matched_boq_lines) >= 4:
                break

    isin_adi = ""
    m_isin = re.search(r"İşin\s+Adı\s*[:|;\-]?\s*([^;|]{6,160})", full_txt, flags=re.IGNORECASE)
    if m_isin:
        isin_adi = m_isin.group(1).strip(" :-|;")
    elif matched_boq_lines:
        isin_adi = "Teklif Cetveli Kalemleri: " + " · ".join(matched_boq_lines[:2])

    return {
        "isin_adi": isin_adi,
        "idare_adi": "",
        "dt_no": dt_no,
        "deadline_raw": deadline_raw,
        "deadline_iso": deadline_iso,
        "phones": phs,
        "emails": ems,
        "is_concluded": is_concluded,
        "hidden_spec_items": hidden_items,
        "is_hidden_spec": bool(hidden_items or is_hidden),
        "boq_lines": matched_boq_lines,
        "text_excerpt": (" ; ".join(matched_boq_lines) + " " + full_txt[:360]).strip()[:550],
    }


def _crawl4ai_sync_render(url: str, timeout_s: float = 7.5) -> str:
    """Headless Chromium SPA/JS renderer via local Crawl4AI microservice (:11235)."""
    c4_base = os.environ.get("CRAWL4AI_URL", "http://127.0.0.1:11235").strip().rstrip("/")
    if not c4_base:
        return ""
    c4_token = os.environ.get("CRAWL4AI_API_TOKEN", "").strip()
    headers = {"Content-Type": "application/json"}
    if c4_token:
        headers["Authorization"] = f"Bearer {c4_token}"
    payload = json.dumps({
        "urls": [url],
        "crawler_config": {
            "type": "CrawlerRunConfig",
            "params": {
                "cache_mode": "bypass",
                "word_count_threshold": 8,
                "page_timeout": int(timeout_s * 1000),
            },
        },
    }).encode("utf-8")
    req = urllib.request.Request(f"{c4_base}/crawl", data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s + 3.0) as resp:
            if resp.status != 200:
                return ""
            data = json.loads(resp.read().decode("utf-8", "ignore"))
            res_list = data.get("results") or []
            if res_list and isinstance(res_list[0], dict):
                return str(res_list[0].get("html") or res_list[0].get("cleaned_html") or "")
    except Exception as exc:
        LOGGER.debug("Crawl4AI render skipped for %s: %s", url, exc)
    return ""


def compute_board_content_sha256(items: Sequence[Dict[str, Any]], raw_len: int = 0) -> str:
    sig_blob = "|".join(sorted(f"{x.get('unique_ref', '')}:{x.get('title', '')}" for x in items)) or f"empty:{raw_len}"
    return hashlib.sha256(sig_blob.encode("utf-8", "ignore")).hexdigest()


def parse_docx_dogrudan_temin_bytes(docx_bytes: bytes, url: str = "") -> Dict[str, Any]:
    """In-memory .docx ('26DT' Doğrudan Temin Alım Kaydı & Teklif Mektubu) XML parser."""
    if not docx_bytes or not docx_bytes.startswith(b"PK\x03\x04"):
        return {}
    try:
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
            if "word/document.xml" not in zf.namelist():
                return {}
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        chunks = [el.text.strip() for el in root.iter() if el.text and el.text.strip()]
        full_txt = re.sub(r"\s+", " ", " ".join(chunks)).strip()
    except Exception as exc:
        LOGGER.debug("DOCX parse warning for %s: %s", url, exc)
        return {}

    if not full_txt:
        return {}

    f_head = _fold(full_txt[:280])
    is_concluded = any(k in f_head for k in ("sonuclanan dogrudan temin", "ihale sonucu", "iptal ilani"))

    isin_adi = ""
    m_isin = re.search(
        r"İşin\s+Adı\s*[:\-]?\s*(.{6,180}?)(?:\s+Fiyat\s+Teklifinin|\s+Doğrudan\s+Temin|\s+İdarenin|\s+Son\s+Teklif|\s+Miktarı)",
        full_txt,
        flags=re.IGNORECASE,
    )
    if m_isin:
        isin_adi = m_isin.group(1).strip(" :-.")

    idare_adi = ""
    m_idare = re.search(
        r"(?:İdarenin\s+Adı|Kurum\s+Adı|İdare)\s*[:\-]?\s*(.{6,130}?)(?:\s+Doğrudan\s+Temin|\s+Adres|\s+Telefon|\s+İşin\s+Adı)",
        full_txt,
        flags=re.IGNORECASE,
    )
    if m_idare:
        idare_adi = m_idare.group(1).strip(" :-.")

    dt_no, deadline_raw, deadline_iso = _extract_dt_code_and_deadline(full_txt)
    phs, ems = _extract_contacts_tr(full_txt)
    hidden_items, is_hidden = extract_hidden_spec_items(isin_adi or url, full_txt)
    return {
        "isin_adi": isin_adi,
        "idare_adi": idare_adi,
        "dt_no": dt_no,
        "deadline_raw": deadline_raw,
        "deadline_iso": deadline_iso,
        "phones": phs,
        "emails": ems,
        "is_concluded": is_concluded,
        "hidden_spec_items": hidden_items,
        "is_hidden_spec": is_hidden,
        "text_excerpt": full_txt[:550],
    }


_BOARD_SNAP_LOCK = threading.Lock()
_LAST_BOARD_SNAPSHOTS: Dict[str, Tuple[str, int]] = {}


def get_last_board_snapshots() -> Dict[str, Tuple[str, int]]:
    with _BOARD_SNAP_LOCK:
        return dict(_LAST_BOARD_SNAPSHOTS)


def _record_board_snapshot(board_url: str, sha256_hex: str, count: int) -> None:
    if not board_url or not sha256_hex:
        return
    with _BOARD_SNAP_LOCK:
        _LAST_BOARD_SNAPSHOTS[board_url] = (sha256_hex, int(count))
def _crawl_single_dt_board(org_name: str, province: str, board_url: str, timeout_s: float = 5.5) -> List[Dict[str, Any]]:
    status, raw_bytes, ctype = _http_fetch_bytes(board_url, timeout_s=timeout_s)
    html_str = raw_bytes.decode("utf-8", "ignore") if (status == 200 and raw_bytes and "pdf" not in ctype) else ""
    found: List[Dict[str, Any]] = []
    ref_today = dt.date.today()

    def _extract_from_html(h_text: str) -> List[Dict[str, Any]]:
        rows_out: List[Dict[str, Any]] = []
        if not h_text or _LexborParser is None:
            return rows_out
        tree = _LexborParser(h_text)
        title_el = tree.css_first("title")
        page_title = (title_el.text(strip=True) if title_el else "").lower()
        if any(ab in page_title for ab in ("just a moment", "checking your browser", "attention required")):
            return rows_out
        tree.strip_tags(["header", "nav", "footer", "script", "style", "aside"])
        root = tree.css_first("main, #content, .content, .page-content, table, body")
        if root is None:
            return rows_out
        page_phs, page_ems = _extract_contacts_tr(root.text(separator=" ") or "")
        inspected_docs = 0
        for node in root.css("tr, .list-group-item, .duyuru-item, article, li"):
            txt = " ".join((node.text(separator=" ") or "").split())
            if len(txt) < 16 or len(txt) > 380:
                continue
            a_el = node.css_first("a[href]")
            href = (a_el.attributes.get("href") or "").strip() if a_el else ""
            if href.startswith(("#", "javascript:")):
                href = ""
            full_link = urljoin(board_url, href) if href else board_url
            dt_no, deadline_raw, deadline_iso = _extract_dt_code_and_deadline(txt)
            if deadline_iso and dt.date.fromisoformat(deadline_iso) < ref_today:
                continue

            doc_body = ""
            hidden_items: List[str] = []
            is_hidden = False
            # If row title looks like generic 'Muhtelif / Tadilat / Tefrişat / Mobilya' and links to .xlsx/.pdf/.docx, inspect BOQ!
            f_row = _fold(txt)
            if (
                inspected_docs < 2
                and full_link != board_url
                and full_link.lower().endswith((".xlsx", ".pdf", ".docx"))
                and not is_expired_or_concluded(tender_date_raw=deadline_raw, title=txt, url=full_link, today=ref_today)
                and any(w in f_row for w in ("mobilya", "tefrisat", "banko", "dolap", "tadilat", "muhtelif", "demirbas", "mefrusat", "kafeterya", "ahsap"))
            ):
                inspected_docs += 1
                d_st, d_bytes, _ = _http_fetch_bytes(full_link, timeout_s=3.5, max_bytes=2_500_000)
                if d_st == 200 and d_bytes:
                    meta_d: Dict[str, Any] = {}
                    if d_bytes.startswith(b"%PDF"):
                        meta_d = parse_pdf_dogrudan_temin_bytes(d_bytes, full_link)
                    elif d_bytes.startswith(b"PK\x03\x04"):
                        meta_d = parse_xlsx_boq_bytes(d_bytes, full_link) or parse_docx_dogrudan_temin_bytes(d_bytes, full_link)
                    if meta_d.get("is_concluded"):
                        continue
                    doc_body = str(meta_d.get("text_excerpt") or "")
                    hidden_items = list(meta_d.get("hidden_spec_items") or [])
                    is_hidden = bool(meta_d.get("is_hidden_spec"))
                    dt_no = dt_no or str(meta_d.get("dt_no") or "")
                    deadline_raw = deadline_raw or str(meta_d.get("deadline_raw") or "")
                    deadline_iso = deadline_iso or str(meta_d.get("deadline_iso") or "")

            if not is_valid_direct_procurement_item(txt, f"{org_name} {doc_body}", full_link, tender_date_raw=deadline_raw, today=ref_today):
                continue
            if deadline_iso and dt.date.fromisoformat(deadline_iso) < ref_today:
                continue

            if not hidden_items and doc_body:
                hidden_items, is_hidden = extract_hidden_spec_items(txt, doc_body)

            _, tier_badge = classify_buyer_ownership_tier(org_name, full_link)
            r_phs, r_ems = _extract_contacts_tr(f"{txt} {doc_body}")
            q_sum = f"🔍 Gizli Şartname: {', '.join(hidden_items)} · {txt[:130]}" if hidden_items else f"{tier_badge} · {txt[:165]}"
            rows_out.append({
                "source_key": "spider_81_il_dt",
                "source_badge": "🔍 Gizli Şartname (BOQ)" if is_hidden and hidden_items else tier_badge,
                "unique_ref": full_link if full_link != board_url else f"{board_url}#{txt[:80]}",
                "category_type": "dogrudan_temin_direkt",
                "signal_nature": "dated_live" if deadline_iso else "direct_desk",
                "hidden_spec_items": hidden_items,
                "is_hidden_spec": is_hidden,
                "ikn": dt_no or "22/D-AKTİF",
                "title": txt[:195],
                "organization": org_name,
                "contractor_name": "",
                "province": province or infer_province_from_url_or_text(board_url, f"{org_name} {txt}"),
                "district": "",
                "tender_type": "Doğrudan Temin / Direkt Alım",
                "tender_method": "Teminatsız Fiyat Teklif Mektubu (Doğrudan Alım)",
                "tender_date_raw": deadline_raw or "Aktif Teklif Toplama",
                "tender_date_iso": deadline_iso,
                "status_hint": "upcoming_urgent" if deadline_iso else "active_open",
                "quantity_summary": q_sum,
                "phones": r_phs or page_phs,
                "emails": r_ems or page_ems,
                "official_url": full_link,
                "website": f"{urlsplit(board_url).scheme}://{urlsplit(board_url).netloc}",
                "_board_url": board_url,
            })
        return rows_out

    found = _extract_from_html(html_str)
    # Automatic Crawl4AI Headless Chromium SPA Fallback for JS-rendered municipal/OSB boards
    if not found and any(js_host in board_url for js_host in ("ankara.bel.tr", "antalya.bel.tr", "adana.bel.tr", "karatay.bel.tr")):
        rendered_html = _crawl4ai_sync_render(board_url, timeout_s=min(5.5, timeout_s + 1.0))
        if rendered_html:
            html_str = rendered_html
            found = _extract_from_html(rendered_html)
    if html_str:
        _record_board_snapshot(board_url, compute_board_content_sha256(found, len(html_str)), len(found))
    return found


def crawl_institutional_dt_boards(timeout_s: float = 4.2) -> List[Dict[str, Any]]:
    targets = list(CURATED_LIVE_DT_BOARDS) + list(DEVELOPMENT_AGENCY_BOARDS)
    out: List[Dict[str, Any]] = []
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=24)
    try:
        futs = [pool.submit(_crawl_single_dt_board, org, prov, url, timeout_s) for org, prov, url in targets]
        concurrent.futures.wait(futs, timeout=11.0)
        for fut in futs:
            if fut.done():
                try:
                    out.extend(fut.result(timeout=0.05))
                except Exception as exc:
                    LOGGER.debug("DT board worker warning: %s", exc)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return out


# ---------------------------------------------------------------------------
# Vector 2: Deep Meta-Dork + PyMuPDF Spec Spider (Kamu + Yarı-Kamu + Özel)
# ---------------------------------------------------------------------------
def _query_searxng_dork(dork_q: str, searxng_url: str = "http://127.0.0.1:8088/search", timeout_s: float = 6.5) -> List[Dict[str, Any]]:
    params = urllib.parse.urlencode({"q": dork_q, "format": "json", "language": "tr-TR"})
    req = urllib.request.Request(
        f"{searxng_url}?{params}",
        headers={"Accept": "application/json", "User-Agent": "HaritalarDirectSpider/12.6"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
            return list((data.get("results") or [])[:12])
    except Exception as exc:
        LOGGER.debug("SearXNG DT dork [%s] warning: %s", dork_q, exc)
        return []


def _enrich_candidate_hit(hit: Dict[str, Any], timeout_s: float = 5.5) -> Optional[Dict[str, Any]]:
    url = str(hit.get("url") or "").strip()
    if not url or not url.startswith(("http://", "https://")):
        return None
    try:
        host = urlsplit(url).netloc.lower().replace("www.", "").split(":")[0]
    except Exception:
        return None
    if not host or any(bad in host for bad in (
        "pinterest.", "facebook.", "instagram.", "youtube.", "linkedin.", "twitter.", "x.com",
        "trendyol.", "hepsiburada.", "n11.", "sahibinden.", "amazon.", "ciceksepeti.",
        "ilan.gov.tr", "toki.gov.tr", "teminmatik.", "ihalebul.", "ekap.kik.gov.tr",
    )):
        return None
    if not host.endswith((".gov.tr", ".edu.tr", ".bel.tr", ".org.tr", ".k12.tr", ".com.tr", ".istanbul")):
        return None

    ref_today = dt.date.today()
    raw_title = _clean_text(hit.get("title") or "")
    snippet = _clean_text(hit.get("content") or "")

    # Early fast reject on expired URL month or concluded title before downloading body
    if is_expired_or_concluded(title=raw_title, body_text=snippet, url=url, today=ref_today):
        return None

    pdf_meta: Dict[str, Any] = {}
    page_phs: List[str] = []
    page_ems: List[str] = []
    body_sample = snippet

    status, content_bytes, ctype = _http_fetch_bytes(url, timeout_s=timeout_s)
    if status == 200 and content_bytes:
        if content_bytes.startswith(b"%PDF") or "application/pdf" in ctype:
            pdf_meta = parse_pdf_dogrudan_temin_bytes(content_bytes, url)
            if pdf_meta.get("is_concluded"):
                return None
            if pdf_meta.get("isin_adi"):
                raw_title = pdf_meta["isin_adi"]
            if pdf_meta.get("text_excerpt"):
                body_sample = f"{snippet} {pdf_meta['text_excerpt']}"
            page_phs = pdf_meta.get("phones") or []
            page_ems = pdf_meta.get("emails") or []
        elif content_bytes.startswith(b"PK\x03\x04") or url.lower().endswith((".docx", ".xlsx")) or "officedocument" in ctype:
            pdf_meta = parse_xlsx_boq_bytes(content_bytes, url) or parse_docx_dogrudan_temin_bytes(content_bytes, url)
            if not pdf_meta or pdf_meta.get("is_concluded"):
                return None
            if pdf_meta.get("isin_adi"):
                raw_title = pdf_meta["isin_adi"]
            if pdf_meta.get("text_excerpt"):
                body_sample = f"{snippet} {pdf_meta['text_excerpt']}"
            page_phs = pdf_meta.get("phones") or []
            page_ems = pdf_meta.get("emails") or []
        else:
            html_s = content_bytes.decode("utf-8", "ignore")
            extracted_txt = ""
            if _trafilatura is not None:
                try:
                    extracted_txt = _trafilatura.extract(html_s, include_tables=True) or ""
                except Exception as exc:
                    LOGGER.debug("trafilatura extract warning on %s: %s", url, exc)
            if not extracted_txt:
                extracted_txt = _clean_text(html_s)[:6500]
            body_sample = f"{snippet} {extracted_txt[:6500]}"
            page_phs, page_ems = _extract_contacts_tr(extracted_txt)

            # Follow embedded .pdf / .xlsx / .docx attachment on institutional wrapper pages (e.g. MEB / Univ / Bel)
            m_att = re.search(
                r'href=["\']([^"\']+\.(?:pdf|xlsx|docx)(?:\?[^"\']*)?)["\']',
                html_s,
                flags=re.IGNORECASE,
            )
            if m_att:
                att_url = urljoin(url, html_mod.unescape(m_att.group(1).strip()))
                if not is_expired_or_concluded(url=att_url, today=ref_today):
                    a_st, a_bytes, _ = _http_fetch_bytes(att_url, timeout_s=min(3.5, timeout_s), max_bytes=2_600_000)
                    if a_st == 200 and a_bytes:
                        if a_bytes.startswith(b"%PDF"):
                            pdf_meta = parse_pdf_dogrudan_temin_bytes(a_bytes, att_url)
                        elif a_bytes.startswith(b"PK\x03\x04"):
                            pdf_meta = parse_xlsx_boq_bytes(a_bytes, att_url) or parse_docx_dogrudan_temin_bytes(a_bytes, att_url)
                        if pdf_meta.get("is_concluded"):
                            return None
                        if pdf_meta.get("isin_adi"):
                            raw_title = f"{raw_title} — {pdf_meta['isin_adi']}"[:200]
                        if pdf_meta.get("text_excerpt"):
                            body_sample = f"{body_sample} {pdf_meta['text_excerpt']}"
                        page_phs = sorted(set(page_phs) | set(pdf_meta.get("phones") or []))
                        page_ems = sorted(set(page_ems) | set(pdf_meta.get("emails") or []))

    dt_no = pdf_meta.get("dt_no") or ""
    deadline_raw = pdf_meta.get("deadline_raw") or ""
    deadline_iso = pdf_meta.get("deadline_iso") or ""
    if not dt_no or not deadline_iso:
        d_code, d_raw, d_iso = _extract_dt_code_and_deadline(f"{raw_title} {body_sample} {url}")
        dt_no = dt_no or d_code
        deadline_raw = deadline_raw or d_raw
        deadline_iso = deadline_iso or d_iso

    if not is_valid_direct_procurement_item(raw_title, body_sample, url, tender_date_raw=deadline_raw, today=ref_today):
        return None
    if is_expired_or_concluded(
        tender_date_iso=deadline_iso,
        tender_date_raw=deadline_raw,
        title=raw_title,
        body_text=body_sample,
        url=url,
        today=ref_today,
    ):
        return None

    s_phs, s_ems = _extract_contacts_tr(snippet, host)
    phones = sorted(set(page_phs) | set(s_phs))[:4]
    emails = prioritize_procurement_emails(set(page_ems) | set(s_ems), host)[:6]

    org = pdf_meta.get("idare_adi") or ""
    if not org:
        if "meb.gov.tr" in host:
            sub = host.split(".")[0].upper()
            org = f"T.C. MİLLİ EĞİTİM BAKANLIĞI — {sub} OKUL / KURUM DOĞRUDAN TEMİN BİRİMİ"
        elif "saglik.gov.tr" in host:
            org = f"T.C. SAĞLIK BAKANLIĞI — {host.split('.')[0].upper()} SATIN ALMA BİRİMİ"
        elif "bel.tr" in host:
            org = f"{host.split('.')[0].upper()} BELEDİYE BAŞKANLIĞI — DOĞRUDAN TEMİN BİRİMİ"
        elif "edu.tr" in host:
            org = f"{host.replace('.edu.tr', '').split('.')[-1].upper()} ÜNİVERSİTESİ — SATINALMA / DOĞRUDAN TEMİN"
        else:
            org = raw_title.split("|")[-1].split(" - ")[-1].strip() if ("|" in raw_title or " - " in raw_title) else host.upper()
    prov = infer_province_from_url_or_text(url, f"{org} {raw_title} {body_sample}")
    tier_code, tier_badge = classify_buyer_ownership_tier(org, url)
    hidden_items, is_hidden = extract_hidden_spec_items(raw_title, body_sample)
    q_sum = (
        f"🔍 Gizli Şartname: {', '.join(hidden_items)} · {body_sample[:140]}"
        if is_hidden and hidden_items
        else (body_sample[:210] if body_sample else raw_title)
    )

    return {
        "source_key": "spider_81_il_dt",
        "source_badge": (
            "26DT Resmi Doğrudan Temin"
            if dt_no.startswith(("26DT", "27DT"))
            else ("🔍 Gizli Şartname (BOQ)" if is_hidden and hidden_items else tier_badge)
        ),
        "unique_ref": dt_no or url,
        "category_type": "dogrudan_temin_direkt",
        "signal_nature": "dated_live" if (deadline_iso or dt_no.startswith(("26DT", "27DT"))) else "direct_desk",
        "hidden_spec_items": hidden_items,
        "is_hidden_spec": is_hidden,
        "ikn": dt_no or ("RFQ-ÖZEL" if tier_code == "ozel_holding" else "22/D-TEKLİF"),
        "title": raw_title[:200],
        "organization": org[:130],
        "contractor_name": "",
        "province": prov,
        "district": "",
        "tender_type": "Kurumsal Teklif İsteme (RFQ)" if tier_code != "kamu" else "Doğrudan Temin / Piyasa Fiyat Araştırması",
        "tender_method": "Doğrudan Teklif Mektubu / Satın Alma Masası" if tier_code != "kamu" else "4734 Md. 22/d Doğrudan Temin (Fiyat Teklif Mektubu)",
        "tender_date_raw": deadline_raw or "Aktif Teklif Toplama",
        "tender_date_iso": deadline_iso,
        "status_hint": "upcoming_urgent" if deadline_iso else "active_open",
        "quantity_summary": q_sum,
        "phones": phones,
        "emails": emails,
        "official_url": url,
        "website": f"https://{host}",
    }


# ---------------------------------------------------------------------------
# Engine 4: Winning Contractor & Fresh Superstructure Subcontract Radar
# ---------------------------------------------------------------------------
_CONTRACTOR_ENTITY_RE = re.compile(
    r"(?:Yüklenici(?:\s+Firma)?|İhaleyi\s+Kazanan(?:\s+Firma)?|Sözleşme\s+İmzalanan(?:\s+Firma)?|Müteahhit(?:\s+Firma)?)\s*[:\-]?\s*"
    r"([A-ZÇĞİÖŞÜ0-9][A-Za-zÇĞİÖŞÜçğıöşü0-9\s.&\-]{3,90}?(?:İNŞAAT|İnşaat|YAPI|Yapı|TAAHHÜT|Taahhüt|MÜHENDİSLİK|Mühendislik|MİMARLIK|Mimarlık|GRUP|Grup|HOLDİNG|Holding)[A-Za-zÇĞİÖŞÜçğıöşü0-9\s.&\-]{0,45}?(?:A\.?\s*Ş\.?|AŞ|LTD\.?\s*ŞTİ\.?|ANONİM\s+ŞİRKETİ|LİMİTED\s+ŞİRKETİ)?)",
    flags=re.IGNORECASE,
)

_INLINE_CORP_SUFFIX_RE = re.compile(
    r"\b([A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü0-9.&\-]{1,28}(?:\s+[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü0-9.&\-]{1,28}){0,4}\s+"
    r"(?:İNŞAAT|İnşaat|YAPI|Yapı|TAAHHÜT|Taahhüt|MÜHENDİSLİK|Mühendislik)"
    r"(?:\s+(?:Sanayi|SANAYİ|San\.?|Ticaret|TİCARET|Tic\.?|Taahhüt|TAAHHÜT|Turizm|TURİZM|Yatırım|YATIRIM|ve|VE)){0,5}"
    r"\s+(?:A\.?\s*Ş\.?|AŞ|Ltd\.?\s*Şti\.?|LTD\.?\s*ŞTİ\.?))",
)

_HEADLINE_WINNER_RE = re.compile(
    r"(?:[:\-]\s*|\b)([A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü0-9.&\-]{1,24}(?:\s+[A-ZÇĞİÖŞÜ][A-Za-zÇĞİÖŞÜçğıöşü0-9.&\-]{1,24}){0,2}\s+"
    r"(?:İNŞAAT|İnşaat|YAPI|Yapı|TAAHHÜT|Taahhüt|GRUP|Grup))"
    r"(?=\s+(?:[\d,.]+\s*(?:Milyar|Milyon|milyar|milyon)|İhalesi|ihalesi|İhaleyi|ihaleyi|ile\s+|kazandı|Kazandı)|\s*[.!|]|$)"
)

_BAD_CONTRACTOR_TOKENS: Tuple[str, ...] = (
    "bakanligi", "belediyesi", "mudurlugu", "universitesi", "baskanligi", "valiligi",
    "muhendislik hizmetleri", "insaat hukuku", "kentsel donusum", "toplu konut",
    "sozlesme", "imzaladi", "imzalandi", "devlet hastanesi", "sehir hastanesi",
    "ihale ", "ihalesi", "ihaleyi", "yeni ",
)


def _valid_contractor_candidate(cand: str) -> str:
    c = re.sub(r"\s+", " ", cand).strip(" :-.,;\"'()[]|")
    # Trim leading Turkish prepositions/verbs if captured
    c = re.sub(r"^(?:ardından|sonucunda|tarafından|şirket\s+aldı|ihalesini|ihaleyi|ile)\s+", "", c, flags=re.IGNORECASE).strip()
    fc = _fold(c)
    if not (6 <= len(c) <= 120):
        return ""
    if any(bad in fc for bad in _BAD_CONTRACTOR_TOKENS):
        return ""
    return c


def extract_winning_contractor_name(text: str) -> str:
    """Extracts the winning corporate construction contractor name from Turkish contract award notices."""
    if not text:
        return ""
    cleaned = re.sub(r"\s+", " ", text).strip()
    f_low = _fold(cleaned)
    if not any(k in f_low for k in ("sozlesme", "kazand", "yuklenici", "ihale sonuc", "yer teslimi", "aldi")):
        return ""

    for rx in (_CONTRACTOR_ENTITY_RE, _INLINE_CORP_SUFFIX_RE, _HEADLINE_WINNER_RE):
        for m in rx.finditer(cleaned):
            v = _valid_contractor_candidate(m.group(1))
            if v:
                return v
    return ""


def harvest_awarded_construction_winners(
    searxng_url: str = "http://127.0.0.1:8088/search",
    timeout_s: float = 6.0,
) -> List[Dict[str, Any]]:
    """Harvests (A) newly awarded building/hospital/school/hotel/housing construction contracts
    with extracted winning contractor company names, and (B) fresh Q4-2026 TOKİ mobilization-stage
    superstructure projects (strictly <= 110 days old) currently procuring reception desks,
    coffee corners, doors, and fixed interior woodwork.
    """
    out: List[Dict[str, Any]] = []
    ref_today = dt.date.today()
    cutoff_recent = ref_today - dt.timedelta(days=115)

    # Part A: Fresh Q4 TOKİ Superstructure Mobilization Projects (/degerlendirme-asamasindaki-ihaleler <= 115 days)
    st_toki, b_toki, _ = _http_fetch_bytes("https://www.toki.gov.tr/degerlendirme-asamasindaki-ihaleler", timeout_s=timeout_s)
    if st_toki == 200 and b_toki and _LexborParser is not None:
        tree = _LexborParser(b_toki.decode("utf-8", "ignore"))
        added_toki_mob = 0
        for tr_node in tree.css("tr"):
            tds = tr_node.css("td")
            if len(tds) < 4:
                continue
            seq_s = (tds[0].text(strip=True) or "")
            if not seq_s.isdigit():
                continue
            proj_title = " ".join((tds[1].text(separator=" ") or "").split())
            konut_s = (tds[2].text(strip=True) or "")
            dt_raw = " ".join((tds[3].text(separator=" ") or "").split())
            dt_iso = parse_any_tr_date_iso(dt_raw)
            if not dt_iso:
                continue
            try:
                d_obj = dt.date.fromisoformat(dt_iso)
            except ValueError:
                continue
            # Strictly keep ONLY fresh mobilization window (within last 115 days), drop older ones
            if d_obj < cutoff_recent:
                continue
            f_p = _fold(proj_title)
            if any(k in f_p for k in ("genel altyapi", "atiksu", "dere islahi")) and not any(
                b in f_p for b in ("konut", "isyeri", "dukkan", "ticaret", "okul", "hastane", "sosyal tesis", "bina")
            ):
                continue
            prov = infer_province_from_url_or_text("", proj_title) or "Ankara"
            qty_desc = (
                f"🏆 Yeni Şantiye Kurulum & Alt Yüklenici Penceresi · {konut_s} Bağımsız Bölüm (Blok Giriş Bankoları, Sosyal Tesis Kahve Alanı & Sabit Mobilya)"
                if konut_s.isdigit()
                else "🏆 Yeni Şantiye Kurulum & Alt Yüklenici Penceresi · Üstyapı Banko, Sosyal Tesis Kahve Alanı & Sabit Ahşap İmalat"
            )
            out.append({
                "source_key": "awarded_mobilization_radar",
                "source_badge": "🏆 Yeni Şantiye / Taşeron Penceresi",
                "unique_ref": f"toki_mob_{dt_iso}_{proj_title[:90]}",
                "category_type": "taseron_muteahhit",
                "signal_nature": "awarded_winner",
                "ikn": f"ŞANTİYE-{dt_iso[:7]}",
                "title": proj_title,
                "organization": "TOKİ Yeni Sözleşme / Değerlendirme Aşaması Üstyapı Şantiyesi",
                "contractor_name": "",
                "province": prov,
                "district": "",
                "tender_type": "Yeni Kurulan Üstyapı Şantiyesi — Alt Yüklenici Tedarik",
                "tender_method": "Ana Yüklenici Teknik Ofis & Satın Alma Teklifi",
                "tender_date_raw": f"İhale Açılış: {dt_raw} (Aktif Taşeron Seçimi)",
                "tender_date_iso": "",
                "status_hint": "awarded_subcontract",
                "quantity_summary": qty_desc,
                "phones": ["+903125652000"],
                "emails": [],
                "official_url": "https://www.toki.gov.tr/degerlendirme-asamasindaki-ihaleler",
                "website": "https://www.toki.gov.tr",
            })
            added_toki_mob += 1
            if added_toki_mob >= 16:
                break

    # Part B: Live Contract Award & Winning Contractor OSINT (2026 Active Superstructure Awards)
    winner_dorks = (
        'ihalesini kazandi insaat hastane okul hizmet binasi konut 2026',
        'ihaleyi kazandi insaat hizmet binasi hastane konut otel 2026',
        'sozlesme imzalandi insaat a.s. bina konut hastane kampus 2026',
        'sozlesme imzalanmistir yuklenici insaat hastane okul bina 2026',
    )
    seen_u: Set[str] = set()
    for wq in winner_dorks:
        params = urllib.parse.urlencode({"q": wq, "format": "json", "language": "tr-TR"})
        req = urllib.request.Request(
            f"{searxng_url}?{params}",
            headers={"Accept": "application/json", "User-Agent": "HaritalarWinnerRadar/12.9"},
        )
        try:
            with urllib.request.urlopen(req, timeout=min(5.5, timeout_s)) as r:
                hits = (json.loads(r.read().decode("utf-8", "ignore")).get("results") or [])[:10]
        except Exception as exc:
            LOGGER.debug("Winner radar dork [%s] warning: %s", wq, exc)
            hits = []

        for h in hits:
            u = str(h.get("url") or "").strip()
            if not u or u in seen_u:
                continue
            seen_u.add(u)
            t_s = _clean_text(h.get("title") or "")
            c_s = _clean_text(h.get("content") or "")
            blob = f"{t_s} {c_s}"
            f_b = _fold(blob)
            if "2026" not in f_b and "2027" not in f_b:
                continue
            if not any(b in f_b for b in ("hastane", "okul", "universite", "otel", "konut", "hizmet binasi", "sosyal tesis", "kampus", "kultur merkezi", "bina", "tesis")):
                continue
            if any(bad in f_b for bad in ("tercume", "avukat", "dava", "yargitay", "asfalt", "kanalizasyon", "demiryolu", "atik su", "aritma")):
                continue
            winner = extract_winning_contractor_name(blob)
            if not winner:
                continue
            prov = infer_province_from_url_or_text(u, blob) or "Türkiye Geneli"
            phs, ems = _extract_contacts_tr(blob)
            out.append({
                "source_key": "awarded_winner_osint",
                "source_badge": f"🏆 Kazanan: {winner[:34]}",
                "unique_ref": f"winner_{winner}_{u[:70]}",
                "category_type": "taseron_muteahhit",
                "signal_nature": "awarded_winner",
                "ikn": "SÖZLEŞME-YENİ",
                "title": t_s[:195],
                "organization": winner,
                "contractor_name": winner,
                "province": prov,
                "district": "",
                "tender_type": "İhaleyi Yeni Kazanan Ana Yüklenici (Sıcak Taşeron İşleri)",
                "tender_method": "Kazanan Müteahhit Satın Alma / Teknik Ofis Teklifi",
                "tender_date_raw": "Yeni Sözleşme / Şantiye Başlangıcı",
                "tender_date_iso": "",
                "status_hint": "awarded_subcontract",
                "quantity_summary": f"🏆 Kazanan Yüklenici: {winner} · {c_s[:160]}",
                "phones": phs,
                "emails": ems,
                "official_url": u,
                "website": "",
            })
    return out


def crawl_deep_dork_dogrudan_temin(
    searxng_url: str = "http://127.0.0.1:8088/search",
    timeout_s: float = 6.0,
) -> List[Dict[str, Any]]:
    candidates_by_url: Dict[str, Dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(_query_searxng_dork, dq, searxng_url, timeout_s) for dq in DEEP_DOGRUDAN_TEMIN_DORKS]
        for fut in concurrent.futures.as_completed(futs):
            for hit in fut.result():
                u = str(hit.get("url") or "").strip()
                if u and u not in candidates_by_url:
                    candidates_by_url[u] = hit

    ref_today = dt.date.today()
    prioritized: List[Dict[str, Any]] = []
    for u, h in candidates_by_url.items():
        if is_expired_or_concluded(
            title=str(h.get("title") or ""),
            body_text=str(h.get("content") or ""),
            url=u,
            today=ref_today,
        ):
            continue
        f_pre = _fold(f"{h.get('title', '')} {h.get('content', '')} {u}")
        if any(bad in f_pre for bad in ("pinterest", "nedir", "yonetmelik", "genelge", "faaliyet raporu", "morg")):
            continue
        if any(good in f_pre for good in ("26dt", "27dt", "dogrudan", "teklif", "mobilya", "tefrisat", "banko", "dolap", "tadilat", "ahsap", "kafeterya")):
            prioritized.append(h)

    results: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as inspect_pool:
        futs2 = [inspect_pool.submit(_enrich_candidate_hit, h, min(3.8, timeout_s)) for h in prioritized[:24]]
        for fut in concurrent.futures.as_completed(futs2):
            try:
                rec = fut.result()
                if rec:
                    results.append(rec)
            except Exception as exc:
                LOGGER.debug("Deep DT candidate inspect warning: %s", exc)
    return results


# ---------------------------------------------------------------------------
# Vector 3: All-81-Province 3-Tier Direct Purchasing Web (Kamu + Yarı-Kamu + Özel/Holding)
# ---------------------------------------------------------------------------
def harvest_81_province_3tier_direct_desks(
    conn: sqlite3.Connection,
    *,
    allow_live_crawl: bool = False,
) -> List[Dict[str, Any]]:
    """Builds a balanced nationwide 81-province Direct Purchasing & Doğrudan Temin
    network covering:
      1. Verified Holdings & Multi-Site Enterprises (KoçZer, Sabancı/Pratis, Zorlu, Eczacıbaşı, Borusan, Sanko, Arkas, Yaşar, Kibar, TUSAŞ, Medicana, Medical Park, Memorial)
      2. Yarı-Kamu / Semi-Public Direct Buyers (BELTUR, BURFAŞ, İSO/İTO, BTSO, ASO, OSB Müdürlükleri, Teknopark A.Ş.'ler, Ticaret/Sanayi Odaları)
      3. 81-Province Private BIST/Industrial Factories, Private Hospitals, 5★ Hotels, Universities & Municipal 22/d Desks from 1.73M SQLite + GitHub registries.
    """
    records: List[Dict[str, Any]] = []
    crawl_targets: List[int] = []

    # Part A: Curated Holdings, Mega-Enterprises & Semi-Public Direct Hubs
    for hub in VERIFIED_PRIVATE_AND_SEMIPUBLIC_DIRECT_HUBS:
        is_priv = hub["tier"] == "ozel_holding"
        src_key = "private_holding_direct" if is_priv else "semi_public_direct"
        badge = "💼 Holding & Özel Sektör Direkt Alım" if is_priv else "🏢 Yarı-Kamu / OSB / Teknopark / İştirak A.Ş."
        rec: Dict[str, Any] = {
            "source_key": src_key,
            "source_badge": badge,
            "unique_ref": f"direct_hub_{hub['website']}",
            "category_type": "dogrudan_temin_direkt",
            "ikn": "HOLDİNG-RFQ" if is_priv else "3-TEKLİF-DİREKT",
            "title": hub["scope"],
            "organization": hub["name"],
            "contractor_name": "",
            "province": hub["city"],
            "district": "",
            "tender_type": "Özel Sektör Kurumsal Direkt Satın Alma" if is_priv else "Yarı-Kamu İstisna Direkt Alım (3 Teklif)",
            "tender_method": "Tedarikçi Kayıt & Doğrudan Fiyat Teklifi (RFQ)",
            "tender_date_raw": "Aktif Kurumsal Satın Alma Masası",
            "tender_date_iso": "",
            "status_hint": "active_open",
            "quantity_summary": hub["scope"],
            "phones": [],
            "emails": [],
            "official_url": hub["portal_url"],
            "website": hub["website"],
        }
        if allow_live_crawl:
            crawl_targets.append(len(records))
        records.append(rec)

    if allow_live_crawl and crawl_targets:
        def _crawl_hub(idx: int) -> Tuple[int, List[str], List[str]]:
            r_obj = records[idx]
            dom = urlsplit(str(r_obj["website"])).netloc.lower().replace("www.", "").split(":")[0]
            st, b_raw, _ = _http_fetch_bytes(str(r_obj["official_url"]), timeout_s=4.5, max_bytes=220_000)
            if st != 200 or not b_raw:
                st, b_raw, _ = _http_fetch_bytes(str(r_obj["website"]), timeout_s=4.5, max_bytes=220_000)
            if st != 200 or not b_raw:
                return idx, [], []
            html_s = b_raw.decode("utf-8", "ignore")
            mailtos = " ".join(re.findall(r"mailto:([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,12})", html_s, flags=re.IGNORECASE))
            phs, ems = _extract_contacts_tr(_clean_text(html_s) + " " + mailtos)
            if dom:
                ems = [e for e in ems if e.split("@", 1)[-1] == dom or e.split("@", 1)[-1].endswith("." + dom)]
            return idx, phs, ems

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
            for idx, c_phs, c_ems in pool.map(_crawl_hub, crawl_targets):
                if c_phs:
                    records[idx]["phones"] = c_phs
                if c_ems:
                    records[idx]["emails"] = c_ems
                if c_phs or c_ems:
                    records[idx]["_enriched_1_73m"] = True

    # Part B: 81-Province Nationwide Direct Purchasing Desks across Private Enterprises, Semi-Public & Public 22/d
    has_fts = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='places_fts'"
    ).fetchone()
    if not has_fts:
        return records

    fts_vectors = [
        # 1. Private Sector: Holdings, BIST Factories, Pharma, Private Hospitals & 5★ Hotels
        (
            '"holding" OR "fabrika" OR "sanayi" AND "anonim"',
            "private_holding_direct",
            "💼 Özel Sektör & Fabrika Direkt Satın Alma",
            "HOLDİNG-DİREKT",
            "Merkez Satın Alma & İdari İşler Direktörlüğü",
        ),
        (
            '"ozel" AND "hastanesi"',
            "private_holding_direct",
            "💼 Özel Hastane Merkez Satın Alma",
            "ÖZEL-SAĞLIK-RFQ",
            "Başhekimlik İdari İşler & Merkez Satın Alma Birimi",
        ),
        (
            '"otel" OR "hotel" OR "resort" AND "turizm"',
            "private_holding_direct",
            "💼 Otel & Kongre Tesisi Direkt Satın Alma",
            "OTEL-TEFRİŞAT-RFQ",
            "Otel Yatırım, Renovasyon & Teknik Satın Alma Müdürlüğü",
        ),
        # 2. Yarı-Kamu: OSB, TSO, Teknopark
        (
            '"organize" AND "sanayi"',
            "semi_public_direct",
            "🏢 OSB Müdürlüğü Direkt Alım (4734 İstisna)",
            "OSB-3-TEKLİF",
            "OSB Bölge Müdürlüğü 3-Teklif Doğrudan Satın Alma Komisyonu",
        ),
        (
            '"ticaret" AND "odasi"',
            "semi_public_direct",
            "🏢 Ticaret / Sanayi Odası Direkt Alım",
            "ODA-3-TEKLİF",
            "Oda Genel Sekreterliği İdari İşler ve Satın Alma Birimi",
        ),
        (
            '"teknopark" OR "teknokent"',
            "semi_public_direct",
            "🏢 Teknopark Yönetici A.Ş. Direkt Satın Alma",
            "TEKNOPARK-RFQ",
            "Teknopark Yönetici A.Ş. Tesis & Doğrudan Satın Alma Birimi",
        ),
        # 3. Resmi Kamu 22/d: Üniversiteler & Belediyeler (81 İl Yayılımı)
        (
            '"universitesi" OR "rektorlugu"',
            "direct_desk_81_il",
            "🏛 Üniversite 4734 Md. 22/d Doğrudan Temin",
            "22/D-ÜNİVERSİTE",
            "İdari ve Mali İşler / Yapı İşleri 4734 Md. 22/d Doğrudan Temin Birimi",
        ),
        (
            '"belediyesi" OR "belediye baskanligi"',
            "direct_desk_81_il",
            "🏛 Belediye Destek Hizm. 4734 Md. 22/d Doğrudan Temin",
            "22/D-BELEDİYE",
            "Destek Hizmetleri Müdürlüğü 4734 Md. 22/d Doğrudan Temin Birimi",
        ),
    ]

    seen_keys: Set[str] = {
        urlsplit(x["website"]).netloc.lower().replace("www.", "") for x in VERIFIED_PRIVATE_AND_SEMIPUBLIC_DIRECT_HUBS
    }
    prov_vec_quota: Dict[str, int] = {}

    # Part B-0: Direct Verified Satın Alma / Tedarik Mailbox Pass across 1.73M SQLite (Corporate, Industrial, Hospital, Hotel & Construction)
    try:
        proc_rows = conn.execute(
            """
            SELECT p.name, p.category, p.website, m.province, m.district, m.emails, m.phones
            FROM place_meta m
            JOIN places p ON p.id = m.place_id
            WHERE (
                m.emails LIKE '%satinalma%@%'
                OR m.emails LIKE '%purchasing%@%'
                OR m.emails LIKE '%procurement%@%'
                OR m.emails LIKE '%tedarik%@%'
                OR m.emails LIKE '%ihale%@%'
            )
            AND m.phones != '[]'
            ORDER BY p.confidence DESC
            LIMIT 220
            """
        ).fetchall()
    except sqlite3.Error:
        proc_rows = []

    added_proc_desks = 0
    for r_name, r_cat, r_web, r_prov, r_dist, raw_em, raw_ph in proc_rows:
        name_s = str(r_name or "").strip()
        f_nm = _fold(f"{name_s} {r_cat}")
        if any(skip in f_nm for skip in (
            "taksi", "duragi", "bufe", "eczane", "market", "emlak", "kuafor", "berber",
            "lokanta", "kebap", "doner", "kafe", "cafe", "kahvehane", "otopark",
            "spor kulubu", "dernegi", "nalbur", "geri donusum", "hurda", "satinalma dunyasi",
        )):
            continue
        if not any(corp_kw in f_nm for corp_kw in (
            "sanayi", "uretim", "fabrika", "holding", "anonim", "insaat", "yapi", "muhendislik",
            "mimarlik", "hastane", "saglik", "tip", "ilac", "otel", "hotel", "turizm",
            "universite", "kolej", "okul", "belediye", "organize", "teknopark", "lojistik",
            "enerji", "otomotiv", "tekstil", "mobilya", "makina", "metal", "gida san", "kimya",
        )):
            continue
        dom = urlsplit(str(r_web or "")).netloc.lower().replace("www.", "")
        ems = prioritize_procurement_emails(
            [
                str(e).lower()
                for e in catalog._loads_list(raw_em)
                if is_usable_commercial_email(e) and not str(e).lower().endswith(".kep.tr")
            ],
            dom,
        )
        if not ems or not is_procurement_email(ems[0]):
            continue
        phs = [
            p for p in (phone_normalize(str(x)) for x in catalog._loads_list(raw_ph))
            if p and p.startswith("+90") and len(p) == 13
        ]
        if not phs:
            continue
        u_tier, _ = classify_buyer_ownership_tier(name_s, str(r_web or ""))
        if u_tier == "ozel_holding":
            corp_ems = [e for e in ems if not e.endswith(("@gmail.com", "@hotmail.com", "@yahoo.com", "@outlook.com", "@yandex.com"))]
            if not corp_ems or not is_procurement_email(corp_ems[0]):
                continue
            ems = prioritize_procurement_emails(corp_ems, dom)
            p_src_key = "private_holding_direct"
            p_badge = "🎯 Doğrulanmış Satın Alma Birimi (Özel Sektör)"
            p_ikn = "SATINALMA-RFQ"
            p_dept = "Doğrudan Satın Alma & Tedarik Müdürlüğü"
        elif u_tier == "yari_kamu":
            p_src_key = "semi_public_direct"
            p_badge = "🎯 Doğrulanmış Satın Alma Birimi (Yarı-Kamu)"
            p_ikn = "3-TEKLİF-SATINALMA"
            p_dept = "Satın Alma ve İdari İşler Müdürlüğü"
        else:
            p_src_key = "direct_desk_81_il"
            p_badge = "🎯 Doğrulanmış Satın Alma Birimi (Kamu 22/d)"
            p_ikn = "22/D-SATINALMA"
            p_dept = "Satın Alma & 4734 Md. 22/d Doğrudan Temin Birimi"

        dedup_key = dom if len(dom) >= 5 else f_nm
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        prov_canon = infer_province_from_url_or_text(str(r_web or ""), f"{r_prov} {name_s}") or str(r_prov or "İstanbul")
        dist_s = str(r_dist or "").strip()
        loc_lbl = f"{dist_s}, {prov_canon}" if dist_s else prov_canon
        nace_code, nace_title = catalog.resolve_nace(str(r_cat or ""), name_s)
        host_disp = dom or ems[0].split("@")[-1]
        records.append({
            "source_key": p_src_key,
            "source_badge": p_badge,
            "unique_ref": f"dt3tier_proc_{dedup_key}",
            "category_type": "dogrudan_temin_direkt",
            "ikn": p_ikn,
            "title": f"{name_s} ({loc_lbl}) — {p_dept}",
            "organization": name_s,
            "contractor_name": "",
            "province": prov_canon,
            "district": dist_s,
            "tender_type": "Kurumsal Direkt Alım (RFQ)" if p_src_key != "direct_desk_81_il" else "4734 Md. 22/d Doğrudan Temin Masası",
            "tender_method": "Doğrudan Satın Alma & Fiyat Teklif Mektubu (Teminatsız)",
            "tender_date_raw": "Aktif Satın Alma Birimi",
            "tender_date_iso": "",
            "status_hint": "active_open",
            "quantity_summary": f"Faaliyet: {nace_title} (NACE {nace_code}) · Konum: {loc_lbl} · Doğrudan Birim: {ems[0]} ({host_disp})",
            "phones": phs[:4],
            "emails": ems[:6],
            "official_url": str(r_web or "") or f"https://{host_disp}",
            "website": str(r_web or ""),
            "_enriched_1_73m": True,
        })
        added_proc_desks += 1
        if added_proc_desks >= 36:
            break

    for fts_q, src_key, badge_lbl, ikn_tag, unit_dept_desc in fts_vectors:
        try:
            rows = conn.execute(
                """
                WITH hits AS (
                    SELECT rowid FROM places_fts WHERE places_fts MATCH ? LIMIT 900
                )
                SELECT p.name, p.category, p.website, m.province, m.district, m.emails, m.phones
                FROM hits h
                JOIN places p ON p.rowid = h.rowid
                JOIN place_meta m ON m.place_id = p.id
                WHERE m.phones != '[]' AND m.emails != '[]'
                ORDER BY (
                    CASE WHEN lower(m.emails) LIKE '%satinalma%'
                           OR lower(m.emails) LIKE '%purchasing%'
                           OR lower(m.emails) LIKE '%procurement%'
                           OR lower(m.emails) LIKE '%tedarik%'
                           OR lower(m.emails) LIKE '%ihale%'
                         THEN 1 ELSE 0 END
                ) DESC, p.confidence DESC
                LIMIT 150
                """,
                (fts_q,),
            ).fetchall()
        except sqlite3.Error as exc:
            LOGGER.debug("3-tier direct desk FTS query warning: %s", exc)
            rows = []

        added_for_vec = 0
        for r_name, r_cat, r_web, r_prov, r_dist, raw_em, raw_ph in rows:
            name_s = str(r_name or "").strip()
            f_nm = _fold(name_s)
            if any(skip in f_nm for skip in (
                "taksi", "duragi", "bufe", "eczane", "market", "emlak", "kuafor", "berber",
                "lokanta", "kebap", "doner", "otopark", "spor kulubu", "dernegi", "nalbur", "hirdavat",
            )):
                continue

            dom = urlsplit(str(r_web or "")).netloc.lower().replace("www.", "")
            ems = prioritize_procurement_emails(
                [
                    str(e).lower()
                    for e in catalog._loads_list(raw_em)
                    if is_usable_commercial_email(e) and not str(e).lower().endswith(".kep.tr")
                ],
                dom,
            )
            phs = [
                p for p in (phone_normalize(str(x)) for x in catalog._loads_list(raw_ph))
                if p and p.startswith("+90") and len(p) == 13
            ]
            if not ems or not phs:
                continue

            # For private companies, prefer corporate domain emails (not @gmail/@hotmail) so quality stays Tier-A
            if src_key == "private_holding_direct":
                corp_ems = [e for e in ems if not e.endswith(("@gmail.com", "@hotmail.com", "@yahoo.com", "@outlook.com", "@yandex.com"))]
                if not corp_ems:
                    continue
                ems = prioritize_procurement_emails(corp_ems, dom)

            prov_canon = infer_province_from_url_or_text(str(r_web or ""), f"{r_prov} {name_s}") or str(r_prov or "İstanbul")
            q_key = f"{ikn_tag}|{prov_canon}"
            if prov_vec_quota.get(q_key, 0) >= 2:
                continue

            dedup_key = dom if len(dom) >= 5 else f_nm
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            prov_vec_quota[q_key] = prov_vec_quota.get(q_key, 0) + 1

            row_src_key = src_key
            row_badge = badge_lbl
            row_ikn = ikn_tag
            if ikn_tag == "22/D-ÜNİVERSİTE":
                u_tier, _ = classify_buyer_ownership_tier(name_s, str(r_web or ""))
                if u_tier == "yari_kamu":
                    row_src_key = "semi_public_direct"
                    row_badge = "🏢 Vakıf Üniversitesi Direkt Satın Alma"
                    row_ikn = "VAKIF-ÜNİV-RFQ"

            dist_s = str(r_dist or "").strip()
            loc_lbl = f"{dist_s}, {prov_canon}" if dist_s else prov_canon
            nace_code, nace_title = catalog.resolve_nace(str(r_cat or ""), name_s)
            host_disp = dom or ems[0].split("@")[-1]
            specific_title = f"{name_s} ({loc_lbl}) — {unit_dept_desc}"
            specific_scope = f"Faaliyet: {nace_title} (NACE {nace_code}) · Konum: {loc_lbl} · Kanal: {unit_dept_desc} ({host_disp})"

            records.append({
                "source_key": row_src_key,
                "source_badge": row_badge,
                "unique_ref": f"dt3tier_{dedup_key}",
                "category_type": "dogrudan_temin_direkt",
                "ikn": row_ikn,
                "title": specific_title,
                "organization": name_s,
                "contractor_name": "",
                "province": prov_canon,
                "district": dist_s,
                "tender_type": "Kurumsal Direkt Alım (RFQ)" if row_src_key != "direct_desk_81_il" else "4734 Md. 22/d Doğrudan Temin Masası",
                "tender_method": "Doğrudan Satın Alma & Fiyat Teklif Mektubu (Teminatsız)",
                "tender_date_raw": "Aktif Doğrudan Alım Masası",
                "tender_date_iso": "",
                "status_hint": "active_open",
                "quantity_summary": specific_scope,
                "phones": phs[:4],
                "emails": ems[:6],
                "official_url": str(r_web or "") or f"https://{ems[0].split('@')[-1]}",
                "website": str(r_web or ""),
                "_enriched_1_73m": True,
            })
            added_for_vec += 1
            if added_for_vec >= 18:
                break

    return records


def crawl_network_direct_procurement(
    *,
    searxng_url: str = "http://127.0.0.1:8088/search",
    timeout_s: float = 5.0,
) -> Tuple[List[Dict[str, Any]], Dict[str, Tuple[List[str], List[str]]]]:
    """Pure network stage (Zero SQLite lock): runs institutional DT boards, deep 26DT dorks,
    and Holding/Semi-Public contact micro-crawl concurrently.
    """
    net_items: List[Dict[str, Any]] = []
    hub_contacts: Dict[str, Tuple[List[str], List[str]]] = {}

    def _crawl_all_hubs() -> Dict[str, Tuple[List[str], List[str]]]:
        out_map: Dict[str, Tuple[List[str], List[str]]] = {}

        def _one_hub(hub: Dict[str, str]) -> Tuple[str, List[str], List[str]]:
            w_url = hub["website"]
            p_url = hub["portal_url"]
            dom = urlsplit(w_url).netloc.lower().replace("www.", "").split(":")[0]
            st, b_raw, _ = _http_fetch_bytes(p_url, timeout_s=3.5, max_bytes=240_000)
            if st != 200 or not b_raw:
                st, b_raw, _ = _http_fetch_bytes(w_url, timeout_s=3.5, max_bytes=240_000)
            if st != 200 or not b_raw:
                return w_url, [], []
            html_s = b_raw.decode("utf-8", "ignore")
            blobs = [html_s]
            # Also follow up to 2 internal Satın Alma / Tedarik / İletişim subpages so satinalma@ & fallback emails are both captured
            sub_cands: List[Tuple[int, str]] = []
            seen_u: Set[str] = {p_url.rstrip("/"), w_url.rstrip("/")}
            for m_a in re.finditer(r'href=["\']([^"\'#]+)["\'][^>]*>([\s\S]{0,120}?)</a>', html_s, flags=re.IGNORECASE):
                href_s = m_a.group(1).strip()
                if href_s.lower().startswith(("mailto:", "tel:", "javascript:")):
                    continue
                fu = urljoin(p_url, html_mod.unescape(href_s))
                fh = urlsplit(fu).netloc.lower().replace("www.", "").split(":")[0]
                if not fh or (dom and fh != dom and not fh.endswith("." + dom)):
                    continue
                nu = fu.split("#")[0].rstrip("/")
                if nu in seen_u:
                    continue
                hay = _fold(f"{urlsplit(fu).path} {_clean_text(m_a.group(2))}")
                if any(k in hay for k in ("satinalma", "satin alma", "satin-alma", "tedarik", "ihale", "purchasing", "procurement")):
                    seen_u.add(nu)
                    sub_cands.append((0, fu))
                elif any(k in hay for k in ("iletisim", "contact", "bize ulas", "kurumsal")):
                    seen_u.add(nu)
                    sub_cands.append((1, fu))
            sub_cands.sort(key=lambda x: x[0])
            for _, su in sub_cands[:2]:
                s_st, s_b, _ = _http_fetch_bytes(su, timeout_s=2.4, max_bytes=200_000)
                if s_st == 200 and s_b:
                    blobs.append(s_b.decode("utf-8", "ignore"))
            comb_html = "\n".join(blobs)
            mailtos = " ".join(re.findall(r"mailto:([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,12})", comb_html, flags=re.IGNORECASE))
            cf_dec = " ".join(
                dec for hx in re.findall(r'data-cfemail=["\']([0-9a-fA-F]{6,})["\']', comb_html)
                if (dec := decode_cfemail(hx))
            )
            phs, ems = _extract_contacts_tr(_clean_text(comb_html) + " " + mailtos + " " + cf_dec, dom)
            if dom and not any(is_procurement_email(e) for e in ems):
                try:
                    sx_q = urlencode({
                        "q": f'"@{dom}" (satinalma OR tedarik OR purchasing OR procurement OR ihale OR teklif OR info OR iletisim)',
                        "format": "json",
                        "language": "tr-TR",
                    })
                    sx_st, sx_b, _ = _http_fetch_bytes(f"{searxng_url}?{sx_q}", timeout_s=2.2, max_bytes=160_000)
                    if sx_st == 200 and sx_b:
                        sx_data = json.loads(sx_b.decode("utf-8", "ignore"))
                        sx_txt = " ".join(
                            f"{r.get('title', '')} {r.get('content', '')}"
                            for r in (sx_data.get("results") or [])[:10]
                            if isinstance(r, dict)
                        )
                        sx_phs, sx_ems = _extract_contacts_tr(sx_txt, dom)
                        for se in sx_ems:
                            ed = se.split("@", 1)[-1]
                            if ed == dom or ed.endswith("." + dom):
                                ems.append(se)
                        if not phs and sx_phs:
                            phs.extend(sx_phs)
                except Exception as exc:
                    LOGGER.debug("Direct hub SearXNG procurement mailbox lookup skipped for %s: %s", dom, exc)
            if dom:
                same_ems = [e for e in ems if e.split("@", 1)[-1] == dom or e.split("@", 1)[-1].endswith("." + dom)]
                other_ems = [e for e in ems if e not in same_ems]
                ems = prioritize_procurement_emails([*same_ems, *other_ems], dom)[:6]
            return w_url, phs, ems

        with concurrent.futures.ThreadPoolExecutor(max_workers=18) as h_pool:
            for w_key, c_phs, c_ems in h_pool.map(_one_hub, VERIFIED_PRIVATE_AND_SEMIPUBLIC_DIRECT_HUBS):
                if c_phs or c_ems:
                    out_map[w_key] = (c_phs, c_ems)
        return out_map

    pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    try:
        f_boards = pool.submit(crawl_institutional_dt_boards, min(4.2, timeout_s))
        f_dorks = pool.submit(crawl_deep_dork_dogrudan_temin, searxng_url, min(4.5, timeout_s))
        f_winners = pool.submit(harvest_awarded_construction_winners, searxng_url, min(5.0, timeout_s))
        f_hubs = pool.submit(_crawl_all_hubs)
        concurrent.futures.wait((f_boards, f_dorks, f_winners, f_hubs), timeout=24.0)
        for fut in (f_boards, f_dorks, f_winners):
            if fut.done():
                try:
                    net_items.extend(fut.result(timeout=0.05))
                except Exception as exc:
                    LOGGER.warning("Direct procurement network spider warning: %s", exc)
        if f_hubs.done():
            try:
                hub_contacts = f_hubs.result(timeout=0.05)
            except Exception as exc:
                LOGGER.warning("Direct hub micro-crawl warning: %s", exc)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    return net_items, hub_contacts


def run_full_direct_procurement_spider(
    conn: sqlite3.Connection,
    *,
    include_network: bool = True,
    searxng_url: str = "http://127.0.0.1:8088/search",
    timeout_s: float = 5.0,
    pre_fetched_network: Optional[Tuple[List[Dict[str, Any]], Dict[str, Tuple[List[str], List[str]]]]] = None,
) -> List[Dict[str, Any]]:
    """Combines pre-fetched network spider hits with fast 0.12s SQLite 81-province 3-tier desks."""
    items: List[Dict[str, Any]] = []
    hub_contacts: Dict[str, Tuple[List[str], List[str]]] = {}
    if pre_fetched_network is not None:
        net_list, hub_contacts = pre_fetched_network
        items.extend(net_list)
    elif include_network:
        net_list, hub_contacts = crawl_network_direct_procurement(searxng_url=searxng_url, timeout_s=timeout_s)
        items.extend(net_list)

    try:
        desks = harvest_81_province_3tier_direct_desks(conn, allow_live_crawl=False)
        for d_rec in desks:
            w_u = str(d_rec.get("website") or "")
            if w_u in hub_contacts:
                h_phs, h_ems = hub_contacts[w_u]
                if h_phs:
                    d_rec["phones"] = sorted(set(d_rec.get("phones") or []) | set(h_phs))[:4]
                if h_ems:
                    d_rec["emails"] = prioritize_procurement_emails(set(d_rec.get("emails") or []) | set(h_ems), w_u)[:6]
                d_rec["_enriched_1_73m"] = True
        items.extend(desks)
    except Exception as exc:
        LOGGER.warning("81-province 3-tier direct desk harvest warning: %s", exc)

    return items
