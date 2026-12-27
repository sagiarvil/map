"""Tier-0 Live Tender, Subcontractor & Corporate Fit-Out Demand Intelligence Engine (Türkiye).

100% Native Python / SQLite architecture (Zero n8n, Zero external paid API, Zero auto-mailer bloat).
Discovers, validates, cross-enriches, and scores active commercial fit-out & modular interior demands:
  1. Kamu İhaleleri (ilan.gov.tr Resmi İhale API — Bakanlık, Belediye, KİT, OSB Mobilya/Banko/Tefrişat/Bina)
  2. TOKİ Güncel İhaleleri & Değerlendirme Aşamasındaki Projeler (toki.gov.tr — Konut, Ticaret Merkezi, Okul, Sosyal Tesis)
  3. Kamu & Özel Okul / Kolej / Üniversite Kampüs Tefrişat, Kayıt Bankosu & Kahve Köşesi Alımları
  4. Kamu & Özel Hastane / Şehir Hastanesi / Sağlık Tesisi Hasta Kabul Bankosu & Tefrişat İhaleleri
  5. Taşeron & Alt Yüklenici Arayan Ana Müteahhitler (Sabit Mobilya, Ahşap, Banko & İnce İşler Tedarik Havuzları)
  6. Özel Sektör Yeni Tesis / Fabrika / Otel Yatırımı & Kongre/Fuaye Talepleri (Canlı SearXNG TR OSINT)

Includes a 7-Dimension Money-OS Payment Probability Engine (PPE 0-100), Engineering Unit Estimator
for Kahve Hücresi, Karşılama Bankosu, Sabit Mobilya/Tefrişat & Kongre Ünitesi, 1.73M SQLite contact
cross-enrichment, 1-click manual proposal copy brief, and Excel (.xlsx) / CSV export.
"""
from __future__ import annotations

import concurrent.futures
import csv
import datetime as dt
import hashlib
import html as html_mod
import io
import json
import logging
import pathlib
import re
import sqlite3
import ssl
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import catalog
from engine import (
    decode_cfemail,
    is_procurement_email,
    is_usable_commercial_email,
    is_whatsapp_phone,
    phone_normalize,
    prioritize_procurement_emails,
    whatsapp_url,
)

try:
    import direct_procurement_spider as _dt_spider
except ImportError:  # pragma: no cover
    _dt_spider = None  # type: ignore[assignment]

try:
    import xlsxwriter as _xlsxwriter
except ImportError:  # pragma: no cover
    _xlsxwriter = None  # type: ignore[assignment]

LOGGER = logging.getLogger(__name__)

_TR_FOLD_MAP = str.maketrans({
    "Ç": "c", "Ğ": "g", "İ": "i", "I": "i", "Ö": "o", "Ş": "s", "Ü": "u",
    "ç": "c", "ğ": "g", "ı": "i", "i": "i", "ö": "o", "ş": "s", "ü": "u",
})

PROVINCE_NAMES: Tuple[str, ...] = (
    "Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Amasya", "Ankara", "Antalya", "Artvin",
    "Aydın", "Balıkesir", "Bilecik", "Bingöl", "Bitlis", "Bolu", "Burdur", "Bursa",
    "Çanakkale", "Çankırı", "Çorum", "Denizli", "Diyarbakır", "Edirne", "Elazığ", "Erzincan",
    "Erzurum", "Eskişehir", "Gaziantep", "Giresun", "Gümüşhane", "Hakkari", "Hatay", "Isparta",
    "Mersin", "İstanbul", "İzmir", "Kars", "Kastamonu", "Kayseri", "Kırklareli", "Kırşehir",
    "Kocaeli", "Konya", "Kütahya", "Malatya", "Manisa", "Kahramanmaraş", "Mardin", "Muğla",
    "Muş", "Nevşehir", "Niğde", "Ordu", "Rize", "Sakarya", "Samsun", "Siirt",
    "Sinop", "Sivas", "Tekirdağ", "Tokat", "Trabzon", "Tunceli", "Şanlıurfa", "Uşak",
    "Van", "Yozgat", "Zonguldak", "Aksaray", "Bayburt", "Karaman", "Kırıkkale", "Batman",
    "Şırnak", "Bartın", "Ardahan", "Iğdır", "Yalova", "Karabük", "Kilis", "Osmaniye", "Düzce",
)


def _fold_tr(text: Any) -> str:
    raw = str(text or "").translate(_TR_FOLD_MAP).lower()
    norm = unicodedata.normalize("NFKD", raw)
    ascii_only = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", ascii_only).strip()


_PROVINCE_BY_FOLD: Dict[str, str] = {_fold_tr(p): p for p in PROVINCE_NAMES}
_PROVINCE_BY_FOLD.update({
    "icel": "Mersin",
    "afyon": "Afyonkarahisar",
    "maras": "Kahramanmaraş",
    "urfa": "Şanlıurfa",
    "antep": "Gaziantep",
    "adapazari": "Sakarya",
    "izmit": "Kocaeli",
})


def normalize_tr_province(raw: Any, fallback_text: str = "") -> str:
    s = _fold_tr(raw)
    if s in _PROVINCE_BY_FOLD:
        return _PROVINCE_BY_FOLD[s]
    for tok in re.split(r"[,/\-\s()]+", s):
        if tok in _PROVINCE_BY_FOLD:
            return _PROVINCE_BY_FOLD[tok]
    fb = _fold_tr(fallback_text)
    if fb:
        for f_key, canon in _PROVINCE_BY_FOLD.items():
            if len(f_key) >= 4 and re.search(rf"\b{re.escape(f_key)}\b", fb):
                return canon
    return ""


TENDER_CATEGORIES: Dict[str, Dict[str, str]] = {
    "dogrudan_temin_direkt": {
        "id": "dogrudan_temin_direkt",
        "label": "⚡ Direkt Alım & Doğrudan Temin (Kamu · Yarı-Kamu · Özel/Holding · 81 İl)",
        "short": "Direkt Alım / Doğrudan Temin",
    },
    "kamu_ihale": {
        "id": "kamu_ihale",
        "label": "🏛 Kamu İhaleleri (Bakanlık · Belediye · KİT · OSB)",
        "short": "Kamu İhalesi",
    },
    "toki_konut_sosyal": {
        "id": "toki_konut_sosyal",
        "label": "🏗 TOKİ İhaleleri & Konut / Sosyal Tesis Projeleri",
        "short": "TOKİ Projesi",
    },
    "okul_universite": {
        "id": "okul_universite",
        "label": "🎓 Kamu & Özel Okul, Kolej ve Üniversite Alımları",
        "short": "Okul & Üniversite",
    },
    "hastane_saglik": {
        "id": "hastane_saglik",
        "label": "🏥 Hastane, Şehir Hastanesi & Sağlık Tesisi Tefrişatı",
        "short": "Hastane & Sağlık",
    },
    "taseron_muteahhit": {
        "id": "taseron_muteahhit",
        "label": "👷 Taşeron & Alt Yüklenici Arayan Ana Müteahhitler",
        "short": "Taşeron / Müteahhit",
    },
    "ozel_yatirim_kongre": {
        "id": "ozel_yatirim_kongre",
        "label": "🏢 Özel Sektör Yeni Tesis / Otel Yatırımı & Kongre",
        "short": "Özel Yatırım & Kongre",
    },
}

FITOUT_PRODUCTS: Dict[str, Dict[str, str]] = {
    "karsilama_bankosu": {
        "id": "karsilama_bankosu",
        "label": "🏢 Karşılama, Danışma & Hasta/Öğrenci Kabul Bankosu",
        "short": "Karşılama Bankosu",
    },
    "kahve_hucresi": {
        "id": "kahve_hucresi",
        "label": "☕ Kahve Hücresi, Öğretmen/Personel & VIP Kahve Köşesi",
        "short": "Kahve Hücresi",
    },
    "sabit_mobilya_tefrisat": {
        "id": "sabit_mobilya_tefrisat",
        "label": "🪵 Sabit Mobilya, Ahşap İnce İşler & Kurumsal Tefrişat",
        "short": "Sabit Mobilya & Tefrişat",
    },
    "kongre_fuar_stand": {
        "id": "kongre_fuar_stand",
        "label": "🎪 Kongre, Konferans Salonu & Fuaye İkram/Kayıt Ünitesi",
        "short": "Kongre & Fuaye Ünitesi",
    },
}

# Verified Tier-1 & Tier-2 Turkish General Contractors (Ana Müteahhitler) & Private School Chains
# actively running Subcontractor / Fit-Out / Fixed-Furniture Procurement Portals in Türkiye.
VERIFIED_TR_MAIN_CONTRACTORS_AND_CHAINS: Tuple[Dict[str, str], ...] = (
    # --- Tier-1 Hospital, Airport, Plaza, Hotel & Mega-Superstructure General Contractors ---
    {
        "name": "Rönesans Holding / Rönesans İnşaat (Şehir Hastaneleri, AVM & A+ Plaza Ana Müteahhidi)",
        "lookup": "Rönesans İnşaat",
        "category_type": "taseron_muteahhit",
        "city": "Ankara",
        "website": "https://www.ronesans.com",
        "portal_url": "https://www.ronesans.com/iletisim/",
        "scope": "Şehir hastaneleri, Piazza AVM'ler ve A+ ofis plazaları için sabit mobilya, hasta kabul/danışma bankosu, ahşap ince işler ve personel kahve alanı alt yüklenici tedariki",
        "department": "Teknik Ofis & Alt Yüklenici / Tedarikçi Satın Alma Direktörlüğü",
    },
    {
        "name": "YDA İnşaat Sanayi ve Ticaret A.Ş. (Şehir Hastaneleri, Havalimanı & Plaza Ana Yüklenicisi)",
        "lookup": "YDA İnşaat",
        "category_type": "taseron_muteahhit",
        "city": "Ankara",
        "website": "https://www.yda.com.tr",
        "portal_url": "https://www.yda.com.tr/iletisim/",
        "scope": "Şehir hastaneleri, havalimanı terminalleri ve YDA Center plazaları için danışma/check-in bankoları, VIP lounge kahve hücreleri ve sabit ahşap tefrişat taşeronluğu",
        "department": "Merkez Satın Alma & İnce İşler Taşeron Yönetimi",
    },
    {
        "name": "Kuzu Grup İnşaat A.Ş. (TOKİ, Emlak Konut, Hastane & Karma Proje Ana Müteahhidi)",
        "lookup": "Kuzu Grup",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.kuzugrup.com",
        "portal_url": "https://www.kuzugrup.com/iletisim",
        "scope": "TOKİ toplu konut etapları, hastane ve rezidans projeleri için blok lobi karşılama bankosu, satış ofisi kahve barı ve sabit ahşap doğrama/mobilya alt yüklenici alımı",
        "department": "Şantiye Satın Alma & Teknik Ofis İhale Birimi",
    },
    {
        "name": "Türkerler İnşaat (Şehir Hastaneleri & Mahall Bomonti / Ankara Karma Projeler)",
        "lookup": "Türkerler İnşaat",
        "category_type": "taseron_muteahhit",
        "city": "Ankara",
        "website": "https://www.turkerler.com",
        "portal_url": "https://www.turkerler.com/iletisim",
        "scope": "İzmir/Kocaeli/Etlik şehir hastaneleri ve Mahall ofis/otel kuleleri için kat bankoları, lobi karşılama ve kurumsal kahve köşesi alt yüklenici işleri",
        "department": "İnce İşler & Sabit Mobilya Satın Alma Müdürlüğü",
    },
    {
        "name": "ENKA İnşaat ve Sanayi A.Ş. (Endüstriyel Tesis, Kampüs & Prestij Üstyapı Müteahhidi)",
        "lookup": "ENKA İnşaat",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.enka.com",
        "portal_url": "https://www.enka.com/tr/iletisim/",
        "scope": "Üstyapı, okul kampüsleri ve yönetim binaları için onaylı tedarikçi ve sabit tefrişat / modüler banko alt yüklenici havuzu",
        "department": "Tedarik Zinciri & Alt Yüklenici Ön Yeterlilik Birimi",
    },
    {
        "name": "Limak İnşaat Sanayi ve Ticaret A.Ş. (Havalimanı, Otel, Kamu Binası & Konut Müteahhidi)",
        "lookup": "Limak İnşaat",
        "category_type": "taseron_muteahhit",
        "city": "Ankara",
        "website": "https://www.limak.com.tr",
        "portal_url": "https://www.limak.com.tr/tr/iletisim",
        "scope": "Havalimanı, 5★ otel, kongre merkezi ve kamu üstyapı şantiyeleri için resepsiyon bankosu, CIP kahve adası ve ahşap dekorasyon taşeronluğu",
        "department": "Merkez İhale & Satın Alma Direktörlüğü",
    },
    {
        "name": "Kalyon İnşaat Sanayi ve Ticaret A.Ş. (TOKİ, Havalimanı, Kampüs & Karma Üstyapı)",
        "lookup": "Kalyon İnşaat",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.kalyonholding.com",
        "portal_url": "https://www.kalyonholding.com/iletisim",
        "scope": "Büyük ölçekli kamu binaları, üniversite kampüsleri ve TOKİ sosyal konut/ticaret etapları için sabit mobilya ve lobi banko alt yükleniciliği",
        "department": "Üstyapı Satın Alma & Taşeron Sözleşmeleri Birimi",
    },
    {
        "name": "Tahincioğlu Gayrimenkul / Nidakule (A+ Kurumsal Ofis Plazaları & Otel Yatırımcısı)",
        "lookup": "Tahincioğlu",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.tahincioglu.com",
        "portal_url": "https://www.tahincioglu.com/iletisim",
        "scope": "Nidakule A+ ofis plazaları ortak lobi karşılama bankosu, kat kahve hücreleri, ortak toplantı/lounge mobilyaları ve kurumsal kiracı fit-out işleri",
        "department": "Mimari Proje & İnşaat Satın Alma Direktörlüğü",
    },
    {
        "name": "Artaş İnşaat / Avrupa Konutları & Vadistanbul (Plaza, AVM, Otel & Konut Müteahhidi)",
        "lookup": "Artaş İnşaat",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.artasgrubu.com",
        "portal_url": "https://www.artasgrubu.com/iletisim",
        "scope": "Avrupa Konutları, Vadistanbul ofis/AVM ve Mövenpick/Radisson otel yatırımları için satış ofisi kahve barı, rezidans lobi bankosu ve sabit ahşap işleri",
        "department": "Teknik Ofis & Taşeron İhale Müdürlüğü",
    },
    {
        "name": "Sur Yapı Endüstri Sanayi ve Ticaret A.Ş. (AVM, Ofis Plazaları & Kentsel Dönüşüm)",
        "lookup": "Sur Yapı",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.suryapi.com.tr",
        "portal_url": "https://www.suryapi.com.tr/iletisim",
        "scope": "Antalya kentsel dönüşüm, AVM ve ofis blokları için danışma bankoları, sosyal tesis kafeterya modülleri ve ahşap ince işler taşeronluğu",
        "department": "Satın Alma & Alt Yüklenici İhale Departmanı",
    },
    {
        "name": "Mesa Mesken Sanayii A.Ş. (Hastane, Konut, Plaza & Turizm Üstyapı Ana Müteahhidi)",
        "lookup": "Mesa Mesken",
        "category_type": "taseron_muteahhit",
        "city": "Ankara",
        "website": "https://www.mesa.com.tr",
        "portal_url": "https://www.mesa.com.tr/iletisim",
        "scope": "Nitelikli konut, özel hastane ve yönetim binaları için lobi karşılama bankosu, satış ofisi VIP kahve köşesi ve sabit mobilya imalatı",
        "department": "Merkez Teknik Ofis & Tedarikçi Yönetimi",
    },
    {
        "name": "Pasifik GYO / Merkez Ankara & Next Level (Mega Ofis Kuleleri & Karma Projeler)",
        "lookup": "Pasifik GYO",
        "category_type": "taseron_muteahhit",
        "city": "Ankara",
        "website": "https://www.pasifikgyo.com.tr",
        "portal_url": "https://www.pasifikgyo.com.tr/iletisim",
        "scope": "Merkez Ankara ve Next Level İstanbul/Ankara ofis kuleleri için kurumsal lobi bankoları, ofis katı kahve hücreleri ve VIP satış ofisi tefrişatı",
        "department": "İnşaat Taahhüt & İnce İşler Satın Alma",
    },
    {
        "name": "Folkart Yapı Sanayi Ticaret A.Ş. (İzmir A+ Kuleler, Plaza, Okul & Rezidans Müteahhidi)",
        "lookup": "Folkart Yapı",
        "category_type": "taseron_muteahhit",
        "city": "İzmir",
        "website": "https://www.folkart.com.tr",
        "portal_url": "https://www.folkart.com.tr/iletisim",
        "scope": "Folkart kuleleri, ticari plazalar ve satış ofisleri için prestij karşılama bankosu, lounge kahve adası ve sabit mobilya taşeronluğu",
        "department": "Satın Alma & Alt Yüklenici Yönetimi",
    },
    {
        "name": "Torunlar GYO (Mall of İstanbul, Torun Center Ofis Kuleleri & Otel Yatırımları)",
        "lookup": "Torunlar GYO",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.torunlargyo.com.tr",
        "portal_url": "https://www.torunlargyo.com.tr/iletisim",
        "scope": "AVM danışma bankoları, ortak alan kahve kioskları, ofis kulesi lobileri ve Hilton Mall of İstanbul kongre fuaye üniteleri",
        "department": "Yatırım & Teknik Satın Alma Direktörlüğü",
    },
    {
        "name": "Sinpaş GYO & Kızılbük Termal/Otel Yatırımları (Karma Konut, Ticari & Turizm)",
        "lookup": "Sinpaş GYO",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.sinpas.com.tr",
        "portal_url": "https://www.sinpas.com.tr/iletisim",
        "scope": "Termal otel/resort resepsiyon bankoları, satış ofisi ikram & kahve barları ve sosyal tesis sabit ahşap mobilya paketleri",
        "department": "Satın Alma & İhale Müdürlüğü",
    },
    {
        "name": "TAV Tepe Akfen / Sera Yapı Endüstrisi (Havalimanı Lounge, Otel & Plaza İnşaatı)",
        "lookup": "Sera Yapı",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.serayapi.com.tr",
        "portal_url": "https://www.serayapi.com.tr",
        "scope": "Primeclass CIP havalimanı lounge self-servis kahve hücreleri, check-in/karşılama bankoları ve A+ ticari bina ince işler taşeronluğu",
        "department": "Teknik Ofis & İnce İşler Satın Alma",
    },
    {
        "name": "Summa Turizm Yatırımcılığı ve İnşaat A.Ş. (Kongre Merkezi, 5★ Otel & Hastane Müteahhidi)",
        "lookup": "Summa İnşaat",
        "category_type": "taseron_muteahhit",
        "city": "Ankara",
        "website": "https://www.summa.com.tr",
        "portal_url": "https://www.summa.com.tr/tr/contact",
        "scope": "Anahtar teslim kongre merkezleri, hastaneler ve 5★ oteller için özel imalat banko, fuaye kahve istasyonu ve mimari ahşap paketleri",
        "department": "Uluslararası & Yurtiçi Proje Satın Alma",
    },
    {
        "name": "Rec Uluslararası İnşaat Yatırım A.Ş. (Kamu Kampüsleri, Şehir Hastanesi & Finans Merkezi)",
        "lookup": "Rec Uluslararası",
        "category_type": "taseron_muteahhit",
        "city": "Ankara",
        "website": "https://www.rec.com.tr",
        "portal_url": "https://www.rec.com.tr/iletisim/",
        "scope": "İstanbul Finans Merkezi, şehir hastaneleri ve büyük kamu kampüsleri için sabit mobilya, banko ve akustik ofis kahve hücresi alt yükleniciliği",
        "department": "Tedarik Zinciri & Alt Yüklenici Yönetimi",
    },
    {
        "name": "Dorçe Prefabrik Yapı ve İnşaat Sanayi Ticaret A.Ş. (Modüler Hastane, Kamp & Ofis Binaları)",
        "lookup": "Dorçe Prefabrik",
        "category_type": "taseron_muteahhit",
        "city": "Ankara",
        "website": "https://www.dorce.com",
        "portal_url": "https://www.dorce.com/tr/iletisim/",
        "scope": "Anahtar teslim modüler idari binalar, sahra/modüler hastaneler ve şantiye yönetim ofisleri için hazır kahve köşesi, banko ve iç tefrişat tedariki",
        "department": "Tedarik & Alt Yüklenici Satın Alma Müdürlüğü",
    },
    {
        "name": "Özak GYO / Aktay Otel & Büyükyalı (5★ Ela Excellence Otel, Plaza & Karma Projeler)",
        "lookup": "Özak GYO",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.ozakgyo.com",
        "portal_url": "https://www.ozakgyo.com/iletisim",
        "scope": "Ticari kuleler, 5★ otel renovasyonları ve satış ofisleri için resepsiyon/lobi bankosu, kahve hücresi ve ahşap tefrişat taşeronluğu",
        "department": "İnşaat Satın Alma & Taşeron Yönetimi",
    },
    {
        "name": "Ege Yapı A.Ş. (ModernYaka, Cer İstanbul, Otel, Teknopark & Ofis Projeleri)",
        "lookup": "Ege Yapı",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.egeyapi.com",
        "portal_url": "https://www.egeyapi.com/iletisim",
        "scope": "Teknopark/ofis binaları, otel ve konut etapları için satış ofisi ikram adası, bina giriş bankoları ve sabit mobilya alt yüklenici işleri",
        "department": "Teknik Ofis & Satın Alma",
    },
    {
        "name": "DAP Gayrimenkul Geliştirme A.Ş. (Yeni Levent, Nişantaşı Koru & A+ Ofis Kuleleri)",
        "lookup": "DAP Yapı",
        "category_type": "taseron_muteahhit",
        "city": "İstanbul",
        "website": "https://www.dapyapi.com.tr",
        "portal_url": "https://www.dapyapi.com.tr/iletisim",
        "scope": "A+ ofis kuleleri ve prestij konut lobileri için özel tasarım karşılama bankosu, VIP müşteri kahve alanı ve ince ahşap imalatlar",
        "department": "Satın Alma & İhale Komisyonu",
    },
    # --- Private School & College Chains (Özel Okul & Kolej Genel Müdürlük Kampüs Tefrişat/Banko) ---
    {
        "name": "Bahçeşehir Koleji Genel Müdürlüğü (150+ Kampüs Kayıt Bankosu, Öğretmen Kahve Köşesi & Tefrişat)",
        "lookup": "Bahçeşehir Koleji",
        "category_type": "okul_universite",
        "city": "İstanbul",
        "website": "https://www.bahcesehir.k12.tr",
        "portal_url": "https://www.bahcesehir.k12.tr/iletisim/",
        "scope": "Yeni açılan ve yenilenen özel okul kampüsleri için veli kabul/kayıt bankoları, öğretmenler odası kahve hücreleri ve konferans/idari sabit mobilya alımı",
        "department": "Merkez Satın Alma, İnşaat & Kampüs Yatırımları Direktörlüğü",
    },
    {
        "name": "TED Okulları / Türk Eğitim Derneği Kampüs Yatırımları (Kolej Kampüs Tefrişatı & Banko)",
        "lookup": "Türk Eğitim Derneği",
        "category_type": "okul_universite",
        "city": "Ankara",
        "website": "https://www.ted.org.tr",
        "portal_url": "https://www.ted.org.tr/iletisim/",
        "scope": "TED kolej kampüsleri giriş karşılama/veli kabul bankosu, öğretmen lounge kahve ünitesi, kütüphane ve konferans salonu sabit ahşap tefrişatı",
        "department": "İdari İşler, İnşaat & Satın Alma Müdürlüğü",
    },
    {
        "name": "Bilfen Şirketler Grubu / Bilfen Okulları (Özel Okul Kampüs Yatırım & Sabit Mobilya Satın Alma)",
        "lookup": "Bilfen",
        "category_type": "okul_universite",
        "city": "İstanbul",
        "website": "https://www.bilfen.com",
        "portal_url": "https://www.bilfen.com/tr/iletisim",
        "scope": "Özel okul kampüsleri veli kayıt lobisi karşılama bankoları, idari kat kahve hücreleri ve yemekhane/kafeterya modüler servis üniteleri",
        "department": "Merkez Satın Alma & Tesis Yönetimi",
    },
    {
        "name": "Doğa Koleji Genel Müdürlüğü (Türkiye Geneli Kampüs Yenileme, Kayıt Bankosu & Kafeterya)",
        "lookup": "Doğa Koleji",
        "category_type": "okul_universite",
        "city": "İstanbul",
        "website": "https://www.dogakoleji.k12.tr",
        "portal_url": "https://www.dogakoleji.k12.tr/iletisim",
        "scope": "Kampüs giriş danışma/veli kabul bankosu, öğretmenler odası self-servis kahve köşesi ve kampüs idari mobilya yenileme alımları",
        "department": "Satın Alma & Kampüs İdari İşler Direktörlüğü",
    },
    {
        "name": "FMV Işık Okulları & Işık Üniversitesi Vakfı (Resmi Vakıf İhale & Satın Alma Duyuruları)",
        "lookup": "Feyziye Mektepleri Vakfı",
        "category_type": "okul_universite",
        "city": "İstanbul",
        "website": "https://www.fmv.edu.tr",
        "portal_url": "https://www.fmv.edu.tr/tr-TR/ihaleler/1096",
        "scope": "Vakıf okulları ve üniversite yerleşkeleri için yıllık mobilya, tefrişat, ahşap doğrama, karşılama bankosu ve kafeterya yenileme ihaleleri",
        "department": "FMV Satın Alma ve İhale Komisyonu",
    },
    {
        "name": "İstek Vakfı Okulları & Yeditepe Kampüsleri (Özel Okul & Üniversite Tefrişat Satın Alma)",
        "lookup": "İstek Okulları",
        "category_type": "okul_universite",
        "city": "İstanbul",
        "website": "https://www.istek.k12.tr",
        "portal_url": "https://www.istek.k12.tr/iletisim",
        "scope": "Özel kolej kampüsleri kayıt/danışma bankoları, öğretmen ve öğrenci kafeterya/kahve köşeleri ile amfi/kütüphane sabit ahşap mobilyaları",
        "department": "Vakıf Merkez Satın Alma Müdürlüğü",
    },
    {
        "name": "Uğur Okulları & Bahçeşehir Uğur Eğitim Kurumları (Kampüs Konsept, Banko & Kahve Alanı)",
        "lookup": "Uğur Okulları",
        "category_type": "okul_universite",
        "city": "İstanbul",
        "website": "https://www.ugurokullari.k12.tr",
        "portal_url": "https://www.ugurokullari.k12.tr/iletisim",
        "scope": "Yeni franchise ve merkez kampüs kurumsal kimlik karşılama bankosu, veli bekleme kahve hücresi ve idari ofis mobilya standart paketi",
        "department": "Mimari Konsept & Merkez Satın Alma Birimi",
    },
    {
        "name": "Sınav Eğitim Kurumları / Sınav Koleji Genel Merkezi (Kampüs Mobilya & Banko Satın Alma)",
        "lookup": "Sınav Koleji",
        "category_type": "okul_universite",
        "city": "Ankara",
        "website": "https://www.sinav.com.tr",
        "portal_url": "https://www.sinav.com.tr/iletisim",
        "scope": "Ankara merkez ve Türkiye geneli kolej kampüsleri için giriş karşılama bankosu, öğretmen dinlenme/kahve modülü ve kampüs tefrişatı",
        "department": "Genel Merkez Satın Alma & Yatırım Birimi",
    },
)

# Tier-1 Direct Interior / Modular Product Keywords vs Tier-2 Building/Subcontract Keywords
_DIRECT_FITOUT_KEYWORDS: Tuple[str, ...] = (
    "mobilya", "tefrisat", "banko", "karsilama", "danisma banko", "danisma masasi", "resepsiyon",
    "kahve", "kafeterya", "kantin", "bufe", "ikram", "lounge",
    "ahsap", "marangoz", "dograma", "dolap", "vestiyer", "mutfak dolabi",
    "buro mobilya", "ofis mobilya", "sabit mobilya", "dekorasyon", "ic mimari",
    "konferans salonu", "amfi", "kutuphane", "fuaye", "stand", "sergi", "koltuk", "masa",
)

_BUILDING_CONSTRUCTION_KEYWORDS: Tuple[str, ...] = (
    "bina insaat", "hizmet binasi", "idari bina", "okul insaat", "okul yapim", "derslik",
    "egitim binasi", "kampus", "fakulte", "yurt binasi", "kres", "anaokulu yapim",
    "hastane insaat", "hastane yapim", "ek bina", "poliklinik", "saglik merkezi yapim",
    "aile sagligi merkezi", "konut insaat", "adet konut", "ticaret merkezi", "sosyal tesis",
    "kultur merkezi", "kongre merkezi", "genclik merkezi", "otel", "misafirhane",
    "tadilat", "bakim onarim", "onarim", "yenileme", "ikmal insaat", "ince isler",
    "restorasyon", "ic mekan", "ustyapi",
)

_HARD_NEGATIVE_TENDER_NOISE: Tuple[str, ...] = (
    "akaryakit", "motorin", "benzin", "fuel oil", "fuel-oil", "komur", "lpg", "dogalgaz alimi",
    "elektrik enerjisi", "tibbi sarf", "ilac alimi", "serum", "asi ve serum", "reaktif", "kit alimi",
    "laboratuvar sarf", "cerrahi alet", "ortopedi", "protez", "mamografi", "kalibrasyon", "validasyon",
    "forklift", "brulor", "ozel saglik sigortasi", "soguk su sayac", "su sayaci",
    "kiraya verilmesi", "kiraya verilecek", "ihale ile kiraya", "kiraya ", "kiralama ihalesi", "yeri kiralama", "kantin kiralama",
    "bufe kiralama", "isletme hakki", "kullanim hakki", "2886 sayili", "tasinmaz satisi", "irtifak hakki",
    "gida alimi", "erzak", "kirmizi et", "beyaz et",
    "ekmek", "sebze", "meyve", "yemek hizmeti", "yemek pisirme", "iase hizmeti",
    "personel tasima", "ogrenci tasima",
    "arac kiralama", "is makinesi kiralama", "cop toplama", "kent temizligi", "hasere", "ilaclama",
    "ameliyat masasi", "kumanda tamiri", "temizlik malzeme", "moloz", "kati atik", "evsel atik", "atik kaldirma",
    "asfalt", "sathi kaplama", "parke tasi", "bordur", "kanalizasyon", "icme suyu", "sulama tesisi",
    "taskin koruma", "dere islahi", "kopru yapim", "karayolu", "toprak isleri", "hafriyat",
    "ozel guvenlik", "kirtasiye", "toner", "bilgisayar sarf", "yazilim lisansi", "sunucu alimi",
    "cenaze", "mezarlik", "hayvan yemi", "gubre", "tohum", "trafo", "jenerator yakit",
    "danismanlik hizmeti", "cevre danismanlik", "mali danismanlik", "denetim hizmeti",
    "ahsap travers", "travers", "demiryolu",
    "iflas etti", "iflas karari", "konkordato",
)

_ILAN_GOV_TR_QUERIES: Tuple[Tuple[str, int], ...] = (
    ("mobilya", 26),
    ("tefrişat", 20),
    ("tefrişatı", 18),
    ("mefruşat", 16),
    ("sabit mobilya", 16),
    ("büro mobilyası", 16),
    ("ofis mobilyası", 16),
    ("teşhir ve tanzim", 14),
    ("kafeterya", 18),
    ("kahve", 14),
    ("banko", 14),
    ("danışma masası", 12),
    ("hemşire", 14),
    ("vestiyer", 14),
    ("bölme duvar", 14),
    ("mutfak dolabı", 14),
    ("ahşap", 18),
    ("dolap", 14),
    ("koltuk", 14),
    ("tadilat", 22),
    ("bina tadilatı", 18),
    ("bakım ve onarım", 18),
    ("muhtelif", 16),
    ("demirbaş", 16),
    ("otel", 16),
    ("misafirhane", 16),
    ("kampüs", 16),
    ("doğrudan temin", 25),
    ("okul inşaatı", 16),
    ("idari bina", 18),
    ("hizmet binası", 16),
    ("hastane", 16),
    ("üniversite", 16),
    ("sosyal tesis", 14),
    ("kültür merkezi", 12),
    ("konferans salonu", 12),
)

_ILAN_SPEC_PRECISION_QUERIES: Set[str] = {
    "mobilya", "tefrişat", "tefrişatı", "mefruşat", "sabit mobilya", "büro mobilyası",
    "ofis mobilyası", "teşhir ve tanzim", "kafeterya", "kahve", "banko", "danışma masası",
    "hemşire", "vestiyer", "bölme duvar", "mutfak dolabı",
}

_SEARXNG_LIVE_QUERIES: Tuple[Tuple[str, str], ...] = (
    ("site:edu.tr ihale mobilya tefrisat banko kafeterya 2026", "okul_universite"),
    ("site:edu.tr kampus tadilat tefrisat ihale duyurusu 2026", "okul_universite"),
    ("site:bel.tr ihale mobilya tefrisat kafeterya tadilat 2026", "kamu_ihale"),
    ("site:org.tr ihale ilani mobilya tefrisat tadilat organize sanayi 2026", "dogrudan_temin_direkt"),
    ("site:com.tr ihale duyurusu otel hastane holding mobilya tadilat 2026", "ozel_yatirim_kongre"),
    ("site:com.tr teklif isteme satinalma otel kampus tefrisat banko mobilya 2026", "dogrudan_temin_direkt"),
    ("site:com.tr tedarikci basvuru alt yuklenici taseron insaat sabit mobilya", "taseron_muteahhit"),
)

_FOREIGN_OR_JUNK_DOMAINS: Tuple[str, ...] = (
    "facebook.com", "instagram.com", "youtube.com", "tiktok.com", "twitter.com", "x.com",
    "linkedin.com", "pinterest.com", "wikipedia.org", "eksisozluk.com", "sikayetvar.com",
    "kariyer.net", "yenibiris.com", "eleman.net", "secretcv.com", "indeed.com",
    "dergipark.org.tr", "academia.edu", "researchgate.net", "resmigazete.gov.tr",
    "mevzuat.gov.tr", "yargitay.gov.tr", "danistay.gov.tr",
)

_TR_MONTHS: Dict[str, int] = {
    "ocak": 1, "subat": 2, "mart": 3, "nisan": 4, "mayis": 5, "haziran": 6,
    "temmuz": 7, "agustos": 8, "eylul": 9, "ekim": 10, "kasim": 11, "aralik": 12,
}

_QUERY_CACHE_LOCK = threading.Lock()
_QUERY_CACHE: Dict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]] = {}
_AUTO_BOOTSTRAP_LOCK = threading.Lock()
_AUTO_BOOTSTRAPPED_DBS: Set[str] = set()
_LIVE_SCAN_LOCK = threading.Lock()
_LAST_LIVE_SCAN_RESULT: Dict[str, Tuple[float, Dict[str, Any]]] = {}


def _invalidate_query_cache() -> None:
    with _QUERY_CACHE_LOCK:
        _QUERY_CACHE.clear()


def _ssl_no_verify_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _clean_html_text(raw_html: Any) -> str:
    if not raw_html:
        return ""
    s = html_mod.unescape(str(raw_html))
    s = re.sub(r"<(script|style)[^>]*>[\s\S]*?</\1>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_tr_date_to_iso(raw_date: Any) -> str:
    s = str(raw_date or "").strip()
    if not s:
        return ""
    # 1) DD.MM.YYYY or DD/MM/YYYY (including glued boundaries)
    m = re.search(r"(?<!\d)(\d{1,2})[./](\d{1,2})[./](20\d{2})(?!\d)", s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError as exc:
            LOGGER.debug("Invalid numeric date token %s: %s", s, exc)
    # 2) YYYY-MM-DD
    m_iso = re.search(r"(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)", s)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}-{m_iso.group(3)}"
    # 3) "28 Aralık 2026 10:30"
    f = _fold_tr(s)
    m_tr = re.search(r"\b(\d{1,2})\s+([a-z]+)\s+(20\d{2})\b", f)
    if m_tr:
        d = int(m_tr.group(1))
        mo = _TR_MONTHS.get(m_tr.group(2), 0)
        y = int(m_tr.group(3))
        if mo:
            try:
                return dt.date(y, mo, d).isoformat()
            except ValueError as exc:
                LOGGER.debug("Invalid Turkish month date token %s: %s", s, exc)
    return ""


def _is_relevant_fitout_or_building_tender(title: str, org: str = "", detail_text: str = "") -> bool:
    f_title = _fold_tr(title)
    f_all = f"{f_title} {_fold_tr(org)} {_fold_tr(detail_text)[:600]}"
    if len(f_title) < 6:
        return False

    if any(noise in f_title for noise in _HARD_NEGATIVE_TENDER_NOISE):
        return False

    has_direct = any(k in f_title for k in _DIRECT_FITOUT_KEYWORDS)
    if has_direct:
        # Still block obvious unrelated items like "koltuk yıkama" or "ahşap yakacak odun"
        if any(bad in f_title for bad in ("yakacak odun", "koltuk yikama", "arac koltuk", "cenaze")):
            return False
        return True

    has_building = any(k in f_title for k in _BUILDING_CONSTRUCTION_KEYWORDS)
    if has_building:
        return True

    # Secondary check in detail summary if title says e.g. "Kampüs İkmal İşi" or "Muhtelif Malzeme Alımı"
    if any(k in f_all for k in ("mobilya", "tefrisat", "banko", "kafeterya", "ahsap dograma", "sabit mobilya")):
        if not any(noise in f_title for noise in _HARD_NEGATIVE_TENDER_NOISE):
            return True

    return False


def classify_tender_category(title: str, org: str, source_key: str = "", hint: str = "") -> str:
    if hint in TENDER_CATEGORIES and hint == "taseron_muteahhit":
        return "taseron_muteahhit"
    if source_key == "toki_gov_tr":
        return "toki_konut_sosyal"

    f = _fold_tr(f"{title} {org}")
    if any(k in f for k in ("toplu konut idaresi", "toki ", "emlak konut")):
        return "toki_konut_sosyal"
    if any(k in f for k in (
        "universite", "rektorluk", "milli egitim", "okul", "kolej", "lise",
        "ilkokul", "ortaokul", "anaokulu", "fakulte", "yuksekokul", "egitim kurumlari",
        "ogrenci yurdu", "kyk ",
    )):
        return "okul_universite"
    if any(k in f for k in (
        "hastane", "sehir hastanesi", "saglik mudurlugu", "saglik bakanligi",
        "poliklinik", "tip fakultesi", "dis sagligi", "agiz ve dis", "klinik",
    )):
        return "hastane_saglik"
    if any(k in f for k in ("alt yuklenici", "taseron", "muteahhit", "tedarikci basvuru")):
        return "taseron_muteahhit"
    if hint in TENDER_CATEGORIES:
        return hint
    return "kamu_ihale"


# Official 30 Metropolitan Municipalities (5216 & 6360 Sayılı Kanun — 4734 Md. 22/d Büyükşehir Rejimi)
_BUYUKSEHIR_30_FOLD: Set[str] = {
    "adana", "ankara", "antalya", "aydin", "balikesir", "bursa", "denizli", "diyarbakir",
    "erzurum", "eskisehir", "gaziantep", "hatay", "istanbul", "izmir", "kahramanmaras",
    "kayseri", "kocaeli", "konya", "malatya", "manisa", "mardin", "mersin", "mugla",
    "ordu", "sakarya", "samsun", "sanliurfa", "tekirdag", "trabzon", "van",
}

_DECLARED_TL_AMOUNT_RE = re.compile(
    r"(?<!\d)(?:"
    r"₺\s*\d{1,3}(?:[.,]\d{1,3})*\s*(?:Milyar|Milyon|Bin)?"
    r"|\d{1,3}(?:[.,]\d{1,3})+\s*(?:Milyar|Milyon)\s*(?:TL|Türk\s*Lirası)?"
    r"|\d{1,4}\s*(?:Milyar|Milyon)\s*(?:TL|Türk\s*Lirası)"
    r"|\d{1,3}(?:\.\d{3}){2,}\s*(?:,\d{2})?\s*(?:TL|Türk\s*Lirası)"
    r")\b",
    flags=re.IGNORECASE,
)

_GENERIC_QTY_FALLBACK_RE = re.compile(
    r"^(?:Mal\s+Alımı|Yapım\s+İşi|Hizmet\s+Alımı|Danışmanlık|Resmi\s+İhale|Yapım\s*&\s*Üstyapı\s+İhalesi)\s*·\s*[\w/\-]+$",
    flags=re.IGNORECASE,
)


def _extract_declared_tl_amount(text: str) -> str:
    if not text:
        return ""
    m = _DECLARED_TL_AMOUNT_RE.search(text)
    if not m:
        return ""
    val = re.sub(r"\s+", " ", m.group(0)).strip()
    if not val.startswith("₺") and "tl" not in val.lower() and "lira" not in val.lower():
        val = f"{val} TL"
    return val


def _extract_factual_quantities_from_text(title: str, quantity_summary: str) -> List[str]:
    """Extracts ONLY explicit, verbatim numerical quantities actually written in the official notice."""
    src = f"{title} {quantity_summary}"
    found: List[str] = []
    patterns = (
        (r"\b(\d{1,5})\s*(?:Adet\s+)?Konut\b", "Konut"),
        (r"\b(\d{1,4})\s*(?:Adet\s+)?Dükkan(?:lı)?\b", "Dükkan"),
        (r"\b(\d{1,4})\s*(?:Adet\s+)?İşyeri\b", "İşyeri"),
        (r"\b(\d{1,4})\s*Bağımsız\s+Bölüm\b", "Bağımsız Bölüm"),
        (r"\b(\d{1,3})\s*Derslik(?:li)?\b", "Derslik"),
        (r"\b(\d{2,4})\s*Yatak(?:lı)?\b", "Yatak"),
        (r"\b(\d{1,4})\s*Kalem\b", "Kalem"),
        (r"\b(\d{1,5})\s*Adet\s+([A-ZÇĞİÖŞÜa-zçğıöşü]{3,24}(?:\s+[A-ZÇĞİÖŞÜa-zçğıöşü]{3,24}){0,2})\b", "ADET_NAMED"),
        (r"\b(\d{1,3}(?:[.,]\d{3})*)\s*(?:m²|m2|metrekare)\b", "m²"),
    )
    for pat, unit_lbl in patterns:
        m = re.search(pat, src, flags=re.IGNORECASE)
        if not m:
            continue
        if unit_lbl == "ADET_NAMED":
            noun = m.group(2).strip()
            if _fold_tr(noun).split()[0] in ("konut", "dukkan", "isyeri", "derslik", "yatak", "kalem"):
                continue
            token = f"{m.group(1)} Adet {noun}"
        else:
            token = f"{m.group(1)} {unit_lbl}"
        if token.lower() not in {x.lower() for x in found}:
            found.append(token)
    return found[:4]


# ---------------------------------------------------------------------------
# 7-Dimension Money-OS Calculation & Authentic Specification Scope Extractor
# ---------------------------------------------------------------------------
def calculate_opportunity_economics(
    *,
    title: str,
    organization: str,
    category_type: str,
    source_key: str,
    ikn: str = "",
    tender_date_iso: str = "",
    status_hint: str = "",
    quantity_summary: str = "",
    tender_type: str = "",
    tender_method: str = "",
    phones: Sequence[str] = (),
    emails: Sequence[str] = (),
    official_url: str = "",
    city: str = "",
    is_hidden_spec: bool = False,
    hidden_spec_items: Sequence[str] = (),
    today: Optional[dt.date] = None,
) -> Dict[str, Any]:
    """Computes 7-Dimension PPE Score (0-100), matched commercial products,
    100% authentic specification scope/quantities (ZERO fabricated unit guesses),
    official statutory procurement regime / declared contract value (zero synthetic tags),
    urgency status, and manual outreach brief.
    """
    ref_today = today or dt.date.today()
    clean_title = re.sub(r"\s+", " ", str(title or "")).strip()
    clean_qty = re.sub(r"\s+", " ", str(quantity_summary or "")).strip()
    f_title = _fold_tr(clean_title)
    f_org = _fold_tr(organization)
    f_qty = _fold_tr(clean_qty)
    f_all = f"{f_title} {f_org} {f_qty}"

    # 1. Determine matched commercial interior products (for filter pills only — zero guessed unit counts!)
    product_ids: List[str] = []

    m_konut = re.search(r"(\d{2,5})\s*(?:adet\s*)?konut", f_all)
    m_dukkan = re.search(r"(\d{1,4})\s*(?:adet\s*)?dukkan", f_all)
    m_derslik = re.search(r"(\d{1,3})\s*derslik", f_all)
    m_yatak = re.search(r"(\d{2,4})\s*yatak", f_all)
    m_kalem = re.search(r"(\d{1,4})\s*kalem", f_all)
    konut_n = int(m_konut.group(1)) if m_konut else 0
    dukkan_n = int(m_dukkan.group(1)) if m_dukkan else 0
    derslik_n = int(m_derslik.group(1)) if m_derslik else 0
    yatak_n = int(m_yatak.group(1)) if m_yatak else 0
    kalem_n = int(m_kalem.group(1)) if m_kalem else 0

    is_direct_furniture = any(k in f_all for k in ("mobilya", "tefrisat", "mefrusat", "ahsap", "dolap", "koltuk", "masa", "marangoz", "vestiyer"))
    is_direct_desk = any(k in f_all for k in ("banko", "danisma", "karsilama", "resepsiyon", "kayit", "hasta kabul"))
    is_direct_coffee = any(k in f_all for k in ("kahve", "kafeterya", "kantin", "bufe", "ikram", "sosyal tesis", "dinlenme", "lounge"))
    is_direct_congress = any(k in f_all for k in ("kongre", "konferans", "kultur merkezi", "amfi", "fuaye", "fuar", "sempozyum", "teshir"))

    if category_type == "hastane_saglik":
        product_ids.extend(["karsilama_bankosu", "kahve_hucresi", "sabit_mobilya_tefrisat"])
    elif category_type == "okul_universite":
        product_ids.extend(["karsilama_bankosu", "kahve_hucresi", "sabit_mobilya_tefrisat"])
        if is_direct_congress or "universite" in f_org:
            product_ids.append("kongre_fuar_stand")
    elif category_type in ("toki_konut_sosyal", "taseron_muteahhit"):
        product_ids.extend(["sabit_mobilya_tefrisat", "karsilama_bankosu", "kahve_hucresi"])
        if is_direct_congress:
            product_ids.append("kongre_fuar_stand")
    elif category_type == "dogrudan_temin_direkt":
        if is_direct_desk or any(k in f_all for k in ("banko", "karsilama", "danisma", "resepsiyon", "hizmet binasi", "hastane", "plaza", "lobi")):
            product_ids.append("karsilama_bankosu")
        if is_direct_coffee or any(k in f_all for k in ("kahve", "kafeterya", "kantin", "teknopark", "fabrika", "holding", "beltur", "burfas", "sosyal tesis")):
            product_ids.append("kahve_hucresi")
        if is_direct_furniture or not product_ids:
            product_ids.append("sabit_mobilya_tefrisat")
        if is_direct_congress or any(k in f_all for k in ("ticaret odasi", "sanayi odasi", "osb", "kongre", "konferans")):
            product_ids.append("kongre_fuar_stand")
    else:
        if is_direct_desk or any(k in f_all for k in ("idari bina", "hizmet binasi", "otel", "genel mudurluk", "plaza")):
            product_ids.append("karsilama_bankosu")
        if is_direct_coffee or any(k in f_all for k in ("idari bina", "hizmet binasi", "otel", "fabrika", "osb", "plaza")):
            product_ids.append("kahve_hucresi")
        if is_direct_furniture or not product_ids:
            product_ids.append("sabit_mobilya_tefrisat")
        if is_direct_congress:
            product_ids.append("kongre_fuar_stand")

    if hidden_spec_items:
        f_hid = _fold_tr(" ".join(hidden_spec_items))
        if any(k in f_hid for k in ("banko", "danisma", "resepsiyon", "hasta kabul", "kayit")):
            if "karsilama_bankosu" not in product_ids:
                product_ids.insert(0, "karsilama_bankosu")
        if any(k in f_hid for k in ("kahve", "kafeterya", "cay ocagi")):
            if "kahve_hucresi" not in product_ids:
                product_ids.append("kahve_hucresi")
        if any(k in f_hid for k in ("mobilya", "vestiyer", "dolap", "bolme", "ahsap", "mefrusat", "tezgah")):
            if "sabit_mobilya_tefrisat" not in product_ids:
                product_ids.append("sabit_mobilya_tefrisat")
        if any(k in f_hid for k in ("konferans", "amfi", "teshir")):
            if "kongre_fuar_stand" not in product_ids:
                product_ids.append("kongre_fuar_stand")

    dedup_prods: List[str] = []
    for pid in product_ids:
        if pid in FITOUT_PRODUCTS and pid not in dedup_prods:
            dedup_prods.append(pid)
    if not dedup_prods:
        dedup_prods = ["sabit_mobilya_tefrisat", "karsilama_bankosu"]

    # 1B. Authentic Verifiable Scope & Metraj Summary (ZERO fabricated unit counts!)
    is_generic_qty = (not clean_qty) or bool(_GENERIC_QTY_FALLBACK_RE.match(clean_qty))
    factual_quants = _extract_factual_quantities_from_text(clean_title, "" if is_generic_qty else clean_qty)

    if is_hidden_spec and hidden_spec_items:
        base_detail = "" if is_generic_qty else re.sub(r"^🔍\s*Gizli\s*Şartname:\s*[^·]+·\s*", "", clean_qty).strip()
        if base_detail and not _GENERIC_QTY_FALLBACK_RE.match(base_detail):
            units_summary = f"Şartname Kalemleri: {', '.join(hidden_spec_items)} · {base_detail}"[:240]
        else:
            units_summary = f"Şartname Kalemleri: {', '.join(hidden_spec_items)} · {clean_title}"[:240]
    elif not is_generic_qty:
        # Preserve authentic specification / BOQ / project text; append distinct title subject if not already included
        if clean_title and _fold_tr(clean_title[:32]) not in f_qty and len(clean_qty) < 120:
            units_summary = f"{clean_qty} · {clean_title}"[:240]
        else:
            units_summary = clean_qty[:240]
    elif factual_quants:
        units_summary = f"Resmi Metraj: {' + '.join(factual_quants)} · {clean_title}"[:240]
    else:
        t_kind = str(tender_type or "").strip()
        units_summary = (f"{t_kind}: {clean_title}" if t_kind and _fold_tr(t_kind) not in f_title else f"Resmi Alım Konusu: {clean_title}")[:240]

    # 2. Urgency & Deadline Window Calculation
    days_left: Optional[int] = None
    if tender_date_iso:
        try:
            t_date = dt.date.fromisoformat(tender_date_iso[:10])
            days_left = (t_date - ref_today).days
        except ValueError:
            days_left = None

    if status_hint == "awarded_subcontract":
        status_code = "awarded_subcontract"
        status_label = "🏆 Yeni Sözleşme / Şantiye → Yüklenici Taşeron Alımı"
        d3_urgency = 15
    elif status_hint == "evaluation_subcontract":
        status_code = "evaluation_subcontract"
        status_label = "🟠 İhale Değerlendirmede → Kazanan Müteahhit Taşeron Fırsatı"
        d3_urgency = 13
    elif days_left is not None:
        if 0 <= days_left <= 10:
            status_code = "upcoming_urgent"
            status_label = f"🔴 Acil Teklif Açık ({days_left} Gün Kaldı)" if days_left > 0 else "🔴 Bugün İhale Günü!"
            d3_urgency = 15
        elif 10 < days_left <= 45:
            status_code = "active_open"
            status_label = f"🟢 Teklif Vermeye Açık ({days_left} Gün Kaldı)"
            d3_urgency = 14
        elif days_left > 45:
            status_code = "active_open"
            status_label = f"🟢 Planlı Açık İhale ({days_left} Gün)"
            d3_urgency = 12
        elif -45 <= days_left < 0:
            status_code = "evaluation_subcontract"
            status_label = "🟠 Yeni İhale Edildi → Yüklenici Alt Taşeron Penceresi"
            d3_urgency = 12
        else:
            status_code = "continuous_subcontract"
            status_label = "🔵 Kurumsal Tedarik & Alt Yüklenici Adayı"
            d3_urgency = 9
    elif category_type == "dogrudan_temin_direkt":
        status_code = "active_open"
        status_label = "🟢 Aktif Doğrudan Temin / Direkt Teklif Masası"
        d3_urgency = 14
    elif category_type == "taseron_muteahhit":
        status_code = "continuous_subcontract"
        status_label = "🔵 Aktif Alt Yüklenici & Tedarikçi Kayıt Havuzu"
        d3_urgency = 12
    else:
        status_code = "active_open"
        status_label = "🟢 Güncel Kurumsal Satın Alma / İhale Talebi"
        d3_urgency = 11

    # 3. 7-Dimension Money-OS Payment Probability Engine (PPE 0-100)
    if source_key in ("ilan_gov_tr", "toki_gov_tr") and ikn:
        d1_payment = 25
    elif source_key in ("spider_81_il_dt", "private_holding_direct", "semi_public_direct", "direct_desk_81_il"):
        d1_payment = 24 if ikn.startswith(("26DT", "27DT", "HOLDİNG")) else 23
    elif source_key in ("ilan_gov_tr", "toki_gov_tr"):
        d1_payment = 23
    elif source_key == "tr_tier1_contractor":
        d1_payment = 23
    else:
        d1_payment = 19

    if is_direct_desk or is_direct_coffee:
        d2_fit = 20
    elif is_direct_furniture or is_direct_congress:
        d2_fit = 19
    elif category_type in ("hastane_saglik", "okul_universite", "taseron_muteahhit"):
        d2_fit = 17
    else:
        d2_fit = 15

    # D4: Proje Hacmi / Metraj Skoru (0-15) + 100% Verifiable Statutory Regime / Declared Value
    declared_tl = _extract_declared_tl_amount(f"{clean_title} {clean_qty}")
    if konut_n >= 300 or yatak_n >= 150 or derslik_n >= 16 or kalem_n >= 15 or "milyar" in _fold_tr(declared_tl):
        d4_volume = 15
    elif konut_n >= 100 or yatak_n >= 50 or derslik_n >= 8 or kalem_n >= 5 or category_type == "taseron_muteahhit":
        d4_volume = 13
    else:
        d4_volume = 11

    ikn_clean = str(ikn or "").strip()
    tm_clean = str(tender_method or "").strip()
    tt_clean = str(tender_type or "").strip()
    f_city = _fold_tr(city)
    is_buyuksehir = f_city in _BUYUKSEHIR_30_FOLD

    if declared_tl:
        budget_band = f"Beyan Edilen Sözleşme / Proje Bedeli: {declared_tl}"
    elif source_key == "toki_gov_tr":
        ikn_note = f" · İKN: {ikn_clean}" if ikn_clean else ""
        budget_band = f"4734 Açık İhale (TOKİ) · {tt_clean or 'Üstyapı Yapım İşi'}{ikn_note}"
    elif source_key == "ilan_gov_tr":
        method_lbl = tm_clean or "4734 Kamu İhalesi"
        type_lbl = f" · {tt_clean}" if tt_clean and _fold_tr(tt_clean) not in _fold_tr(method_lbl) else ""
        ref_lbl = f" (İKN: {ikn_clean})" if "/" in ikn_clean else (f" (İlan No: {ikn_clean})" if ikn_clean else "")
        budget_band = f"{method_lbl}{type_lbl}{ref_lbl} · Yaklaşık Maliyet Resmi Şartnamede"
    elif source_key == "awarded_mobilization_radar":
        budget_band = "TOKİ Yeni Kurulan Üstyapı Şantiyesi · Ana Yüklenici Teknik Ofis Alt Taşeron Alımı"
    elif source_key == "awarded_winner_osint":
        budget_band = "Yeni İmzalanan Üstyapı Sözleşmesi · Kazanan Müteahhit Alt Yüklenici Teklifi"
    elif source_key in ("tr_tier1_contractor", "catalog_1_73m_contractor") or category_type == "taseron_muteahhit":
        if category_type == "okul_universite":
            budget_band = "Özel Eğitim Kurumu Merkez Satın Alma · Kurumsal Teklif İsteme (RFQ)"
        else:
            budget_band = "Ana Müteahhit Teknik Ofis & Onaylı Alt Yüklenici Teklif Usulü (RFQ)"
    elif source_key == "private_holding_direct":
        budget_band = "Özel Sektör Kurumsal Satın Alma · Teminatsız Doğrudan Fiyat Teklifi (RFQ)"
    elif source_key == "semi_public_direct":
        budget_band = "4734 İstisna / Yarı-Kamu Satın Alma · 3 Teklif Doğrudan Alım Usulü"
    elif ikn_clean.upper().startswith(("26DT", "27DT")) or source_key in ("spider_81_il_dt", "direct_desk_81_il") or category_type == "dogrudan_temin_direkt":
        lim_lbl = f"{city} Büyükşehir Limiti İçi" if (city and is_buyuksehir) else (f"{city} İl Limiti İçi" if city else "4734 Md. 22/d Limiti İçi")
        dt_ref = f" · Kayıt: {ikn_clean}" if ikn_clean.upper().startswith(("26DT", "27DT")) else ""
        budget_band = f"4734 Md. 22/d Doğrudan Temin ({lim_lbl} · Teminatsız Teklif Mektubu){dt_ref}"
    else:
        budget_band = f"{tm_clean or 'Kurumsal İhale / Doğrudan Teklif'} · {tt_clean or 'Resmi Şartname Kapsamı'}"

    # D5: Satın Alma Tetikleyicisi / Purchase Trigger (0-10)
    if ikn and (days_left is None or days_left >= -30):
        d5_trigger = 10
    elif category_type in ("toki_konut_sosyal", "taseron_muteahhit"):
        d5_trigger = 9
    else:
        d5_trigger = 8

    # D6: Karar Vericiye & Satın Alma Birimine Doğrudan Erişilebilirlik (0-10)
    has_ph = bool(phones)
    has_em = bool(emails)
    has_proc_em = any(is_procurement_email(e) for e in emails)
    if has_ph and has_em:
        d6_access = 10
    elif has_proc_em:
        d6_access = 9
    elif (has_ph or has_em) and official_url:
        d6_access = 8
    elif has_ph or has_em or official_url:
        d6_access = 6
    else:
        d6_access = 4

    # D7: Tekrar Sipariş / Çoklu Şantiye Potansiyeli (0-5)
    if category_type in ("taseron_muteahhit", "toki_konut_sosyal", "okul_universite"):
        d7_repeat = 5
    elif category_type == "hastane_saglik":
        d7_repeat = 4
    else:
        d7_repeat = 3

    hidden_bonus = 5 if (is_hidden_spec or hidden_spec_items) else 0
    ppe_score = min(
        100,
        max(0, d1_payment + d2_fit + d3_urgency + d4_volume + d5_trigger + d6_access + d7_repeat + hidden_bonus),
    )

    # Target decision-maker department
    if category_type == "dogrudan_temin_direkt":
        if source_key == "private_holding_direct":
            dept = "Holding / Fabrika Merkez Satın Alma & İdari İşler Direktörlüğü"
        elif source_key == "semi_public_direct":
            dept = "OSB / Oda / Teknopark / İştirak A.Ş. Satın Alma Komisyonu (3 Teklif)"
        else:
            dept = "Doğrudan Temin (4734 Md. 22/d) & Piyasa Fiyat Araştırma Birimi"
    elif category_type == "taseron_muteahhit":
        dept = "Teknik Ofis, İnce İşler & Alt Yüklenici Satın Alma Müdürlüğü"
    elif category_type == "toki_konut_sosyal":
        dept = "TOKİ İhale Komisyonu & İhaleyi Alan Ana Müteahhit Teknik Ofisi"
    elif category_type == "okul_universite":
        dept = "Yapı İşleri ve Teknik Daire Bşk. / Kampüs Satın Alma Komisyonu"
    elif category_type == "hastane_saglik":
        dept = "İdari ve Mali İşler / Destek Hizmetleri & Satın Alma Birimi"
    else:
        dept = "Destek Hizmetleri / İhale ve Satın Alma Müdürlüğü"

    prod_labels = [FITOUT_PRODUCTS[p]["short"] for p in dedup_prods]
    ikn_part = f" ({ikn})" if ikn else ""
    city_part = f" {city}" if city else ""
    if category_type == "dogrudan_temin_direkt":
        manual_pitch = (
            f"Sayın {organization} Satın Alma / Doğrudan Temin Yetkilisi,{city_part} kurumunuzun güncel doğrudan alım "
            f"ve teklif isteme süreçleri{ikn_part} kapsamında; kendi üretimimiz olan {', '.join(prod_labels)} kalemlerinde "
            f"teminatsız, doğrudan fatura karşılığı hızlı imalat/montaj ile birim fiyat teklif mektubumuzu ve teknik "
            f"kataloğumuzu sunmak isteriz."
        )
    elif category_type in ("taseron_muteahhit", "toki_konut_sosyal") and status_code in ("evaluation_subcontract", "continuous_subcontract"):
        manual_pitch = (
            f"Sayın {organization} Teknik Ofis ve Satın Alma Yetkilisi,{city_part} projeleriniz{ikn_part} kapsamında "
            f"özel ölçü {', '.join(prod_labels)} imalat ve anahtar teslim montaj işlerinde alt yüklenici / onaylı "
            f"üretici olarak keşif ve birim fiyat teklifi sunmak isteriz. Teknik katalog ve referans dosyamızı paylaşabiliriz."
        )
    else:
        manual_pitch = (
            f"Sayın {organization} Satın Alma / İhale Yetkilisi, \"{title}\"{ikn_part} alımınız ve kurumunuzun "
            f"ticari mekan ihtiyaçları kapsamında kendi üretimimiz olan {', '.join(prod_labels)} çözümlerimiz için "
            f"teknik şartnameye tam uyumlu imalat teklifimizi ve 3D yerleşim dosyamızı iletmek isteriz."
        )

    return {
        "product_ids": dedup_prods,
        "recommended_products": [FITOUT_PRODUCTS[p] for p in dedup_prods],
        "calculated_units_summary": units_summary,
        "estimated_budget_band": budget_band,
        "status_code": status_code,
        "status_label": status_label,
        "days_left": days_left,
        "ppe_score": ppe_score,
        "ppe_breakdown": {
            "odeme_kesinligi": d1_payment,
            "urun_uyumu": d2_fit,
            "aciliyet": d3_urgency,
            "hacim_metraj": d4_volume,
            "tetikleyici": d5_trigger,
            "karar_verici_erisimi": d6_access,
            "tekrar_potansiyeli": d7_repeat,
        },
        "target_department": dept,
        "manual_pitch_text": manual_pitch,
    }


def determine_signal_nature(
    *,
    category_type: str,
    source_key: str,
    status_code: str,
    tender_date_iso: str,
    ikn: str,
    today_iso: str = "",
) -> str:
    """Deterministically classifies every record into one of 3 transparent natures:
      - 'awarded_winner': Newly won construction contract / active mobilization site / general contractor subcontract pool
      - 'dated_live': Verified active open tender / 26DT-27DT RFQ with a live future/current deadline (>= today)
      - 'direct_desk': Continuous 3-tier corporate/holding/hotel/OSB/22-d direct purchasing desk (no single expiry date)
    """
    ref_iso = today_iso or dt.date.today().isoformat()
    st = str(status_code or "").strip()
    sk = str(source_key or "").strip()
    cat = str(category_type or "").strip()
    ikn_s = str(ikn or "").strip().upper()
    dt_iso = str(tender_date_iso or "").strip()

    if (
        st in ("awarded_subcontract", "continuous_subcontract", "evaluation_subcontract")
        or cat == "taseron_muteahhit"
        or sk in ("awarded_mobilization_radar", "awarded_winner_osint", "tr_tier1_contractor", "catalog_1_73m_contractor")
    ):
        # Note: Private school chains in tr_tier1_contractor have cat='okul_universite' and no tender_date_iso -> direct_desk
        if sk == "tr_tier1_contractor" and cat != "taseron_muteahhit":
            return "direct_desk"
        return "awarded_winner"

    if (dt_iso and dt_iso >= ref_iso) or ikn_s.startswith(("26DT", "27DT")):
        return "dated_live"

    return "direct_desk"


# ---------------------------------------------------------------------------
# SQLite Schema & Persistence
# ---------------------------------------------------------------------------
def ensure_tender_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS commercial_tenders_signals (
            signal_id TEXT PRIMARY KEY,
            category_type TEXT NOT NULL,
            source_key TEXT NOT NULL,
            source_badge TEXT NOT NULL,
            ikn TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL,
            organization TEXT NOT NULL,
            contractor_name TEXT NOT NULL DEFAULT '',
            province TEXT NOT NULL DEFAULT '',
            district TEXT NOT NULL DEFAULT '',
            tender_type TEXT NOT NULL DEFAULT '',
            tender_method TEXT NOT NULL DEFAULT '',
            tender_date_raw TEXT NOT NULL DEFAULT '',
            tender_date_iso TEXT NOT NULL DEFAULT '',
            status_code TEXT NOT NULL DEFAULT '',
            status_label TEXT NOT NULL DEFAULT '',
            quantity_summary TEXT NOT NULL DEFAULT '',
            product_ids_json TEXT NOT NULL DEFAULT '[]',
            calculated_units_summary TEXT NOT NULL DEFAULT '',
            estimated_budget_band TEXT NOT NULL DEFAULT '',
            ppe_score INTEGER NOT NULL DEFAULT 75,
            ppe_breakdown_json TEXT NOT NULL DEFAULT '{}',
            target_department TEXT NOT NULL DEFAULT '',
            phones_json TEXT NOT NULL DEFAULT '[]',
            emails_json TEXT NOT NULL DEFAULT '[]',
            whatsapp_url TEXT NOT NULL DEFAULT '',
            official_url TEXT NOT NULL DEFAULT '',
            website TEXT NOT NULL DEFAULT '',
            manual_pitch_text TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL,
            signal_nature TEXT NOT NULL DEFAULT 'dated_live',
            hidden_spec_items_json TEXT NOT NULL DEFAULT '[]',
            is_hidden_spec INTEGER NOT NULL DEFAULT 0,
            first_seen_at TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS tender_board_snapshots (
            board_url TEXT PRIMARY KEY,
            content_sha256 TEXT NOT NULL,
            items_found INTEGER NOT NULL DEFAULT 0,
            checked_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_tenders_ppe ON commercial_tenders_signals(ppe_score DESC, tender_date_iso DESC);
        CREATE INDEX IF NOT EXISTS idx_tenders_cat ON commercial_tenders_signals(category_type, ppe_score DESC);
        CREATE INDEX IF NOT EXISTS idx_tenders_prov ON commercial_tenders_signals(province, ppe_score DESC);
        """
    )
    existing_cols = {
        str(row[1]) for row in conn.execute("PRAGMA table_info(commercial_tenders_signals)").fetchall()
    }
    migrated_nature = False
    for col_name, col_ddl in (
        ("signal_nature", "TEXT NOT NULL DEFAULT 'dated_live'"),
        ("hidden_spec_items_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("is_hidden_spec", "INTEGER NOT NULL DEFAULT 0"),
        ("first_seen_at", "TEXT NOT NULL DEFAULT ''"),
    ):
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE commercial_tenders_signals ADD COLUMN {col_name} {col_ddl}")
            if col_name == "signal_nature":
                migrated_nature = True

    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_tenders_nature ON commercial_tenders_signals(signal_nature, is_hidden_spec DESC, ppe_score DESC)"
    )
    if migrated_nature:
        today_s = dt.date.today().isoformat()
        conn.execute(
            """
            UPDATE commercial_tenders_signals
            SET signal_nature = CASE
                WHEN (source_key = 'tr_tier1_contractor' AND category_type != 'taseron_muteahhit')
                THEN 'direct_desk'
                WHEN status_code IN ('awarded_subcontract', 'continuous_subcontract')
                     OR category_type = 'taseron_muteahhit'
                     OR source_key IN ('awarded_mobilization_radar', 'awarded_winner_osint', 'tr_tier1_contractor', 'catalog_1_73m_contractor')
                THEN 'awarded_winner'
                WHEN (tender_date_iso != '' AND tender_date_iso >= ?)
                     OR upper(ikn) LIKE '26DT%' OR upper(ikn) LIKE '27DT%'
                THEN 'dated_live'
                ELSE 'direct_desk'
            END,
            first_seen_at = CASE WHEN first_seen_at = '' THEN updated_at ELSE first_seen_at END
            """,
            (today_s,),
        )
        conn.commit()


def _make_signal_id(source_key: str, unique_ref: str, org: str) -> str:
    seed = f"{source_key}|{_fold_tr(unique_ref)}|{_fold_tr(org)}"
    return "sig_" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:16]


def _extract_contacts_from_text(text: str) -> Tuple[List[str], List[str]]:
    phones: Set[str] = set()
    emails: Set[str] = set()
    if not text:
        return [], []

    # Turkish landline & mobile phone extraction (0312..., 0212..., +90 532..., 0(388) 232 33 77)
    for m in re.finditer(r"(?:\+?90[\s\-()]*)?0?\s*\(?([23458]\d{2})\)?[\s\-]*(\d{3})[\s\-]*(\d{2})[\s\-]*(\d{2})\b", text):
        cand = f"+90{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}"
        norm_p = phone_normalize(cand)
        if norm_p:
            phones.add(norm_p)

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

    return sorted(phones), prioritize_procurement_emails(emails)


# ---------------------------------------------------------------------------
# 1.73M SQLite Local Contact Cross-Enrichment (Authority & Contractor Match)
# ---------------------------------------------------------------------------
_GENERIC_ORG_WORDS: Set[str] = {
    "tc", "t", "c", "ve", "ile", "icin", "mudurlugu", "baskanligi", "genel", "daire",
    "kurumu", "bakanligi", "il", "ilce", "merkez", "anonim", "sirketi", "limited",
    "sanayi", "ticaret", "as", "ltd", "sti", "insaat", "taahhut", "yapi", "grup",
    "holding", "yatirim", "gayrimenkul", "gelistirme", "turizm",
}


def _enrich_contacts_from_1_73m(
    conn: sqlite3.Connection,
    org_name: str,
    province: str = "",
    website_hint: str = "",
) -> Tuple[List[str], List[str], str]:
    """Cross-matches an institution or main contractor against the 1.73M SQLite catalog
    to attach verified phones, procurement emails, and corporate website.
    """
    phones: Set[str] = set()
    emails: Set[str] = set()
    found_web = website_hint or ""

    has_places = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='places'"
    ).fetchone()
    if not has_places:
        return [], [], found_web

    has_fts = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='places_fts'"
    ).fetchone()

    dom_clean = ""
    if website_hint:
        try:
            host = urllib.parse.urlsplit(website_hint).netloc.lower()
            if host.startswith("www."):
                host = host[4:]
            dom_clean = host.split(":")[0]
        except Exception:
            dom_clean = ""

    rows: List[Tuple[Any, ...]] = []
    dom_root = dom_clean.split(".")[0] if dom_clean else ""

    # 1) Fast O(log N) FTS5 bounded lookup using ASCII-folded tokens (matches catalog.fold search_text!)
    if has_fts:
        folded_words = [
            w for w in re.findall(r"[0-9a-z]{3,}", _fold_tr(org_name))
            if w not in _GENERIC_ORG_WORDS
        ]
        fts_queries: List[str] = []
        if dom_root and len(dom_root) >= 4 and dom_root not in _GENERIC_ORG_WORDS:
            if folded_words and folded_words[0] != dom_root:
                fts_queries.append(f'"{dom_root}" OR "{folded_words[0]}"')
            else:
                fts_queries.append(f'"{dom_root}"')
        if folded_words:
            q_and = " AND ".join(f'"{w}"' for w in folded_words[:3])
            if q_and not in fts_queries:
                fts_queries.append(q_and)

        for fq in fts_queries:
            try:
                rows = conn.execute(
                    """
                    WITH hits AS (
                        SELECT rowid FROM places_fts WHERE places_fts MATCH ? LIMIT 40
                    )
                    SELECT p.name, p.website, m.province, m.emails, m.phones
                    FROM hits h
                    JOIN places p ON p.rowid = h.rowid
                    LEFT JOIN place_meta m ON m.place_id = p.id
                    ORDER BY p.confidence DESC
                    LIMIT 12
                    """,
                    (fq,),
                ).fetchall()
            except sqlite3.Error:
                rows = []
            if rows:
                break

    # 2) Fallback website LIKE ONLY on small test DBs (< 10,000 rows), NEVER full-scan 1.73M places!
    if not rows and dom_clean and len(dom_clean) >= 5:
        try:
            max_rid_row = conn.execute("SELECT max(rowid) FROM places").fetchone()
            approx_rows = int(max_rid_row[0] or 0) if max_rid_row else 0
            if approx_rows < 10000:
                rows = conn.execute(
                    """
                    SELECT p.name, p.website, m.province, m.emails, m.phones
                    FROM places p
                    LEFT JOIN place_meta m ON m.place_id = p.id
                    WHERE p.website LIKE ?
                    ORDER BY p.confidence DESC
                    LIMIT 8
                    """,
                    (f"%{dom_clean}%",),
                ).fetchall()
        except sqlite3.Error:
            rows = []

    f_prov = _fold_tr(province)
    f_org_full = _fold_tr(org_name)
    f_org_tokens = {
        w for w in f_org_full.split()
        if len(w) >= 3 and w not in _GENERIC_ORG_WORDS and w not in _PROVINCE_BY_FOLD
    }
    is_public_or_univ = any(
        kw in f_org_full
        for kw in ("mudurlugu", "bakanligi", "baskanligi", "belediyesi", "universitesi", "rektorlugu", "valiligi", "kaymakamligi", "idaresi", "devlet hastanesi", "sehir hastanesi")
    )
    is_construction_corp = any(
        ck in f_org_full for ck in ("insaat", "yapi", "taahhut", "muhendislik", "mimarlik", "gayrimenkul", "gyo")
    )

    for r_name, r_web, r_prov, raw_em, raw_ph in rows:
        r_web_low = str(r_web or "").lower()
        r_fold = _fold_tr(r_name)
        if any(
            bad_shop in r_fold or bad_shop in r_web_low
            for bad_shop in ("iskembe", "lokanta", "kebap", "doner", "pastane", "firin", "kasap", "kuafor", "berber", "eczane", "taksi", "bufe")
        ):
            continue
        if dom_clean:
            # Strict domain ownership: never pull contacts from unrelated namesakes (e.g. artronesans / hotmail / adanacevremerkezi)
            if dom_clean not in r_web_low and not any(
                str(e).lower().endswith(("@" + dom_clean, "." + dom_clean)) for e in catalog._loads_list(raw_em)
            ):
                continue
        else:
            if f_prov and r_prov and _fold_tr(r_prov) != f_prov:
                continue
            r_tokens = {w for w in r_fold.split() if len(w) >= 3 and w not in _GENERIC_ORG_WORDS and w not in _PROVINCE_BY_FOLD}
            if not f_org_tokens or not (f_org_tokens & r_tokens):
                continue
            if len(f_org_tokens) >= 2 and len(f_org_tokens & r_tokens) < 2:
                continue
            if is_construction_corp and not any(
                ck in r_fold for ck in ("insaat", "yapi", "taahhut", "muhendislik", "mimarlik", "proje", "holding", "grup", "gayrimenkul", "gyo", "anonim")
            ):
                continue
            if is_public_or_univ and not any(
                ik in r_fold for ik in ("mudurluk", "mudurlugu", "bakanlik", "baskanlik", "belediye", "universite", "hastane", "idare", "valilik", "rekt", "devlet")
            ):
                continue

        if not found_web and r_web:
            found_web = str(r_web)
        for em in catalog._loads_list(raw_em):
            em_low = str(em).lower().strip()
            if not is_usable_commercial_email(em_low) or em_low.endswith(".kep.tr"):
                continue
            em_dom = em_low.split("@", 1)[-1]
            if dom_clean and not (em_dom == dom_clean or em_dom.endswith("." + dom_clean)):
                continue
            if is_public_or_univ and not em_dom.endswith((".gov.tr", ".edu.tr", ".bel.tr", ".org.tr", ".k12.tr", ".pol.tr")):
                continue
            emails.add(em_low)
        for ph in catalog._loads_list(raw_ph):
            np = phone_normalize(str(ph))
            if np and np.startswith("+90") and len(np) == 13:
                phones.add(np)

    return sorted(phones)[:5], prioritize_procurement_emails(emails, dom_clean)[:6], found_web


# ---------------------------------------------------------------------------
# Live Collector 1: ilan.gov.tr Official Public & Foundation Tender API
# ---------------------------------------------------------------------------
_ILAN_HEADERS: Dict[str, str] = {
    "accept": "text/plain",
    "accept-language": "tr-TR,tr;q=0.9",
    "content-type": "application/json-patch+json",
    "origin": "https://www.ilan.gov.tr",
    "referer": "https://www.ilan.gov.tr/ilan/tum-ilanlar",
    "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "x-request-origin": "IGT-UI",
    "x-requested-with": "XMLHttpRequest",
}


def _fetch_ilan_query(query_text: str, max_count: int = 18, timeout_s: float = 12.0) -> List[Dict[str, Any]]:
    ctx = _ssl_no_verify_ctx()
    payload = json.dumps({
        "keys": {"q": [query_text], "ats": [3]},  # ats=[3] => Official İHALE category
        "skipCount": 0,
        "maxResultCount": max_count,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://www.ilan.gov.tr/api/api/services/app/Ad/AdsByFilter",
        data=payload,
        headers=_ILAN_HEADERS,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s, context=ctx) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
            return list((data.get("result") or {}).get("ads") or [])
    except Exception as exc:
        LOGGER.debug("ilan.gov.tr search [%s] warning: %s", query_text, exc)
        return []


def _fetch_ilan_detail(ad_int_id: Any, title_hint: str = "", timeout_s: float = 10.0) -> Dict[str, Any]:
    if not ad_int_id:
        return {}
    ctx = _ssl_no_verify_ctx()
    url = f"https://www.ilan.gov.tr/api/api/services/app/AdDetail/GetAdDetail?id={urllib.parse.quote(str(ad_int_id))}"
    req = urllib.request.Request(url, headers=_ILAN_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s, context=ctx) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
            res = data.get("result") or {}
            if res.get("isMasked"):
                return {}
            c_txt = _clean_html_text(res.get("content") or "")
            if not c_txt:
                return {}
            phones, emails = _extract_contacts_from_text(c_txt)
            hidden_items: List[str] = []
            is_hidden = False
            if _dt_spider is not None:
                hidden_items, is_hidden = _dt_spider.extract_hidden_spec_items(title_hint, c_txt)
            m_qty = re.search(
                r"(?:Niteliği,\s*türü\s*ve\s*miktarı|İşin\s*niteliği|İhalenin\s*konusu|Malın(?:/Hizmetin)?\s*niteliği|Alımın\s*konusu|Miktarı\s*ve\s*türü)\s*[:\-]\s*(.{8,260}?)(?:\s+[234]\.[1234]\.|\s+Ayrıntılı\s+bilgiye|\s+4\s*[-.]|\s+İhale\s+doküman|\s+İşin\s+yapılacağı|\s+Teslim\s+edileceği|$)",
                c_txt,
                flags=re.IGNORECASE,
            )
            qty = m_qty.group(1).strip(" :-.") if m_qty else ""
            if not qty:
                q_frags = _extract_factual_quantities_from_text(title_hint, c_txt[:1400])
                if q_frags:
                    qty = " + ".join(q_frags)
            m_ikn = re.search(r"\b(202[5-8]/\d{4,9})\b", c_txt)
            return {
                "phones": phones,
                "emails": emails,
                "quantity_summary": qty[:220],
                "ikn": m_ikn.group(1) if m_ikn else "",
                "hidden_spec_items": hidden_items,
                "is_hidden_spec": is_hidden,
                "plain_text": c_txt[:1800],
            }
    except Exception as exc:
        LOGGER.debug("ilan.gov.tr detail [%s] warning: %s", ad_int_id, exc)
        return {}


def harvest_ilan_gov_tr_tenders(timeout_s: float = 5.5, max_detail_fetches: int = 96) -> List[Dict[str, Any]]:
    seen_ads: Dict[str, Dict[str, Any]] = {}
    matched_spec_queries: Dict[str, Set[str]] = {}
    today_iso = dt.date.today().isoformat()

    with concurrent.futures.ThreadPoolExecutor(max_workers=22) as pool:
        fut_to_q = {pool.submit(_fetch_ilan_query, q_txt, max_c, min(4.5, timeout_s)): q_txt for q_txt, max_c in _ILAN_GOV_TR_QUERIES}
        for fut in concurrent.futures.as_completed(fut_to_q):
            q_origin = fut_to_q[fut]
            for ad in fut.result():
                if ad.get("isArchived"):
                    continue
                ad_key = str(ad.get("adNo") or ad.get("idInt") or ad.get("id") or "")
                if not ad_key:
                    continue
                if q_origin in _ILAN_SPEC_PRECISION_QUERIES:
                    matched_spec_queries.setdefault(ad_key, set()).add(q_origin)
                if ad_key in seen_ads:
                    continue

                title = _clean_html_text(ad.get("title") or "")
                org = _clean_html_text(ad.get("advertiserName") or "")
                if not title or not org:
                    continue
                f_title = _fold_tr(title)
                if any(noise in f_title for noise in _HARD_NEGATIVE_TENDER_NOISE):
                    continue

                # Upfront lease/2886 & past-deadline rejection BEFORE wasting detail fetches
                filters_pre = {str(x.get("key") or ""): str(x.get("value") or "") for x in (ad.get("adTypeFilters") or []) if isinstance(x, dict)}
                t_date_pre = filters_pre.get("İhale ve Teklif Açma Tarihi") or str(ad.get("publishStartDate") or "")[:16]
                t_iso_pre = _parse_tr_date_to_iso(t_date_pre)
                if t_iso_pre and t_iso_pre < today_iso:
                    continue
                url_pre = str(ad.get("urlStr") or "")
                f_tm_pre = _fold_tr(f"{filters_pre.get('İhale Türü', '')} {filters_pre.get('İhale Usulü', '')} {url_pre}")
                if any(
                    lkw in f_tm_pre
                    for lkw in ("2886", "kiraya verme", "kiraya-verilme", "satis", "irtifak", "kullanim-hakki", "isletme-haklarinin-kiraya")
                ):
                    continue

                is_title_rel = _is_relevant_fitout_or_building_tender(title, org)
                # Keep generic wrapper titles ('Bakım Onarım', 'Muhtelif Mal Alımı', 'Tadilat', 'Demirbaş', 'Kampüs')
                # when ilan.gov.tr full-text search matched a precision interior spec term inside the ad body!
                is_spec_hit_candidate = (q_origin in _ILAN_SPEC_PRECISION_QUERIES) and any(
                    wk in f_title
                    for wk in (
                        "tadilat", "onarim", "bakim", "muhtelif", "demirbas", "donanim", "mal alimi",
                        "malzeme alimi", "tefrisat", "mefrusat", "kampus", "hastane", "universite",
                        "otel", "misafirhane", "sosyal tesis", "hizmet binasi", "idari bina", "yurt",
                        "kutuphane", "fakulte", "okul", "poliklinik", "yenileme", "ikmal",
                    )
                )
                if not (is_title_rel or is_spec_hit_candidate):
                    continue
                seen_ads[ad_key] = ad

    # Prioritize: (0) hidden-spec wrapper candidates matched by interior spec queries, (1) direct interior titles, (2) hospital/school/hotel/campus
    def _detail_priority(ad_obj: Dict[str, Any]) -> Tuple[int, int]:
        ak = str(ad_obj.get("adNo") or ad_obj.get("idInt") or "")
        ft = _fold_tr(ad_obj.get("title") or "")
        spec_q_cnt = len(matched_spec_queries.get(ak) or ())
        has_explicit_title_fit = any(k in ft for k in ("mobilya", "tefrisat", "mefrusat", "banko", "kafeterya", "vestiyer", "ahsap"))
        if spec_q_cnt > 0 and not has_explicit_title_fit:
            return (0, -spec_q_cnt)
        if has_explicit_title_fit:
            return (1, -spec_q_cnt)
        if any(k in ft for k in ("hastane", "universite", "okul", "kolej", "otel", "misafirhane", "idari bina", "tadilat")):
            return (2, -spec_q_cnt)
        return (3, 0)

    ordered_items = sorted(seen_ads.values(), key=_detail_priority)
    detail_targets = ordered_items[:max_detail_fetches]
    details_by_id: Dict[str, Dict[str, Any]] = {}
    if detail_targets:
        with concurrent.futures.ThreadPoolExecutor(max_workers=28) as d_pool:
            fut_map = {
                d_pool.submit(
                    _fetch_ilan_detail,
                    ad.get("idInt") or ad.get("id"),
                    _clean_html_text(ad.get("title") or ""),
                    min(5.0, timeout_s),
                ): str(ad.get("adNo") or ad.get("idInt"))
                for ad in detail_targets
            }
            for fut, key_id in fut_map.items():
                try:
                    details_by_id[key_id] = fut.result()
                except Exception as exc:
                    LOGGER.debug("ilan.gov.tr detail worker warning for %s: %s", key_id, exc)
                    details_by_id[key_id] = {}

    records: List[Dict[str, Any]] = []
    for ad in ordered_items:
        ad_no = str(ad.get("adNo") or ad.get("idInt") or "")
        title = _clean_html_text(ad.get("title") or "")
        org = _clean_html_text(ad.get("advertiserName") or "")
        filters = {str(x.get("key") or ""): str(x.get("value") or "") for x in (ad.get("adTypeFilters") or []) if isinstance(x, dict)}
        det = details_by_id.get(ad_no) or {}
        hidden_items = list(det.get("hidden_spec_items") or [])
        is_hidden_spec = bool(det.get("is_hidden_spec") and hidden_items)

        # Final precision check: if title alone was generic, require either hidden_items or full-text fitout relevance
        if not hidden_items and not _is_relevant_fitout_or_building_tender(title, org, str(det.get("plain_text") or "")):
            continue

        ikn = filters.get("İhale Kayıt No") or det.get("ikn") or ad_no
        t_date_raw = filters.get("İhale ve Teklif Açma Tarihi") or str(ad.get("publishStartDate") or "")[:16]
        t_date_iso = _parse_tr_date_to_iso(t_date_raw)
        if t_date_iso and t_date_iso < today_iso:
            continue
        t_type = filters.get("İhale Türü") or "Resmi İhale"
        t_method = filters.get("İhale Usulü") or "4734 Kamu / Kurum İhalesi"
        url_str = str(ad.get("urlStr") or "")
        f_type_method = _fold_tr(f"{t_type} {t_method} {url_str}")
        if any(
            lease_kw in f_type_method
            for lease_kw in ("2886", "kiraya verme", "kiraya-verilme", "satis", "irtifak", "kullanim-hakki", "isletme-haklarinin-kiraya")
        ):
            continue
        prov = normalize_tr_province(ad.get("addressCityName"), f"{org} {title}")
        dist = _clean_html_text(ad.get("addressCountyName") or "").title()
        full_url = f"https://www.ilan.gov.tr{url_str}" if url_str.startswith("/") else (url_str or "https://www.ilan.gov.tr/ilan/kategori/9/ihale-duyurulari")

        f_m = _fold_tr(f"{t_method} {title} {org}")
        src_badge = "🔍 Gizli Şartname (ilan.gov.tr)" if is_hidden_spec else "Resmi İhale (ilan.gov.tr)"
        if "vakif yuksekogretim" in f_m:
            cat_type = "dogrudan_temin_direkt"
            if not is_hidden_spec:
                src_badge = "🏢 Vakıf Üniv. Resmi İlan (ilan.gov.tr)"
        elif "istisna" in f_m or "kapsam disi" in f_m:
            cat_type = "dogrudan_temin_direkt"
            if not is_hidden_spec:
                src_badge = "🏢 İstisna / Yarı-Kamu İlanı (ilan.gov.tr)"
        elif any(k in f_m for k in ("dogrudan temin", "22/d", "teklif isteme")):
            cat_type = "dogrudan_temin_direkt"
        else:
            cat_type = classify_tender_category(title, org, source_key="ilan_gov_tr")

        base_qty = det.get("quantity_summary") or f"{t_type} · {ad_no}"
        if is_hidden_spec and hidden_items:
            qty_out = f"🔍 Gizli Şartname: {', '.join(hidden_items)} · {base_qty}"[:250]
        else:
            qty_out = base_qty

        records.append({
            "source_key": "ilan_gov_tr",
            "source_badge": src_badge,
            "unique_ref": ikn or ad_no or full_url,
            "category_type": cat_type,
            "signal_nature": "dated_live" if t_date_iso else "direct_desk",
            "hidden_spec_items": hidden_items,
            "is_hidden_spec": is_hidden_spec,
            "ikn": ikn,
            "title": title,
            "organization": org,
            "contractor_name": "",
            "province": prov,
            "district": dist,
            "tender_type": t_type,
            "tender_method": t_method,
            "tender_date_raw": t_date_raw,
            "tender_date_iso": t_date_iso,
            "status_hint": "",
            "quantity_summary": qty_out,
            "phones": det.get("phones") or [],
            "emails": det.get("emails") or [],
            "official_url": full_url,
            "website": "",
        })
    return records


# ---------------------------------------------------------------------------
# Live Collector 2: toki.gov.tr Official Tender Schedule & Evaluation Projects
# ---------------------------------------------------------------------------
def _fetch_toki_page(path: str, timeout_s: float = 12.0) -> str:
    ctx = _ssl_no_verify_ctx()
    req = urllib.request.Request(
        f"https://www.toki.gov.tr{path}",
        headers={
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/140.0.0.0 Safari/537.36",
            "accept-language": "tr-TR,tr;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s, context=ctx) as resp:
            return resp.read().decode("utf-8", "ignore")
    except Exception as exc:
        LOGGER.debug("toki.gov.tr [%s] warning: %s", path, exc)
        return ""


def _fetch_toki_detail_ikn(detail_path: str, timeout_s: float = 9.0) -> Tuple[str, List[str]]:
    html_raw = _fetch_toki_page(detail_path, timeout_s=timeout_s)
    if not html_raw:
        return "", []
    txt = _clean_html_text(html_raw)
    m_ikn = re.search(r"\b(202[5-8]/\d{4,9})\b", txt)
    phones, _ = _extract_contacts_from_text(txt)
    return (m_ikn.group(1) if m_ikn else ""), phones


def harvest_toki_tenders(timeout_s: float = 12.0) -> List[Dict[str, Any]]:
    # Strictly harvest ONLY active/upcoming non-expired TOKİ tenders (>= today)
    pages = [
        ("/ihale-tarihleri", "active_open", "TOKİ Güncel İhale Takvimi"),
    ]
    parsed_rows: List[Dict[str, Any]] = []
    detail_paths: List[str] = []
    today_iso = dt.date.today().isoformat()

    for path, status_hint, badge in pages:
        raw_html = _fetch_toki_page(path, timeout_s=timeout_s)
        if not raw_html:
            continue
        for tr_html in re.findall(r"<tr[^>]*>([\s\S]*?)</tr>", raw_html, flags=re.IGNORECASE):
            tds = re.findall(r"<td[^>]*>([\s\S]*?)</td>", tr_html, flags=re.IGNORECASE)
            if len(tds) < 4:
                continue
            seq_txt = _clean_html_text(tds[0])
            if not seq_txt.isdigit():
                continue
            proj_title = _clean_html_text(tds[1])
            konut_cnt = _clean_html_text(tds[2])
            date_raw = _clean_html_text(tds[3])
            t_iso = _parse_tr_date_to_iso(date_raw)
            if t_iso and t_iso < today_iso:
                continue
            f_proj = _fold_tr(proj_title)
            if not proj_title:
                continue
            # Exclude pure earthwork/infrastructure-only tenders with no building/social facility
            if any(k in f_proj for k in ("genel altyapi", "atiksu", "icmesuyu", "dere islahi")) and not any(
                b in f_proj for b in ("konut", "dukkan", "ticaret", "okul", "cami", "bina", "sosyal tesis", "hastane", "millet bahcesi")
            ):
                continue

            m_href = re.search(r"href=[\"'](/ihale-tarihleri/\d+)[\"']", tr_html, flags=re.IGNORECASE)
            det_href = m_href.group(1) if m_href else ""
            if det_href and len(detail_paths) < 12 and det_href not in detail_paths:
                detail_paths.append(det_href)

            prov = normalize_tr_province("", proj_title)
            m_ilce = re.search(r"İli[,\s]+([A-Za-zÇĞİÖŞÜçğıöşü]+)\s+İlçesi", proj_title)
            dist = m_ilce.group(1).strip() if m_ilce else ""
            qty_str = f"{konut_cnt} Adet Konut + Sosyal/Ticari Üstyapı" if konut_cnt.isdigit() else "TOKİ Üstyapı & Ticari/Sosyal Donatı Projesi"

            parsed_rows.append({
                "source_key": "toki_gov_tr",
                "source_badge": badge,
                "unique_ref": det_href or proj_title[:120],
                "category_type": "toki_konut_sosyal",
                "ikn": det_href.replace("/ihale-tarihleri/", "TOKİ-") if det_href else "",
                "title": proj_title,
                "organization": "T.C. Çevre, Şehircilik ve İklim Değişikliği Bakanlığı — TOKİ Başkanlığı",
                "contractor_name": "",
                "province": prov or "Ankara",
                "district": dist,
                "tender_type": "Yapım & Üstyapı İhalesi",
                "tender_method": "4734 Açık İhale (TOKİ)",
                "tender_date_raw": date_raw,
                "tender_date_iso": _parse_tr_date_to_iso(date_raw),
                "status_hint": status_hint if status_hint == "evaluation_subcontract" else "",
                "quantity_summary": qty_str,
                "phones": ["+903125652000"],
                "emails": [],
                "official_url": f"https://www.toki.gov.tr{det_href}" if det_href else f"https://www.toki.gov.tr{path}",
                "website": "https://www.toki.gov.tr",
                "_det_href": det_href,
            })
            if len([r for r in parsed_rows if r["source_badge"] == badge]) >= 60:
                break

    if detail_paths:
        ikn_map: Dict[str, Tuple[str, List[str]]] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            fmap = {pool.submit(_fetch_toki_detail_ikn, dp, 8.0): dp for dp in detail_paths}
            for fut, dp in fmap.items():
                try:
                    ikn_map[dp] = fut.result()
                except Exception as exc:
                    LOGGER.debug("TOKİ detail IKN fetch warning for %s: %s", dp, exc)
        for r in parsed_rows:
            dp = r.pop("_det_href", "")
            if dp and dp in ikn_map:
                real_ikn, phs = ikn_map[dp]
                if real_ikn:
                    r["ikn"] = real_ikn
                    r["unique_ref"] = real_ikn
                if phs:
                    r["phones"] = phs
    else:
        for r in parsed_rows:
            r.pop("_det_href", None)

    return parsed_rows


# ---------------------------------------------------------------------------
# Live Collector 3: Tier-1 Turkish Main Contractors & Private School Chains
# ---------------------------------------------------------------------------
def _micro_crawl_corporate_contacts(portal_url: str, website: str, timeout_s: float = 4.5) -> Tuple[List[str], List[str]]:
    """Fetches a verified contractor/school contact + procurement subpages to extract Satın Alma & reachable corporate emails + +90 phones."""
    ctx = _ssl_no_verify_ctx()
    base_target = portal_url or website
    if not base_target:
        return [], []
    dom = urllib.parse.urlsplit(website or portal_url).netloc.lower().replace("www.", "").split(":")[0]
    hdrs = {
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/140.0.0.0 Safari/537.36",
        "accept-language": "tr-TR,tr;q=0.9",
    }

    def _fetch_one(u: str, to_s: float) -> str:
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=hdrs), timeout=to_s, context=ctx) as resp:
                return resp.read(240_000).decode("utf-8", "ignore")
        except Exception:
            return ""

    raw = _fetch_one(base_target, timeout_s)
    if not raw and website and website != base_target:
        raw = _fetch_one(website, timeout_s)
    if not raw:
        return [], []

    html_blobs = [raw]
    # Discover internal Satın Alma / Tedarik / İhale / İletişim subpages so satinalma@ AND fallback emails are both captured
    sub_candidates: List[Tuple[int, str]] = []
    seen_subs: Set[str] = {base_target.rstrip("/")}
    for m_a in re.finditer(r'href=["\']([^"\'#]+)["\'][^>]*>([\s\S]{0,120}?)</a>', raw, flags=re.IGNORECASE):
        href_raw, lbl_raw = m_a.group(1).strip(), _clean_html_text(m_a.group(2))
        if href_raw.lower().startswith(("mailto:", "tel:", "javascript:")):
            continue
        full_u = urllib.parse.urljoin(base_target, html_mod.unescape(href_raw))
        u_host = urllib.parse.urlsplit(full_u).netloc.lower().replace("www.", "").split(":")[0]
        if not u_host or (dom and u_host != dom and not u_host.endswith("." + dom)):
            continue
        norm_u = full_u.split("#")[0].rstrip("/")
        if norm_u in seen_subs:
            continue
        hay_f = _fold_tr(f"{urllib.parse.urlsplit(full_u).path} {lbl_raw}")
        if any(k in hay_f for k in ("satinalma", "satin alma", "satin-alma", "tedarik", "ihale", "purchasing", "procurement")):
            seen_subs.add(norm_u)
            sub_candidates.append((0, full_u))
        elif any(k in hay_f for k in ("iletisim", "contact", "bize ulas", "kurumsal")):
            seen_subs.add(norm_u)
            sub_candidates.append((1, full_u))

    sub_candidates.sort(key=lambda x: x[0])
    if dom and not any(x[0] == 0 for x in sub_candidates):
        base_root = f"https://www.{dom}" if not (website or "").startswith("http") else website.rstrip("/")
        for direct_slug in ("/satinalma", "/tedarikci", "/iletisim"):
            cand_u = f"{base_root}{direct_slug}"
            if cand_u.rstrip("/") not in seen_subs:
                seen_subs.add(cand_u.rstrip("/"))
                sub_candidates.append((0 if "iletisim" not in direct_slug else 1, cand_u))
        sub_candidates.sort(key=lambda x: x[0])

    for _, sub_u in sub_candidates[:2]:
        sub_raw = _fetch_one(sub_u, min(2.4, timeout_s))
        if sub_raw:
            html_blobs.append(sub_raw)

    combined_raw = "\n".join(html_blobs)
    mailtos = " ".join(re.findall(r"mailto:([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,12})", combined_raw, flags=re.IGNORECASE))
    cf_decoded = " ".join(
        dec for hx in re.findall(r'data-cfemail=["\']([0-9a-fA-F]{6,})["\']', combined_raw)
        if (dec := decode_cfemail(hx))
    )
    txt = _clean_html_text(combined_raw) + " " + mailtos + " " + cf_decoded
    phs, ems = _extract_contacts_from_text(txt)

    # Local SearXNG OSINT pass for published @<domain> procurement & corporate mailboxes (e.g. PDFs / supplier notices / KVKK)
    if dom and not any(is_procurement_email(e) for e in ems):
        try:
            sx_q = urllib.parse.urlencode({
                "q": f'"@{dom}" (satinalma OR tedarik OR purchasing OR procurement OR ihale OR teklif OR info OR iletisim)',
                "format": "json",
                "language": "tr-TR",
            })
            sx_req = urllib.request.Request(
                f"http://127.0.0.1:8088/search?{sx_q}",
                headers={"accept": "application/json", "user-agent": "HaritalarTier0/12.9"},
            )
            with urllib.request.urlopen(sx_req, timeout=2.2) as sx_resp:
                sx_data = json.loads(sx_resp.read().decode("utf-8", "ignore"))
                sx_txt = " ".join(
                    f"{r.get('title', '')} {r.get('content', '')}"
                    for r in (sx_data.get("results") or [])[:10]
                    if isinstance(r, dict)
                )
                sx_phs, sx_ems = _extract_contacts_from_text(sx_txt)
                for se in sx_ems:
                    e_dom = se.split("@", 1)[-1]
                    if e_dom == dom or e_dom.endswith("." + dom):
                        ems.append(se)
                if not phs and sx_phs:
                    phs.extend(sx_phs)
        except Exception as exc:
            LOGGER.debug("Corporate SearXNG procurement mailbox lookup skipped for %s: %s", dom, exc)

    phs_tr = [p for p in phs if p.startswith("+90") and len(p) == 13]
    if dom:
        same_dom_ems = [e for e in ems if e.split("@", 1)[-1] == dom or e.split("@", 1)[-1].endswith("." + dom)]
        other_ems = [e for e in ems if e not in same_dom_ems]
        ems = prioritize_procurement_emails([*same_dom_ems, *other_ems], dom)
    else:
        ems = prioritize_procurement_emails(ems)
    return phs_tr[:4], ems[:6]


def harvest_verified_contractors_and_schools(
    conn: sqlite3.Connection,
    *,
    allow_live_crawl: bool = False,
) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    crawl_indices: List[int] = []
    for item in VERIFIED_TR_MAIN_CONTRACTORS_AND_CHAINS:
        phs, ems, web = _enrich_contacts_from_1_73m(
            conn,
            org_name=item["lookup"],
            province=item["city"],
            website_hint=item["website"],
        )
        cat_type = item["category_type"]
        is_school = cat_type == "okul_universite"
        rec = {
            "source_key": "tr_tier1_contractor",
            "source_badge": "Özel Okul/Kolej Satın Alma" if is_school else "Ana Müteahhit Taşeron Havuzu",
            "unique_ref": item["website"],
            "category_type": cat_type,
            "ikn": "KAMPÜS-2026" if is_school else "TAŞERON-2026",
            "title": item["scope"],
            "organization": item["name"],
            "contractor_name": "" if is_school else item["lookup"],
            "province": item["city"],
            "district": "",
            "tender_type": "Özel Kampüs Tefrişat & Banko Alımı" if is_school else "Alt Yüklenici / Tedarikçi Alımı",
            "tender_method": "Kurumsal Teklif İsteme (RFQ) / Tedarikçi Ön Yeterlilik",
            "tender_date_raw": "2026 Aktif Satın Alma Dönemi",
            "tender_date_iso": "",
            "status_hint": "active_open" if is_school else "continuous_subcontract",
            "quantity_summary": item["scope"],
            "phones": phs,
            "emails": ems,
            "official_url": item["portal_url"],
            "website": web or item["website"],
            "_enriched_1_73m": bool(phs or ems),
        }
        if allow_live_crawl and (not phs or not ems):
            crawl_indices.append(len(records))
        records.append(rec)

    if allow_live_crawl and crawl_indices:
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
            fmap = {
                pool.submit(
                    _micro_crawl_corporate_contacts,
                    str(records[idx]["official_url"]),
                    str(records[idx]["website"]),
                    4.5,
                ): idx
                for idx in crawl_indices
            }
            for fut, idx in fmap.items():
                try:
                    c_phs, c_ems = fut.result()
                except Exception:
                    c_phs, c_ems = [], []
                if c_phs or c_ems:
                    merged_ph = sorted(set(records[idx]["phones"]) | set(c_phs))[:4]
                    merged_em = prioritize_procurement_emails(set(records[idx]["emails"]) | set(c_ems), str(records[idx]["website"]))[:6]
                    records[idx]["phones"] = merged_ph
                    records[idx]["emails"] = merged_em
                    records[idx]["_enriched_1_73m"] = True

    # Also pull top verified Turkish construction general contractors from 1.73M SQLite with both Phone & Email
    has_fts = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='places_fts'"
    ).fetchone()
    if has_fts:
        seen_domains = {urllib.parse.urlsplit(x["website"]).netloc.replace("www.", "").lower() for x in VERIFIED_TR_MAIN_CONTRACTORS_AND_CHAINS}
        try:
            db_rows = conn.execute(
                """
                WITH hits AS (
                    SELECT rowid FROM places_fts
                    WHERE places_fts MATCH '"insaat" AND "taahhut"'
                    LIMIT 220
                )
                SELECT p.name, p.category, p.website, m.province, m.district, m.emails, m.phones
                FROM hits h
                JOIN places p ON p.rowid = h.rowid
                JOIN place_meta m ON m.place_id = p.id
                WHERE p.website != ''
                  AND m.emails != '[]'
                  AND m.phones != '[]'
                ORDER BY p.confidence DESC
                LIMIT 45
                """
            ).fetchall()
        except sqlite3.Error:
            db_rows = []

        added_db = 0
        for r_name, r_cat, r_web, r_prov, r_dist, raw_em, raw_ph in db_rows:
            f_nm = _fold_tr(r_name)
            if any(skip in f_nm for skip in ("emlak", "gayrimenkul danisman", "nalbur", "hirdavat", "boya", "tesisat", "elektrikci")):
                continue
            dom = urllib.parse.urlsplit(str(r_web)).netloc.replace("www.", "").lower()
            if not dom or dom in seen_domains:
                continue
            ems = prioritize_procurement_emails(
                [
                    str(e).lower()
                    for e in catalog._loads_list(raw_em)
                    if is_usable_commercial_email(e) and not str(e).lower().endswith(".kep.tr")
                ],
                dom,
            )
            phs = [p for p in (phone_normalize(str(x)) for x in catalog._loads_list(raw_ph)) if p]
            if not ems or not phs:
                continue
            seen_domains.add(dom)
            prov_norm = normalize_tr_province(r_prov, str(r_name)) or "İstanbul"
            dist_s = str(r_dist or "").strip()
            loc_lbl = f"{dist_s}, {prov_norm}" if dist_s else prov_norm
            nace_code, nace_title = catalog.resolve_nace(str(r_cat or ""), str(r_name or ""))
            records.append({
                "source_key": "catalog_1_73m_contractor",
                "source_badge": "1.73M Doğrulanmış Müteahhit",
                "unique_ref": f"db_contractor_{dom}",
                "category_type": "taseron_muteahhit",
                "ikn": "ŞANTİYE-2026",
                "title": f"{r_name} ({loc_lbl}) — {nace_title} Alt Yüklenici & Teknik Ofis Satın Alma",
                "organization": str(r_name),
                "contractor_name": str(r_name),
                "province": prov_norm,
                "district": dist_s,
                "tender_type": "Müteahhit Teknik Ofis & Satın Alma",
                "tender_method": "Doğrudan Teknik Ofis Teklif / Tedarikçi Kaydı",
                "tender_date_raw": "Aktif Şantiye Tedarik",
                "tender_date_iso": "",
                "status_hint": "continuous_subcontract",
                "quantity_summary": f"Faaliyet: {nace_title} (NACE {nace_code}) · Bölge: {loc_lbl} · Resmi Web: {dom}",
                "phones": phs[:4],
                "emails": ems[:6],
                "official_url": str(r_web),
                "website": str(r_web),
            })
            added_db += 1
            if added_db >= 18:
                break

    return records


# ---------------------------------------------------------------------------
# Live Collector 4: SearXNG Turkish Institutional RFQ & Investment OSINT
# ---------------------------------------------------------------------------
def _is_trusted_turkish_signal_url(url: str, title: str, content: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(url)
        host = parsed.netloc.lower().split(":")[0]
    except Exception:
        return False
    if not host:
        return False
    if host.startswith("www."):
        host = host[4:]
    if any(host == jd or host.endswith("." + jd) for jd in _FOREIGN_OR_JUNK_DOMAINS):
        return False
    # Exclude ilan/toki duplicates already harvested via official structured APIs & archival years
    if host.endswith("ilan.gov.tr") or host.endswith("toki.gov.tr"):
        return False
    url_low = url.lower()
    if re.search(r"/20(?:1\d|2[0-4])/", url_low):
        return False
    if any(skip in url_low for skip in ("stratejik-plan", "etik-ilke", "isci-sagligi", "surdurulebilirlik", "kvkk", "gizlilik", "/firmalar")):
        return False

    is_tr_tld = host.endswith((".gov.tr", ".edu.tr", ".bel.tr", ".org.tr", ".com.tr", ".k12.tr", ".net.tr"))
    combined = f"{title} {content}"
    f_comb = _fold_tr(combined)
    if re.fullmatch(r"e[-\s]?ihale(?:\s*[-|]\s*.+)?", _fold_tr(title)):
        return False

    # Require explicit active procurement/subcontract intent in URL or Title
    f_title_url = _fold_tr(f"{title} {url_low}")
    if not any(k in f_title_url for k in ("ihale", "teklif", "satinalma", "satin-alma", "satin alma", "tedarikci", "taseron", "yuklenici", "dogrudan temin", "sartname")):
        return False

    # Block legal essays, academic theses, dictionary/blog fluff
    if any(bad in f_comb for bad in (
        "eser sozlesmesi", "yargitay", "hukuk burosu", "avukat", "makale", "nedir",
        "tez ", "ansiklopedi", "casino", "bahis", "bet ", "porn",
    )):
        return False

    tr_words_hits = sum(
        1 for w in ("ihale", "satinalma", "satin alma", "teklif", "mobilya", "tefrisat", "insaat", "yatirim", "kampus", "taseron", "yuklenici")
        if w in f_comb
    )
    if is_tr_tld and tr_words_hits >= 1:
        return True

    # Allow .com / .org only if unmistakable Turkish characters + multiple Turkish procurement terms exist
    has_tr_chars = any(ch in combined for ch in "ğĞşŞıİçÇöÖüÜ")
    if host.endswith((".com", ".org", ".net")) and has_tr_chars and tr_words_hits >= 2:
        return True
    return False


def harvest_live_searxng_signals(
    searxng_url: str = "http://127.0.0.1:8088/search",
    timeout_s: float = 7.0,
) -> List[Dict[str, Any]]:
    seen_urls: Set[str] = set()
    out: List[Dict[str, Any]] = []

    def _run_one(q_str: str, cat_hint: str) -> List[Dict[str, Any]]:
        params = urllib.parse.urlencode({
            "q": q_str,
            "format": "json",
            "language": "tr-TR",
        })
        req = urllib.request.Request(
            f"{searxng_url}?{params}",
            headers={"accept": "application/json", "user-agent": "HaritalarTier0/12.5"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                payload = json.loads(resp.read().decode("utf-8", "ignore"))
                return [(r, cat_hint) for r in (payload.get("results") or [])[:12]]  # type: ignore[misc]
        except Exception:
            return []

    raw_pairs: List[Tuple[Dict[str, Any], str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(_run_one, q_s, c_h) for q_s, c_h in _SEARXNG_LIVE_QUERIES]
        for fut in concurrent.futures.as_completed(futs):
            raw_pairs.extend(fut.result())

    for res_item, cat_hint in raw_pairs:
        url = str(res_item.get("url") or "").strip()
        if not url or url in seen_urls:
            continue
        title = _clean_html_text(res_item.get("title") or "")
        snippet = _clean_html_text(res_item.get("content") or "")
        if not _is_trusted_turkish_signal_url(url, title, snippet):
            continue
        if not _is_relevant_fitout_or_building_tender(title, "", snippet) and cat_hint != "ozel_yatirim_kongre":
            continue
        seen_urls.add(url)
        host = urllib.parse.urlsplit(url).netloc.replace("www.", "")
        org_guess = title.split("|")[-1].split(" - ")[-1].strip() if ("|" in title or " - " in title) else host
        if len(org_guess) < 4 or len(org_guess) > 95:
            org_guess = host
        phs, ems = _extract_contacts_from_text(snippet)
        prov = normalize_tr_province("", f"{title} {snippet}")
        cat_final = classify_tender_category(title, org_guess, source_key="searxng_live_tr", hint=cat_hint)
        sx_hidden_items: List[str] = []
        sx_is_hidden = False
        if _dt_spider is not None:
            sx_hidden_items, sx_is_hidden = _dt_spider.extract_hidden_spec_items(title, snippet)
        sx_date_iso = _parse_tr_date_to_iso(f"{title} {snippet}")
        if sx_date_iso and sx_date_iso < dt.date.today().isoformat():
            continue

        out.append({
            "source_key": "searxng_live_tr",
            "source_badge": "🔍 Gizli Şartname (Web)" if sx_is_hidden and sx_hidden_items else "Canlı Kurumsal Duyuru / Web",
            "unique_ref": url,
            "category_type": cat_final,
            "hidden_spec_items": sx_hidden_items,
            "is_hidden_spec": bool(sx_is_hidden and sx_hidden_items),
            "ikn": "",
            "title": title[:200],
            "organization": org_guess[:120],
            "contractor_name": "",
            "province": prov,
            "district": "",
            "tender_type": "Kurumsal İhale / Yatırım Duyurusu",
            "tender_method": "Açık Kurumsal İlan / Teklif İsteme",
            "tender_date_raw": sx_date_iso or "2026 Güncel Duyuru",
            "tender_date_iso": sx_date_iso,
            "status_hint": "",
            "quantity_summary": (
                f"🔍 Gizli Şartname: {', '.join(sx_hidden_items)} · {snippet[:150]}"
                if sx_is_hidden and sx_hidden_items
                else (snippet[:210] if snippet else title)
            ),
            "phones": phs,
            "emails": ems,
            "official_url": url,
            "website": f"https://{host}",
        })
    return out


# ---------------------------------------------------------------------------
# Full Live Orchestrator: Scan -> Cross-Enrich -> Calculate PPE -> Upsert
# ---------------------------------------------------------------------------
def scan_and_persist_live_tenders(
    db_path: pathlib.Path | str,
    *,
    include_network: bool = True,
    timeout_s: float = 14.0,
) -> Dict[str, Any]:
    """Runs all native tender, TOKİ, school/hospital, and main-contractor collectors
    in parallel, cross-enriches contacts against the 1.73M SQLite catalog, calculates
    7-Dimension Money-OS PPE scores & unit estimates, and persists to SQLite.
    """
    t0 = time.perf_counter()
    p_db = pathlib.Path(db_path)
    p_db.parent.mkdir(parents=True, exist_ok=True)
    db_key = f"{p_db.resolve()}|net={int(include_network)}"

    with _LIVE_SCAN_LOCK:
        prev = _LAST_LIVE_SCAN_RESULT.get(db_key)
        if include_network and prev and (time.time() - prev[0]) < 20.0:
            return dict(prev[1])
        res_out = _scan_and_persist_live_tenders_locked(p_db, include_network=include_network, timeout_s=timeout_s, t0=t0)
        if include_network:
            _LAST_LIVE_SCAN_RESULT[db_key] = (time.time(), res_out)
        return dict(res_out)


def _scan_and_persist_live_tenders_locked(
    p_db: pathlib.Path,
    *,
    include_network: bool,
    timeout_s: float,
    t0: float,
) -> Dict[str, Any]:

    raw_items: List[Dict[str, Any]] = []
    source_counts: Dict[str, int] = {
        "ilan_gov_tr": 0,
        "toki_gov_tr": 0,
        "tr_tier1_contractor": 0,
        "searxng_live_tr": 0,
        "direct_procurement_spider": 0,
    }

    pre_fetched_dt: Optional[Tuple[List[Dict[str, Any]], Dict[str, Tuple[List[str], List[str]]]]] = None
    contractor_web_contacts: Dict[str, Tuple[List[str], List[str]]] = {}

    # Stage 1: Pure Parallel Network I/O (ZERO SQLite lock held during network fetches!)
    if include_network:
        def _crawl_contractor_portals() -> Dict[str, Tuple[List[str], List[str]]]:
            out_c: Dict[str, Tuple[List[str], List[str]]] = {}

            def _one_c(it: Dict[str, str]) -> Tuple[str, List[str], List[str]]:
                c_phs, c_ems = _micro_crawl_corporate_contacts(it["portal_url"], it["website"], 3.0)
                return it["website"], c_phs, c_ems

            c_pool = concurrent.futures.ThreadPoolExecutor(max_workers=24)
            try:
                f_map = {c_pool.submit(_one_c, it): it["website"] for it in VERIFIED_TR_MAIN_CONTRACTORS_AND_CHAINS}
                concurrent.futures.wait(f_map.keys(), timeout=22.0)
                for c_fut, w_k in f_map.items():
                    if c_fut.done():
                        try:
                            _, phs_c, ems_c = c_fut.result(timeout=0.05)
                            if phs_c or ems_c:
                                out_c[w_k] = (phs_c, ems_c)
                        except Exception as c_exc:
                            LOGGER.debug("Contractor portal item warning: %s", c_exc)
            finally:
                c_pool.shutdown(wait=False, cancel_futures=True)
            return out_c

        pool = concurrent.futures.ThreadPoolExecutor(max_workers=5)
        try:
            f_ilan = pool.submit(harvest_ilan_gov_tr_tenders, min(5.0, timeout_s), 96)
            f_toki = pool.submit(harvest_toki_tenders, min(8.5, timeout_s))
            f_sx = pool.submit(harvest_live_searxng_signals, "http://127.0.0.1:8088/search", min(4.5, timeout_s))
            f_dt = (
                pool.submit(_dt_spider.crawl_network_direct_procurement, searxng_url="http://127.0.0.1:8088/search", timeout_s=min(5.0, timeout_s))
                if _dt_spider is not None
                else None
            )
            f_cport = pool.submit(_crawl_contractor_portals)

            wait_set = [f for f in (f_ilan, f_toki, f_sx, f_dt, f_cport) if f is not None]
            concurrent.futures.wait(wait_set, timeout=44.0)

            for key_name, fut in (("ilan_gov_tr", f_ilan), ("toki_gov_tr", f_toki), ("searxng_live_tr", f_sx)):
                res_list: List[Dict[str, Any]] = []
                if fut.done():
                    try:
                        res_list = fut.result(timeout=0.05)
                    except Exception as exc:
                        LOGGER.warning("Collector %s warning: %s", key_name, exc)
                source_counts[key_name] = len(res_list)
                raw_items.extend(res_list)

            if f_dt is not None and f_dt.done():
                try:
                    pre_fetched_dt = f_dt.result(timeout=0.05)
                except Exception as exc:
                    LOGGER.warning("Direct procurement network stage warning: %s", exc)
                    pre_fetched_dt = ([], {})
            if f_cport.done():
                try:
                    contractor_web_contacts = f_cport.result(timeout=0.05)
                except Exception as exc:
                    LOGGER.warning("Contractor portal micro-crawl warning: %s", exc)
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today_obj = dt.date.today()
    today_iso = today_obj.isoformat()
    upserted = 0
    skipped_expired = 0
    enriched_contacts = 0

    # Stage 2: Fast Sub-200ms Local SQLite Read/Write (Zero HTTP calls while DB connection is open!)
    with sqlite3.connect(str(p_db), timeout=30.0) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        ensure_tender_schema(conn)

        contractor_items = harvest_verified_contractors_and_schools(conn, allow_live_crawl=False)
        for c_rec in contractor_items:
            cw = str(c_rec.get("website") or "")
            if cw in contractor_web_contacts:
                cp_phs, cp_ems = contractor_web_contacts[cw]
                if cp_phs:
                    c_rec["phones"] = sorted(set(c_rec.get("phones") or []) | set(cp_phs))[:4]
                if cp_ems:
                    c_rec["emails"] = prioritize_procurement_emails(set(c_rec.get("emails") or []) | set(cp_ems), cw)[:6]
                c_rec["_enriched_1_73m"] = True
        source_counts["tr_tier1_contractor"] = len(contractor_items)
        raw_items.extend(contractor_items)

        if _dt_spider is not None:
            dt_items = _dt_spider.run_full_direct_procurement_spider(
                conn,
                include_network=False,
                pre_fetched_network=pre_fetched_dt,
            )
            source_counts["direct_procurement_spider"] = len(dt_items)
            raw_items.extend(dt_items)

        # Auto-evict all expired / past-date, concluded evaluation, lease/rental ('kiraya'), or non-procurement waste noise
        conn.execute(
            "DELETE FROM commercial_tenders_signals WHERE (tender_date_iso != '' AND tender_date_iso < ?) "
            "OR status_code = 'evaluation_subcontract' "
            "OR lower(title) LIKE '%kiraya%' OR lower(title) LIKE '%işletme hakkı%' OR lower(title) LIKE '%kiralama%' "
            "OR lower(title) LIKE '%moloz%' OR lower(title) LIKE '%katı atık%' OR lower(title) LIKE '%ameliyat masası%' "
            "OR lower(title) LIKE '%temizlik malzeme%' OR lower(title) LIKE '%travers%' OR lower(title) LIKE 'e-ihale -%'",
            (today_iso,),
        )

        # Also purge legacy Turkish-uppercase noise rows (e.g. 'E-İhale - ...') using Python _fold_tr
        stale_ids: List[str] = []
        for s_id, s_title in conn.execute("SELECT signal_id, title FROM commercial_tenders_signals").fetchall():
            ft_s = _fold_tr(s_title)
            if re.fullmatch(r"e[-\s]?ihale(?:\s*[-|]\s*.+)?", ft_s) or any(noise in ft_s for noise in _HARD_NEGATIVE_TENDER_NOISE):
                stale_ids.append(str(s_id))
        if stale_ids:
            conn.executemany("DELETE FROM commercial_tenders_signals WHERE signal_id = ?", [(x,) for x in stale_ids])

        existing_first_seen: Dict[str, str] = {
            str(r_id): str(r_fs or "")
            for r_id, r_fs in conn.execute("SELECT signal_id, first_seen_at FROM commercial_tenders_signals").fetchall()
        }

        # Update SHA-256 Content-Diff Board Snapshots for ALL reachable open institutional boards
        board_groups: Dict[str, List[Dict[str, Any]]] = {}
        for it_b in raw_items:
            b_u = str(it_b.get("_board_url") or "").strip()
            if b_u:
                board_groups.setdefault(b_u, []).append(it_b)
        board_diffs_changed = 0
        if _dt_spider is not None:
            live_snaps = _dt_spider.get_last_board_snapshots() if hasattr(_dt_spider, "get_last_board_snapshots") else {}
            for b_u, b_items in board_groups.items():
                if b_u not in live_snaps:
                    live_snaps[b_u] = (_dt_spider.compute_board_content_sha256(b_items, len(b_items)), len(b_items))
            if live_snaps:
                prev_snaps = {
                    str(bu): str(sha)
                    for bu, sha in conn.execute("SELECT board_url, content_sha256 FROM tender_board_snapshots").fetchall()
                }
                for b_u, (new_sha, item_cnt) in live_snaps.items():
                    if prev_snaps.get(b_u) != new_sha:
                        board_diffs_changed += 1
                    conn.execute(
                        """
                        INSERT INTO tender_board_snapshots(board_url, content_sha256, items_found, checked_at)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(board_url) DO UPDATE SET
                            content_sha256 = excluded.content_sha256,
                            items_found = excluded.items_found,
                            checked_at = excluded.checked_at
                        """,
                        (b_u, new_sha, int(item_cnt), now_iso),
                    )

        newly_discovered = 0
        dated_live_indexed = 0
        hidden_spec_indexed = 0
        awarded_winner_indexed = 0

        seen_sig_ids: Set[str] = set()
        for item in raw_items:
            is_awarded_mob = str(item.get("status_hint") or "") == "awarded_subcontract"
            if is_awarded_mob:
                # Newly won contracts / mobilizing sites (<= 115 days) carry their contract/opening date in tender_date_raw
                # as mobilization context; they are ACTIVE subcontract buyers, NOT expired tender notices!
                it_date_iso = ""
                item["tender_date_iso"] = ""
            else:
                it_date_iso = str(item.get("tender_date_iso") or "") or _parse_tr_date_to_iso(item.get("tender_date_raw"))
                item["tender_date_iso"] = it_date_iso
                # Hard Zero-Expired Gate across ALL open tender/RFQ collectors
                if it_date_iso and it_date_iso < today_iso:
                    skipped_expired += 1
                    continue
                if _dt_spider is not None and _dt_spider.is_expired_or_concluded(
                    tender_date_iso=it_date_iso,
                    tender_date_raw=str(item.get("tender_date_raw") or ""),
                    title=str(item.get("title") or ""),
                    body_text=str(item.get("quantity_summary") or ""),
                    url=str(item.get("official_url") or ""),
                    today=today_obj,
                ):
                    skipped_expired += 1
                    continue
            sig_id = _make_signal_id(
                str(item.get("source_key") or "live"),
                str(item.get("unique_ref") or item.get("title") or ""),
                str(item.get("organization") or ""),
            )
            if sig_id in seen_sig_ids:
                continue
            seen_sig_ids.add(sig_id)

            phs_set = {p for p in (phone_normalize(str(x)) for x in (item.get("phones") or [])) if p}
            ems_set = {
                str(e).lower()
                for e in (item.get("emails") or [])
                if is_usable_commercial_email(e) and not str(e).lower().endswith(".kep.tr")
            }
            web_url = str(item.get("website") or "")
            contractor_nm = str(item.get("contractor_name") or "").strip()

            if item.get("_enriched_1_73m"):
                enriched_contacts += 1
            elif not phs_set or not ems_set:
                lookup_target = contractor_nm or str(item.get("organization") or "")
                lookup_prov = "" if contractor_nm else str(item.get("province") or "")
                if contractor_nm and not web_url:
                    fc_nm = _fold_tr(contractor_nm)
                    for vc in VERIFIED_TR_MAIN_CONTRACTORS_AND_CHAINS:
                        if _fold_tr(vc["lookup"]) in fc_nm or fc_nm in _fold_tr(vc["lookup"]):
                            web_url = vc["website"]
                            break
                db_phs, db_ems, db_web = _enrich_contacts_from_1_73m(
                    conn,
                    org_name=lookup_target,
                    province=lookup_prov,
                    website_hint=web_url,
                )
                if db_phs or db_ems:
                    enriched_contacts += 1
                phs_set.update(db_phs)
                ems_set.update(db_ems)
                if not web_url and db_web:
                    web_url = db_web

            phs_final = sorted(phs_set)[:5]
            ems_final = prioritize_procurement_emails(ems_set, web_url or str(item.get("official_url") or ""))[:6]
            wa_num = next((p for p in phs_final if is_whatsapp_phone(p)), "")
            wa_link = whatsapp_url(wa_num) if wa_num else ""

            hidden_items = [str(x) for x in (item.get("hidden_spec_items") or []) if str(x).strip()]
            is_hidden_flag = bool(item.get("is_hidden_spec") and hidden_items)
            if not hidden_items and _dt_spider is not None:
                h_found, h_hid = _dt_spider.extract_hidden_spec_items(
                    str(item.get("title") or ""),
                    str(item.get("quantity_summary") or ""),
                )
                if h_hid and h_found and str(item.get("source_key") or "") not in (
                    "private_holding_direct",
                    "semi_public_direct",
                    "direct_desk_81_il",
                    "tr_tier1_contractor",
                    "catalog_1_73m_contractor",
                    "awarded_mobilization_radar",
                    "awarded_winner_osint",
                ) and str(item.get("category_type") or "") != "taseron_muteahhit":
                    hidden_items = h_found
                    is_hidden_flag = True

            econ = calculate_opportunity_economics(
                title=str(item.get("title") or ""),
                organization=str(item.get("organization") or ""),
                category_type=str(item.get("category_type") or "kamu_ihale"),
                source_key=str(item.get("source_key") or ""),
                ikn=str(item.get("ikn") or ""),
                tender_date_iso=str(item.get("tender_date_iso") or ""),
                status_hint=str(item.get("status_hint") or ""),
                quantity_summary=str(item.get("quantity_summary") or ""),
                tender_type=str(item.get("tender_type") or ""),
                tender_method=str(item.get("tender_method") or ""),
                phones=phs_final,
                emails=ems_final,
                official_url=str(item.get("official_url") or ""),
                city=str(item.get("province") or ""),
                is_hidden_spec=is_hidden_flag,
                hidden_spec_items=hidden_items,
            )

            sig_nature = determine_signal_nature(
                category_type=str(item.get("category_type") or "kamu_ihale"),
                source_key=str(item.get("source_key") or ""),
                status_code=econ["status_code"],
                tender_date_iso=it_date_iso,
                ikn=str(item.get("ikn") or ""),
                today_iso=today_iso,
            )
            if sig_id not in existing_first_seen:
                newly_discovered += 1
                first_seen_val = now_iso
            else:
                first_seen_val = existing_first_seen[sig_id] or now_iso

            if sig_nature == "dated_live":
                dated_live_indexed += 1
            elif sig_nature == "awarded_winner":
                awarded_winner_indexed += 1
            if is_hidden_flag:
                hidden_spec_indexed += 1

            conn.execute(
                """
                INSERT INTO commercial_tenders_signals (
                    signal_id, category_type, source_key, source_badge, ikn, title,
                    organization, contractor_name, province, district, tender_type,
                    tender_method, tender_date_raw, tender_date_iso, status_code,
                    status_label, quantity_summary, product_ids_json,
                    calculated_units_summary, estimated_budget_band, ppe_score,
                    ppe_breakdown_json, target_department, phones_json, emails_json,
                    whatsapp_url, official_url, website, manual_pitch_text, updated_at,
                    signal_nature, hidden_spec_items_json, is_hidden_spec, first_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(signal_id) DO UPDATE SET
                    category_type = excluded.category_type,
                    source_badge = excluded.source_badge,
                    ikn = CASE WHEN excluded.ikn != '' THEN excluded.ikn ELSE commercial_tenders_signals.ikn END,
                    title = excluded.title,
                    organization = excluded.organization,
                    contractor_name = CASE WHEN excluded.contractor_name != '' THEN excluded.contractor_name ELSE commercial_tenders_signals.contractor_name END,
                    province = CASE WHEN excluded.province != '' THEN excluded.province ELSE commercial_tenders_signals.province END,
                    district = CASE WHEN excluded.district != '' THEN excluded.district ELSE commercial_tenders_signals.district END,
                    tender_date_raw = excluded.tender_date_raw,
                    tender_date_iso = excluded.tender_date_iso,
                    status_code = excluded.status_code,
                    status_label = excluded.status_label,
                    quantity_summary = excluded.quantity_summary,
                    product_ids_json = excluded.product_ids_json,
                    calculated_units_summary = excluded.calculated_units_summary,
                    estimated_budget_band = excluded.estimated_budget_band,
                    ppe_score = excluded.ppe_score,
                    ppe_breakdown_json = excluded.ppe_breakdown_json,
                    target_department = excluded.target_department,
                    phones_json = CASE WHEN excluded.phones_json != '[]' THEN excluded.phones_json ELSE commercial_tenders_signals.phones_json END,
                    emails_json = CASE WHEN excluded.emails_json != '[]' THEN excluded.emails_json ELSE commercial_tenders_signals.emails_json END,
                    whatsapp_url = CASE WHEN excluded.whatsapp_url != '' THEN excluded.whatsapp_url ELSE commercial_tenders_signals.whatsapp_url END,
                    official_url = excluded.official_url,
                    website = CASE WHEN excluded.website != '' THEN excluded.website ELSE commercial_tenders_signals.website END,
                    manual_pitch_text = excluded.manual_pitch_text,
                    updated_at = excluded.updated_at,
                    signal_nature = excluded.signal_nature,
                    hidden_spec_items_json = excluded.hidden_spec_items_json,
                    is_hidden_spec = excluded.is_hidden_spec,
                    first_seen_at = CASE WHEN commercial_tenders_signals.first_seen_at != '' THEN commercial_tenders_signals.first_seen_at ELSE excluded.first_seen_at END
                """,
                (
                    sig_id,
                    str(item.get("category_type") or "kamu_ihale"),
                    str(item.get("source_key") or "live"),
                    str(item.get("source_badge") or "Canlı İhale"),
                    str(item.get("ikn") or ""),
                    str(item.get("title") or ""),
                    str(item.get("organization") or ""),
                    contractor_nm,
                    str(item.get("province") or ""),
                    str(item.get("district") or ""),
                    str(item.get("tender_type") or ""),
                    str(item.get("tender_method") or ""),
                    str(item.get("tender_date_raw") or ""),
                    str(item.get("tender_date_iso") or ""),
                    econ["status_code"],
                    econ["status_label"],
                    str(item.get("quantity_summary") or ""),
                    json.dumps(econ["product_ids"], ensure_ascii=False),
                    econ["calculated_units_summary"],
                    econ["estimated_budget_band"],
                    int(econ["ppe_score"]),
                    json.dumps(econ["ppe_breakdown"], ensure_ascii=False),
                    econ["target_department"],
                    json.dumps(phs_final, ensure_ascii=False),
                    json.dumps(ems_final, ensure_ascii=False),
                    wa_link,
                    str(item.get("official_url") or ""),
                    web_url,
                    econ["manual_pitch_text"],
                    now_iso,
                    sig_nature,
                    json.dumps(hidden_items, ensure_ascii=False),
                    1 if is_hidden_flag else 0,
                    first_seen_val,
                ),
            )
            upserted += 1
        conn.commit()
        total_db = int(conn.execute("SELECT count(*) FROM commercial_tenders_signals").fetchone()[0])

    _invalidate_query_cache()
    return {
        "ok": True,
        "upserted": upserted,
        "newly_discovered": newly_discovered,
        "dated_live_indexed": dated_live_indexed,
        "hidden_spec_indexed": hidden_spec_indexed,
        "awarded_winner_indexed": awarded_winner_indexed,
        "board_diffs_changed": board_diffs_changed,
        "skipped_expired": skipped_expired,
        "total_indexed": total_db,
        "cross_enriched_contacts": enriched_contacts,
        "sources": source_counts,
        "updated_at": now_iso,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


def ingest_bridge_signals(
    db_path: pathlib.Path | str,
    external_items: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Manual On-Demand Türkiye-IP Hybrid Sync Ingestor:
    Validates, Zero-Expired filters, cross-enriches against 1.73M SQLite, extracts hidden
    spec items, calculates 7-Dimension PPE scores, and upserts items pushed from TR-IP bridge.
    """
    t0 = time.perf_counter()
    p_db = pathlib.Path(db_path)
    p_db.parent.mkdir(parents=True, exist_ok=True)
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today_obj = dt.date.today()
    today_iso = today_obj.isoformat()

    ingested = 0
    skipped = 0
    newly_discovered = 0

    with sqlite3.connect(str(p_db), timeout=30.0) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        ensure_tender_schema(conn)
        existing_fs: Dict[str, str] = {
            str(r_id): str(r_fs or "")
            for r_id, r_fs in conn.execute("SELECT signal_id, first_seen_at FROM commercial_tenders_signals").fetchall()
        }

        for raw in list(external_items)[:500]:
            if not isinstance(raw, dict):
                skipped += 1
                continue
            title = _clean_html_text(raw.get("title") or "")[:210]
            org = _clean_html_text(raw.get("organization") or "")[:140]
            if len(title) < 6 or len(org) < 3:
                skipped += 1
                continue
            f_title = _fold_tr(title)
            if any(noise in f_title for noise in _HARD_NEGATIVE_TENDER_NOISE):
                skipped += 1
                continue

            t_raw = str(raw.get("tender_date_raw") or "").strip()[:60]
            t_iso = str(raw.get("tender_date_iso") or "").strip()[:10] or _parse_tr_date_to_iso(t_raw)
            if t_iso and t_iso < today_iso:
                skipped += 1
                continue
            spec_blob = _clean_html_text(raw.get("spec_text") or raw.get("quantity_summary") or "")
            off_url = str(raw.get("official_url") or "").strip()[:360]
            if _dt_spider is not None and _dt_spider.is_expired_or_concluded(
                tender_date_iso=t_iso,
                tender_date_raw=t_raw,
                title=title,
                body_text=spec_blob,
                url=off_url,
                today=today_obj,
            ):
                skipped += 1
                continue

            src_key = str(raw.get("source_key") or "tr_ip_bridge").strip()[:60]
            ikn = str(raw.get("ikn") or "").strip()[:60]
            prov = normalize_tr_province(raw.get("province"), f"{org} {title}")
            dist = _clean_html_text(raw.get("district") or "")[:60]
            contractor_nm = _clean_html_text(raw.get("contractor_name") or "")[:120]
            cat_type = str(raw.get("category_type") or "").strip()
            if cat_type not in TENDER_CATEGORIES:
                cat_type = classify_tender_category(title, org, source_key=src_key)

            hidden_items = [str(x) for x in (raw.get("hidden_spec_items") or []) if str(x).strip()]
            is_hidden_flag = bool(raw.get("is_hidden_spec"))
            raw_spec_only = _clean_html_text(raw.get("spec_text") or "")
            if (
                not hidden_items
                and _dt_spider is not None
                and raw_spec_only
                and src_key not in ("awarded_mobilization_radar", "awarded_winner_osint")
                and cat_type != "taseron_muteahhit"
            ):
                hidden_items, is_hidden_flag = _dt_spider.extract_hidden_spec_items(title, raw_spec_only)

            phs_set = {p for p in (phone_normalize(str(x)) for x in (raw.get("phones") or [])) if p}
            ems_set = {
                str(e).lower()
                for e in (raw.get("emails") or [])
                if is_usable_commercial_email(e) and not str(e).lower().endswith(".kep.tr")
            }
            t_phs, t_ems = _extract_contacts_from_text(spec_blob)
            phs_set.update(t_phs)
            ems_set.update(t_ems)
            web_url = str(raw.get("website") or "").strip()[:240]

            if not phs_set or not ems_set:
                db_phs, db_ems, db_web = _enrich_contacts_from_1_73m(
                    conn,
                    org_name=contractor_nm or org,
                    province=prov,
                    website_hint=web_url,
                )
                phs_set.update(db_phs)
                ems_set.update(db_ems)
                if not web_url and db_web:
                    web_url = db_web

            phs_final = sorted(phs_set)[:5]
            ems_final = prioritize_procurement_emails(ems_set, web_url or off_url)[:6]
            wa_num = next((p for p in phs_final if is_whatsapp_phone(p)), "")
            wa_link = whatsapp_url(wa_num) if wa_num else ""

            qty_sum = _clean_html_text(raw.get("quantity_summary") or spec_blob)[:220] or title
            if is_hidden_flag and hidden_items and "Gizli Şartname:" not in qty_sum:
                qty_sum = f"🔍 Gizli Şartname: {', '.join(hidden_items)} · {qty_sum}"[:250]

            status_hint = str(raw.get("status_hint") or "")
            econ = calculate_opportunity_economics(
                title=title,
                organization=org,
                category_type=cat_type,
                source_key=src_key,
                ikn=ikn,
                tender_date_iso=t_iso,
                status_hint=status_hint,
                quantity_summary=qty_sum,
                tender_type=str(raw.get("tender_type") or ""),
                tender_method=str(raw.get("tender_method") or ""),
                phones=phs_final,
                emails=ems_final,
                official_url=off_url,
                city=prov,
                is_hidden_spec=is_hidden_flag,
                hidden_spec_items=hidden_items,
            )

            sig_nature = determine_signal_nature(
                category_type=cat_type,
                source_key=src_key,
                status_code=econ["status_code"],
                tender_date_iso=t_iso,
                ikn=ikn,
                today_iso=today_iso,
            )
            sig_id = _make_signal_id(src_key, str(raw.get("unique_ref") or ikn or off_url or title), org)
            if sig_id not in existing_fs:
                newly_discovered += 1
                fs_val = now_iso
            else:
                fs_val = existing_fs[sig_id] or now_iso

            src_badge = str(raw.get("source_badge") or "").strip()[:80] or (
                "🔍 Gizli Şartname (TR Köprü)" if is_hidden_flag else "🇹🇷 TR-IP Canlı Köprü"
            )
            conn.execute(
                """
                INSERT INTO commercial_tenders_signals (
                    signal_id, category_type, source_key, source_badge, ikn, title,
                    organization, contractor_name, province, district, tender_type,
                    tender_method, tender_date_raw, tender_date_iso, status_code,
                    status_label, quantity_summary, product_ids_json,
                    calculated_units_summary, estimated_budget_band, ppe_score,
                    ppe_breakdown_json, target_department, phones_json, emails_json,
                    whatsapp_url, official_url, website, manual_pitch_text, updated_at,
                    signal_nature, hidden_spec_items_json, is_hidden_spec, first_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(signal_id) DO UPDATE SET
                    category_type = excluded.category_type,
                    source_badge = excluded.source_badge,
                    ikn = CASE WHEN excluded.ikn != '' THEN excluded.ikn ELSE commercial_tenders_signals.ikn END,
                    title = excluded.title,
                    organization = excluded.organization,
                    contractor_name = CASE WHEN excluded.contractor_name != '' THEN excluded.contractor_name ELSE commercial_tenders_signals.contractor_name END,
                    province = CASE WHEN excluded.province != '' THEN excluded.province ELSE commercial_tenders_signals.province END,
                    district = CASE WHEN excluded.district != '' THEN excluded.district ELSE commercial_tenders_signals.district END,
                    tender_date_raw = excluded.tender_date_raw,
                    tender_date_iso = excluded.tender_date_iso,
                    status_code = excluded.status_code,
                    status_label = excluded.status_label,
                    quantity_summary = excluded.quantity_summary,
                    product_ids_json = excluded.product_ids_json,
                    calculated_units_summary = excluded.calculated_units_summary,
                    estimated_budget_band = excluded.estimated_budget_band,
                    ppe_score = excluded.ppe_score,
                    ppe_breakdown_json = excluded.ppe_breakdown_json,
                    target_department = excluded.target_department,
                    phones_json = CASE WHEN excluded.phones_json != '[]' THEN excluded.phones_json ELSE commercial_tenders_signals.phones_json END,
                    emails_json = CASE WHEN excluded.emails_json != '[]' THEN excluded.emails_json ELSE commercial_tenders_signals.emails_json END,
                    whatsapp_url = CASE WHEN excluded.whatsapp_url != '' THEN excluded.whatsapp_url ELSE commercial_tenders_signals.whatsapp_url END,
                    official_url = excluded.official_url,
                    website = CASE WHEN excluded.website != '' THEN excluded.website ELSE commercial_tenders_signals.website END,
                    manual_pitch_text = excluded.manual_pitch_text,
                    updated_at = excluded.updated_at,
                    signal_nature = excluded.signal_nature,
                    hidden_spec_items_json = excluded.hidden_spec_items_json,
                    is_hidden_spec = excluded.is_hidden_spec
                """,
                (
                    sig_id,
                    cat_type,
                    src_key,
                    src_badge,
                    ikn,
                    title,
                    org,
                    contractor_nm,
                    prov,
                    dist,
                    str(raw.get("tender_type") or "Kurumsal İhale / Yatırım Talebi")[:90],
                    str(raw.get("tender_method") or "Doğrudan Teklif / Şartname")[:90],
                    t_raw or t_iso or "Güncel",
                    t_iso,
                    econ["status_code"],
                    econ["status_label"],
                    qty_sum,
                    json.dumps(econ["product_ids"], ensure_ascii=False),
                    econ["calculated_units_summary"],
                    econ["estimated_budget_band"],
                    int(econ["ppe_score"]),
                    json.dumps(econ["ppe_breakdown"], ensure_ascii=False),
                    econ["target_department"],
                    json.dumps(phs_final, ensure_ascii=False),
                    json.dumps(ems_final, ensure_ascii=False),
                    wa_link,
                    off_url,
                    web_url,
                    econ["manual_pitch_text"],
                    now_iso,
                    sig_nature,
                    json.dumps(hidden_items, ensure_ascii=False),
                    1 if is_hidden_flag else 0,
                    fs_val,
                ),
            )
            ingested += 1
        conn.commit()
        total_db = int(conn.execute("SELECT count(*) FROM commercial_tenders_signals").fetchone()[0])

    _invalidate_query_cache()
    return {
        "ok": True,
        "ingested": ingested,
        "newly_discovered": newly_discovered,
        "skipped": skipped,
        "total_indexed": total_db,
        "updated_at": now_iso,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


# ---------------------------------------------------------------------------
# Fast Filtered Query API
# ---------------------------------------------------------------------------
def query_tenders_signals(
    db_path: pathlib.Path | str,
    *,
    category_type: str = "",
    ownership_tier: str = "all",
    signal_nature: str = "all",
    product: str = "",
    province: str = "",
    status_filter: str = "all",
    contact_mode: str = "all",
    search_q: str = "",
    offset: int = 0,
    limit: int = 100,
    auto_bootstrap: bool = True,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    p_db = pathlib.Path(db_path)
    p_db.parent.mkdir(parents=True, exist_ok=True)

    cat_clean = str(category_type or "").strip()
    tier_clean = str(ownership_tier or "all").strip()
    nat_clean = str(signal_nature or "all").strip()
    prod_clean = str(product or "").strip()
    prov_clean = normalize_tr_province(province) if province and province not in ("__all__", "all") else ""
    st_clean = str(status_filter or "all").strip()
    cm_clean = str(contact_mode or "all").strip()
    q_clean = str(search_q or "").strip()
    f_q = _fold_tr(q_clean)
    offset_i = max(0, int(offset))
    limit_i = max(1, min(500, int(limit)))
    today_iso = dt.date.today().isoformat()
    cutoff_24h_iso = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")

    db_key = str(p_db.resolve())
    with sqlite3.connect(str(p_db), timeout=30.0) as conn:
        ensure_tender_schema(conn)
        existing_cnt = int(conn.execute("SELECT count(*) FROM commercial_tenders_signals").fetchone()[0])

    if existing_cnt == 0 and auto_bootstrap:
        with _AUTO_BOOTSTRAP_LOCK:
            if db_key not in _AUTO_BOOTSTRAPPED_DBS:
                _AUTO_BOOTSTRAPPED_DBS.add(db_key)
                scan_and_persist_live_tenders(p_db, include_network=False)

    cache_key = (db_key, today_iso, cat_clean, tier_clean, nat_clean, prod_clean, prov_clean, st_clean, cm_clean, f_q, offset_i, limit_i)
    with _QUERY_CACHE_LOCK:
        cached = _QUERY_CACHE.get(cache_key)
        if cached and (time.time() - cached[0]) < 45.0:
            return dict(cached[1])

    with sqlite3.connect(str(p_db), timeout=30.0) as conn:
        conn.row_factory = sqlite3.Row
        ensure_tender_schema(conn)
        all_rows = conn.execute(
            """
            SELECT *
            FROM commercial_tenders_signals
            ORDER BY
                CASE
                    WHEN is_hidden_spec = 1 AND signal_nature = 'dated_live' THEN 0
                    WHEN signal_nature = 'dated_live' AND status_code = 'upcoming_urgent' THEN 1
                    WHEN signal_nature = 'dated_live' THEN 2
                    WHEN status_code = 'awarded_subcontract' THEN 3
                    WHEN is_hidden_spec = 1 THEN 4
                    WHEN signal_nature = 'awarded_winner' THEN 5
                    ELSE 6
                END ASC,
                CASE
                    WHEN lower(emails_json) LIKE '%satinalma%'
                      OR lower(emails_json) LIKE '%purchasing%'
                      OR lower(emails_json) LIKE '%procurement%'
                      OR lower(emails_json) LIKE '%tedarik%'
                      OR lower(emails_json) LIKE '%ihale%'
                    THEN 0 ELSE 1
                END ASC,
                ppe_score DESC,
                tender_date_iso DESC,
                updated_at DESC
            """
        ).fetchall()

    matched: List[Dict[str, Any]] = []
    kpi_direct_buy = 0
    kpi_kamu_toki = 0
    kpi_semi_priv = 0
    kpi_school_hosp = 0
    kpi_subcontractor = 0
    kpi_urgent_open = 0
    kpi_with_contact = 0
    kpi_dated_live = 0
    kpi_hidden_spec = 0
    kpi_awarded_winner = 0
    kpi_direct_desk = 0
    kpi_newly_discovered = 0
    prov_counts: Dict[str, int] = {}
    cat_counts: Dict[str, int] = {}
    tier_counts: Dict[str, int] = {"kamu": 0, "yari_kamu": 0, "ozel_holding": 0}
    nature_counts: Dict[str, int] = {
        "all": 0,
        "dated_live": 0,
        "hidden_spec": 0,
        "awarded_winner": 0,
        "direct_desk": 0,
        "new_24h": 0,
    }
    global_kpis: Dict[str, int] = {
        "total": 0,
        "direct_buy_count": 0,
        "semi_private_count": 0,
        "kamu_toki_count": 0,
        "subcontractor_count": 0,
        "with_contact_count": 0,
    }
    last_updated = ""

    for r in all_rows:
        # Real-time Zero-Expired & Noise Guard at read time
        r_date_iso = r["tender_date_iso"] or ""
        if r_date_iso and r_date_iso < today_iso:
            continue
        f_r_title = _fold_tr(r["title"])
        if any(bad in f_r_title for bad in ("moloz", "kati atik", "ameliyat masasi", "temizlik malzeme")) or re.fullmatch(
            r"e[-\s]?ihale(?:\s*[-|]\s*.+)?", f_r_title
        ):
            continue

        r_prov = r["province"] or ""
        if prov_clean and _fold_tr(r_prov) != _fold_tr(prov_clean):
            continue

        prods = json.loads(r["product_ids_json"] or "[]")
        if prod_clean and prod_clean not in prods:
            continue

        r_status = r["status_code"] or ""
        if st_clean == "urgent_open" and r_status not in ("upcoming_urgent", "active_open", "awarded_subcontract"):
            continue
        if st_clean == "official_ikn" and not (
            r["source_key"] in ("ilan_gov_tr", "toki_gov_tr") or str(r["ikn"]).startswith(("26DT", "27DT"))
        ):
            continue
        if st_clean == "subcontract_window" and r_status not in ("awarded_subcontract", "evaluation_subcontract", "continuous_subcontract"):
            continue

        phs = json.loads(r["phones_json"] or "[]")
        ems = prioritize_procurement_emails(json.loads(r["emails_json"] or "[]"), r["website"] or r["official_url"])
        has_ph, has_em = bool(phs), bool(ems)

        if _dt_spider is not None:
            r_tier, r_tier_badge = _dt_spider.classify_buyer_ownership_tier(
                r["organization"], r["official_url"] or r["website"], r["source_key"]
            )
        else:
            r_tier, r_tier_badge = ("kamu", "🏛 Resmi Kamu")

        r_hidden_items = json.loads(r["hidden_spec_items_json"] or "[]") if "hidden_spec_items_json" in r.keys() else []
        r_is_hidden = bool(int(r["is_hidden_spec"] or 0)) if "is_hidden_spec" in r.keys() else False
        if not r_hidden_items and _dt_spider is not None and r["source_key"] in ("ilan_gov_tr", "spider_81_il_dt", "searxng_live_tr", "tr_ip_bridge"):
            h_f, h_fl = _dt_spider.extract_hidden_spec_items(r["title"], r["quantity_summary"])
            if h_fl and h_f:
                r_hidden_items = h_f
                r_is_hidden = True

        if f_q:
            hay = _fold_tr(
                f"{r['title']} {r['organization']} {r['contractor_name']} {r['ikn']} {r['province']} "
                f"{r['quantity_summary']} {r['source_badge']} {r_tier_badge} {' '.join(r_hidden_items)}"
            )
            if not all(tok in hay for tok in f_q.split()):
                continue

        r_cat = r["category_type"]

        # Tally unfiltered KPI bucket counts for the 6 clickable KPI buttons (for current province/product/search)
        global_kpis["total"] += 1
        if r_cat == "dogrudan_temin_direkt":
            global_kpis["direct_buy_count"] += 1
        if r_tier in ("yari_kamu", "ozel_holding"):
            global_kpis["semi_private_count"] += 1
        if r_cat in ("kamu_ihale", "toki_konut_sosyal"):
            global_kpis["kamu_toki_count"] += 1
        if r_cat == "taseron_muteahhit":
            global_kpis["subcontractor_count"] += 1
        if has_ph or has_em:
            global_kpis["with_contact_count"] += 1

        # Now apply Category, Ownership Tier, and Contact Mode filters
        if cat_clean == "okul_hastane_group":
            if r_cat not in ("okul_universite", "hastane_saglik"):
                continue
        elif cat_clean == "kamu_toki_group":
            if r_cat not in ("kamu_ihale", "toki_konut_sosyal"):
                continue
        elif cat_clean and r_cat != cat_clean:
            continue

        if tier_clean and tier_clean != "all":
            if tier_clean == "yari_kamu_ozel":
                if r_tier not in ("yari_kamu", "ozel_holding"):
                    continue
            elif r_tier != tier_clean:
                continue

        if cm_clean == "any_contact" and not (has_ph or has_em):
            continue
        if cm_clean == "both" and not (has_ph and has_em):
            continue
        if cm_clean == "phone" and not has_ph:
            continue
        if cm_clean == "email" and not has_em:
            continue
        if cm_clean == "ppe_85" and int(r["ppe_score"] or 0) < 85:
            continue

        r_nature = determine_signal_nature(
            category_type=r_cat,
            source_key=r["source_key"],
            status_code=r_status,
            tender_date_iso=r_date_iso,
            ikn=r["ikn"],
            today_iso=today_iso,
        )
        r_first_seen = (r["first_seen_at"] if "first_seen_at" in r.keys() else "") or r["updated_at"] or ""
        r_is_new = bool(r_first_seen and r_first_seen >= cutoff_24h_iso)

        # Tally cross-nature pill counters BEFORE applying signal_nature tab filter
        nature_counts["all"] += 1
        if r_nature in nature_counts:
            nature_counts[r_nature] += 1
        if r_is_hidden:
            nature_counts["hidden_spec"] += 1
        if r_is_new:
            nature_counts["new_24h"] += 1

        if nat_clean and nat_clean != "all":
            if nat_clean == "dated_live" and r_nature != "dated_live":
                continue
            if nat_clean == "hidden_spec" and not r_is_hidden:
                continue
            if nat_clean == "awarded_winner" and r_nature != "awarded_winner":
                continue
            if nat_clean == "direct_desk" and r_nature != "direct_desk":
                continue
            if nat_clean == "new_24h" and not r_is_new:
                continue

        if r["updated_at"] and r["updated_at"] > last_updated:
            last_updated = r["updated_at"]

        if r_cat == "dogrudan_temin_direkt":
            kpi_direct_buy += 1
        if r_cat in ("kamu_ihale", "toki_konut_sosyal"):
            kpi_kamu_toki += 1
        if r_tier in ("yari_kamu", "ozel_holding"):
            kpi_semi_priv += 1
        if r_cat in ("okul_universite", "hastane_saglik"):
            kpi_school_hosp += 1
        if r_cat == "taseron_muteahhit":
            kpi_subcontractor += 1
        if r_status in ("upcoming_urgent", "active_open", "awarded_subcontract"):
            kpi_urgent_open += 1
        if has_ph or has_em:
            kpi_with_contact += 1
        if r_nature == "dated_live":
            kpi_dated_live += 1
        elif r_nature == "awarded_winner":
            kpi_awarded_winner += 1
        elif r_nature == "direct_desk":
            kpi_direct_desk += 1
        if r_is_hidden:
            kpi_hidden_spec += 1
        if r_is_new:
            kpi_newly_discovered += 1

        if r_prov:
            prov_counts[r_prov] = prov_counts.get(r_prov, 0) + 1
        cat_counts[r_cat] = cat_counts.get(r_cat, 0) + 1
        tier_counts[r_tier] = tier_counts.get(r_tier, 0) + 1

        cat_meta = TENDER_CATEGORIES.get(r_cat, TENDER_CATEGORIES["kamu_ihale"])
        matched.append({
            "signal_id": r["signal_id"],
            "signal_nature": r_nature,
            "is_hidden_spec": r_is_hidden,
            "hidden_spec_items": r_hidden_items,
            "first_seen_at": r_first_seen,
            "is_newly_discovered": r_is_new,
            "category_type": r_cat,
            "category_label": cat_meta["label"],
            "category_short": cat_meta["short"],
            "ownership_tier": r_tier,
            "ownership_tier_label": r_tier_badge,
            "source_key": r["source_key"],
            "source_badge": r["source_badge"],
            "ikn": r["ikn"],
            "title": r["title"],
            "organization": r["organization"],
            "contractor_name": r["contractor_name"],
            "city": r_prov or "Türkiye Geneli",
            "district": r["district"],
            "tender_type": r["tender_type"],
            "tender_method": r["tender_method"],
            "tender_date_raw": r["tender_date_raw"],
            "tender_date_iso": r["tender_date_iso"],
            "status_code": r_status,
            "status_label": r["status_label"],
            "quantity_summary": r["quantity_summary"],
            "product_ids": prods,
            "recommended_products": [FITOUT_PRODUCTS[p] for p in prods if p in FITOUT_PRODUCTS],
            "calculated_units_summary": r["calculated_units_summary"],
            "estimated_budget_band": r["estimated_budget_band"],
            "ppe_score": int(r["ppe_score"] or 0),
            "ppe_breakdown": json.loads(r["ppe_breakdown_json"] or "{}"),
            "target_department": r["target_department"],
            "phones": phs,
            "emails": ems,
            "whatsapp_url": r["whatsapp_url"],
            "official_url": r["official_url"],
            "website": r["website"],
            "manual_pitch_text": r["manual_pitch_text"],
            "updated_at": r["updated_at"],
        })

    page_rows = matched[offset_i : offset_i + limit_i]
    result = {
        "total": len(matched),
        "dated_live_count": kpi_dated_live,
        "hidden_spec_count": kpi_hidden_spec,
        "awarded_winner_count": kpi_awarded_winner,
        "direct_desk_count": kpi_direct_desk,
        "newly_discovered_count": kpi_newly_discovered,
        "nature_counts": nature_counts,
        "global_kpis": global_kpis,
        "direct_buy_count": kpi_direct_buy,
        "kamu_toki_count": kpi_kamu_toki,
        "semi_private_count": kpi_semi_priv,
        "school_hospital_count": kpi_school_hosp,
        "subcontractor_count": kpi_subcontractor,
        "urgent_open_count": kpi_urgent_open,
        "with_contact_count": kpi_with_contact,
        "provinces_covered_count": len(prov_counts),
        "top_provinces": sorted(prov_counts.items(), key=lambda kv: kv[1], reverse=True)[:18],
        "category_counts": cat_counts,
        "tier_counts": tier_counts,
        "last_updated": last_updated,
        "rows": page_rows,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }
    with _QUERY_CACHE_LOCK:
        if len(_QUERY_CACHE) >= 64:
            _QUERY_CACHE.clear()
        _QUERY_CACHE[cache_key] = (time.time(), result)
    return dict(result)


# ---------------------------------------------------------------------------
# Excel (.xlsx) & CSV Export for Tenders & Subcontractor Signals
# ---------------------------------------------------------------------------
def _safe_cell(val: Any) -> str:
    s = str(val if val is not None else "").strip()
    if s.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + s
    return s


def export_tenders_signals_csv_bytes(rows: Sequence[Dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow([
        "PPE Skoru (0-100)",
        "Talep / İhale Kategorisi",
        "İKN / Kayıt No",
        "İhale / Proje / İhtiyaç Başlığı",
        "İdare / Kurum / Ana Müteahhit",
        "Durum & Takvim",
        "İhale Tarihi",
        "İl",
        "İlçe",
        "Uygun Ticari Ürünler",
        "Hesaplanan Ünite & Metraj Tahmini",
        "Tahmini Paket Bütçesi",
        "Muhatap Birim",
        "Telefonlar",
        "WhatsApp",
        "Kurumsal E-postalar",
        "Resmi İlan / Başvuru Linki",
        "Hazır Manuel Teklif Metni",
    ])
    for r in rows:
        prods = " | ".join(p.get("short", "") for p in (r.get("recommended_products") or []))
        writer.writerow([
            str(r.get("ppe_score", "")),
            _safe_cell(r.get("category_short") or r.get("category_label")),
            _safe_cell(r.get("ikn")),
            _safe_cell(r.get("title")),
            _safe_cell(r.get("organization")),
            _safe_cell(r.get("status_label")),
            _safe_cell(r.get("tender_date_raw")),
            _safe_cell(r.get("city")),
            _safe_cell(r.get("district")),
            _safe_cell(prods),
            _safe_cell(r.get("calculated_units_summary")),
            _safe_cell(r.get("estimated_budget_band")),
            _safe_cell(r.get("target_department")),
            _safe_cell(", ".join(r.get("phones") or [])),
            _safe_cell(r.get("whatsapp_url")),
            _safe_cell(", ".join(r.get("emails") or [])),
            _safe_cell(r.get("official_url")),
            _safe_cell(r.get("manual_pitch_text")),
        ])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def export_tenders_signals_xlsx(rows: Sequence[Dict[str, Any]], dest_path: pathlib.Path | str) -> None:
    if _xlsxwriter is None:
        pathlib.Path(dest_path).write_bytes(export_tenders_signals_csv_bytes(rows))
        return
    wb = _xlsxwriter.Workbook(str(dest_path))
    ws = wb.add_worksheet("Guncel Ihale ve Taseron")
    hdr_fmt = wb.add_format({"bold": True, "bg_color": "#0F172A", "font_color": "#FFFFFF", "border": 1})
    cell_fmt = wb.add_format({"border": 1, "valign": "top"})
    headers = [
        "PPE Skoru",
        "Kategori",
        "İKN / Kayıt No",
        "İhale / Proje Başlığı",
        "Kurum / Ana Müteahhit",
        "Durum",
        "İhale Tarihi",
        "İl",
        "İlçe",
        "Uygun Ürünler",
        "Hesaplanan Ünite & Metraj",
        "Tahmini Bütçe Bandı",
        "Muhatap Birim",
        "Telefonlar",
        "WhatsApp",
        "E-postalar",
        "Resmi İlan / Başvuru Linki",
        "Manuel Teklif Metni",
    ]
    for col, h in enumerate(headers):
        ws.write(0, col, h, hdr_fmt)
        ws.set_column(col, col, 22 if col not in (0, 2, 6, 7, 8) else 15)
    ws.set_column(3, 4, 38)
    ws.set_column(10, 11, 34)
    ws.set_column(17, 17, 48)

    for r_idx, r in enumerate(rows, start=1):
        prods = " · ".join(p.get("short", "") for p in (r.get("recommended_products") or []))
        vals = [
            int(r.get("ppe_score") or 0),
            _safe_cell(r.get("category_short") or r.get("category_label")),
            _safe_cell(r.get("ikn")),
            _safe_cell(r.get("title")),
            _safe_cell(r.get("organization")),
            _safe_cell(r.get("status_label")),
            _safe_cell(r.get("tender_date_raw")),
            _safe_cell(r.get("city")),
            _safe_cell(r.get("district")),
            _safe_cell(prods),
            _safe_cell(r.get("calculated_units_summary")),
            _safe_cell(r.get("estimated_budget_band")),
            _safe_cell(r.get("target_department")),
            _safe_cell(", ".join(r.get("phones") or [])),
            _safe_cell(r.get("whatsapp_url")),
            _safe_cell(", ".join(r.get("emails") or [])),
            _safe_cell(r.get("official_url")),
            _safe_cell(r.get("manual_pitch_text")),
        ]
        for col, v in enumerate(vals):
            ws.write(r_idx, col, v, cell_fmt)
    wb.close()
