"""Tier-0 Turkish & Global Marketplace Merchant Intelligence Engine.

Extracts real 3rd-party B2B/B2C sellers, manufacturers, official legal names,
VKN/MERSIS/EU-VAT/GSTIN tax identifiers, direct storefront metadata, and resolves
merchant identities to their official corporate websites for contact harvesting.
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import json
import logging
import os
import re
import time
import unicodedata
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import quote_plus, urljoin, urlsplit

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]

try:
    from curl_cffi import requests as _curl_requests
except ImportError:  # pragma: no cover
    _curl_requests = None  # type: ignore[assignment]

try:
    from duckduckgo_search import DDGS as _DDGS
except ImportError:  # pragma: no cover
    try:
        from ddgs import DDGS as _DDGS
    except ImportError:
        _DDGS = None  # type: ignore[assignment]

_TR_TRANS = str.maketrans("çğıöşüÇĞIİÖŞÜ", "cgiosuCGIIOSU")


def _fold(val: Any) -> str:
    s = unicodedata.normalize("NFKD", str(val or "").translate(_TR_TRANS))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return " ".join(s.lower().split())


# Declarative platform matrix: Türkiye (tr) + Global (global) major marketplaces.
MARKETPLACE_PLATFORMS: Tuple[Dict[str, Any], ...] = (
    # --- Türkiye Pazaryerleri ---
    {
        "key": "trendyol",
        "name": "Trendyol",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("trendyol.com",),
        "store_dork": "site:trendyol.com/magaza",
        "store_path_hints": ("/magaza/",),
        "direct_open": False,
    },
    {
        "key": "hepsiburada",
        "name": "Hepsiburada",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("hepsiburada.com",),
        "store_dork": "site:hepsiburada.com/magaza",
        "store_path_hints": ("/magaza/",),
        "direct_open": True,
    },
    {
        "key": "n11",
        "name": "N11",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("n11.com",),
        "store_dork": "site:n11.com/magaza",
        "store_path_hints": ("/magaza/",),
        "search_url": "https://www.n11.com/arama?q={query}",
        "direct_open": True,
    },
    {
        "key": "ciceksepeti",
        "name": "ÇiçekSepeti",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("ciceksepeti.com",),
        "store_dork": "site:ciceksepeti.com/tum-urunler",
        "store_path_hints": ("/tum-urunler", "/magaza/"),
        "direct_open": True,
    },
    {
        "key": "pazarama",
        "name": "Pazarama",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("pazarama.com",),
        "store_dork": "site:pazarama.com/magaza",
        "store_path_hints": ("/magaza/",),
        "direct_open": False,
    },
    {
        "key": "pttavm",
        "name": "PTTAVM",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("pttavm.com",),
        "store_dork": "site:pttavm.com/magaza",
        "store_path_hints": ("/magaza/",),
        "direct_open": False,
    },
    {
        "key": "sahibinden",
        "name": "Sahibinden",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("sahibinden.com",),
        "store_dork": "site:sahibinden.com -site:www.sahibinden.com -site:banaozel.sahibinden.com -site:yardim.sahibinden.com -site:kurumsal.sahibinden.com -site:s.sahibinden.com",
        "store_path_hints": (".sahibinden.com",),
        "subdomain_store": True,
        "direct_open": False,
    },
    {
        "key": "sahibinden_hizmetler",
        "name": "Sahibinden Hizmetler",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("sahibinden.com",),
        "store_dork": "site:sahibinden.com/hizmetler/p",
        "store_path_hints": ("/hizmetler/p/",),
        "direct_open": False,
    },
    {
        "key": "idefix",
        "name": "İdefix",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("idefix.com",),
        "store_dork": "site:idefix.com/satici",
        "store_path_hints": ("/satici/", "/magaza/"),
        "direct_open": False,
    },
    {
        "key": "koctas",
        "name": "Koçtaş",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("koctas.com.tr",),
        "store_dork": "site:koctas.com.tr/magaza",
        "store_path_hints": ("/magaza/", "/satici/"),
        "direct_open": False,
    },
    {
        "key": "teknosa",
        "name": "Teknosa",
        "region": "tr",
        "country": "Türkiye",
        "iso": "TR",
        "domains": ("teknosa.com",),
        "store_dork": "site:teknosa.com/magaza",
        "store_path_hints": ("/magaza/",),
        "direct_open": False,
    },
    # --- Global Pazaryerleri (B2B & B2C) ---
    {
        "key": "amazon",
        "name": "Amazon",
        "region": "global",
        "country": "Global",
        "iso": "US",
        "domains": (
            "amazon.com", "amazon.de", "amazon.co.uk", "amazon.com.tr",
            "amazon.fr", "amazon.it", "amazon.es", "amazon.ae", "amazon.sa",
        ),
        "store_dork": "(site:amazon.de/sp OR site:amazon.co.uk/sp OR site:amazon.com/sp OR site:amazon.com.tr/sp)",
        "store_path_hints": ("/sp", "/stores/"),
        "direct_open": False,
    },
    {
        "key": "alibaba",
        "name": "Alibaba.com",
        "region": "global",
        "country": "Çin",
        "iso": "CN",
        "domains": ("alibaba.com",),
        "store_dork": "site:alibaba.com/company_profile",
        "store_path_hints": ("/company_profile", ".en.alibaba.com"),
        "direct_open": False,
    },
    {
        "key": "made_in_china",
        "name": "Made-in-China",
        "region": "global",
        "country": "Çin",
        "iso": "CN",
        "domains": ("made-in-china.com",),
        "store_dork": "site:made-in-china.com",
        "store_path_hints": (".en.made-in-china.com", "/company-"),
        "subdomain_store": True,
        "direct_open": True,
    },
    {
        "key": "indiamart",
        "name": "IndiaMART",
        "region": "global",
        "country": "Hindistan",
        "iso": "IN",
        "domains": ("indiamart.com",),
        "store_dork": "site:indiamart.com -inurl:impcat -inurl:proddetail -inurl:city",
        "store_path_hints": ("www.indiamart.com/",),
        "direct_open": True,
    },
    {
        "key": "ebay",
        "name": "eBay",
        "region": "global",
        "country": "Global",
        "iso": "DE",
        "domains": ("ebay.com", "ebay.de", "ebay.co.uk"),
        "store_dork": "(site:ebay.de/str OR site:ebay.co.uk/str OR site:ebay.com/str)",
        "store_path_hints": ("/str/", "/usr/"),
        "direct_open": True,
    },
    {
        "key": "etsy",
        "name": "Etsy",
        "region": "global",
        "country": "Global",
        "iso": "US",
        "domains": ("etsy.com",),
        "store_dork": "site:etsy.com/shop",
        "store_path_hints": ("/shop/",),
        "direct_open": False,
    },
    {
        "key": "mercadolibre",
        "name": "MercadoLibre",
        "region": "global",
        "country": "Meksika",
        "iso": "MX",
        "domains": ("mercadolibre.com.mx", "mercadolivre.com.br", "mercadolibre.com.ar", "mercadolibre.com"),
        "store_dork": "(site:mercadolibre.com.mx/tienda OR site:mercadolivre.com.br/tienda OR site:mercadolibre.com.ar/tienda)",
        "store_path_hints": ("/tienda/", "/perfil/"),
        "direct_open": False,
    },
    {
        "key": "allegro",
        "name": "Allegro",
        "region": "global",
        "country": "Polonya",
        "iso": "PL",
        "domains": ("allegro.pl",),
        "store_dork": "site:allegro.pl/uzytkownik",
        "store_path_hints": ("/uzytkownik/", "/sklep/"),
        "direct_open": False,
    },
    {
        "key": "otto",
        "name": "OTTO",
        "region": "global",
        "country": "Almanya",
        "iso": "DE",
        "domains": ("otto.de",),
        "store_dork": "site:otto.de",
        "store_path_hints": ("/shoppages/", "/marken/"),
        "direct_open": False,
    },
    {
        "key": "aliexpress",
        "name": "AliExpress",
        "region": "global",
        "country": "Çin",
        "iso": "CN",
        "domains": ("aliexpress.com",),
        "store_dork": "site:aliexpress.com/store",
        "store_path_hints": ("/store/",),
        "direct_open": False,
    },
    {
        "key": "walmart",
        "name": "Walmart",
        "region": "global",
        "country": "ABD",
        "iso": "US",
        "domains": ("walmart.com",),
        "store_dork": "site:walmart.com/seller",
        "store_path_hints": ("/seller/", "/reviews/seller/"),
        "direct_open": False,
    },
    {
        "key": "rakuten",
        "name": "Rakuten",
        "region": "global",
        "country": "Japonya",
        "iso": "JP",
        "domains": ("rakuten.co.jp", "rakuten.com"),
        "store_dork": "site:rakuten.co.jp",
        "store_path_hints": ("rakuten.co.jp/",),
        "direct_open": False,
    },
    {
        "key": "europages",
        "name": "Europages",
        "region": "global",
        "country": "Global",
        "iso": "DE",
        "domains": ("europages.com", "europages.com.tr", "europages.co.uk", "europages.de", "europages.fr"),
        "store_dork": "(site:europages.com/companies OR site:europages.com.tr/firmalar OR site:europages.co.uk/companies OR site:europages.com/en/company)",
        "store_path_hints": ("/companies/", "/firmalar/", "/enterprise/", "/company/"),
        "direct_open": False,
    },
    {
        "key": "kompass",
        "name": "Kompass",
        "region": "global",
        "country": "Global",
        "iso": "FR",
        "domains": ("kompass.com",),
        "store_dork": "site:kompass.com/c",
        "store_path_hints": ("/c/",),
        "direct_open": False,
    },
    {
        "key": "globalsources",
        "name": "Global Sources",
        "region": "global",
        "country": "Çin",
        "iso": "CN",
        "domains": ("globalsources.com",),
        "store_dork": "site:globalsources.com",
        "store_path_hints": (".globalsources.com", "/si/"),
        "direct_open": False,
    },
)

PLATFORM_BY_KEY: Dict[str, Dict[str, Any]] = {p["key"]: p for p in MARKETPLACE_PLATFORMS}

MARKETPLACE_ROOT_DOMAINS: frozenset[str] = frozenset(
    dom for plat in MARKETPLACE_PLATFORMS for dom in plat["domains"]
)

# Operator entities that MUST never be mistaken for 3rd-party marketplace sellers.
_PLATFORM_OPERATOR_FOLDS: frozenset[str] = frozenset({
    "trendyol", "dsm grup", "dsm grup danismanlik", "trendyol.com",
    "hepsiburada", "d-market", "d market elektronik", "hepsiburada.com",
    "n11", "dogus planet", "n11.com",
    "ciceksepeti", "ciceksepeti internet", "ciceksepeti.com",
    "pazarama", "pttavm", "epttavm", "ptt avm",
    "sahibinden", "sahibinden bilgi", "sahibinden.com",
    "idefix", "koctas", "teknosa",
    "amazon", "amazon europe", "amazon eu", "amazon services", "amazon.com", "amazon.de",
    "alibaba", "alibaba group", "alibaba.com", "aliexpress",
    "made-in-china", "focus technology", "indiamart", "indiamart intermesh",
    "ebay", "ebay gmbh", "ebay inc", "etsy", "etsy ireland",
    "mercadolibre", "mercadolivre", "allegro", "otto gmbh", "walmart",
    "rakuten", "europages", "kompass", "global sources", "globalsources",
    "cloudflare", "just a moment", "attention required", "access denied", "error page",
})

_DOMAIN_COUNTRY_MAP: Dict[str, Tuple[str, str]] = {
    "amazon.de": ("Almanya", "DE"),
    "otto.de": ("Almanya", "DE"),
    "ebay.de": ("Almanya", "DE"),
    "europages.de": ("Almanya", "DE"),
    "amazon.co.uk": ("İngiltere", "GB"),
    "ebay.co.uk": ("İngiltere", "GB"),
    "europages.co.uk": ("İngiltere", "GB"),
    "amazon.com.tr": ("Türkiye", "TR"),
    "europages.com.tr": ("Türkiye", "TR"),
    "amazon.fr": ("Fransa", "FR"),
    "europages.fr": ("Fransa", "FR"),
    "amazon.it": ("İtalya", "IT"),
    "amazon.es": ("İspanya", "ES"),
    "amazon.ae": ("BAE", "AE"),
    "amazon.sa": ("Suudi Arabistan", "SA"),
    "amazon.com": ("ABD", "US"),
    "walmart.com": ("ABD", "US"),
    "allegro.pl": ("Polonya", "PL"),
    "mercadolibre.com.mx": ("Meksika", "MX"),
    "mercadolivre.com.br": ("Brezilya", "BR"),
    "mercadolibre.com.ar": ("Arjantin", "AR"),
    "rakuten.co.jp": ("Japonya", "JP"),
    "indiamart.com": ("Hindistan", "IN"),
    "alibaba.com": ("Çin", "CN"),
    "made-in-china.com": ("Çin", "CN"),
    "aliexpress.com": ("Çin", "CN"),
    "globalsources.com": ("Çin", "CN"),
}

_TR_CITIES_FOLDED: Tuple[str, ...] = (
    "adana", "adiyaman", "afyonkarahisar", "agri", "aksaray", "amasya", "ankara", "antalya",
    "ardahan", "artvin", "aydin", "balikesir", "bartin", "batman", "bayburt", "bilecik",
    "bingol", "bitlis", "bolu", "burdur", "bursa", "canakkale", "cankiri", "corum",
    "denizli", "diyarbakir", "duzce", "edirne", "elazig", "erzincan", "erzurum", "eskisehir",
    "gaziantep", "giresun", "gumushane", "hakkari", "hatay", "igdir", "isparta", "istanbul",
    "izmir", "kahramanmaras", "karabuk", "karaman", "kars", "kastamonu", "kayseri", "kilis",
    "kirikkale", "kirklareli", "kirsehir", "kocaeli", "konya", "kutahya", "malatya", "manisa",
    "mardin", "mersin", "mugla", "mus", "nevsehir", "nigde", "ordu", "osmaniye", "rize",
    "sakarya", "samsun", "sanliurfa", "siirt", "sinop", "sirnak", "sivas", "tekirdag",
    "tokat", "trabzon", "tunceli", "usak", "van", "yalova", "yozgat", "zonguldak",
)

_BLOCK_SIGNATURES: Tuple[str, ...] = (
    "just a moment...", "cf-browser-verification", "attention required!",
    "verify you are human", "robot check", "access denied", "g-recaptcha",
    "h-captcha", "turnstile",
)

_STORE_SUFFIX_RE = re.compile(
    r"\s*(?:"
    r"[-–|]\s*(?:trendyol|hepsiburada|n11(?:\.com)?|pazarama|pttavm|çiceksepeti|ciceksepeti|idefix|koçtaş|koctas|teknosa|sahibinden(?:\.com)?|amazon(?:\.[a-z.]+)?|alibaba(?:\.com)?|made-in-china(?:\.com)?|indiamart|ebay|etsy|mercadolibre|mercadolivre|allegro|otto|walmart|rakuten|europages|kompass|global\s*sources).*$"
    r"|\s+[-–|]\s*sayfa\s*\d+.*$|\s+mağazası.*$|\s+ürünleri,?\s*(?:modelleri|indirimleri|kampanyaları).*$|\s+online\s+alışveriş.*$|\s+vasıta\s+ilanları.*$|\s+emlak\s+ilanları.*$|\s+-\s+contact\s+details.*$"
    r"|\s*\|\s*\d+\+?\s*listings\s+for\s+sale.*$|\s*\|\s*updated\s+[a-z]+\s+\d{4}.*$"
    r")",
    re.IGNORECASE,
)


def split_merchant_brand_words(raw_name: str, keyword: str = "") -> Tuple[str, List[str]]:
    """Split CamelCase, snake_case, and joined Turkish/English compound storefront names into clean brand tokens."""
    s = re.sub(r"[_\-.]+", " ", str(raw_name or "").strip())
    # Split CamelCase boundaries: BayNuvolaMutfak -> Bay Nuvola Mutfak, DiscountCabinetCenter -> Discount Cabinet Center
    s = re.sub(r"([a-zçğıöşü])([A-ZÇĞIİÖŞÜ])", r"\1 \2", s)
    s = re.sub(r"([A-ZÇĞIİÖŞÜ]+)([A-ZÇĞIİÖŞÜ][a-zçğıöşü])", r"\1 \2", s)
    # Split known trailing industry words stuck onto lowercase single-word slugs (e.g. hanendemutfak -> hanende mutfak)
    if " " not in s and len(s) >= 8:
        kw_f = _fold(keyword)
        stems = [w for w in ([kw_f] if len(kw_f) >= 4 and " " not in kw_f else [])] + [
            "mutfak", "mobilya", "makina", "makine", "tekstil", "insaat", "elektrik", "otomotiv",
            "medikal", "plastik", "metal", "celik", "dekorasyon", "kitchen", "cabinet", "furniture",
            "hardware", "industrial", "retail", "store", "group",
        ]
        s_fold = _fold(s)
        for st in stems:
            if s_fold.endswith(st) and len(s_fold) > len(st) + 2:
                prefix_len = len(s) - len(st)
                s = f"{s[:prefix_len]} {s[prefix_len:]}"
                break
            if s_fold.startswith(st) and len(s_fold) > len(st) + 2:
                s = f"{s[:len(st)]} {s[len(st):]}"
                break
    spaced = " ".join(s.split())
    toks = [t for t in re.findall(r"[a-z0-9]{2,}", _fold(spaced))]
    return spaced, toks


_SAHIBINDEN_SYSTEM_SUBDOMAINS: frozenset[str] = frozenset({
    "www", "m", "banaozel", "secure", "yardim", "kurumsal", "s", "st", "i0", "s0",
    "shbd", "api", "login", "kariyer", "blog", "emlakofisim", "galerim", "ilan",
})

_TR_CITY_DISPLAY_BY_FOLD: Dict[str, str] = {
    "adana": "Adana", "adiyaman": "Adıyaman", "afyonkarahisar": "Afyonkarahisar", "agri": "Ağrı",
    "aksaray": "Aksaray", "amasya": "Amasya", "ankara": "Ankara", "antalya": "Antalya",
    "ardahan": "Ardahan", "artvin": "Artvin", "aydin": "Aydın", "balikesir": "Balıkesir",
    "bartin": "Bartın", "batman": "Batman", "bayburt": "Bayburt", "bilecik": "Bilecik",
    "bingol": "Bingöl", "bitlis": "Bitlis", "bolu": "Bolu", "burdur": "Burdur",
    "bursa": "Bursa", "canakkale": "Çanakkale", "cankiri": "Çankırı", "corum": "Çorum",
    "denizli": "Denizli", "diyarbakir": "Diyarbakır", "duzce": "Düzce", "edirne": "Edirne",
    "elazig": "Elazığ", "erzincan": "Erzincan", "erzurum": "Erzurum", "eskisehir": "Eskişehir",
    "gaziantep": "Gaziantep", "giresun": "Giresun", "gumushane": "Gümüşhane", "hakkari": "Hakkari",
    "hatay": "Hatay", "igdir": "Iğdır", "isparta": "Isparta", "istanbul": "İstanbul",
    "izmir": "İzmir", "kahramanmaras": "Kahramanmaraş", "karabuk": "Karabük", "karaman": "Karaman",
    "kars": "Kars", "kastamonu": "Kastamonu", "kayseri": "Kayseri", "kilis": "Kilis",
    "kirikkale": "Kırıkkale", "kirklareli": "Kırklareli", "kirsehir": "Kırşehir", "kocaeli": "Kocaeli",
    "konya": "Konya", "kutahya": "Kütahya", "malatya": "Malatya", "manisa": "Manisa",
    "mardin": "Mardin", "mersin": "Mersin", "mugla": "Muğla", "mus": "Muş",
    "nevsehir": "Nevşehir", "nigde": "Niğde", "ordu": "Ordu", "osmaniye": "Osmaniye",
    "rize": "Rize", "sakarya": "Sakarya", "samsun": "Samsun", "sanliurfa": "Şanlıurfa",
    "siirt": "Siirt", "sinop": "Sinop", "sirnak": "Şırnak", "sivas": "Sivas",
    "tekirdag": "Tekirdağ", "tokat": "Tokat", "trabzon": "Trabzon", "tunceli": "Tunceli",
    "usak": "Uşak", "van": "Van", "yalova": "Yalova", "yozgat": "Yozgat", "zonguldak": "Zonguldak",
}

_SAHIBINDEN_CAT_TAIL_RE = re.compile(
    r"\s+(?:"
    r"İkinci\s+El\s+ve\s+Sıfır(?:\s+Alışveriş)?|"
    r"ikinci\s+el\s+ve\s+sıfır(?:\s+alışveriş)?|"
    r"İş\s+Makineleri\s*(?:&|ve)\s*Sanayi|"
    r"Yedek\s+Parça,?\s*Aksesuar(?:\s*,?\s*Donanım\s*(?:&|ve)\s*Tuning)?|"
    r"Vasıta(?:\s+İlanları)?|"
    r"Emlak(?:\s+İlanları|\s+Ofisi)?|"
    r"Alışveriş\s+İlanları|"
    r"Hayvanlar\s+Alemi|"
    r"Ustalar\s+ve\s+Hizmetler|"
    r"satılık\s+ve\s+kiralık|"
    r"ilanları\s+sahibinden"
    r").*$",
    re.IGNORECASE,
)


def extract_sahibinden_corporate_profile(raw_title: Any, raw_snippet: Any, url: str) -> Dict[str, str]:
    """Extract corporate store name, province (İl), district (İlçe), and store subdomain slug from *.sahibinden.com."""
    parsed = urlsplit(str(url or ""))
    host = (parsed.hostname or "").lower()
    sub = host.split(".")[0] if host.endswith(".sahibinden.com") else ""
    store_slug = sub if sub and sub not in _SAHIBINDEN_SYSTEM_SUBDOMAINS else ""

    t = re.sub(r"\s+", " ", _html.unescape(str(raw_title or ""))).strip()
    t = re.sub(r"^sahibinden(?:\.com)?\s*[-–|:]\s*", "", t, flags=re.I).strip()
    t = _STORE_SUFFIX_RE.sub("", t).strip(" -–|·:,.")

    city_out = ""
    district_out = ""
    words = t.split()
    if len(words) >= 3:
        w0_f = _fold(words[0])
        if w0_f in _TR_CITY_DISPLAY_BY_FOLD:
            city_out = _TR_CITY_DISPLAY_BY_FOLD[w0_f]
            if _fold(words[1]) not in ("ilanlari", "vasita", "emlak", "is", "ikinci"):
                district_out = words[1].strip(" -–|·:,.")
                t = " ".join(words[2:]).strip()
            else:
                t = " ".join(words[1:]).strip()

    t_name = _SAHIBINDEN_CAT_TAIL_RE.sub("", t).strip(" -–|·:,")

    # Cross-check snippet prefix "<TAM İŞLETME ÜNVANI> - ..." which is never truncated by SERP title ellipsis
    snip = re.sub(r"\s+", " ", _html.unescape(str(raw_snippet or ""))).strip()
    snip_name = ""
    if " - " in snip:
        cand_s = snip.split(" - ", 1)[0].strip(" -–|·:,")
        if 3 <= len(cand_s) <= 88 and not cand_s.lower().startswith("sahibinden"):
            cs_words = cand_s.split()
            if cs_words and _fold(cs_words[0]) in _TR_CITY_DISPLAY_BY_FOLD and len(cs_words) >= 3:
                if not city_out:
                    city_out = _TR_CITY_DISPLAY_BY_FOLD[_fold(cs_words[0])]
                    district_out = cs_words[1]
                cand_s = " ".join(cs_words[2:])
            cand_s = _SAHIBINDEN_CAT_TAIL_RE.sub("", cand_s).strip(" -–|·:,")
            if cand_s and not is_platform_operator_name(cand_s):
                snip_name = cand_s

    best_name = t_name
    if snip_name and (
        not best_name
        or "..." in best_name
        or "…" in best_name
        or (_LEGAL_ENTITY_MARKER_RE.search(snip_name) and not _LEGAL_ENTITY_MARKER_RE.search(best_name))
        or (len(snip_name) > len(best_name) and _fold(best_name)[:10] in _fold(snip_name))
    ):
        best_name = snip_name

    if not best_name or is_platform_operator_name(best_name):
        best_name = store_slug.replace("-", " ").title() if store_slug else ""

    legal_nm = best_name if _LEGAL_ENTITY_MARKER_RE.search(best_name) else ""
    return {
        "seller_name": best_name[:140],
        "legal_company_name": legal_nm[:160],
        "city": city_out,
        "district": district_out,
        "store_slug": store_slug,
    }


_HIZMETLER_NON_NAME_WORDS: frozenset[str] = frozenset({
    "mutfak", "mobilya", "dekorasyon", "dekarasyon", "tadilat", "nakliyat", "nakliye",
    "depolama", "insaat", "yapi", "mimarlik", "ic", "dis", "tesisat", "elektrik",
    "boya", "badana", "temizlik", "servis", "servisi", "teknik", "oto", "tamir",
    "cilingir", "klima", "kombi", "cam", "balkon", "pvc", "dogalgaz", "kalorifer",
    "izolasyon", "cati", "parke", "fayans", "mermer", "granit", "celik", "kapi",
    "demir", "dograma", "aluminyum", "peyzaj", "bahce", "organizasyon", "fotograf",
    "ozel", "ders", "hizmet", "hizmetleri", "magazasi", "usta", "ustasi", "grup",
    "group", "ticaret", "sanayi", "ltd", "sti", "evden", "eve", "sehir", "arasi",
    "banyo", "tasimacilik", "transport", "lojistik", "merkezi", "atolyesi",
})

_HIZMETLER_TITLE_TAIL_RE = re.compile(
    r"\s*(?:[-–|]\s*Her\s+İşin\s+Ustası.*$|[-–|]\s*sahibinden(?:\.com)?.*$|\.\.\.\s*[-–|]\s*Sahibinden.*$)",
    re.IGNORECASE,
)


def extract_sahibinden_hizmetler_profile(raw_title: Any, raw_snippet: Any, url: str) -> Dict[str, str]:
    """Extract verified service business name, owner full name, city, and brand slug from sahibinden.com/hizmetler/p/<slug>."""
    parsed = urlsplit(str(url or ""))
    path = parsed.path or ""
    m_slug = re.search(r"/hizmetler/p/([a-zA-Z0-9_-]+)", path, re.I)
    raw_slug = re.sub(r"-\d{3,}$", "", (m_slug.group(1) if m_slug else "")).strip("-_").lower()
    slug_parts = [p for p in raw_slug.split("-") if p]

    if len(slug_parts) >= 4 and len(slug_parts) % 2 == 0:
        half = len(slug_parts) // 2
        if slug_parts[:half] == slug_parts[half:]:
            slug_parts = slug_parts[:half]

    t = re.sub(r"\s+", " ", _html.unescape(str(raw_title or ""))).strip()
    t = _HIZMETLER_TITLE_TAIL_RE.sub("", t).strip(" -–|·:,")
    t = _STORE_SUFFIX_RE.sub("", t).strip(" -–|·:,")

    owner_from_title = ""
    if "-" in t and " - " not in t:
        left_t, right_t = [x.strip() for x in t.rsplit("-", 1)]
        r_words = right_t.split()
        if 2 <= len(r_words) <= 3 and all(_fold(w) not in _HIZMETLER_NON_NAME_WORDS for w in r_words):
            t = left_t
            owner_from_title = right_t

    t_fold_toks = set(re.findall(r"[a-z0-9]{2,}", _fold(t)))
    owner_toks: List[str] = []
    biz_slug_toks = list(slug_parts)
    if len(slug_parts) >= 3:
        cand_owner: List[str] = []
        idx = len(slug_parts) - 1
        while idx >= 1 and len(cand_owner) < 3:
            tk = slug_parts[idx]
            if not tk.isalpha() or len(tk) < 2 or tk in _HIZMETLER_NON_NAME_WORDS or tk in _TR_CITY_DISPLAY_BY_FOLD:
                break
            if len(cand_owner) >= 2 and tk in t_fold_toks:
                break
            cand_owner.insert(0, tk)
            idx -= 1
        if len(cand_owner) >= 2:
            owner_toks = cand_owner
            biz_slug_toks = slug_parts[: len(slug_parts) - len(cand_owner)]

    owner_name = owner_from_title or (" ".join(w.capitalize() for w in owner_toks) if owner_toks else "")
    snip = re.sub(r"\s+", " ", _html.unescape(str(raw_snippet or ""))).strip()
    city_out = ""
    f_blob = _fold(f"{t} {snip}")
    for c_fold, c_disp in _TR_CITY_DISPLAY_BY_FOLD.items():
        if re.search(rf"\b{c_fold}\b", f_blob):
            city_out = c_disp
            break
    if not city_out and "didim" in f_blob:
        city_out = "Aydın"
    elif not city_out and any(x in f_blob for x in ("bodrum", "fethiye", "marmaris")):
        city_out = "Muğla"
    elif not city_out and any(x in f_blob for x in ("alanya", "manavgat")):
        city_out = "Antalya"
    elif not city_out and any(x in f_blob for x in ("corlu", "cerkezkoy")):
        city_out = "Tekirdağ"
    elif not city_out and "gebze" in f_blob:
        city_out = "Kocaeli"
    elif not city_out and "inegol" in f_blob:
        city_out = "Bursa"

    seller_name = t if (t and not is_platform_operator_name(t)) else " ".join(w.capitalize() for w in (biz_slug_toks or slug_parts))
    store_slug = "".join(biz_slug_toks) if biz_slug_toks else "".join(slug_parts[:2])
    legal_nm = seller_name if _LEGAL_ENTITY_MARKER_RE.search(seller_name) else ""
    return {
        "seller_name": seller_name[:140],
        "legal_company_name": legal_nm[:160],
        "owner_name": owner_name[:80],
        "city": city_out,
        "district": "",
        "store_slug": store_slug[:64],
    }


def is_valid_storefront_hit(url: str, plat: Dict[str, Any]) -> bool:
    """Ensure URL represents an actual seller storefront / manufacturer company profile, not a category directory."""
    parsed = urlsplit(str(url or ""))
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()
    key = plat.get("key", "")
    if re.search(r"/(?:arama|search|impcat|proddetail|products-search|hot-china-products|product-directory|market|c/|b\b)", path):
        return False
    if key == "sahibinden":
        if not host.endswith(".sahibinden.com"):
            return False
        sub = host.split(".")[0]
        return bool(sub) and sub not in _SAHIBINDEN_SYSTEM_SUBDOMAINS and "/ilan/" not in path
    if key == "sahibinden_hizmetler":
        return (
            host in ("www.sahibinden.com", "sahibinden.com")
            and path.startswith("/hizmetler/p/")
            and not path.startswith("/hizmetler/p/hizmetler-magazasi")
            and len(path) > len("/hizmetler/p/") + 3
        )
    if key == "made_in_china":
        return ".en.made-in-china.com" in host or "/company-" in path
    if key == "indiamart":
        segs = [s for s in path.strip("/").split("/") if s]
        return len(segs) >= 1 and "dir.indiamart.com" not in host and segs[0] not in ("impcat", "proddetail", "city", "search", "aboutus")
    if key == "alibaba":
        return "/company_profile" in path or ".en.alibaba.com" in host
    if key == "europages":
        return any(h in path for h in ("/company", "/enterprise/", "/firmalar/")) and "/companies/" not in path
    hints = plat.get("store_path_hints") or ()
    return any(h in (host + path) for h in hints) if hints else True


def match_marketplace_platform(url_or_host: str) -> Optional[Dict[str, Any]]:
    """Identify marketplace platform configuration from any storefront/product/host string."""
    raw = str(url_or_host or "").strip().lower()
    if not raw:
        return None
    parsed = urlsplit(raw) if "://" in raw else None
    host = (parsed.hostname if parsed is not None else raw.split("/")[0]).lower().lstrip("www.") if raw else ""
    if not host:
        return None
    path_low = (parsed.path.lower() if parsed is not None else ("/" + raw.split("/", 1)[1] if "/" in raw else ""))
    if (host == "sahibinden.com" or host.endswith(".sahibinden.com")) and path_low.startswith("/hizmetler/"):
        return PLATFORM_BY_KEY.get("sahibinden_hizmetler")
    for plat in MARKETPLACE_PLATFORMS:
        if plat["key"] == "sahibinden_hizmetler":
            continue
        for dom in plat["domains"]:
            if host == dom or host.endswith("." + dom):
                return plat
    return None


def is_marketplace_domain(host: str) -> bool:
    """Return True if host belongs to a recognized Turkish or Global marketplace."""
    return match_marketplace_platform(host) is not None


def is_platform_operator_name(name: Any) -> bool:
    """Guard against mistaking a marketplace platform operator for a 3rd-party seller."""
    f = _fold(name)
    if not f or len(f) < 2:
        return True
    if f in _PLATFORM_OPERATOR_FOLDS:
        return True
    return any(
        f.startswith(op + " ") and len(f) <= len(op) + 28
        for op in (
            "trendyol", "hepsiburada", "ciceksepeti", "dsm grup", "d-market",
            "dogus planet", "amazon europe", "amazon eu", "indiamart intermesh",
        )
    )


def _extract_url_store_slug(url: str, plat: Optional[Dict[str, Any]]) -> str:
    parsed = urlsplit(str(url or ""))
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""
    if plat:
        if plat.get("subdomain_store") and host:
            sub = host.split(".")[0]
            if sub not in ("www", "m", "tr", "en", "dir", "shop", "de", "uk", "fr", "es", "it") and len(sub) >= 3:
                return sub.replace("-", " ").title()[:100]
        m = re.search(r"/(?:magaza/profil|magaza|satici|shop|store|str|tienda|uzytkownik|seller|companies|firmalar)/([^/?#]+)", path, re.I)
        if m:
            slug = re.sub(r"-(?:m|s)-\d+$", "", m.group(1)).replace("-", " ").replace("_", " ").strip()
            if slug and not is_platform_operator_name(slug):
                return slug.title()[:100]
        if plat["key"] == "indiamart":
            segs = [seg for seg in path.strip("/").split("/") if seg]
            if segs and segs[0] not in ("impcat", "proddetail", "city", "search", "aboutus"):
                return segs[0].replace("-", " ").title()[:100]
    return ""


_GENERIC_B2B_TITLE_PREFIX_RE = re.compile(
    r"^(?:company\s+(?:overview|profile|information|introduction)|contact\s+(?:information|details|us)|about\s+us|factory\s+tour|product\s+catalog(?:ue)?)\s*[-–|:]\s*",
    re.IGNORECASE,
)

_LEGAL_ENTITY_MARKER_RE = re.compile(
    r"\b(?:co\.?,?\s*ltd\.?|ltd\.?\s*şti\.?|a\.?\s*ş\.?|llc|inc\.?|gmbh|corp\.?|pvt\.?\s*ltd\.?|s\.?r\.?l\.?|s\.?a\.?s\.?|industrial|technology|manufacturing|sanayi|ticaret)\b",
    re.IGNORECASE,
)


def clean_marketplace_seller_name(raw_title: Any, url: str = "", platform: Optional[Dict[str, Any]] = None) -> str:
    """Extract crisp merchant/seller/brand name from storefront page title, URL slug, or company field."""
    plat = platform or match_marketplace_platform(url)
    url_slug = _extract_url_store_slug(url, plat)
    title = re.sub(r"\s+", " ", _html.unescape(str(raw_title or ""))).strip()
    if title:
        cleaned = _STORE_SUFFIX_RE.sub("", title).strip(" -–|·:,")
        cleaned = _GENERIC_B2B_TITLE_PREFIX_RE.sub("", cleaned).strip(" -–|·:,")
        # For Alibaba / Made-in-China / IndiaMART "<Product> - <Company Co., Ltd.>" titles, extract the company half
        if " - " in cleaned or " – " in cleaned:
            parts_dash = [p.strip() for p in re.split(r"\s+[-–]\s+", cleaned) if p.strip()]
            if len(parts_dash) >= 2:
                if _LEGAL_ENTITY_MARKER_RE.search(parts_dash[-1]) and not _LEGAL_ENTITY_MARKER_RE.search(parts_dash[0]):
                    cleaned = parts_dash[-1]
                elif _LEGAL_ENTITY_MARKER_RE.search(parts_dash[0]) and not _LEGAL_ENTITY_MARKER_RE.search(parts_dash[-1]):
                    cleaned = parts_dash[0]
        # Strip trailing "... Manufacturer from <City>" / "Service Provider from ..." when URL slug gives real brand
        if url_slug and re.search(
            r"\b(?:manufacturer|supplier|exporter|wholesaler|service\s+provider|custom\s+joine[ry]y?|products?,?\s+china)\b",
            cleaned,
            re.I,
        ) and not _LEGAL_ENTITY_MARKER_RE.search(cleaned):
            return url_slug
        if cleaned and not is_platform_operator_name(cleaned):
            low_f = _fold(cleaned)
            # Strip generic Sahibinden/search wrappers around actual shop title
            if plat and plat["key"] == "sahibinden":
                sh_prof = extract_sahibinden_corporate_profile(title, "", url)
                if sh_prof["seller_name"]:
                    return sh_prof["seller_name"]
            if cleaned and not any(g in low_f for g in (
                "modelleri ve fiyatlari", "aradigin urun", "online alisveris sitesi",
                "search results", "products search", "hot china products",
            )):
                return cleaned[:140]

    return url_slug


def _extract_balanced_json_object(text: str, key_marker: str) -> Optional[Dict[str, Any]]:
    """Safely parse the JSON object immediately following a key like '\"seller\":{' in SSR hydration HTML."""
    idx = text.find(key_marker)
    if idx < 0:
        return None
    brace_start = text.find("{", idx)
    if brace_start < 0 or brace_start - idx > 40:
        return None
    depth = 0
    in_str = False
    esc = False
    limit = min(len(text), brace_start + 16000)
    for pos in range(brace_start, limit):
        ch = text[pos]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                blob = text[brace_start : pos + 1]
                try:
                    obj = json.loads(blob)
                    return obj if isinstance(obj, dict) else None
                except Exception:
                    return None
    return None


def _valid_gib_vkn(vkn: str) -> bool:
    s = re.sub(r"\D", "", str(vkn or ""))
    if len(s) != 10 or len(set(s)) == 1:
        return False
    total = 0
    for i in range(9):
        tmp = (int(s[i]) + (9 - i)) % 10
        total += 9 if tmp == 9 else ((tmp * (2 ** (9 - i))) % 9)
    return ((10 - (total % 10)) % 10) == int(s[9])


def _infer_country_city_for_marketplace(url: str, blob_text: str, plat: Dict[str, Any], default_country: str) -> Tuple[str, str]:
    host = (urlsplit(str(url or "")).hostname or "").lower().lstrip("www.")
    country = plat["country"]
    if country == "Global":
        for dom_k, (ctry, _iso) in _DOMAIN_COUNTRY_MAP.items():
            if host == dom_k or host.endswith("." + dom_k):
                country = ctry
                break
        if country == "Global":
            low = _fold(blob_text[:4000])
            if "turkey" in low or "turkiye" in low or "+90" in blob_text[:4000]:
                country = "Türkiye"
            elif "germany" in low or "deutschland" in low or "+49" in blob_text[:4000]:
                country = "Almanya"
            elif "china" in low or "guangdong" in low or "zhejiang" in low or "jiangsu" in low:
                country = "Çin"
            elif "india" in low or "mumbai" in low or "delhi" in low or "gujarat" in low:
                country = "Hindistan"
            elif "united kingdom" in low or "+44" in blob_text[:4000]:
                country = "İngiltere"
            elif default_country and default_country not in ("Global", "Dünya"):
                country = default_country

    city = ""
    f_blob = _fold(blob_text[:5000])
    if country == "Türkiye":
        for c in _TR_CITIES_FOLDED:
            if re.search(rf"\b{c}\b", f_blob):
                city = c.capitalize()
                if city == "Istanbul":
                    city = "İstanbul"
                elif city == "Izmir":
                    city = "İzmir"
                break
    return country, city


def parse_marketplace_storefront_html(
    html_text: str,
    url: str,
    platform: Optional[Dict[str, Any]] = None,
    snippet: str = "",
) -> Dict[str, Any]:
    """Parse real 3rd-party seller company, legal IDs (VKN/MERSIS/EU-VAT), phones, emails,
    external company website links, and discovered sibling store URLs from storefront HTML."""
    plat = platform or match_marketplace_platform(url) or {
        "key": "marketplace", "name": "Pazaryeri", "region": "global", "country": "Global", "iso": "TR", "domains": ()
    }
    raw = str(html_text or "")
    low = raw.lower()
    blocked = any(sig in low[:6000] for sig in _BLOCK_SIGNATURES)

    out: Dict[str, Any] = {
        "platform_key": plat["key"],
        "platform_name": plat["name"],
        "marketplace_region": plat["region"],
        "storefront_url": url,
        "seller_name": "",
        "legal_company_name": "",
        "external_website": "",
        "emails": [],
        "phones": [],
        "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""},
        "country": plat["country"],
        "city": "",
        "district": "",
        "store_slug": "",
        "owner_name": "",
        "address": "",
        "blocked": blocked,
        "discovered_store_urls": [],
    }
    if not raw or blocked:
        return out

    # Discover linked store URLs (e.g. N11 search -> /magaza/<slug>, MIC search -> *.en.made-in-china.com)
    if plat["key"] == "n11":
        for slug in re.findall(r'href=["\'](?:https://www\.n11\.com)?(/magaza/[a-zA-Z0-9_-]{2,64})', raw):
            cand = "https://www.n11.com" + slug
            if cand not in out["discovered_store_urls"]:
                out["discovered_store_urls"].append(cand)
    elif plat["key"] == "made_in_china":
        for sub_u in re.findall(r'https?://[a-z0-9-]+\.en\.made-in-china\.com(?:/contact-info\.html)?', raw, re.I):
            base = sub_u if sub_u.lower().endswith("contact-info.html") else sub_u.rstrip("/") + "/contact-info.html"
            if base not in out["discovered_store_urls"]:
                out["discovered_store_urls"].append(base)

    # 1. N11 exact hydrated seller JSON object (verified live schema)
    if plat["key"] == "n11":
        seller_obj = _extract_balanced_json_object(raw, '"seller":{')
        if isinstance(seller_obj, dict):
            bname = str(seller_obj.get("businessName") or seller_obj.get("companyName") or "").strip()
            nick = str(seller_obj.get("nickName") or "").strip()
            mersis = re.sub(r"\D", "", str(seller_obj.get("mersisNo") or ""))
            reg_em = str(seller_obj.get("registeredEmail") or "").strip().lower()
            if bname and not is_platform_operator_name(bname):
                out["legal_company_name"] = bname[:160]
                out["seller_name"] = bname[:160]
            elif nick and not is_platform_operator_name(nick):
                out["seller_name"] = nick[:120]
            if len(mersis) == 16:
                out["corporate_ids"]["mersis"] = mersis
                if _valid_gib_vkn(mersis[1:11]):
                    out["corporate_ids"]["vkn"] = mersis[1:11]
            if reg_em and reg_em.endswith(".kep.tr"):
                out["corporate_ids"]["kep"] = reg_em
            elif reg_em and "@" in reg_em:
                out["emails"].append(reg_em)

    # 2. Generic SSR hydration seller fields (Trendyol / Hepsiburada / Pazarama / AliExpress / Amazon)
    if not out["legal_company_name"]:
        for key_rx in (
            r'"businessName"\s*:\s*"([^"]{3,140})"',
            r'"officialName"\s*:\s*"([^"]{3,140})"',
            r'"companyName"\s*:\s*"([^"]{3,140})"',
            r'"companyTitle"\s*:\s*"([^"]{3,140})"',
            r'"traderName"\s*:\s*"([^"]{3,140})"',
            r'"sellerName"\s*:\s*"([^"]{3,120})"',
            r'"merchantName"\s*:\s*"([^"]{3,120})"',
        ):
            m = re.search(key_rx, raw)
            if m:
                cand_nm = _html.unescape(m.group(1)).strip()
                if cand_nm and not is_platform_operator_name(cand_nm):
                    out["legal_company_name"] = cand_nm[:160]
                    out["seller_name"] = out["seller_name"] or cand_nm[:160]
                    break

    # 3. EU DSA / Amazon / eBay / Etsy Business Seller Disclosure HTML blocks
    visible = re.sub(r"<script[^>]*>.*?</script>|<style[^>]*>.*?</style>", " ", raw, flags=re.S | re.I)
    visible = re.sub(r"<[^>]+>", " ", _html.unescape(visible))
    visible = re.sub(r"\s+", " ", visible).strip()

    for lbl_rx in (
        r"(?:Business Name|Geschäftsname|Firmenname|Legal Name|Trader Name|Şirket Ünvanı|Ticari Ünvan|Satıcı Ünvanı)\s*[:\-]\s*([^|;]{3,110}?)(?=\s+(?:Business|Adresse|Address|VAT|USt|Tax|Phone|Telefon|E-?mail|MERSİS|Handelsregister|$))",
    ):
        m_biz = re.search(lbl_rx, visible, re.I)
        if m_biz:
            cand_biz = m_biz.group(1).strip(" .,-:")
            if cand_biz and not is_platform_operator_name(cand_biz):
                out["legal_company_name"] = out["legal_company_name"] or cand_biz[:140]
                out["seller_name"] = out["seller_name"] or cand_biz[:140]

    # EU VAT / USt-IdNr / GSTIN / Turkish MERSIS & VKN (strict contextual prefix avoids SKU collisions)
    m_vat = re.search(
        r"(?:VAT(?:\s*(?:No|Number|ID))?|USt[\-\s]?IdNr\.?|Steuernummer|TVA|NIP|BTW|Partita\s*IVA|CIF|NIF)\s*[:#\-]?\s*((?:DE|AT|FR|NL|PL|IT|ES|BE|GB)[0-9A-Z]{8,12})\b",
        visible,
        re.I,
    )
    if m_vat and not out["corporate_ids"]["eu_vat"]:
        v_code = m_vat.group(1).upper()
        if not v_code.startswith("DE000"):
            out["corporate_ids"]["eu_vat"] = v_code

    m_mersis = re.search(r"\b(0[0-9]{15})\b", visible)
    if m_mersis and not out["corporate_ids"]["mersis"] and _valid_gib_vkn(m_mersis.group(1)[1:11]):
        out["corporate_ids"]["mersis"] = m_mersis.group(1)
        out["corporate_ids"]["vkn"] = m_mersis.group(1)[1:11]

    # Address line extraction for EU / Made-in-China / TR seller blocks
    m_addr = re.search(
        r"(?:Business Address|Adresse|Contact Address|Adres)\s*[:\-]\s*([^|]{8,160}?)(?=\s+(?:VAT|USt|Phone|Telefon|E-?mail|Send Inquiry|Back to|$))",
        visible,
        re.I,
    )
    if m_addr:
        out["address"] = m_addr.group(1).strip(" .,-:")[:180]

    # Title fallback only on storefront/profile pages, never on generic search-listing pages
    is_search_listing = bool(re.search(r"/(?:arama|search|sr\b|impcat|products-search|sch/)|[?&](?:q|query|searchtext)=", url, re.I))
    if not out["seller_name"] and not is_search_listing:
        m_t = re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
        t_txt = m_t.group(1) if m_t else ""
        out["seller_name"] = clean_marketplace_seller_name(t_txt, url, plat)

    # Extract usable external company website links (ignore platform, social, CDN, ad links)
    for href in re.findall(r'href=["\'](https?://[^"\'\s<>]+)["\']', raw, re.I):
        h_host = (urlsplit(href).hostname or "").lower().lstrip("www.")
        if not h_host or is_marketplace_domain(h_host):
            continue
        if any(sk in h_host for sk in (
            "google.", "facebook.", "instagram.", "twitter.", "x.com", "youtube.",
            "linkedin.", "tiktok.", "pinterest.", "w3.org", "schema.org",
            "cloudflare.", "akamaized.", "cloudfront.", "gstatic.", "googleapis.",
            "apple.com", "play.google.com", "adjust.com", "branch.io", "appsflyer.",
            "hepsipay.", "trendyoldan.", "n11cdn.", "micstatic.",
        )):
            continue
        # Require reasonable domain length and prefer non-CDN hosts matching seller token if possible
        if 4 <= len(h_host) <= 70 and "." in h_host:
            s_toks = [tk for tk in re.findall(r"[a-z0-9]{3,}", _fold(out["seller_name"] or ""))]
            if s_toks and any(tk in h_host.replace("-", "") for tk in s_toks[:2]):
                out["external_website"] = f"https://{h_host}"
                break

    # Extract visible commercial emails (filter platform domains!) and phones
    for em in re.findall(r"[a-zA-Z0-9._%+\-]{2,64}@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,12}", visible[:60000]):
        em_l = em.lower()
        em_dom = em_l.rpartition("@")[2]
        if em_dom.endswith(".kep.tr"):
            if not out["corporate_ids"]["kep"]:
                out["corporate_ids"]["kep"] = em_l
            continue
        if is_marketplace_domain(em_dom) or em_dom.startswith("example.") or any(op in em_dom for op in ("sentry.", "wixpress.", "akamaized.")):
            continue
        if em_l not in out["emails"]:
            out["emails"].append(em_l)

    for ph_m in re.findall(r"(?:\+\d{1,3}[\s.\-()]*(?:\d[\s.\-()]*){7,13}|0(?:2\d{2}|3\d{2}|4\d{2}|5\d{2}|850)[\s.\-]*\d{3}[\s.\-]*\d{2}[\s.\-]*\d{2})", visible[:60000]):
        cleaned_ph = re.sub(r"\s+", " ", ph_m).strip()
        if cleaned_ph not in out["phones"]:
            out["phones"].append(cleaned_ph)
            if len(out["phones"]) >= 6:
                break

    ctry, cty = _infer_country_city_for_marketplace(url, f"{visible[:3000]} {snippet}", plat, plat["country"])
    out["country"] = ctry
    out["city"] = cty
    return out


def build_marketplace_dorks(
    query: str,
    scope: str = "hybrid",
    country: str = "Türkiye",
    city: str = "",
    regions: Sequence[str] = ("tr", "global"),
    platform_keys: Optional[Sequence[str]] = None,
) -> List[Tuple[Dict[str, Any], str, str]]:
    """Build targeted storefront & supplier dorks for selected Turkish and Global marketplaces."""
    q = str(query or "").strip()
    if not q:
        return []
    reg_set = {str(r).lower() for r in (regions or ("tr", "global"))}
    if scope == "tr":
        reg_set = {"tr"}
    elif scope == "world":
        reg_set = {"global"}

    key_filter = {k.lower() for k in (platform_keys or ())}
    city_part = f" {city.strip()}" if city and city.strip() else ""
    out: List[Tuple[Dict[str, Any], str, str]] = []

    if "tr" in reg_set and (not key_filter or any(PLATFORM_BY_KEY[k]["region"] == "tr" for k in key_filter if k in PLATFORM_BY_KEY)):
        # Group Turkish marketplace storefront dorks cleanly into high-yield queries
        if not key_filter or "trendyol" in key_filter or "hepsiburada" in key_filter:
            parts = []
            if not key_filter or "trendyol" in key_filter:
                parts.append("site:trendyol.com/magaza")
            if not key_filter or "hepsiburada" in key_filter:
                parts.append("site:hepsiburada.com/magaza")
            out.append((PLATFORM_BY_KEY["trendyol"], f'({" OR ".join(parts)}) "{q}"{city_part}', "tr-TR"))

        if not key_filter or any(k in key_filter for k in ("n11", "pazarama", "pttavm", "ciceksepeti", "idefix")):
            parts = [
                PLATFORM_BY_KEY[k]["store_dork"]
                for k in ("n11", "pazarama", "pttavm", "ciceksepeti", "idefix")
                if k in PLATFORM_BY_KEY and (not key_filter or k in key_filter)
            ]
            if parts:
                out.append((PLATFORM_BY_KEY["n11"], f'({" OR ".join(parts)}) "{q}"{city_part}', "tr-TR"))

        if not key_filter or "sahibinden" in key_filter:
            sh_dork = PLATFORM_BY_KEY["sahibinden"]["store_dork"]
            out.append((PLATFORM_BY_KEY["sahibinden"], f'({sh_dork}) "{q}"{city_part}', "tr-TR"))
            if "sahibinden" in key_filter:
                out.append((
                    PLATFORM_BY_KEY["sahibinden"],
                    f'({sh_dork}) {q}{city_part} ("A.Ş" OR "LTD" OR "SANAYİ" OR "TİCARET" OR "OTOMOTİV" OR "EMLAK" OR "MARKET" OR "MOBİLYA" OR "MAKİNA" OR "YAPI")',
                    "tr-TR",
                ))

        if not key_filter or "sahibinden_hizmetler" in key_filter:
            sh_hiz_dork = PLATFORM_BY_KEY["sahibinden_hizmetler"]["store_dork"]
            out.append((PLATFORM_BY_KEY["sahibinden_hizmetler"], f'{sh_hiz_dork} "{q}"{city_part}', "tr-TR"))
            if "sahibinden_hizmetler" in key_filter:
                out.append((PLATFORM_BY_KEY["sahibinden_hizmetler"], f'{sh_hiz_dork} {q}{city_part}', "tr-TR"))

        if not key_filter or any(k in key_filter for k in ("koctas", "teknosa")):
            parts = []
            if not key_filter or "koctas" in key_filter:
                parts.append("site:koctas.com.tr/magaza")
            if not key_filter or "teknosa" in key_filter:
                parts.append("site:teknosa.com/magaza")
            if parts:
                out.append((PLATFORM_BY_KEY["koctas"], f'({" OR ".join(parts)}) "{q}"{city_part}', "tr-TR"))

    if "global" in reg_set and (not key_filter or any(PLATFORM_BY_KEY[k]["region"] == "global" for k in key_filter if k in PLATFORM_BY_KEY)):
        c_hint = ""
        if scope == "country" and country and _fold(country) not in ("turkiye", "turkey", "global", "dunya"):
            c_hint = f" {country}"
        if not key_filter or "amazon" in key_filter:
            out.append((PLATFORM_BY_KEY["amazon"], f'{PLATFORM_BY_KEY["amazon"]["store_dork"]} "{q}"{c_hint}{city_part}', "all"))
        if not key_filter or any(k in key_filter for k in ("ebay", "etsy", "otto", "walmart")):
            parts = [PLATFORM_BY_KEY[k]["store_dork"] for k in ("ebay", "etsy") if not key_filter or k in key_filter]
            if parts:
                out.append((PLATFORM_BY_KEY["ebay"], f'({" OR ".join(parts)}) "{q}"{c_hint}{city_part}', "all"))
        if not key_filter or "alibaba" in key_filter:
            out.append((PLATFORM_BY_KEY["alibaba"], f'(site:en.alibaba.com OR site:alibaba.com/company_profile) "{q}"', "all"))
        if not key_filter or any(k in key_filter for k in ("made_in_china", "globalsources", "aliexpress")):
            out.append((PLATFORM_BY_KEY["made_in_china"], f'(site:made-in-china.com OR site:globalsources.com) "{q}" manufacturer', "all"))
        if not key_filter or "indiamart" in key_filter:
            out.append((PLATFORM_BY_KEY["indiamart"], f'site:www.indiamart.com "{q}"{c_hint}', "all"))
        if not key_filter or any(k in key_filter for k in ("europages", "kompass", "mercadolibre", "allegro", "rakuten")):
            out.append((PLATFORM_BY_KEY["europages"], f'(site:europages.com/companies OR site:europages.co.uk/companies OR site:europages.com.tr/firmalar OR site:kompass.com/c) "{q}"{c_hint}', "all"))

    return out


async def _fetch_search_results_async(query: str, searxng_url: str, lang: str = "all", max_results: int = 16, pageno: int = 1) -> List[Dict[str, str]]:
    """Query SearXNG JSON API asynchronously with DDGS fallback."""
    rows: List[Dict[str, str]] = []
    if searxng_url and httpx is not None:
        try:
            async with httpx.AsyncClient(timeout=4.5) as client:
                r = await client.get(
                    f"{searxng_url.rstrip('/')}/search",
                    params={"q": query, "format": "json", "categories": "general", "language": lang, "pageno": pageno},
                )
                if r.status_code == 200:
                    for it in ((r.json() or {}).get("results") or [])[:max_results]:
                        if it.get("url"):
                            rows.append({
                                "url": str(it["url"]),
                                "title": str(it.get("title") or ""),
                                "snippet": str(it.get("content") or ""),
                                "engine": "SearXNG-Pazaryeri",
                            })
        except Exception as exc:
            logging.getLogger(__name__).debug("marketplace searxng query fail: %s", exc)
    if not rows and pageno == 1 and _DDGS is not None and not searxng_url:
        def _ddg_sync() -> List[Dict[str, str]]:
            out_d: List[Dict[str, str]] = []
            try:
                with _DDGS(timeout=3.5) as ddgs:
                    for r in (ddgs.text(query, region="tr-tr" if lang == "tr-TR" else "wt-wt", safesearch="off", max_results=max_results, backend="bing") or []):
                        if r.get("href"):
                            out_d.append({
                                "url": str(r["href"]),
                                "title": str(r.get("title") or ""),
                                "snippet": str(r.get("body") or r.get("snippet") or ""),
                                "engine": "Web-Pazaryeri",
                            })
            except Exception as exc:
                logging.getLogger(__name__).debug("marketplace ddgs query fail: %s", exc)
            return out_d
        rows = await asyncio.to_thread(_ddg_sync)
    return rows


async def _fast_fetch_storefront_html(url: str, _ent: Any = None, timeout: float = 4.5) -> str:
    """Fetch storefront HTML via native C curl_cffi AsyncSession TLS/HTTP2 first (~0.4s), escalating to Crawl4AI only if needed."""
    html_out = ""
    if _curl_requests is not None and hasattr(_curl_requests, "AsyncSession"):
        try:
            async with _curl_requests.AsyncSession(impersonate="chrome") as sess:
                r = await sess.get(
                    url,
                    timeout=timeout,
                    allow_redirects=True,
                    headers={"Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7"},
                )
                if r.status_code == 200 and r.text:
                    html_out = r.text[:750_000]
        except Exception:
            html_out = ""
        if html_out and not any(sig in html_out[:5000].lower() for sig in _BLOCK_SIGNATURES) and len(html_out) > 2500:
            return html_out
    if _ent is not None:
        c4_html = await _ent._crawl4ai_fetch_html(url, timeout=min(5.5, timeout + 1.2), delay_before_return=0.25)
        if c4_html:
            return c4_html
    return html_out


async def fetch_marketplace_merchants_intelligence(
    query: str,
    scope: str = "hybrid",
    country: str = "Türkiye",
    city: str = "",
    regions: Sequence[str] = ("tr", "global"),
    platform_keys: Optional[Sequence[str]] = None,
    searxng_url: str = "",
    include_live_storefront: bool = True,
    limit: int = 36,
    timeout: float = 9.5,
) -> Dict[str, Any]:
    """Unified Turkish & Global Marketplace Merchant Discovery + Live Storefront Extraction."""
    q = str(query or "").strip()[:160]
    if len(q) < 2:
        return {"merchants": [], "platforms_used": [], "direct_stores_parsed": 0}

    try:
        import tier0_enterprise as _ent
    except Exception:
        _ent = None  # type: ignore[assignment]

    if not searxng_url and _ent is not None:
        searxng_url = _ent.resolve_service_url("SEARXNG_URL", "http://127.0.0.1:8088", "/", timeout=1.2)

    rds = _ent.get_redis_client() if _ent is not None else None
    reg_norm = ",".join(sorted({str(r).lower() for r in (regions or ("tr", "global"))}))
    plat_norm = ",".join(sorted({k.lower() for k in (platform_keys or ())}))
    want_regions = {str(r).lower() for r in (regions or ("tr", "global"))}
    if scope == "tr":
        want_regions = {"tr"}
    elif scope == "world":
        want_regions = {"global"}
    key_filter = {k.lower() for k in (platform_keys or ())}
    cache_key = "haritalar:mkt:v9:" + hashlib.md5(f"{q.lower()}|{scope}|{country.lower()}|{city.lower()}|{','.join(sorted(want_regions))}|{plat_norm}".encode()).hexdigest()
    if rds is not None:
        try:
            cached = rds.get(cache_key)
            if cached:
                return json.loads(cached)
        except Exception as exc:
            logging.getLogger(__name__).debug("marketplace cache read skip: %s", exc)

    dorks = build_marketplace_dorks(q, scope=scope, country=country, city=city, regions=regions, platform_keys=platform_keys)
    tasks = []
    for _p, d_query, d_lang in dorks:
        tasks.append(asyncio.create_task(_fetch_search_results_async(d_query, searxng_url, lang=d_lang, max_results=28, pageno=1)))
        # Multi-page expansion when specific platform(s) like Sahibinden are targeted
        if key_filter and len(key_filter) <= 3:
            tasks.append(asyncio.create_task(_fetch_search_results_async(d_query, searxng_url, lang=d_lang, max_results=28, pageno=2)))
    if tasks:
        await asyncio.wait(tasks, timeout=min(5.2, timeout * 0.58))

    raw_hits: List[Dict[str, str]] = []
    seen_urls: Set[str] = set()
    for tk in tasks:
        if tk.done() and not tk.cancelled() and not tk.exception():
            for row in (tk.result() or []):
                u = row.get("url") or ""
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    raw_hits.append(row)
        elif not tk.done():
            tk.cancel()

    # Wave 2: Simplified high-yield queries when strict boolean dorks return few/zero hits
    if len(raw_hits) < 6:
        city_part = f" {city.strip()}" if city and city.strip() else ""
        w2_queries: List[Tuple[str, str]] = []
        if "tr" in want_regions:
            if not key_filter or "sahibinden" in key_filter:
                w2_queries.append((f"sahibinden {q}{city_part}", "tr-TR"))
                w2_queries.append((f"site:sahibinden.com {q}{city_part}", "tr-TR"))
            if not key_filter or "sahibinden_hizmetler" in key_filter:
                w2_queries.append((f"site:sahibinden.com/hizmetler {q}{city_part}", "tr-TR"))
            if not key_filter or "trendyol" in key_filter:
                w2_queries.append((f"trendyol {q}{city_part}", "tr-TR"))
            if not key_filter or "hepsiburada" in key_filter:
                w2_queries.append((f"hepsiburada {q}{city_part}", "tr-TR"))
            if not key_filter or "n11" in key_filter:
                w2_queries.append((f"n11 {q}{city_part}", "tr-TR"))
        if "global" in want_regions and not w2_queries:
            w2_queries.extend([
                (f"alibaba.com {q} manufacturer", "all"),
                (f"made-in-china.com {q}", "all"),
                (f"europages.com {q}", "all"),
            ])
        w2_tasks = [
            asyncio.create_task(_fetch_search_results_async(wq, searxng_url, lang=wlang, max_results=20, pageno=1))
            for wq, wlang in w2_queries[:6]
        ]
        if w2_tasks:
            await asyncio.wait(w2_tasks, timeout=4.2)
            for tk in w2_tasks:
                if tk.done() and not tk.cancelled() and not tk.exception():
                    for row in (tk.result() or []):
                        u = row.get("url") or ""
                        if u and u not in seen_urls:
                            seen_urls.add(u)
                            raw_hits.append(row)
                elif not tk.done():
                    tk.cancel()

    merchants_by_key: Dict[str, Dict[str, Any]] = {}
    direct_crawl_targets: List[Tuple[Dict[str, Any], str, str]] = []
    platforms_count: Dict[str, int] = {}

    def _register_merchant(item: Dict[str, Any], plat: Dict[str, Any]) -> None:
        sname = item.get("legal_company_name") or item.get("seller_name") or ""
        if not sname or is_platform_operator_name(sname):
            return
        m_key = f"{plat['key']}:{_fold(sname)[:72]}"
        platforms_count[plat["name"]] = platforms_count.get(plat["name"], 0) + 1
        existing = merchants_by_key.get(m_key)
        if existing is None:
            merchants_by_key[m_key] = item
        else:
            for fk in ("emails", "phones"):
                vals = list(existing.get(fk) or [])
                for v in (item.get(fk) or []):
                    if v not in vals:
                        vals.append(v)
                existing[fk] = vals
            if not existing.get("external_website") and item.get("external_website"):
                existing["external_website"] = item["external_website"]
            if len(str(item.get("legal_company_name") or "")) > len(str(existing.get("legal_company_name") or "")):
                existing["legal_company_name"] = item["legal_company_name"]
                existing["seller_name"] = item["legal_company_name"]
            cids = dict(existing.get("corporate_ids") or {})
            for ck, cv in (item.get("corporate_ids") or {}).items():
                if cv and not cids.get(ck):
                    cids[ck] = cv
            existing["corporate_ids"] = cids

    for hit in raw_hits:
        u = hit["url"]
        plat = match_marketplace_platform(u)
        if not plat:
            continue
        if want_regions and plat.get("region") not in want_regions:
            continue
        if key_filter and plat.get("key") not in key_filter:
            continue
        if not is_valid_storefront_hit(u, plat):
            continue
        # Strip noisy pagination query params on storefronts while preserving seller/store identifiers
        parsed_clean = urlsplit(u)
        if plat["key"] == "sahibinden":
            u = f"{parsed_clean.scheme or 'https'}://{parsed_clean.netloc}/"
        elif plat["key"] == "sahibinden_hizmetler":
            u = f"{parsed_clean.scheme or 'https'}://{parsed_clean.netloc}{parsed_clean.path.rstrip('/')}"
        elif parsed_clean.query and not any(k in parsed_clean.query.lower() for k in ("seller=", "sellername=", "merchant")):
            u = f"{parsed_clean.scheme}://{parsed_clean.netloc}{parsed_clean.path}"
        title = hit.get("title") or ""
        snip = hit.get("snippet") or ""
        sh_info: Dict[str, str] = {}
        if plat["key"] == "sahibinden":
            sh_info = extract_sahibinden_corporate_profile(title, snip, u)
            seller_nm = sh_info["seller_name"]
        elif plat["key"] == "sahibinden_hizmetler":
            sh_info = extract_sahibinden_hizmetler_profile(title, snip, u)
            seller_nm = sh_info["seller_name"]
        else:
            seller_nm = clean_marketplace_seller_name(title, u, plat)
        ctry, cty = _infer_country_city_for_marketplace(u, f"{title} {snip}", plat, country)
        if sh_info.get("city"):
            cty = sh_info["city"]

        # Queue open storefront URLs (N11 stores, Made-in-China contacts, non-blocked pages) for live extraction
        if include_live_storefront and plat.get("direct_open"):
            target_u = u
            if plat["key"] == "made_in_china" and ".en.made-in-china.com" in u.lower() and "contact-info.html" not in u.lower():
                parsed_u = urlsplit(u)
                target_u = f"{parsed_u.scheme}://{parsed_u.netloc}/contact-info.html"
            if len(direct_crawl_targets) < 10 and any(h in target_u.lower() for h in plat.get("store_path_hints", ())):
                direct_crawl_targets.append((plat, target_u, snip))

        if seller_nm:
            # Extract inline phones/emails from snippet (ignoring marketplace boilerplate)
            parsed_snip = parse_marketplace_storefront_html(f"<html><title>{_html.escape(title)}</title><body>{_html.escape(snip)}</body></html>", u, plat, snippet=snip)
            parsed_snip["seller_name"] = seller_nm
            if sh_info.get("legal_company_name"):
                parsed_snip["legal_company_name"] = sh_info["legal_company_name"]
            if sh_info.get("district"):
                parsed_snip["district"] = sh_info["district"]
            if sh_info.get("store_slug"):
                parsed_snip["store_slug"] = sh_info["store_slug"]
            if sh_info.get("owner_name"):
                parsed_snip["owner_name"] = sh_info["owner_name"]
            if city and not parsed_snip["city"] and _fold(city) in _fold(f"{title} {snip}"):
                parsed_snip["city"] = city
            if sh_info.get("city"):
                parsed_snip["city"] = sh_info["city"]
            elif not parsed_snip["city"] and cty:
                parsed_snip["city"] = cty
            if not parsed_snip["country"]:
                parsed_snip["country"] = ctry
            _register_merchant(parsed_snip, plat)

    # Inject direct N11 search discovery only if few direct store URLs were already discovered
    want_tr = ("tr" in want_regions and scope != "world")
    if include_live_storefront and _ent is not None and want_tr and (not key_filter or "n11" in key_filter) and len(direct_crawl_targets) < 3:
        n11_search_u = f"https://www.n11.com/arama?q={quote_plus(q)}"
        direct_crawl_targets.append((PLATFORM_BY_KEY["n11"], n11_search_u, ""))

    direct_parsed = 0
    if include_live_storefront and direct_crawl_targets:
        sem_sf = asyncio.Semaphore(6)

        async def _crawl_one(plat_cfg: Dict[str, Any], target_url: str, snip_txt: str) -> Optional[Dict[str, Any]]:
            async with sem_sf:
                html_res = await _fast_fetch_storefront_html(target_url, _ent=_ent, timeout=4.2)
                if not html_res:
                    return None
                return parse_marketplace_storefront_html(html_res, target_url, plat_cfg, snippet=snip_txt)

        c_tasks = [
            asyncio.create_task(_crawl_one(p, u, sn))
            for p, u, sn in direct_crawl_targets[:10]
        ]
        await asyncio.wait(c_tasks, timeout=min(6.0, timeout * 0.6))
        discovered_n11_stores: List[str] = []
        for tk in c_tasks:
            if tk.done() and not tk.cancelled() and not tk.exception():
                res = tk.result()
                if isinstance(res, dict) and not res.get("blocked"):
                    direct_parsed += 1
                    if res.get("seller_name"):
                        _register_merchant(res, PLATFORM_BY_KEY.get(res["platform_key"], {"key": res["platform_key"], "name": res["platform_name"]}))
                    for su in (res.get("discovered_store_urls") or [])[:4]:
                        if "n11.com" in su.lower() and su not in discovered_n11_stores and len(discovered_n11_stores) < 4:
                            discovered_n11_stores.append(su)
            elif not tk.done():
                tk.cancel()

        if discovered_n11_stores:
            n11_plat = PLATFORM_BY_KEY["n11"]
            s_tasks = [asyncio.create_task(_crawl_one(n11_plat, su, "")) for su in discovered_n11_stores[:4]]
            await asyncio.wait(s_tasks, timeout=4.5)
            for stk in s_tasks:
                if stk.done() and not stk.cancelled() and not stk.exception():
                    sres = stk.result()
                    if isinstance(sres, dict) and not sres.get("blocked") and sres.get("seller_name"):
                        direct_parsed += 1
                        _register_merchant(sres, n11_plat)
                elif not stk.done():
                    stk.cancel()

    merchants_list = list(merchants_by_key.values())[:limit]
    platforms_used = [f"L2:Pazaryeri-{pname} ({cnt})" for pname, cnt in platforms_count.items()]
    result_payload = {
        "merchants": merchants_list,
        "platforms_used": platforms_used,
        "direct_stores_parsed": direct_parsed,
    }
    if merchants_list and rds is not None:
        try:
            rds.setex(cache_key, 1800, json.dumps(result_payload, ensure_ascii=False))
        except Exception as exc:
            logging.getLogger(__name__).debug("marketplace cache write skip: %s", exc)
    return result_payload
