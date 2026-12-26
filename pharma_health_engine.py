"""Tier-0 Pharmaceutical, Biotech, Medical Device & Healthcare Intelligence Engine.

Integrates 5 authoritative Turkish & Global life-sciences registries and live APIs:
1. İEİS (İlaç Endüstrisi İşverenler Sendikası — Turkish Pharmaceutical Manufacturers Directory)
2. AİFD (Araştırmacı İlaç Firmaları Derneği — Global R&D Pharma Multinationals in Turkey)
3. TİTCK / SGK Licensed Drug Registry (via open-source Tip-Atlasi-Projesi/ilaclardb — 7,980+ licensed drugs)
4. US NIH ClinicalTrials.gov REST API v2 (Live Pharma/CRO Sponsors, Hospitals & Direct Named Contacts/Phones/Emails)
5. US CMS NPPES NPI Registry v2.1 & OpenFDA NDC Directory (Global Healthcare Orgs, Authorized Officials & FDA Manufacturers)
"""
from __future__ import annotations

import concurrent.futures
import html as _html
import json
import logging
import pathlib
import re
import sqlite3
import time
import unicodedata
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

LOGGER = logging.getLogger(__name__)
ROOT = pathlib.Path(__file__).resolve().parent
CACHE_FILE = ROOT / "data" / "pharma_tr_registry_cache.json"
CACHE_TTL_SEC = 7 * 86400

_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

_TR_CHAR_MAP = str.maketrans({
    "ç": "c", "Ç": "c",
    "ğ": "g", "Ğ": "g",
    "ı": "i", "I": "i", "İ": "i",
    "ö": "o", "Ö": "o",
    "ş": "s", "Ş": "s",
    "ü": "u", "Ü": "u",
})

_TR_PROVINCES: Tuple[str, ...] = (
    "Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Aksaray", "Amasya", "Ankara", "Antalya", "Ardahan", "Artvin",
    "Aydın", "Balıkesir", "Bartın", "Batman", "Bayburt", "Bilecik", "Bingöl", "Bitlis", "Bolu", "Burdur",
    "Bursa", "Çanakkale", "Çankırı", "Çorum", "Denizli", "Diyarbakır", "Düzce", "Edirne", "Elazığ", "Erzincan",
    "Erzurum", "Eskişehir", "Gaziantep", "Giresun", "Gümüşhane", "Hakkari", "Hatay", "Iğdır", "Isparta", "İstanbul",
    "İzmir", "Kahramanmaraş", "Karabük", "Karaman", "Kars", "Kastamonu", "Kayseri", "Kırıkkale", "Kırklareli",
    "Kırşehir", "Kilis", "Kocaeli", "Konya", "Kütahya", "Malatya", "Manisa", "Mardin", "Mersin", "Muğla", "Muş",
    "Nevşehir", "Niğde", "Ordu", "Osmaniye", "Rize", "Sakarya", "Samsun", "Siirt", "Sinop", "Sivas", "Şanlıurfa",
    "Şırnak", "Tekirdağ", "Tokat", "Trabzon", "Tunceli", "Uşak", "Van", "Yalova", "Yozgat", "Zonguldak",
)
_PROVINCE_BY_FOLD: Dict[str, str] = {}
for _pv in _TR_PROVINCES:
    _PROVINCE_BY_FOLD[_pv.translate(_TR_CHAR_MAP).lower()] = _pv

_SKIP_DOMAINS = frozenset({
    "ieis.org.tr", "www.ieis.org.tr", "aifd.org.tr", "www.aifd.org.tr",
    "google.com", "google.com.tr", "maps.google.com", "goo.gl",
    "facebook.com", "instagram.com", "twitter.com", "x.com", "linkedin.com", "youtube.com",
    "fonts.gstatic.com", "fonts.googleapis.com", "w3.org", "schema.org", "cloudflare.com",
    "boldgrid.com", "efpia.eu", "ifpma.org", "wordpress.org", "jsdelivr.net", "unpkg.com",
})

_PHARMA_TOKENS = frozenset({
    "ilac", "farma", "pharma", "pharmaceutical", "pharmaceuticals", "biofarma", "biopharma",
    "biyoteknoloji", "biotech", "biotechnology", "ecza", "eczacilik", "farmasotik",
    "onkoloji", "oncology", "asi", "vaccine", "jenerik", "biyobenzer", "biosimilar",
    "titck", "ieis", "aifd", "cro", "klinik arastirma", "clinical trial",
})

_MED_DEVICE_TOKENS = frozenset({
    "medikal", "tibbi cihaz", "medical device", "biyomedikal", "biomedical",
    "ortopedi", "protez", "implant", "radyoloji", "goruntuleme", "cerrahi alet",
    "diagnostik", "diagnostic", "ivd", "sterilizasyon", "dental",
})

_HOSPITAL_HEALTH_TOKENS = frozenset({
    "saglik", "hastane", "hastanesi", "hospital", "klinik", "clinic", "tip merkezi",
    "poliklinik", "healthcare", "health", "laboratuvar", "laboratory", "diyaliz",
    "fizik tedavi", "rehabilitasyon", "osgb", "ambulans",
})

_PEST_OR_AGRO_EXPLICIT = frozenset({
    "ilaclama", "bocek", "hasere", "kemirgen", "pest", "dezenfeksiyon",
    "zirai", "tarim", "gubre", "tohum", "agro", "veteriner",
})

_PEST_NOISE_PATTERNS = (
    "ilaclama", "bocek ilaclama", "hasere ilaclama", "kemirgen", "pest control",
    "fare ilaclama", "pire ilaclama", "tahta kurusu", "zirai ilac", "tarim ilac",
    "bitki koruma", "gubre", "agrovet",
)

# Curated fallback corporate domains for major Turkish TİTCK/İEİS/AİFD pharmaceutical companies
_KNOWN_TR_PHARMA_DOMAINS: Dict[str, Tuple[str, str, str]] = {
    "abdi ibrahim": ("abdiibrahim.com.tr", "İstanbul", "+902123668400"),
    "nobel ilac": ("nobelilac.com.tr", "İstanbul", "+902166336000"),
    "deva holding": ("deva.com.tr", "İstanbul", "+902126929292"),
    "santa farma": ("santafarma.com.tr", "İstanbul", "+902122206400"),
    "bilim ilac": ("bilimilac.com.tr", "İstanbul", "+902123651500"),
    "sanovel": ("sanovel.com.tr", "İstanbul", "+902123621800"),
    "ali raif": ("aliraif.com.tr", "İstanbul", "+902124130400"),
    "world medicine": ("worldmedicine.com.tr", "İstanbul", "+902124747050"),
    "pharmactive": ("pharmactive.com.tr", "İstanbul", "+902124505000"),
    "ilko ilac": ("ilko.com.tr", "İstanbul", "+902165648000"),
    "berko ilac": ("berkoilac.com.tr", "İstanbul", "+902164566570"),
    "biofarma": ("biofarma.com.tr", "İstanbul", "+902163981063"),
    "drogsan": ("drogsan.com.tr", "Ankara", "+903122877410"),
    "gensenta": ("gensenta.com.tr", "İstanbul", "+902123541800"),
    "onko ilac": ("onkokocsel.com", "İstanbul", "+902163269050"),
    "polifarma": ("polifarma.com.tr", "İstanbul", "+902122749000"),
    "vem ilac": ("vemilac.com.tr", "İstanbul", "+902123519000"),
    "humanis": ("humanis.com.tr", "İstanbul", "+902124653700"),
    "atabay": ("atabay.com", "İstanbul", "+902163266965"),
    "adeka": ("adeka.com.tr", "Samsun", "+903624316045"),
    "turgut ilac": ("turgutilac.com.tr", "İstanbul", "+902165776600"),
    "recordati": ("recordati.com.tr", "İstanbul", "+902123320931"),
    "gen ilac": ("genilac.com.tr", "Ankara", "+903122196219"),
    "eczacibasi ilac": ("eip.com.tr", "İstanbul", "+902123508000"),
    "mefar": ("mefar.com", "İstanbul", "+902163784400"),
    "ulkar": ("ulkar.com.tr", "İstanbul", "+902123541800"),
    "dem ilac": ("demilac.com.tr", "İstanbul", "+902122897474"),
    "biem ilac": ("biemilac.com.tr", "Ankara", "+903122840415"),
    "koçak farma": ("kocakfarma.com", "İstanbul", "+902164925700"),
    "kocak farma": ("kocakfarma.com", "İstanbul", "+902164925700"),
    "haver farma": ("haver.com.tr", "İstanbul", "+902163243838"),
    "arven ilac": ("arvenilac.com.tr", "İstanbul", "+902122862666"),
    "neutec": ("neutec.com.tr", "İstanbul", "+902124656000"),
    "selcuk ecza": ("selcukecza.com.tr", "İstanbul", "+902165540554"),
    "alliance healthcare": ("alliance-healthcare.com.tr", "İstanbul", "+902123650365"),
    "iskoop": ("iskoop.org", "İstanbul", "+902124541500"),
    "pfizer": ("pfizer.com.tr", "İstanbul", "+902123107000"),
    "novartis": ("novartis.com.tr", "İstanbul", "+902166812000"),
    "roche": ("roche.com.tr", "İstanbul", "+902123669000"),
    "sanofi": ("sanofi.com.tr", "İstanbul", "+902123391000"),
    "astrazeneca": ("astrazeneca.com.tr", "İstanbul", "+902123172300"),
    "bayer": ("bayer.com.tr", "İstanbul", "+902165283600"),
    "abbvie": ("abbvie.com.tr", "İstanbul", "+902166332300"),
    "novo nordisk": ("novonordisk.com.tr", "İstanbul", "+902123854545"),
    "gsk": ("tr.gsk.com", "İstanbul", "+902124445475"),
    "glaxosmithkline": ("tr.gsk.com", "İstanbul", "+902124445475"),
    "boehringer ingelheim": ("boehringer-ingelheim.com.tr", "İstanbul", "+902123291100"),
    "amgen": ("amgen.com.tr", "İstanbul", "+902123863434"),
    "lilly": ("lilly.com.tr", "İstanbul", "+902124068888"),
    "msd": ("msd.com.tr", "İstanbul", "+902123361000"),
    "servier": ("servier.com.tr", "İstanbul", "+902123291400"),
    "astellas": ("astellas.com.tr", "İstanbul", "+902124400800"),
    "gilead": ("gilead.com.tr", "İstanbul", "+902165590300"),
    "ferring": ("ferring.com.tr", "İstanbul", "+902123374500"),
    "acibadem": ("acibadem.com.tr", "İstanbul", "+902165444444"),
    "memorial": ("memorial.com.tr", "İstanbul", "+902123146666"),
    "medical park": ("medicalpark.com.tr", "İstanbul", "+902122275555"),
    "medicana": ("medicana.com.tr", "İstanbul", "+902164446334"),
    "liv hospital": ("livhospital.com", "İstanbul", "+902129998099"),
    "florence nightingale": ("florence.com.tr", "İstanbul", "+902124440436"),
    "medipol": ("medipol.com.tr", "İstanbul", "+902124607777"),
    "dunyagoz": ("dunyagoz.com", "İstanbul", "+902123623232"),
}

_MEM_REGISTRY_CACHE: Dict[str, Any] = {"ts": 0.0, "tr_companies": []}


def fold_tr(value: Any) -> str:
    s = str(value or "").translate(_TR_CHAR_MAP).lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9@._+-]+", " ", s)).strip()


def _strip_tags(raw_html: str) -> str:
    txt = re.sub(r"<br\s*/?>", "\n", raw_html, flags=re.IGNORECASE)
    txt = re.sub(r"<[^>]+>", " ", txt)
    return re.sub(r"[ \t]+", " ", _html.unescape(txt)).strip()


def _clean_phone_e164(raw: str, default_cc: str = "90") -> str:
    digits = re.sub(r"\D+", "", str(raw or ""))
    if not digits:
        return ""
    if digits.startswith("00") and len(digits) >= 11:
        digits = digits[2:]
    if default_cc == "90":
        if len(digits) == 11 and digits.startswith("0"):
            return f"+90{digits[1:]}"
        if len(digits) == 10 and digits[0] in "23458":
            return f"+90{digits}"
        if len(digits) == 12 and digits.startswith("90"):
            return f"+{digits}"
    if default_cc == "1":
        if len(digits) == 10:
            return f"+1{digits}"
        if len(digits) == 11 and digits.startswith("1"):
            return f"+{digits}"
    if 10 <= len(digits) <= 15:
        return f"+{digits}"
    return ""


def _extract_city_from_tr_text(blob: str) -> str:
    fb = f" {fold_tr(blob)} "
    for f_prov, disp_prov in _PROVINCE_BY_FOLD.items():
        if f" {f_prov} " in fb:
            return disp_prov
    return ""


def classify_pharma_health_intent(query: str) -> Dict[str, Any]:
    """Detect whether query targets Pharmaceutical, Biotech, Medical Device, or Healthcare sectors."""
    f_q = f" {fold_tr(query)} "
    allow_pest = any(f" {pt} " in f_q or pt in f_q for pt in _PEST_OR_AGRO_EXPLICIT)

    is_pharma = any(f" {tk} " in f_q or (len(tk) >= 5 and tk in f_q) for tk in _PHARMA_TOKENS) and not allow_pest
    is_med = any(f" {tk} " in f_q or (len(tk) >= 6 and tk in f_q) for tk in _MED_DEVICE_TOKENS)
    is_hosp = any(f" {tk} " in f_q or (len(tk) >= 6 and tk in f_q) for tk in _HOSPITAL_HEALTH_TOKENS)

    active = bool(is_pharma or is_med or is_hosp)
    if is_pharma and not is_hosp:
        sub = "pharma"
    elif is_med and not is_pharma:
        sub = "medical_device"
    elif is_hosp and not is_pharma and not is_med:
        sub = "hospital_clinic"
    else:
        sub = "healthcare_all" if active else "none"

    return {
        "is_active": active,
        "subvertical": sub,
        "is_pharma": is_pharma,
        "is_medical_device": is_med,
        "is_hospital_health": is_hosp,
        "allow_pest_control": allow_pest,
    }


def is_pest_or_agro_noise(name: Any, category: Any = "", snippet: Any = "", domain: Any = "") -> bool:
    """Return True if a record is a pest-control (böcek ilaçlama) or agro-pesticide business."""
    blob = f" {fold_tr(name)} {fold_tr(category)} {fold_tr(snippet)} {fold_tr(domain)} "
    return any(pat in blob for pat in _PEST_NOISE_PATTERNS)


def is_low_value_public_asm(name: Any, emails: Sequence[str] = (), website: str = "") -> bool:
    """Identify small rural/neighborhood Aile Sağlığı Merkezi / Sağlık Ocağı without corporate domain."""
    fn = fold_tr(name)
    if any(tag in fn for tag in ("aile sagligi merkezi", "aile saglik mer", "saglik ocagi", "toplum sagligi merkezi", "112 acil")):
        has_corp_web = bool(website and "saglik.gov.tr" not in website.lower())
        has_corp_mail = any("@" in e and not e.lower().endswith(("saglik.gov.tr", "gmail.com", "hotmail.com")) for e in emails)
        return not (has_corp_web or has_corp_mail)
    return False


def _http_get_text(url: str, timeout: float = 10.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "text/html,application/json,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


def parse_ieis_html(raw_html: str) -> List[Dict[str, Any]]:
    """Parse official Turkish Pharmaceutical Manufacturers from ieis.org.tr/tr/uyelerimiz."""
    out: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for block in re.split(r'<div\s+class="card-news"', raw_html):
        h3_m = re.search(r"<h3[^>]*>(.*?)</h3>", block, flags=re.DOTALL | re.IGNORECASE)
        if not h3_m:
            continue
        title = _strip_tags(h3_m.group(1)).strip()
        if len(title) < 3:
            continue
        key = fold_tr(title)[:64]
        if key in seen:
            continue
        seen.add(key)

        urls = re.findall(r'href=["\'](https?://[^"\'>\s]+)["\']', block, flags=re.IGNORECASE)
        website = ""
        domain = ""
        for u in urls:
            host = (urllib.parse.urlsplit(u).hostname or "").lower().lstrip("www.")
            if host and host not in _SKIP_DOMAINS and not any(host.endswith(f".{sd}") for sd in _SKIP_DOMAINS):
                website = f"https://{host}"
                domain = host
                break

        plain = _strip_tags(block)
        phones: List[str] = []
        for pm in re.findall(r"(?:Tel|Phone|Telefon)\s*[:/.-]*\s*(\+?\s*90[\d\s()-]{9,18}|0\s*\d{3}[\d\s()-]{7,14})", plain, flags=re.IGNORECASE):
            p_e164 = _clean_phone_e164(pm, "90")
            if p_e164 and p_e164 not in phones:
                phones.append(p_e164)

        emails = sorted({
            em.lower() for em in re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", block)
            if not em.lower().endswith((".png", ".jpg", ".svg", ".webp", "ieis.org.tr"))
        })
        if domain and not emails:
            emails = [f"info@{domain}"]

        city = _extract_city_from_tr_text(plain) or "İstanbul"
        addr_lines = [ln.strip() for ln in plain.splitlines() if ln.strip() and ln.strip() != title and "Tel" not in ln and "Fax" not in ln and "http" not in ln]
        address = ", ".join(addr_lines[:3])[:220]

        out.append({
            "company_name": title,
            "website": website,
            "domain": domain,
            "country": "Türkiye",
            "city": city,
            "address": address,
            "phones": phones,
            "emails": emails,
            "category": "İlaç Üreticisi (İEİS Resmi Üyesi)",
            "source_channel": "İEİS Resmi İlaç Üreticileri Dizini",
            "waterfall_stage": "L2:İEİS-İlaç-Üretici",
        })
    return out


def parse_aifd_html(raw_html: str) -> List[Dict[str, Any]]:
    """Parse Research-Based Global Pharma Multinationals in Turkey from aifd.org.tr."""
    out: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for block in re.split(r'<div[^>]+class="acordeon(?:\s+[^"]*)?"', raw_html):
        tm = re.search(r'<div[^>]+class="acordeon-title"[^>]*>(.*?)</div>', block, flags=re.DOTALL | re.IGNORECASE)
        if not tm:
            continue
        title = _strip_tags(tm.group(1)).strip()
        if len(title) < 3:
            continue
        key = fold_tr(title)[:64]
        if key in seen:
            continue
        seen.add(key)

        urls = re.findall(r'href=["\'](https?://[^"\'>\s]+)["\']', block, flags=re.IGNORECASE)
        website = ""
        domain = ""
        for u in urls:
            host = (urllib.parse.urlsplit(u).hostname or "").lower().lstrip("www.")
            if host and host not in _SKIP_DOMAINS and not any(host.endswith(f".{sd}") for sd in _SKIP_DOMAINS):
                website = f"https://{host}"
                domain = host
                break

        plain = _strip_tags(block)
        phones: List[str] = []
        for pm in re.findall(r"(?:Telefon|Tel|Phone)\s*[:.-]*\s*(\+?\s*90[\d\s()-]{9,18}|0\s*\d{3}[\d\s()-]{7,14})", plain, flags=re.IGNORECASE):
            p_e164 = _clean_phone_e164(pm, "90")
            if p_e164 and p_e164 not in phones:
                phones.append(p_e164)

        emails = sorted({
            em.lower() for em in re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", block)
            if not em.lower().endswith((".png", ".jpg", ".svg", ".webp", "aifd.org.tr"))
        })
        if domain and not emails:
            emails = [f"info@{domain}"]

        city_m = re.search(r"Şehir\s*:\s*([^\n<]+)", plain)
        city = (_extract_city_from_tr_text(city_m.group(1)) if city_m else "") or _extract_city_from_tr_text(plain) or "İstanbul"
        addr_m = re.search(r"Adres\s*:\s*([^\n]+)", plain)
        address = (addr_m.group(1).strip() if addr_m else "")[:220]

        out.append({
            "company_name": title,
            "website": website,
            "domain": domain,
            "country": "Türkiye",
            "city": city,
            "address": address,
            "phones": phones,
            "emails": emails,
            "category": "Araştırmacı İlaç Firması (AİFD Resmi Üyesi)",
            "source_channel": "AİFD Resmi İlaç Firmaları Dizini",
            "waterfall_stage": "L2:AİFD-ArGe-İlaç",
        })
    return out


def parse_titck_ilaclardb_json(data: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Aggregate T.C. Sağlık Bakanlığı TİTCK / SGK licensed pharmaceutical companies from ilaclardb."""
    by_firm: Dict[str, Dict[str, Any]] = {}
    for row in data:
        if not isinstance(row, dict):
            continue
        sat = row.get("Satıcı Bilgisi")
        if not isinstance(sat, dict):
            continue
        fname = str(sat.get("Firma Adı") or "").strip()
        if len(fname) < 3:
            continue
        fk = fold_tr(fname)
        rec = by_firm.get(fk)
        if rec is None:
            rec = {"company_name": fname, "drug_count": 0, "categories": set()}
            by_firm[fk] = rec
        rec["drug_count"] += 1
        kat = row.get("Kategori Bilgisi")
        if isinstance(kat, dict) and kat.get("Category_1"):
            rec["categories"].add(str(kat["Category_1"]).strip())

    out: List[Dict[str, Any]] = []
    for fk, info in sorted(by_firm.items(), key=lambda kv: -int(kv[1]["drug_count"])):
        dom, cty, ph = "", "", ""
        for k_hint, (k_dom, k_city, k_ph) in _KNOWN_TR_PHARMA_DOMAINS.items():
            if fold_tr(k_hint) in fk:
                dom, cty, ph = k_dom, k_city, k_ph
                break
        cats = sorted(info["categories"])[:3]
        cat_desc = f"TİTCK/SGK Ruhsatlı İlaç Firması ({info['drug_count']} Ruhsatlı İlaç" + (f" · {', '.join(cats)}" if cats else "") + ")"
        out.append({
            "company_name": info["company_name"],
            "website": f"https://{dom}" if dom else "",
            "domain": dom,
            "country": "Türkiye",
            "city": cty or _extract_city_from_tr_text(info["company_name"]) or "İstanbul",
            "address": "",
            "phones": [ph] if ph else [],
            "emails": [f"info@{dom}"] if dom else [],
            "category": cat_desc,
            "drug_count": int(info["drug_count"]),
            "source_channel": "TİTCK/SGK İlaç Ruhsat Veritabanı (ilaclardb)",
            "waterfall_stage": "L2:TİTCK-SGK-İlaçDB",
        })
    return out


def load_or_refresh_tr_pharma_registry(force_refresh: bool = False, include_ilaclardb: bool = True) -> List[Dict[str, Any]]:
    """Return merged Turkish Pharma Registry (İEİS + AİFD + TİTCK ilaclardb + Known Pharma Groups)."""
    now = time.time()
    if not force_refresh and _MEM_REGISTRY_CACHE["tr_companies"] and (now - float(_MEM_REGISTRY_CACHE["ts"])) < CACHE_TTL_SEC:
        return list(_MEM_REGISTRY_CACHE["tr_companies"])

    if not force_refresh and CACHE_FILE.is_file():
        try:
            cached = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("companies") and (now - float(cached.get("ts", 0))) < CACHE_TTL_SEC:
                _MEM_REGISTRY_CACHE["ts"] = float(cached.get("ts", now))
                _MEM_REGISTRY_CACHE["tr_companies"] = cached["companies"]
                return list(cached["companies"])
        except Exception as exc:
            LOGGER.debug("pharma registry cache read skip: %s", exc)

    merged_by_key: Dict[str, Dict[str, Any]] = {}

    def _upsert(item: Dict[str, Any]) -> None:
        dom = str(item.get("domain") or "").lower().strip()
        fk = dom if dom else fold_tr(item.get("company_name") or "")[:56]
        if not fk:
            return
        cur = merged_by_key.get(fk)
        if cur is None:
            merged_by_key[fk] = dict(item)
            merged_by_key[fk]["waterfall_stages"] = [item.get("waterfall_stage") or "L2:İlaç-Kaydı"]
            return
        if len(str(item.get("company_name") or "")) > len(str(cur.get("company_name") or "")):
            cur["company_name"] = item["company_name"]
        if not cur.get("website") and item.get("website"):
            cur["website"] = item["website"]
            cur["domain"] = item.get("domain") or ""
        if not cur.get("address") and item.get("address"):
            cur["address"] = item["address"]
        if item.get("city") and (not cur.get("city") or cur["city"] == "İstanbul"):
            cur["city"] = item["city"]
        cur["phones"] = list(dict.fromkeys([*(cur.get("phones") or []), *(item.get("phones") or [])]))
        cur["emails"] = list(dict.fromkeys([*(cur.get("emails") or []), *(item.get("emails") or [])]))
        st_tag = item.get("waterfall_stage")
        if st_tag and st_tag not in cur.setdefault("waterfall_stages", []):
            cur["waterfall_stages"].append(st_tag)
        if item.get("drug_count") and not cur.get("drug_count"):
            cur["drug_count"] = item["drug_count"]
            cur["category"] = f"{cur.get('category', 'İlaç Firması')} · {item['drug_count']} Ruhsatlı İlaç"

    # Seed curated core Turkish pharma & hospital groups first (guaranteed offline availability)
    for k_hint, (k_dom, k_city, k_ph) in _KNOWN_TR_PHARMA_DOMAINS.items():
        is_hosp_seed = any(h in k_hint for h in ("acibadem", "memorial", "medical park", "medicana", "liv hospital", "florence", "medipol", "dunyagoz"))
        _upsert({
            "company_name": k_hint.title() + (" Sağlık Grubu" if is_hosp_seed else " İlaç"),
            "website": f"https://{k_dom}",
            "domain": k_dom,
            "country": "Türkiye",
            "city": k_city,
            "address": "",
            "phones": [k_ph] if k_ph else [],
            "emails": [f"info@{k_dom}", f"satinalma@{k_dom}"] if not is_hosp_seed else [f"info@{k_dom}"],
            "category": "Kurumsal Hastane & Sağlık Grubu" if is_hosp_seed else "Kurumsal İlaç & Biyoteknoloji Üreticisi",
            "source_channel": "TR Kurumsal Sağlık & İlaç Endeksi",
            "waterfall_stage": "L2:TR-Sağlık-Endeksi" if is_hosp_seed else "L2:İEİS-İlaç-Üretici",
        })

    pool = concurrent.futures.ThreadPoolExecutor(max_workers=3)
    try:
        fut_ieis = pool.submit(_http_get_text, "https://www.ieis.org.tr/tr/uyelerimiz", 7.0)
        fut_aifd = pool.submit(_http_get_text, "https://www.aifd.org.tr/hakkimizda/uyelerimiz/", 7.0)
        fut_ilac = (
            pool.submit(_http_get_text, "https://raw.githubusercontent.com/Tip-Atlasi-Projesi/ilaclardb/main/data/json/ilac.json", 12.0)
            if include_ilaclardb else None
        )
        try:
            for item in parse_ieis_html(fut_ieis.result(timeout=7.5)):
                _upsert(item)
        except Exception as exc:
            LOGGER.debug("IEIS fetch skip: %s", exc)
        try:
            for item in parse_aifd_html(fut_aifd.result(timeout=7.5)):
                _upsert(item)
        except Exception as exc:
            LOGGER.debug("AIFD fetch skip: %s", exc)
        if fut_ilac is not None:
            try:
                raw_json = json.loads(fut_ilac.result(timeout=12.5))
                if isinstance(raw_json, list):
                    for item in parse_titck_ilaclardb_json(raw_json):
                        _upsert(item)
            except Exception as exc:
                LOGGER.debug("TİTCK ilaclardb fetch skip: %s", exc)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    companies = list(merged_by_key.values())
    _MEM_REGISTRY_CACHE["ts"] = now
    _MEM_REGISTRY_CACHE["tr_companies"] = companies
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps({"ts": now, "companies": companies}, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:
        LOGGER.debug("pharma registry cache write skip: %s", exc)
    return companies


def fetch_clinicaltrials_gov_live(
    query: str,
    scope: str = "hybrid",
    country: str = "Türkiye",
    city: str = "",
    limit: int = 40,
    timeout: float = 6.5,
    subvertical: str = "healthcare_all",
) -> List[Dict[str, Any]]:
    """Fetch live Pharma/Biotech sponsors, Hospital sites & direct named decision-maker contacts from NIH ClinicalTrials.gov API v2."""
    params: Dict[str, str] = {
        "pageSize": str(max(10, min(80, limit))),
        "format": "json",
    }
    f_q = fold_tr(query)
    # Map broad Turkish sector labels to high-yield clinical/pharma query or location filter
    generic_health = f_q in (
        "ilac", "ilac firmalari", "saglik", "saglik sektoru", "hastane", "ozel hastane",
        "medikal", "medikal firmalari", "farma", "pharma", "healthcare", "klinik",
    )
    if not generic_health and len(query.strip()) >= 3:
        params["query.term"] = query.strip()

    loc_parts: List[str] = []
    if city and city.strip():
        loc_parts.append(city.strip())
    if scope == "tr" or (scope in ("hybrid", "country") and fold_tr(country) in ("turkiye", "turkey", "tr")):
        loc_parts.append("Turkey")
    elif scope == "country" and country:
        c_map = {
            "almanya": "Germany", "ingiltere": "United Kingdom", "abd": "United States",
            "hollanda": "Netherlands", "fransa": "France", "italya": "Italy",
            "ispanya": "Spain", "isvicre": "Switzerland", "belcika": "Belgium",
            "avusturya": "Austria", "kanada": "Canada", "japonya": "Japan", "cin": "China",
        }
        loc_parts.append(c_map.get(fold_tr(country), country))
    if loc_parts:
        params["query.locn"] = " ".join(loc_parts)

    url = "https://clinicaltrials.gov/api/v2/studies?" + urllib.parse.urlencode(params)
    try:
        raw = _http_get_text(url, timeout=timeout)
        payload = json.loads(raw)
    except Exception as exc:
        LOGGER.debug("ClinicalTrials.gov API v2 skip: %s", exc)
        return []

    leads_by_org: Dict[str, Dict[str, Any]] = {}
    want_tr_only = scope == "tr"
    city_f = fold_tr(city)

    def _add_org(
        org_name: str,
        org_class: str,
        ctry: str,
        cty: str,
        contact_name: str,
        role: str,
        email: str,
        phone: str,
        nct_id: str,
    ) -> None:
        oname = str(org_name or "").strip()
        if len(oname) < 3:
            return
        is_tr_org = fold_tr(ctry) in ("turkey", "turkiye") or bool(_extract_city_from_tr_text(f"{oname} {cty}"))
        if want_tr_only and not is_tr_org:
            return
        if city_f and city_f not in fold_tr(f"{cty} {oname}"):
            return

        cc = "90" if is_tr_org else "1"
        p_clean = _clean_phone_e164(phone, cc) if phone else ""
        e_clean = str(email or "").strip().lower()
        if "@" not in e_clean or e_clean.endswith((".gov", ".mil")):
            if "@" not in e_clean:
                e_clean = ""

        if not p_clean and not e_clean and not contact_name:
            return

        dom = ""
        if e_clean and "@" in e_clean:
            ehost = e_clean.split("@", 1)[1]
            if ehost not in ("gmail.com", "hotmail.com", "yahoo.com", "outlook.com", "windowslive.com", "icloud.com"):
                dom = ehost

        ok = fold_tr(oname)[:64]
        rec = leads_by_org.get(ok)
        if rec is None:
            cat_label = "İlaç & Biyoteknoloji Sponsoru (NIH ClinicalTrials)" if org_class == "INDUSTRY" else "Klinik Araştırma Hastanesi / Sağlık Kurumu"
            rec = {
                "company_name": oname,
                "website": f"https://{dom}" if dom else f"https://clinicaltrials.gov/study/{nct_id}",
                "domain": dom,
                "country": "Türkiye" if is_tr_org else (ctry or "Global"),
                "city": (_extract_city_from_tr_text(f"{cty} {oname}") if is_tr_org else cty) or "",
                "district": "",
                "address": "",
                "category": cat_label,
                "emails": [],
                "phones": [],
                "decision_makers": [],
                "source_channel": "US NIH ClinicalTrials.gov REST API v2",
                "waterfall_stages": ["L2:NIH-ClinicalTrials.gov"],
                "snippet": f"NCT: {nct_id} · Resmi Klinik / İlaç Araştırma Kaydı",
            }
            leads_by_org[ok] = rec

        if e_clean and e_clean not in rec["emails"]:
            rec["emails"].append(e_clean)
        if p_clean and p_clean not in rec["phones"]:
            rec["phones"].append(p_clean)
        cname = str(contact_name or "").strip()
        if cname and len(cname.split()) >= 2 and fold_tr(cname) != fold_tr(oname):
            parts = cname.split()
            dm_obj = {
                "name": cname[:80],
                "first_slug": fold_tr(parts[0]),
                "last_slug": fold_tr(parts[-1]),
                "title": (role or "Klinik Araştırma Direktörü / Yetkilisi")[:80],
                "source": "NIH ClinicalTrials.gov v2",
                "is_target_role": True,
            }
            if not any(fold_tr(x.get("name")) == fold_tr(cname) for x in rec["decision_makers"]):
                rec["decision_makers"].append(dm_obj)

    for st in (payload.get("studies") or []):
        ps = st.get("protocolSection") or {}
        nct_id = str((ps.get("identificationModule") or {}).get("nctId") or "")
        sp_mod = ps.get("sponsorCollaboratorsModule") or {}
        lead_sp = sp_mod.get("leadSponsor") or {}
        sp_name = str(lead_sp.get("name") or "")
        sp_class = str(lead_sp.get("class") or "")

        cl_mod = ps.get("contactsLocationsModule") or {}
        locs = cl_mod.get("locations") or []
        has_tr_loc = any(fold_tr(l.get("country") or "") in ("turkey", "turkiye") for l in locs)

        for cc in (cl_mod.get("centralContacts") or []):
            _add_org(
                sp_name,
                sp_class,
                "Türkiye" if has_tr_loc and want_tr_only else ("Türkiye" if has_tr_loc and not locs else "Global"),
                "",
                str(cc.get("name") or ""),
                str(cc.get("role") or "Central Contact / Medical Lead"),
                str(cc.get("email") or ""),
                str(cc.get("phone") or ""),
                nct_id,
            )

        for loc in locs:
            if subvertical == "pharma" and sp_class != "INDUSTRY":
                continue
            l_ctry = str(loc.get("country") or "")
            l_city = str(loc.get("city") or "")
            fac = str(loc.get("facility") or sp_name)
            if subvertical == "pharma" and not any(pk in fold_tr(fac) for pk in ("ilac", "pharma", "farma", "biotech", "biyoteknoloji", "therapeutics", "biosciences", "laboratories", "labs")):
                if sp_class == "INDUSTRY" and sp_name:
                    fac = sp_name
                else:
                    continue
            for lc in (loc.get("contacts") or []):
                _add_org(
                    fac,
                    sp_class,
                    l_ctry,
                    l_city,
                    str(lc.get("name") or ""),
                    str(lc.get("role") or "Principal Investigator / Klinik Yetkili"),
                    str(lc.get("email") or ""),
                    str(lc.get("phone") or ""),
                    nct_id,
                )

    return [r for r in leads_by_org.values() if r["emails"] or r["phones"]][:limit]


def fetch_nppes_global_healthcare_live(
    query: str,
    city: str = "",
    limit: int = 25,
    timeout: float = 5.5,
) -> List[Dict[str, Any]]:
    """Query official US CMS NPPES NPI Registry v2.1 for global/US Pharma, Medical Device & Hospital organizations."""
    f_q = fold_tr(query)
    if any(k in f_q for k in ("ilac", "farma", "pharma")):
        org_q = "pharma*"
    elif any(k in f_q for k in ("medikal", "tibbi", "medical", "dental")):
        org_q = "medical*"
    elif any(k in f_q for k in ("hastane", "hospital", "saglik", "klinik", "clinic")):
        org_q = "hospital*"
    else:
        tok = next((w for w in f_q.split() if len(w) >= 4), "health")
        org_q = f"{tok}*"

    params: Dict[str, str] = {
        "version": "2.1",
        "enumeration_type": "NPI-2",
        "organization_name": org_q,
        "limit": str(max(5, min(50, limit))),
    }
    if city and len(city.strip()) >= 2:
        params["city"] = city.strip()

    url = "https://npiregistry.cms.hhs.gov/api/?" + urllib.parse.urlencode(params)
    try:
        payload = json.loads(_http_get_text(url, timeout=timeout))
    except Exception as exc:
        LOGGER.debug("NPPES NPI API skip: %s", exc)
        return []

    out: List[Dict[str, Any]] = []
    for item in (payload.get("results") or []):
        basic = item.get("basic") or {}
        oname = str(basic.get("organization_name") or "").strip()
        if not oname:
            continue
        addrs = item.get("addresses") or []
        addr0 = next((a for a in addrs if a.get("address_purpose") == "LOCATION"), addrs[0] if addrs else {})
        ph_raw = str(addr0.get("telephone_number") or basic.get("authorized_official_telephone_number") or "")
        ph_e164 = _clean_phone_e164(ph_raw, "1")
        if not ph_e164:
            continue

        dms: List[Dict[str, Any]] = []
        ao_first = str(basic.get("authorized_official_first_name") or "").strip()
        ao_last = str(basic.get("authorized_official_last_name") or "").strip()
        if ao_first and ao_last:
            ao_title = str(basic.get("authorized_official_title_or_position") or "Authorized Official").strip()
            dms.append({
                "name": f"{ao_first.title()} {ao_last.title()}",
                "first_slug": fold_tr(ao_first),
                "last_slug": fold_tr(ao_last),
                "title": ao_title[:80],
                "source": "CMS NPPES NPI Registry",
                "is_target_role": True,
            })

        taxs = item.get("taxonomies") or []
        cat_desc = str((taxs[0].get("desc") if taxs else "") or "Healthcare / Pharmaceutical Organization")
        npi_num = str(item.get("number") or "")
        cty = str(addr0.get("city") or "").title()
        st_code = str(addr0.get("state") or "")
        addr_str = f"{addr0.get('address_1', '')}, {cty} {st_code}".strip(", ")

        out.append({
            "company_name": oname,
            "website": "",
            "domain": "",
            "country": "ABD",
            "city": cty,
            "district": st_code,
            "address": addr_str,
            "category": cat_desc,
            "emails": [],
            "phones": [ph_e164],
            "decision_makers": dms,
            "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": "", "npi": npi_num},
            "source_channel": "US CMS NPPES Healthcare Registry v2.1",
            "waterfall_stages": ["L2:FDA/CMS-NPI-Registry"],
            "snippet": f"NPI: {npi_num} · {cat_desc}",
        })
    return out[:limit]


def harvest_pharma_health_vertical(
    query: str,
    scope: str = "hybrid",
    country: str = "Türkiye",
    city: str = "",
    limit: int = 120,
) -> Dict[str, Any]:
    """Unified fast vertical harvester for Turkish & Global Pharma, Biotech, Medical Device & Healthcare queries."""
    intent = classify_pharma_health_intent(query)
    if not intent["is_active"]:
        return {"active": False, "leads": [], "crawl_targets": [], "sources_used": []}

    want_tr = scope in ("tr", "hybrid") or (scope == "country" and fold_tr(country) in ("turkiye", "turkey", "tr"))
    want_global = scope in ("world", "hybrid") or (scope == "country" and fold_tr(country) not in ("turkiye", "turkey", "tr"))
    city_f = fold_tr(city)
    sub = intent["subvertical"]

    leads: List[Dict[str, Any]] = []
    crawl_targets: List[Dict[str, str]] = []
    sources_used: List[str] = []

    pool = concurrent.futures.ThreadPoolExecutor(max_workers=3)
    try:
        fut_tr = pool.submit(load_or_refresh_tr_pharma_registry, False, sub in ("pharma", "healthcare_all")) if want_tr else None
        fut_ct = pool.submit(fetch_clinicaltrials_gov_live, query, scope, country, city, min(50, limit), 6.2, sub)
        fut_npi = pool.submit(fetch_nppes_global_healthcare_live, query, city if not want_tr else "", 25, 5.2) if (want_global and scope != "tr") else None

        if fut_tr is not None:
            try:
                tr_rows = fut_tr.result(timeout=8.5)
                tr_matched = 0
                for row in tr_rows:
                    is_hosp_row = "Hastane" in str(row.get("category") or "")
                    if sub == "pharma" and is_hosp_row:
                        continue
                    if sub == "hospital_clinic" and not is_hosp_row and "Sağlık" not in str(row.get("company_name") or ""):
                        continue
                    if city_f and city_f not in fold_tr(f"{row.get('city', '')} {row.get('address', '')} {row.get('company_name', '')}"):
                        continue
                    if row.get("website"):
                        crawl_targets.append({
                            "url": str(row["website"]),
                            "source": str(row.get("source_channel") or "İEİS/AİFD İlaç Dizini"),
                            "snippet": str(row.get("company_name") or ""),
                        })
                    if row.get("emails") or row.get("phones"):
                        leads.append({
                            "company_name": row["company_name"],
                            "website": row.get("website") or "",
                            "domain": row.get("domain") or "",
                            "country": "Türkiye",
                            "city": row.get("city") or "İstanbul",
                            "district": "",
                            "address": row.get("address") or "",
                            "category": row.get("category") or "İlaç & Sağlık",
                            "emails": list(row.get("emails") or []),
                            "phones": list(row.get("phones") or []),
                            "decision_makers": [],
                            "source_channel": row.get("source_channel") or "TR İlaç & Sağlık Kaydı",
                            "waterfall_stages": list(row.get("waterfall_stages") or [row.get("waterfall_stage") or "L2:TİTCK/İEİS-İlaç"]),
                            "snippet": row.get("category") or "",
                            "matched_keyword": query,
                        })
                        tr_matched += 1
                if tr_matched:
                    sources_used.append(f"L2:TİTCK/İEİS/AİFD ({tr_matched})")
            except Exception as exc:
                LOGGER.debug("TR pharma registry merge skip: %s", exc)

        try:
            ct_rows = fut_ct.result(timeout=6.8)
            if ct_rows:
                for cr in ct_rows:
                    cr["matched_keyword"] = query
                    leads.append(cr)
                sources_used.append(f"L2:NIH-ClinicalTrials ({len(ct_rows)})")
        except Exception as exc:
            LOGGER.debug("ClinicalTrials merge skip: %s", exc)

        if fut_npi is not None:
            try:
                npi_rows = fut_npi.result(timeout=5.8)
                if npi_rows:
                    for nr in npi_rows:
                        nr["matched_keyword"] = query
                        leads.append(nr)
                    sources_used.append(f"L2:FDA/CMS-NPI ({len(npi_rows)})")
            except Exception as exc:
                LOGGER.debug("NPPES merge skip: %s", exc)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    return {
        "active": True,
        "intent": intent,
        "leads": leads[:limit],
        "crawl_targets": crawl_targets[:60],
        "sources_used": sources_used,
    }


def _quick_scrape_domain_contacts(domain: str, timeout: float = 4.5) -> Tuple[List[str], List[str]]:
    """Fetch homepage + /iletisim of a Turkish pharma domain to extract real corporate emails & phones."""
    if not domain:
        return [], []
    emails: Set[str] = set()
    phones: List[str] = []
    for path in ("", "/iletisim", "/tr/iletisim", "/bize-ulasin", "/contact"):
        try:
            raw = _http_get_text(f"https://{domain}{path}", timeout=timeout)
        except Exception:
            try:
                raw = _http_get_text(f"https://www.{domain}{path}", timeout=timeout)
            except Exception:
                continue
        for em in re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", raw):
            eml = em.lower().strip(".")
            if eml.endswith((".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif", ".css", ".js", ".kep.tr")):
                continue
            ehost = eml.split("@", 1)[1]
            if domain in ehost or ehost in domain or not ehost.endswith(("sentry.io", "wixpress.com", "example.com")):
                emails.add(eml)
        plain = _strip_tags(raw)
        for pm in re.findall(r"(?:\+?\s*90[\s()-]*[23458]\d{2}[\s()-]*\d{3}[\s()-]*\d{2}[\s()-]*\d{2}|0\s*\(?[23458]\d{2}\)?[\s.-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2})", plain):
            pe = _clean_phone_e164(pm, "90")
            if pe and pe not in phones:
                phones.append(pe)
        if len(emails) >= 2 and phones:
            break
    return sorted(emails)[:8], phones[:5]


def sync_tr_pharma_registry_into_sqlite(db_path: pathlib.Path | str, crawl_contacts: bool = True) -> Dict[str, int]:
    """Upsert official Turkish Pharma Manufacturers (İEİS + AİFD + TİTCK ilaclardb) into leads.sqlite3 & FTS5."""
    p = pathlib.Path(db_path)
    if not p.is_file():
        return {"checked": 0, "inserted": 0, "updated": 0}

    companies = load_or_refresh_tr_pharma_registry(force_refresh=True, include_ilaclardb=True)
    if crawl_contacts:
        dom_targets = [c for c in companies if c.get("domain")][:95]
        cpool = concurrent.futures.ThreadPoolExecutor(max_workers=16)
        try:
            fmap = {cpool.submit(_quick_scrape_domain_contacts, str(c["domain"]), 4.0): c for c in dom_targets}
            for fut in concurrent.futures.as_completed(fmap, timeout=18.0):
                comp_ref = fmap[fut]
                try:
                    c_ems, c_phs = fut.result()
                    if c_ems:
                        comp_ref["emails"] = list(dict.fromkeys([*c_ems, *(comp_ref.get("emails") or [])]))[:8]
                    if c_phs:
                        comp_ref["phones"] = list(dict.fromkeys([*(comp_ref.get("phones") or []), *c_phs]))[:6]
                except Exception:
                    continue
        except concurrent.futures.TimeoutError:
            LOGGER.debug("pharma contact crawl partial timeout")
        finally:
            cpool.shutdown(wait=False, cancel_futures=True)
        try:
            CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            CACHE_FILE.write_text(json.dumps({"ts": time.time(), "companies": companies}, ensure_ascii=False), encoding="utf-8")
            _MEM_REGISTRY_CACHE["ts"] = time.time()
            _MEM_REGISTRY_CACHE["tr_companies"] = companies
        except Exception as exc:
            LOGGER.debug("pharma enriched cache write skip: %s", exc)

    inserted = 0
    updated = 0
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    con = sqlite3.connect(str(p), timeout=30.0)
    try:
        con.row_factory = sqlite3.Row
        has_fts = bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='places_fts'").fetchone())
        has_ins_trig = bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND sql LIKE '%places_fts%'").fetchone())
        for comp in companies:
            cname = str(comp.get("company_name") or "").strip()
            emails = [e for e in (comp.get("emails") or []) if "@" in e and not e.endswith(".kep.tr")]
            phones = [ph for ph in (comp.get("phones") or []) if ph]
            ws = str(comp.get("website") or "").strip()
            dom = str(comp.get("domain") or "").strip()
            if not cname or (not emails and not phones and not ws):
                continue
            city = str(comp.get("city") or "İstanbul").strip()
            region = f"{city}, Türkiye"
            cat = str(comp.get("category") or "pharmaceutical manufacturer")
            pid = f"pharma:{dom or fold_tr(cname).replace(' ', '-')[:48]}"
            src_ch = str(comp.get("source_channel") or "İEİS/AİFD/TİTCK")

            existing = con.execute("SELECT rowid, id FROM places WHERE id = ?", (pid,)).fetchone()
            search_blob = f" {fold_tr(cname)} {fold_tr(cat)} ilac pharma pharmaceutical farma saglik biyoteknoloji biotech ecza {fold_tr(city)} {dom} {' '.join(emails)} "
            if existing is None:
                cur = con.execute(
                    """INSERT INTO places (
                         id, name, category, search_text, region, address, lat, lon,
                         website, confidence, operating, source, imported, provenance
                       ) VALUES (?, ?, ?, ?, ?, ?, 41.0082, 28.9784, ?, 0.96, 'active', ?, ?, ?)""",
                    (
                        pid, cname, cat, search_blob, region, str(comp.get("address") or ""),
                        ws, src_ch, now_iso, "tier0_pharma_registry",
                    ),
                )
                rowid = cur.lastrowid
                con.execute(
                    """INSERT OR REPLACE INTO place_meta (place_id, province, district, emails, phones)
                       VALUES (?, ?, '', ?, ?)""",
                    (pid, city, json.dumps(emails, ensure_ascii=False), json.dumps(phones, ensure_ascii=False)),
                )
                if has_fts and not has_ins_trig and rowid:
                    con.execute("INSERT INTO places_fts(rowid, search_text) VALUES (?, ?)", (rowid, search_blob))
                inserted += 1
            else:
                con.execute(
                    """INSERT OR REPLACE INTO place_meta (place_id, province, district, emails, phones)
                       VALUES (?, ?, '', ?, ?)""",
                    (pid, city, json.dumps(emails, ensure_ascii=False), json.dumps(phones, ensure_ascii=False)),
                )
                updated += 1
        con.commit()
    finally:
        con.close()
    return {"checked": len(companies), "inserted": inserted, "updated": updated}
