"""Tier-0 Commercial Fit-Out & Modular Product Buyer Intelligence Engine (Türkiye).

Targets high-budget, high-payment-intent corporate & institutional buyers for:
  1. Kahve Hücresi / Kurumsal Kahve Köşesi (Multi-employee offices, plazas, factories, technoparks, AVMs, VIP lounges)
  2. Karşılama & Resepsiyon Bankosu (Holdings, factory visitor lobbies, private hospitals, health-tourism clinics, 5★ hotels)
  3. Kongre Bilgi Bankosu & Fuaye Mobil Kahve/İkram Barı (Pharma/biotech congress sponsors, medtech, PCO agencies, venues)
  4. VIP Müşteri Showroom, Satış Ofisi & CIP Lounge Adası (Export factories, GYO sales offices, auto plazas, marinas, airports)

Integrates 12 verified public GitHub repositories (BIST/KAP 803 enterprises, TİTCK 398 pharma firms,
680 health-tourism clinics, 568 private hospitals, 68 BDDK bank HQs, 189 AVMs, 200+ universities,
386 Turkish corporate brands, 4-5★ congress hotels, ROR R&D centers) directly with the 1.73M SQLite FTS5 catalog.
"""
from __future__ import annotations

import concurrent.futures
import csv
import datetime as dt
import heapq
import io
import json
import logging
import pathlib
import re
import sqlite3
import threading
import time
import unicodedata
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import urlsplit

import catalog
from engine import is_procurement_email, prioritize_procurement_emails

try:
    import pharma_health_engine as _pharma
except ImportError:  # pragma: no cover
    _pharma = None  # type: ignore[assignment]

try:
    import xlsxwriter as _xlsxwriter
except ImportError:  # pragma: no cover
    _xlsxwriter = None  # type: ignore[assignment]

LOGGER = logging.getLogger(__name__)

# Official 1..81 Turkish license plate code -> Province name
PLATE_TO_PROVINCE: Dict[int, str] = {
    1: "Adana", 2: "Adıyaman", 3: "Afyonkarahisar", 4: "Ağrı", 5: "Amasya",
    6: "Ankara", 7: "Antalya", 8: "Artvin", 9: "Aydın", 10: "Balıkesir",
    11: "Bilecik", 12: "Bingöl", 13: "Bitlis", 14: "Bolu", 15: "Burdur",
    16: "Bursa", 17: "Çanakkale", 18: "Çankırı", 19: "Çorum", 20: "Denizli",
    21: "Diyarbakır", 22: "Edirne", 23: "Elazığ", 24: "Erzincan", 25: "Erzurum",
    26: "Eskişehir", 27: "Gaziantep", 28: "Giresun", 29: "Gümüşhane", 30: "Hakkari",
    31: "Hatay", 32: "Isparta", 33: "Mersin", 34: "İstanbul", 35: "İzmir",
    36: "Kars", 37: "Kastamonu", 38: "Kayseri", 39: "Kırklareli", 40: "Kırşehir",
    41: "Kocaeli", 42: "Konya", 43: "Kütahya", 44: "Malatya", 45: "Manisa",
    46: "Kahramanmaraş", 47: "Mardin", 48: "Muğla", 49: "Muş", 50: "Nevşehir",
    51: "Niğde", 52: "Ordu", 53: "Rize", 54: "Sakarya", 55: "Samsun",
    56: "Siirt", 57: "Sinop", 58: "Sivas", 59: "Tekirdağ", 60: "Tokat",
    61: "Trabzon", 62: "Tunceli", 63: "Şanlıurfa", 64: "Uşak", 65: "Van",
    66: "Yozgat", 67: "Zonguldak", 68: "Aksaray", 69: "Bayburt", 70: "Karaman",
    71: "Kırıkkale", 72: "Batman", 73: "Şırnak", 74: "Bartın", 75: "Ardahan",
    76: "Iğdır", 77: "Yalova", 78: "Karabük", 79: "Kilis", 80: "Osmaniye",
    81: "Düzce",
}

COMMERCIAL_PRODUCTS: Dict[str, Dict[str, str]] = {
    "kahve_hucresi": {
        "id": "kahve_hucresi",
        "label": "☕ Kahve Hücresi & Kahve Köşesi",
        "short": "Kahve Hücresi",
        "pitch": "Çok çalışanlı ofis katları, fabrika idari/müşteri alanları, teknoparklar ve VIP bekleme salonları için modüler self-servis kahve hücresi.",
    },
    "karsilama_bankosu": {
        "id": "karsilama_bankosu",
        "label": "🏢 Karşılama & Resepsiyon Bankosu",
        "short": "Karşılama Bankosu",
        "pitch": "Plaza giriş lobisi, fabrika ziyaretçi kabulü, özel hastane/klinik hasta kabulü ve 5★ oteller için kurumsal karşılama bankosu.",
    },
    "kongre_fuar_stand": {
        "id": "kongre_fuar_stand",
        "label": "🎪 Kongre Bankosu & Fuaye Kahve Barı",
        "short": "Kongre & Fuaye Ünitesi",
        "pitch": "İlaç ve medikal kongreleri, sempozyumlar, lansmanlar ve fuar merkezleri için sökülebilir bilgi bankosu ve mobil fuaye ikram barı.",
    },
    "vip_showroom_lounge": {
        "id": "vip_showroom_lounge",
        "label": "🛋 VIP Müşteri Showroom & Lounge Adası",
        "short": "VIP Showroom & Lounge",
        "pitch": "İhracatçı fabrika müşteri salonları, GYO satış ofisleri, otomotiv plazaları ve CIP lounge alanları için ikram ve numune sunum adası.",
    },
}

BUYER_SEGMENTS: Dict[str, Dict[str, Any]] = {
    "pharma_congress": {
        "id": "pharma_congress",
        "label": "İlaç & Biyoteknoloji (Kongre + Plaza + Fabrika)",
        "base_budget_score": 66,
        "products": ["kongre_fuar_stand", "kahve_hucresi", "karsilama_bankosu"],
        "departments": "Satın Alma · Kongre & Etkinlik Yönetimi · İdari İşler & Tesis Yönetimi",
        "estimated_scope": "Tıp kongreleri fuaye bilgi bankosu & ikram barı + genel merkez ve üretim tesisi kahve hücresi",
        "harvest_dept": "satın alma",
        "catalog_query": "ilaç|biyoteknoloji|ecza deposu",
    },
    "bist_holding_plaza": {
        "id": "bist_holding_plaza",
        "label": "BIST / KAP Şirketleri, Holdingler & Büyük Plazalar",
        "base_budget_score": 65,
        "products": ["kahve_hucresi", "karsilama_bankosu", "vip_showroom_lounge"],
        "departments": "Kurumsal Satın Alma · İdari İşler & Tesis Yönetimi (Workplace/FM)",
        "estimated_scope": "Genel müdürlük ana lobi karşılama bankosu + ofis katları personel/misafir kahve hücresi",
        "harvest_dept": "satın alma",
        "catalog_query": "holding",
    },
    "factory_osb_industrial": {
        "id": "factory_osb_industrial",
        "label": "Çok Çalışanlı Fabrikalar, OSB & İhracatçı Sanayi",
        "base_budget_score": 62,
        "products": ["karsilama_bankosu", "kahve_hucresi", "vip_showroom_lounge"],
        "departments": "Satın Alma Müdürü · İdari İşler Müdürü · Fabrika Müdürü",
        "estimated_scope": "Fabrika idari bina ziyaretçi kabul bankosu + personel kahve köşesi + müşteri numune/showroom barı",
        "harvest_dept": "satın alma",
        "catalog_query": "organize sanayi|demir çelik|petrokimya|otomotiv sanayi|beyaz eşya|savunma sanayi|havacılık",
    },
    "private_hospital_health_tourism": {
        "id": "private_hospital_health_tourism",
        "label": "Özel Hastaneler & Sağlık Turizmi Merkezleri",
        "base_budget_score": 65,
        "products": ["karsilama_bankosu", "kahve_hucresi"],
        "departments": "Merkez Satın Alma · Başhekimlik / İdari Direktör · Uluslararası Hasta Hizmetleri",
        "estimated_scope": "Hasta kabul & poliklinik danışma bankoları + doktor/refakatçi bekleme alanı kahve köşesi",
        "harvest_dept": "satın alma",
        "catalog_query": "özel hastane",
    },
    "dental_aesthetic_clinic": {
        "id": "dental_aesthetic_clinic",
        "label": "Diş / İmplant Poliklinikleri & Estetik Zincirleri",
        "base_budget_score": 61,
        "products": ["karsilama_bankosu", "kahve_hucresi", "vip_showroom_lounge"],
        "departments": "Satın Alma · Klinik Kurucusu · Zincir Yatırım Direktörü",
        "estimated_scope": "Klinik giriş hasta karşılama bankosu + bekleme salonu VIP kahve & ikram ünitesi",
        "harvest_dept": "satın alma",
        "catalog_query": "diş hekimi",
    },
    "medtech_lab_equipment": {
        "id": "medtech_lab_equipment",
        "label": "Tıbbi Cihaz, Dental İmplant & Laboratuvar Sistemleri",
        "base_budget_score": 60,
        "products": ["kongre_fuar_stand", "vip_showroom_lounge", "kahve_hucresi"],
        "departments": "Satın Alma · Kongre & Fuar Pazarlama · Ürün Müdürü",
        "estimated_scope": "Kongre/fuar cihaz teşhir bankosu + merkez showroom & bayi eğitim salonu kahve köşesi",
        "harvest_dept": "satın alma",
        "catalog_query": "tıbbi cihaz|laboratuvar",
    },
    "technopark_software_rd": {
        "id": "technopark_software_rd",
        "label": "Teknopark / Teknokent, Yazılım, Telekom & Ar-Ge",
        "base_budget_score": 61,
        "products": ["kahve_hucresi", "karsilama_bankosu"],
        "departments": "Satın Alma · Workplace & İdari İşler · Çalışan Deneyimi",
        "estimated_scope": "Ar-Ge ve açık ofis katları modüler kahve hücresi + kampüs/plaza giriş karşılama bankosu",
        "harvest_dept": "satın alma",
        "catalog_query": "veri merkezi|telekom|yazılım|siber güvenlik",
    },
    "hotel_congress_venue": {
        "id": "hotel_congress_venue",
        "label": "5★ Kongre Otelleri, Fuar Merkezleri & Kongre Ajansları",
        "base_budget_score": 63,
        "products": ["kongre_fuar_stand", "karsilama_bankosu", "kahve_hucresi"],
        "departments": "Satın Alma Müdürü · Teknik & Yatırım Direktörü · Kongre Operasyon",
        "estimated_scope": "Otel lobi resepsiyon/concierge bankosu + kongre fuaye kahve mola & kayıt istasyonları",
        "harvest_dept": "satın alma",
        "catalog_query": "otel",
    },
    "bank_finance_law_hq": {
        "id": "bank_finance_law_hq",
        "label": "Banka, Sigorta, Finans Genel Müdürlükleri & Büyük Hukuk",
        "base_budget_score": 64,
        "products": ["kahve_hucresi", "karsilama_bankosu", "vip_showroom_lounge"],
        "departments": "Satın Alma · İnşaat Emlak & Şube Konsept Yönetimi · İdari İşler",
        "estimated_scope": "Genel müdürlük kat kahve hücreleri + şube/özel bankacılık müşteri karşılama bankoları",
        "harvest_dept": "satın alma",
        "catalog_query": "banka|finans|leasing|sigorta",
    },
    "mall_cowork_gyo_airport": {
        "id": "mall_cowork_gyo_airport",
        "label": "AVM'ler, Hazır Ofis / Coworking, GYO & Havalimanı Lounge",
        "base_budget_score": 63,
        "products": ["kahve_hucresi", "karsilama_bankosu", "vip_showroom_lounge"],
        "departments": "Satın Alma · AVM / Tesis Yönetimi · Mimari Yatırım Direktörlüğü",
        "estimated_scope": "Ortak alan self-servis kahve kiosku + danışma/kayıt bankosu + satış ofisi ikram adası",
        "harvest_dept": "satın alma",
        "catalog_query": "avm|gyo",
    },
    "auto_plaza_marina": {
        "id": "auto_plaza_marina",
        "label": "Otomotiv Plazaları, Yetkili Bayi Grupları & Marinalar",
        "base_budget_score": 60,
        "products": ["karsilama_bankosu", "kahve_hucresi", "vip_showroom_lounge"],
        "departments": "Satın Alma · Bayi Grubu Yatırım & Kurumsal Kimlik Müdürü · İdari İşler",
        "estimated_scope": "Showroom müşteri karşılama & servis kabul bankoları + müşteri bekleme salonu kahve barı",
        "harvest_dept": "satın alma",
        "catalog_query": "otomotiv|denizcilik",
    },
    "fitout_architect_ocs_channel": {
        "id": "fitout_architect_ocs_channel",
        "label": "İç Mimarlık, Ticari Fit-Out & Kurumsal Kahve (OCS) Kanalı",
        "base_budget_score": 64,
        "products": ["kahve_hucresi", "karsilama_bankosu", "kongre_fuar_stand", "vip_showroom_lounge"],
        "departments": "Satın Alma & Keşif Müdürü · Kurucu İç Mimar · OCS Operasyon Direktörü",
        "estimated_scope": "Kurumsal ofis projeleri için özel ölçü karşılama bankosu & modüler kahve hücresi tedarik kanalı",
        "harvest_dept": "satın alma",
        "catalog_query": "mimar",
    },
}

VERIFIED_TR_GITHUB_REPOS: List[Dict[str, Any]] = [
    {
        "id": "pykap_bist",
        "badge": "GH:BIST-KAP (803)",
        "repo": "cemsinano/pykap",
        "repo_url": "https://github.com/cemsinano/pykap",
        "raw_url": "https://raw.githubusercontent.com/cemsinano/pykap/master/pykap/data/bist_companies_general.json",
        "title": "KAP / Borsa İstanbul 803 Halka Açık Türk Şirketi & Fabrikası",
        "tr_records": 803,
        "license": "MIT",
        "segments": ["bist_holding_plaza", "factory_osb_industrial", "pharma_congress", "technopark_software_rd", "mall_cowork_gyo_airport"],
        "use_case": "Çok çalışanlı genel merkez plazalarında kat başı kahve hücresi + üretim tesislerinde ziyaretçi karşılama bankosu.",
    },
    {
        "id": "bist_symbols",
        "badge": "GH:BIST-Endeks (537)",
        "repo": "ahmeterenodaci/Istanbul-Stock-Exchange--BIST--including-symbols-and-logos",
        "repo_url": "https://github.com/ahmeterenodaci/Istanbul-Stock-Exchange--BIST--including-symbols-and-logos",
        "raw_url": "https://raw.githubusercontent.com/ahmeterenodaci/Istanbul-Stock-Exchange--BIST--including-symbols-and-logos/main/without_logo.json",
        "title": "Borsa İstanbul Sanayi, Holding ve Hizmet Şirketleri Dizini",
        "tr_records": 537,
        "license": "MIT",
        "segments": ["bist_holding_plaza", "factory_osb_industrial"],
        "use_case": "BIST sembol doğrulamalı yüksek sermayeli kurumsal genel müdürlük ve fabrika yatırımları.",
    },
    {
        "id": "titck_ilaclardb",
        "badge": "GH:TİTCK-İlaç (398)",
        "repo": "Tip-Atlasi-Projesi/ilaclardb",
        "repo_url": "https://github.com/Tip-Atlasi-Projesi/ilaclardb",
        "raw_url": "https://raw.githubusercontent.com/Tip-Atlasi-Projesi/ilaclardb/main/ilaclar.json",
        "title": "TİTCK Onaylı 7.987 İlaçtan Çıkarılan 398 Ruhsatlı İlaç & Biyoteknoloji Firması (+ İEİS/AİFD)",
        "tr_records": 398,
        "license": "Open Data",
        "segments": ["pharma_congress"],
        "use_case": "Ulusal/uluslararası tıp kongreleri için modüler bilgi bankosu ve fuaye kahve barı + GMP fabrika/plaza kahve hücresi.",
    },
    {
        "id": "turkclinics_health_tourism",
        "badge": "GH:SağlıkTurizmi (680)",
        "repo": "turkclinicsguide/licensed-health-tourism-facilities-turkey",
        "repo_url": "https://github.com/turkclinicsguide/licensed-health-tourism-facilities-turkey",
        "raw_url": "https://raw.githubusercontent.com/turkclinicsguide/licensed-health-tourism-facilities-turkey/48d72f8328015eb3020f1d8599aa431fa772e01b/data/licensed-health-tourism-facilities-turkey.csv",
        "title": "Sağlık Bakanlığı Yetkili 680 Uluslararası Sağlık Turizmi Hastanesi & VIP Diş/Estetik Kliniği",
        "tr_records": 680,
        "license": "CC BY 4.0",
        "segments": ["private_hospital_health_tourism", "dental_aesthetic_clinic"],
        "use_case": "Döviz gelirli uluslararası hasta karşılama bankoları ve VIP refakatçi kahve köşeleri.",
    },
    {
        "id": "tr_hospitals_json",
        "badge": "GH:ÖzelHastane (568)",
        "repo": "osman-koc/en-yakin-hastane-telegram-botu",
        "repo_url": "https://github.com/osman-koc/en-yakin-hastane-telegram-botu",
        "raw_url": "https://raw.githubusercontent.com/osman-koc/en-yakin-hastane-telegram-botu/master/db/hospitals.json",
        "title": "Türkiye 81 İl Özel Hastane (568) & Büyük Hastane Yerleşkeleri Veri Seti",
        "tr_records": 568,
        "license": "Open Source",
        "segments": ["private_hospital_health_tourism"],
        "use_case": "Ana lobi hasta kabul bankosu, kat danışma bankoları ve doktor/refakatçi kahve hücreleri.",
    },
    {
        "id": "bddk_turkish_banks",
        "badge": "GH:BDDK-Banka (68)",
        "repo": "izzetemredemir/turkish-banks",
        "repo_url": "https://github.com/izzetemredemir/turkish-banks",
        "raw_url": "https://raw.githubusercontent.com/izzetemredemir/turkish-banks/main/bankalar.json",
        "title": "BDDK Lisanslı 68 Türkiye Bankası Genel Müdürlüğü (Telefon, Web & Merkez Kule Adresi)",
        "tr_records": 68,
        "license": "MIT",
        "segments": ["bank_finance_law_hq"],
        "use_case": "Genel müdürlük kulelerinde 10–30 kat çalışan kahve hücreleri + özel bankacılık karşılama bankoları.",
    },
    {
        "id": "commondata_tr_nace_banks",
        "badge": "GH:TR-BankaŞube & NACE",
        "repo": "volkangunaydin/CommonDataForDevelopment",
        "repo_url": "https://github.com/volkangunaydin/CommonDataForDevelopment",
        "raw_url": "https://raw.githubusercontent.com/volkangunaydin/CommonDataForDevelopment/main/data/countries/TR/banking/banks/banks.csv",
        "title": "Türkiye Resmi NACE Rev. 2, Banka Bölge Müdürlükleri & Kurumsal Referans Veri Seti",
        "tr_records": 68,
        "license": "MIT",
        "segments": ["bank_finance_law_hq"],
        "use_case": "Ticari/kurumsal banka bölge müdürlükleri ve şube dönüşüm ihaleleri.",
    },
    {
        "id": "turkiye_avm_listesi",
        "badge": "GH:TR-AVM (189)",
        "repo": "metinagaoglu/Turkiye-AVM-Listesi",
        "repo_url": "https://github.com/metinagaoglu/Turkiye-AVM-Listesi",
        "raw_url": "https://raw.githubusercontent.com/metinagaoglu/Turkiye-AVM-Listesi/master/avmler.json",
        "title": "Türkiye Genelindeki 189 Alışveriş ve Yaşam Merkezi (AVM — Web, İl & Adres)",
        "tr_records": 189,
        "license": "Open Source",
        "segments": ["mall_cowork_gyo_airport"],
        "use_case": "AVM ortak alan self-servis kahve hücresi/kiosk + AVM danışma/concierge karşılama bankosu.",
    },
    {
        "id": "tr_universities_json",
        "badge": "GH:TR-Üniversite (200+)",
        "repo": "anilozmen/TR-iller-universiteler-JSON",
        "repo_url": "https://github.com/anilozmen/TR-iller-universiteler-JSON",
        "raw_url": "https://raw.githubusercontent.com/anilozmen/TR-iller-universiteler-JSON/master/province-universities.json",
        "title": "YÖK Kaynaklı 81 İl Vakıf & Devlet Üniversiteleri (Doğrudan Telefon, E-posta & Web)",
        "tr_records": 207,
        "license": "MIT",
        "segments": ["mall_cowork_gyo_airport", "technopark_software_rd"],
        "use_case": "Vakıf üniversitesi aday öğrenci kayıt/tanıtım bankoları, kütüphane ve kampüs kahve köşeleri.",
    },
    {
        "id": "turkiye_brand_db",
        "badge": "GH:TR-Markalar (386)",
        "repo": "f/turkiye-brand-db",
        "repo_url": "https://github.com/f/turkiye-brand-db",
        "raw_url": "https://raw.githubusercontent.com/f/turkiye-brand-db/main/brands.json",
        "title": "Türkiye'nin 386 Büyük Kurumsal Markası, Perakende Zinciri & Sanayi Genel Merkezi",
        "tr_records": 386,
        "license": "MIT",
        "segments": ["bist_holding_plaza", "factory_osb_industrial", "fitout_architect_ocs_channel"],
        "use_case": "Çok çalışanlı marka genel müdürlükleri, kahve zincirleri ve flagship mağaza karşılama alanları.",
    },
    {
        "id": "eventthing_hotels_venues",
        "badge": "GH:5★Otel & Kongre",
        "repo": "eventthing-ai/venue-library",
        "repo_url": "https://github.com/eventthing-ai/venue-library",
        "raw_url": "https://raw.githubusercontent.com/eventthing-ai/venue-library/43dd53b460dbbd4eebd7c0dde84c61734bf47ebe/data/hotels.public.csv",
        "title": "Türkiye 4 ve 5 Yıldızlı Kongre, Şehir & Resort Otelleri Dizini",
        "tr_records": 154,
        "license": "CC BY 4.0",
        "segments": ["hotel_congress_venue"],
        "use_case": "Lobi resepsiyon bankosu, kongre fuaye tekerlekli kahve barları ve toplantı katı ikram istasyonları.",
    },
    {
        "id": "ror_tr_research_corps",
        "badge": "GH:ROR-ArGe & Teknopark",
        "repo": "ror-community/ror-data",
        "repo_url": "https://github.com/ror-community/ror-data",
        "raw_url": "https://api.ror.org/v2/organizations?query.advanced=locations.geonames_details.country_code:TR&page=1",
        "title": "ROR v2.17 Türkiye Kurumsal Ar-Ge Merkezleri, Teknopark Şirketleri & Üniversite Hastaneleri",
        "tr_records": 612,
        "license": "CC0",
        "segments": ["technopark_software_rd", "pharma_congress", "private_hospital_health_tourism"],
        "use_case": "Yüksek mühendis/araştırmacı kadrolu Ar-Ge merkezlerinde çalışan tutundurma amaçlı kahve hücreleri.",
    },
]

_REPO_BY_ID: Dict[str, Dict[str, Any]] = {r["id"]: r for r in VERIFIED_TR_GITHUB_REPOS}

_CDN_OR_NON_CORP_HOSTS = frozenset({
    "upload.wikimedia.org", "wikimedia.org", "wikipedia.org", "cdn.sanity.io",
    "sanity.io", "ideacdn.net", "mncdn.com", "ticimax.cloud", "myideasoft.com",
    "cloudfront.net", "amazonaws.com", " fastly.net", "akamaized.net",
    "googleusercontent.com", "blogspot.com", "wordpress.com", "wixstatic.com",
    "shopify.com", "cdn.shopify.com", "imgur.com", "ibb.co", "tabletalkmedia.co.uk",
})

_BUYER_QUERY_CACHE_LOCK = threading.Lock()
_BUYER_QUERY_CACHE: Dict[Tuple[Any, ...], Dict[str, Any]] = {}


def _fold(s: Any) -> str:
    return catalog.fold(str(s or ""))


def _normalize_tr_province(raw_city: Any) -> str:
    txt = str(raw_city or "").strip()
    if not txt:
        return ""
    if txt.isdigit():
        return PLATE_TO_PROVINCE.get(int(txt), "")
    cleaned = re.sub(r"\b(?:province|ili|merkez)\b", "", txt, flags=re.IGNORECASE).strip(" ,-/")
    aliases = {
        "istanbul": "İstanbul",
        "izmir": "İzmir",
        "ankara": "Ankara",
        "diyarbakir": "Diyarbakır",
        "izmit": "Kocaeli",
        "adapazari": "Sakarya",
        "antakya": "Hatay",
        "iskenderun": "Hatay",
        "bodrum": "Muğla",
        "marmaris": "Muğla",
        "fethiye": "Muğla",
        "alanya": "Antalya",
        "manavgat": "Antalya",
        "kemer": "Antalya",
        "belek": "Antalya",
        "gebze": "Kocaeli",
        "corlu": "Tekirdağ",
        "cerkezkoy": "Tekirdağ",
        "bandirma": "Balıkesir",
        "inegol": "Bursa",
        "tarsus": "Mersin",
        "afyon": "Afyonkarahisar",
        "maras": "Kahramanmaraş",
        "urfa": "Şanlıurfa",
        "antep": "Gaziantep",
    }
    fc = _fold(cleaned)
    if fc in aliases:
        return aliases[fc]
    return catalog.province_of(cleaned) or cleaned.title()


def _normalize_tr_phone(raw_phone: Any) -> str:
    s = str(raw_phone or "").strip()
    if not s:
        return ""
    digits = re.sub(r"\D", "", s)
    if len(digits) == 10 and digits[0] in ("2", "3", "4", "5", "8"):
        return "+90" + digits
    if len(digits) == 11 and digits.startswith("0") and digits[1] in ("2", "3", "4", "5", "8"):
        return "+90" + digits[1:]
    if len(digits) == 12 and digits.startswith("90") and digits[2] in ("2", "3", "4", "5", "8"):
        return "+" + digits
    if re.fullmatch(r"444\d{4}", digits):
        return "+90" + digits
    return ""


def _normalize_http_url(raw_url: Any) -> str:
    u = str(raw_url or "").strip().split(";")[0].strip()
    if not u:
        return ""
    if u.startswith("//"):
        u = "https:" + u
    elif not u.startswith(("http://", "https://")) and "." in u and " " not in u:
        u = "https://" + u
    try:
        sp = urlsplit(u)
        if sp.scheme in ("http", "https") and sp.hostname and "." in sp.hostname:
            return f"{sp.scheme}://{sp.hostname}{sp.path or ''}".rstrip("/")
    except ValueError:
        return ""
    return ""


def classify_bist_or_corporate_segment(name: str, category: str = "") -> str:
    """Deterministically map a Turkish corporation/institution into one of the 12 high-spend segments."""
    f = _fold(f"{name} {category}")
    if any(b in f for b in ("ilaclama", "bocek", "hasere")):
        return ""
    if any(k in f for k in ("ilac", "farma", "pharma", "pharmaceutical", "biofarma", "biopharma", "biyoteknoloji", "biotech", "ecza deposu")):
        return "pharma_congress"
    if any(k in f for k in ("dis poliklin", "agiz ve dis", "dental", "dent ", "implant", "estetik", "sac ekim", "plastic surgery", "medical spa", "wellness")):
        return "dental_aesthetic_clinic"
    if any(k in f for k in ("tibbi cihaz", "medikal", "biyomedikal", "medical device", "medizintechnik", "laboratuvar", "laboratory", "diagnostik")):
        return "medtech_lab_equipment"
    if any(k in f for k in ("hastane", "hospital", "tip merkezi", "medical center", "saglik hizmet", "saglik grubu", "poliklinik", "klinik", "clinic")) and not any(
        a in f for a in ("aile sagligi", "saglik ocagi", "veteriner")
    ):
        return "private_hospital_health_tourism"
    if any(k in f for k in ("ic mimar", "mimarlik", "interior design", "architect", "fit out", "ofis tasarim", "kahve makine", "otomat", "vending", "office coffee", "kahve dunyasi")):
        return "fitout_architect_ocs_channel"
    if any(k in f for k in ("otel", "hotel", "resort", "turizm otel", "kongre merkez", "fuar merkez", "convention", "exhibition", "kongre organizasyon", "fuar stand", "etkinlik")):
        return "hotel_congress_venue"
    if any(k in f for k in ("alisveris merkez", "avm", "shopping mall", "gayrimenkul yatirim ortakligi", "gyo", "hazir ofis", "coworking", "havalimani", "airport", "tav havaliman", "universite", "university", "vakif universite")):
        return "mall_cowork_gyo_airport"
    if any(k in f for k in ("banka", "bank ", "katilim bank", "sigorta", "leasing", "finansal kiralama", "faktoring", "yatirim menkul", "portfoy", "hukuk burosu", "bagimsiz denetim")):
        return "bank_finance_law_hq"
    if any(k in f for k in ("teknopark", "teknokent", "yazilim", "bilisim", "software", "telekom", "turkcell", "veri merkezi", "data center", "siber guvenlik", "aselsan", "havelsan", "roketsan", "tusas", "ar ge", "arge")):
        return "technopark_software_rd"
    if any(k in f for k in ("otomotiv bay", "oto plaza", "yetkili satici", "auto dealer", "marina", "yat ", "yacht", "dogus otomotiv")):
        return "auto_plaza_marina"
    if any(k in f for k in ("holding", "yatirim holding", "sirketler grubu", "group of companies", "genel mudurluk", "plaza")):
        return "bist_holding_plaza"
    if any(k in f for k in (
        "sanayi", "fabrika", "osb", "organize sanayi", "demir celik", "metalurji", "petrokimya",
        "rafineri", "cimento", "beton", "otomotiv", "makina", "beyaz esya", "tekstil", "kimya",
        "ambalaj", "kagit", "oluklu mukavva", "gida", "enerji", "elektrik", "kablo", "trafo",
        "cam", "seramik", "maden", "tersane", "havacilik", "savunma", "celik", "plastik", "boru",
    )):
        return "factory_osb_industrial"
    return "bist_holding_plaza"


# ---------------------------------------------------------------------------
# Pure Parsers for Verified Turkish Public GitHub Datasets
# ---------------------------------------------------------------------------
_BIST_TICKER_SEGMENTS: Dict[str, str] = {
    # Pharma & Biotech (Heavy Congress Spenders + HQ/Factory)
    "DEVA": "pharma_congress", "ECILC": "pharma_congress", "GENIL": "pharma_congress",
    "TRILC": "pharma_congress", "SELEC": "pharma_congress",
    # Medtech & Diagnostics
    "MEDTR": "medtech_lab_equipment", "ONCSM": "medtech_lab_equipment",
    "ANGEN": "medtech_lab_equipment", "RTALB": "medtech_lab_equipment",
    # Private Hospital Groups
    "MPARK": "private_hospital_health_tourism", "LKMNH": "private_hospital_health_tourism",
    "TNZTP": "private_hospital_health_tourism",
    # Major Multi-Employee Factories & Industrial Giants
    "ARCLK": "factory_osb_industrial", "VESBE": "factory_osb_industrial", "VESTL": "factory_osb_industrial",
    "SISE": "factory_osb_industrial", "EREGL": "factory_osb_industrial", "KRDMD": "factory_osb_industrial",
    "ISDMR": "factory_osb_industrial", "TUPRS": "factory_osb_industrial", "PETKM": "factory_osb_industrial",
    "SASA": "factory_osb_industrial", "FROTO": "factory_osb_industrial", "TOASO": "factory_osb_industrial",
    "TTRAK": "factory_osb_industrial", "OTKAR": "factory_osb_industrial", "KORDS": "factory_osb_industrial",
    "BRISA": "factory_osb_industrial", "AKCNS": "factory_osb_industrial", "CIMSA": "factory_osb_industrial",
    "ULKER": "factory_osb_industrial", "AEFES": "factory_osb_industrial", "CCOLA": "factory_osb_industrial",
    # Defense, Tech, Telecom & R&D Campuses
    "ASELS": "technopark_software_rd", "SDTTR": "technopark_software_rd", "PAPIL": "technopark_software_rd",
    "LOGO": "technopark_software_rd", "TCELL": "technopark_software_rd", "TTKOM": "technopark_software_rd",
    "MIATK": "technopark_software_rd", "ARDYZ": "technopark_software_rd", "KFEIN": "technopark_software_rd",
    "NETAS": "technopark_software_rd", "KAREL": "technopark_software_rd", "INDES": "technopark_software_rd",
    # Auto Dealer Plazas & Airport / GYO
    "DOAS": "auto_plaza_marina", "TAVHL": "mall_cowork_gyo_airport",
    "EKGYO": "mall_cowork_gyo_airport", "ISGYO": "mall_cowork_gyo_airport", "TRGYO": "mall_cowork_gyo_airport",
    "AKFGY": "mall_cowork_gyo_airport", "ZRGYO": "mall_cowork_gyo_airport", "RYSAS": "mall_cowork_gyo_airport",
}


def parse_pykap_bist_json(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Parse cemsinano/pykap `bist_companies_general.json` (803 BIST/KAP corporations)."""
    out: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for r in rows:
        if not isinstance(r, dict):
            continue
        name = " ".join(str(r.get("name") or "").split()).strip()
        ticker = str(r.get("ticker") or "").strip().upper()
        if not name:
            continue
        key = _fold(name)
        if key in seen:
            continue
        seen.add(key)
        city = _normalize_tr_province(r.get("city") or "İstanbul") or "İstanbul"
        seg = _BIST_TICKER_SEGMENTS.get(ticker) or classify_bist_or_corporate_segment(name, "BIST KAP Halka Açık Şirket")
        if ticker not in _BIST_TICKER_SEGMENTS and seg == "factory_osb_industrial" and "holding" in _fold(name):
            seg = "bist_holding_plaza"
        kap_url = _normalize_http_url(r.get("summary_page"))
        out.append({
            "id": f"gh:bist:{(ticker or _fold(name)[:24]).lower()}",
            "name": f"{name} (BIST: {ticker})" if ticker and f"({ticker})" not in name else name,
            "clean_name": name,
            "ticker": ticker,
            "segment": seg or "bist_holding_plaza",
            "category": f"BIST / KAP Kurumsal Şirket ({ticker})" if ticker else "BIST / KAP Kurumsal Şirket",
            "city": city,
            "district": "",
            "address": f"{city} · KAP Denetçi: {r.get('auditor', '')}".strip(" ·:"),
            "website": kap_url,
            "phones": [],
            "emails": [],
            "source": "github:pykap_bist",
            "repo_id": "pykap_bist",
            "confidence": 0.96,
        })
    return out


def parse_turkclinics_csv(csv_text: str) -> List[Dict[str, Any]]:
    """Parse turkclinicsguide `licensed-health-tourism-facilities-turkey.csv` (680 VIP health facilities)."""
    out: List[Dict[str, Any]] = []
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    for idx, r in enumerate(reader):
        name = " ".join(str(r.get("name") or "").split()).strip()
        if not name:
            continue
        city = _normalize_tr_province(r.get("province") or "") or "İstanbul"
        dist = " ".join(str(r.get("district") or "").split()).strip()
        addr = " ".join(str(r.get("address") or "").split()).strip()
        type_tr = " ".join(str(r.get("type") or "Sağlık Turizmi Tesisi").split()).strip()
        type_en = str(r.get("type_en") or "").lower()
        is_dental = "dental" in type_en or any(k in _fold(f"{name} {type_tr}") for k in ("dis ", "agiz ve dis", "dental", "dent"))
        seg = "dental_aesthetic_clinic" if is_dental else "private_hospital_health_tourism"
        slug = re.sub(r"[^a-z0-9]+", "-", _fold(f"{name}-{city}-{idx}"))[:48].strip("-")
        out.append({
            "id": f"gh:turkclinics:{slug}",
            "name": name,
            "clean_name": name,
            "segment": seg,
            "category": f"Sağlık Turizmi Yetkili · {type_tr}",
            "city": city,
            "district": dist,
            "address": f"{dist}, {addr}".strip(", "),
            "website": "",
            "phones": [],
            "emails": [],
            "source": "github:turkclinics_health_tourism",
            "repo_id": "turkclinics_health_tourism",
            "confidence": 0.94,
        })
    return out


def parse_tr_hospitals_json(rows: Sequence[Dict[str, Any]], private_only: bool = True) -> List[Dict[str, Any]]:
    """Parse osman-koc `db/hospitals.json` (568 Private Hospitals across Türkiye with coordinates)."""
    out: List[Dict[str, Any]] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        htype = str(r.get("type") or "").strip()
        name = " ".join(str(r.get("name") or "").split()).strip()
        if not name:
            continue
        is_priv = "özel" in htype.lower() or "ozel" in _fold(htype) or "özel" in name.lower()
        is_city_or_univ = any(k in _fold(name) for k in ("sehir hastanesi", "universite", "tip fakultesi", "egitim ve arastirma"))
        if private_only and not (is_priv or is_city_or_univ):
            continue
        city = _normalize_tr_province(r.get("city") or "") or "İstanbul"
        dist = " ".join(str(r.get("district") or "").split()).strip()
        addr = " ".join(str(r.get("address") or "").split()).strip()
        loc = r.get("location") if isinstance(r.get("location"), dict) else {}
        try:
            lat = float(loc.get("lat") or 0.0)
            lon = float(loc.get("lon") or 0.0)
        except (TypeError, ValueError):
            lat, lon = 0.0, 0.0
        hid = str(r.get("id") or _fold(f"{name}-{city}")[:32])
        out.append({
            "id": f"gh:trhosp:{hid}",
            "name": name,
            "clean_name": name,
            "segment": "private_hospital_health_tourism",
            "category": "Özel Hastane" if is_priv else "Üniversite / Şehir Hastanesi",
            "city": city,
            "district": dist,
            "address": addr,
            "lat": lat,
            "lon": lon,
            "website": "",
            "phones": [],
            "emails": [],
            "source": "github:tr_hospitals_json",
            "repo_id": "tr_hospitals_json",
            "confidence": 0.92 if is_priv else 0.88,
        })
    return out


def parse_turkish_banks_json(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Parse izzetemredemir/turkish-banks `bankalar.json` (68 BDDK-licensed bank HQs)."""
    out: List[Dict[str, Any]] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        name = " ".join(str(r.get("ad") or r.get("kisa_ad") or "").split()).strip()
        if not name:
            continue
        slug = re.sub(r"[^a-z0-9\-]", "", str(r.get("slug") or _fold(name)).lower())[:36]
        city = _normalize_tr_province(r.get("il") or "İstanbul") or "İstanbul"
        ph = _normalize_tr_phone(r.get("telefon"))
        web = _normalize_http_url(r.get("web"))
        addr = " ".join(str(r.get("adres") or "").split()).strip()
        btur = str(r.get("tur") or "Banka").strip().title()
        out.append({
            "id": f"gh:bank:{slug}",
            "name": name,
            "clean_name": str(r.get("kisa_ad") or name).strip(),
            "segment": "bank_finance_law_hq",
            "category": f"BDDK Lisanslı Banka Genel Müdürlüğü ({btur})",
            "city": city,
            "district": "",
            "address": addr,
            "website": web,
            "phones": [ph] if ph else [],
            "emails": [],
            "source": "github:bddk_turkish_banks",
            "repo_id": "bddk_turkish_banks",
            "confidence": 0.97,
        })
    return out


def parse_turkiye_avm_json(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Parse metinagaoglu/Turkiye-AVM-Listesi `avmler.json` (189 Shopping Malls across Türkiye)."""
    out: List[Dict[str, Any]] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        name = " ".join(str(r.get("name") or "").split()).strip()
        if not name:
            continue
        city = _normalize_tr_province(r.get("city_id") or "") or "İstanbul"
        addr = re.sub(r"<[^>]+>", " ", str(r.get("address") or ""))
        addr = " ".join(addr.split()).strip()
        web = _normalize_http_url(r.get("web"))
        aid = str(r.get("id") or _fold(name)[:28])
        out.append({
            "id": f"gh:avm:{aid}",
            "name": name if "avm" in _fold(name) or "merkez" in _fold(name) else f"{name} AVM",
            "clean_name": name,
            "segment": "mall_cowork_gyo_airport",
            "category": "Alışveriş ve Yaşam Merkezi (AVM)",
            "city": city,
            "district": "",
            "address": addr,
            "website": web,
            "phones": [],
            "emails": [],
            "source": "github:turkiye_avm_listesi",
            "repo_id": "turkiye_avm_listesi",
            "confidence": 0.93,
        })
    return out


def parse_tr_universities_json(provinces_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Parse anilozmen/TR-iller-universiteler-JSON `province-universities.json` (200+ Universities)."""
    out: List[Dict[str, Any]] = []
    for p_block in provinces_rows:
        if not isinstance(p_block, dict):
            continue
        city = _normalize_tr_province(p_block.get("province") or p_block.get("id") or "") or "İstanbul"
        univs = p_block.get("universities")
        if not isinstance(univs, list):
            continue
        for u in univs:
            if not isinstance(u, dict):
                continue
            name = " ".join(str(u.get("name") or "").split()).strip()
            if not name:
                continue
            utype = str(u.get("type") or "").strip().title()
            is_vakif = "vak" in _fold(utype)
            ph = _normalize_tr_phone(u.get("phone"))
            web = _normalize_http_url(u.get("website"))
            raw_em = str(u.get("email") or "").strip().lower()
            em_ok = raw_em if (raw_em and "@" in raw_em and catalog.is_usable_commercial_email(raw_em)) else ""
            addr = " ".join(str(u.get("adress") or u.get("address") or "").split()).strip()
            if addr == "-":
                addr = ""
            slug = re.sub(r"[^a-z0-9\-]", "-", _fold(name))[:40].strip("-")
            out.append({
                "id": f"gh:univ:{slug}",
                "name": name,
                "clean_name": name,
                "segment": "mall_cowork_gyo_airport",
                "category": "Vakıf Üniversitesi Kampüsü" if is_vakif else "Üniversite Kampüsü & Rektörlük",
                "city": city,
                "district": "",
                "address": addr,
                "website": web,
                "phones": [ph] if ph else [],
                "emails": [em_ok] if em_ok else [],
                "source": "github:tr_universities_json",
                "repo_id": "tr_universities_json",
                "confidence": 0.96 if is_vakif else 0.91,
            })
    return out


def parse_turkiye_brand_db_json(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Parse f/turkiye-brand-db `brands.json` (386 Turkish corporate brand HQs)."""
    out: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for r in rows:
        if not isinstance(r, dict):
            continue
        ctry = str(r.get("country") or "").strip().upper()
        if ctry and ctry not in ("TR", "TURKEY", "TÜRKİYE"):
            continue
        name = " ".join(str(r.get("text") or "").split()).strip()
        if not name or len(name) < 2:
            continue
        fn = _fold(name)
        if fn in seen:
            continue
        seen.add(fn)
        cat_raw = " ".join(str(r.get("category") or r.get("name") or "Kurumsal Marka").split()).strip()
        logo_url = _normalize_http_url(r.get("logo"))
        web = ""
        if logo_url:
            host = (urlsplit(logo_url).hostname or "").lower().lstrip("www.")
            if host and not any(host == ch or host.endswith("." + ch) for ch in _CDN_OR_NON_CORP_HOSTS):
                # Strip asset subdomains like img.brand.com.tr or media.brand.com.tr
                parts = host.split(".")
                if len(parts) >= 3 and parts[0] in ("img", "images", "cdn", "static", "media", "assets"):
                    host = ".".join(parts[1:])
                web = f"https://www.{host}"
        seg = classify_bist_or_corporate_segment(name, cat_raw)
        out.append({
            "id": f"gh:trbrand:{re.sub(r'[^a-z0-9]+', '-', fn)[:36].strip('-')}",
            "name": f"{name} Genel Merkezi",
            "clean_name": name,
            "segment": seg,
            "category": f"Türkiye Kurumsal Marka · {cat_raw}",
            "city": "İstanbul",
            "district": "",
            "address": "",
            "website": web,
            "phones": [],
            "emails": [],
            "source": "github:turkiye_brand_db",
            "repo_id": "turkiye_brand_db",
            "confidence": 0.90,
        })
    return out


def parse_bist_symbols_json(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Parse ahmeterenodaci BIST `without_logo.json` (537 BIST symbol-verified corporations)."""
    out: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for r in rows:
        if not isinstance(r, dict):
            continue
        name = " ".join(str(r.get("name") or "").split()).strip()
        sym = str(r.get("symbol") or "").strip().upper()
        if not name or not sym:
            continue
        key = f"{sym}:{_fold(name)}"
        if key in seen:
            continue
        seen.add(key)
        seg = _BIST_TICKER_SEGMENTS.get(sym) or classify_bist_or_corporate_segment(name, "BIST Endeks Şirketi")
        city = _normalize_tr_province(name) if any(p.lower() in name.lower() for p in PLATE_TO_PROVINCE.values()) else "İstanbul"
        if city not in PLATE_TO_PROVINCE.values():
            city = "İstanbul"
        out.append({
            "id": f"gh:bistsym:{sym.lower()}",
            "name": f"{name} (BIST: {sym})" if f"({sym})" not in name else name,
            "clean_name": name,
            "ticker": sym,
            "segment": seg or "bist_holding_plaza",
            "category": f"Borsa İstanbul Endeks Şirketi ({sym})",
            "city": city,
            "district": "",
            "address": f"{city} · BIST Sembol: {sym}",
            "website": "",
            "phones": [],
            "emails": [],
            "source": "github:bist_symbols",
            "repo_id": "bist_symbols",
            "confidence": 0.94,
        })
    return out


def parse_commondata_tr_banks_csv(csv_text: str) -> List[Dict[str, Any]]:
    """Parse volkangunaydin/CommonDataForDevelopment `countries/TR/banking/banks/banks.csv`."""
    out: List[Dict[str, Any]] = []
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    for r in reader:
        name = " ".join(str(r.get("name") or "").split()).strip()
        code = str(r.get("code") or "").strip()
        if not name:
            continue
        web = _normalize_http_url(r.get("website"))
        btype = str(r.get("type") or "bank").replace("_", " ").title()
        slug = re.sub(r"[^a-z0-9\-]", "-", _fold(f"{code}-{name}"))[:40].strip("-")
        out.append({
            "id": f"gh:cdbank:{slug}",
            "name": name,
            "clean_name": name,
            "segment": "bank_finance_law_hq",
            "category": f"Türkiye Bankacılık & Finans Genel Müdürlüğü ({btype})",
            "city": "Ankara" if any(k in _fold(name) for k in ("merkez bankasi", "iller bankasi", "ziraat", "halk bankasi", "vakiflar")) else "İstanbul",
            "district": "",
            "address": f"EFT Kodu: {code}" if code else "",
            "website": web,
            "phones": [],
            "emails": [],
            "source": "github:commondata_tr_nace_banks",
            "repo_id": "commondata_tr_nace_banks",
            "confidence": 0.95,
        })
    return out


def parse_ror_tr_organizations_json(items: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Parse ROR v2 (`ror-community/ror-data`) Turkish research, R&D, hospital & technopark entities."""
    out: List[Dict[str, Any]] = []
    seen_ids: Set[str] = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        ror_url = str(it.get("id") or "").strip()
        ror_code = ror_url.rstrip("/").split("/")[-1] if ror_url else ""
        if not ror_code or ror_code in seen_ids:
            continue
        seen_ids.add(ror_code)

        # Prefer Turkish display/label name, fallback to ror_display
        chosen_name = ""
        for nm_obj in (it.get("names") or []):
            if not isinstance(nm_obj, dict):
                continue
            val = " ".join(str(nm_obj.get("value") or "").split()).strip()
            langs = nm_obj.get("lang") or ""
            types = nm_obj.get("types") or []
            if val and langs == "tr" and ("label" in types or "ror_display" in types):
                chosen_name = val
                break
            if val and "ror_display" in types and not chosen_name:
                chosen_name = val
            elif val and not chosen_name:
                chosen_name = val
        if not chosen_name:
            continue

        web = ""
        for lnk in (it.get("links") or []):
            if isinstance(lnk, dict) and lnk.get("type") == "website":
                web = _normalize_http_url(lnk.get("value"))
                if web:
                    break

        city = "İstanbul"
        lat, lon = 39.0, 35.0
        locs = it.get("locations") or []
        if locs and isinstance(locs[0], dict):
            gd = locs[0].get("geonames_details") or {}
            if isinstance(gd, dict):
                raw_c = str(gd.get("country_subdivision_name") or gd.get("name") or "")
                city = _normalize_tr_province(raw_c) or "İstanbul"
                try:
                    lat = float(gd.get("lat") or 39.0)
                    lon = float(gd.get("lng") or 35.0)
                except (TypeError, ValueError):
                    lat, lon = 39.0, 35.0

        r_types = [str(t).lower() for t in (it.get("types") or [])]
        f_nm = _fold(chosen_name)
        if "healthcare" in r_types or any(k in f_nm for k in ("hastane", "hospital", "tip", "medical", "klinik")):
            seg = "private_hospital_health_tourism"
            cat_lbl = "ROR Doğrulanmış Üniversite / Araştırma Hastanesi"
        elif any(k in f_nm for k in ("ilac", "pharma", "biotech", "biyoteknoloji", "genetik", "asi")):
            seg = "pharma_congress"
            cat_lbl = "ROR Doğrulanmış İlaç & Biyoteknoloji Ar-Ge Merkezi"
        else:
            seg = "technopark_software_rd"
            cat_lbl = "ROR Doğrulanmış Kurumsal Ar-Ge & Teknopark Merkezi"

        out.append({
            "id": f"gh:ror:{ror_code}",
            "name": chosen_name,
            "clean_name": chosen_name,
            "segment": seg,
            "category": cat_lbl,
            "city": city,
            "district": "",
            "address": f"ROR ID: {ror_code}",
            "lat": lat,
            "lon": lon,
            "website": web,
            "phones": [],
            "emails": [],
            "source": "github:ror_tr_research_corps",
            "repo_id": "ror_tr_research_corps",
            "confidence": 0.94,
        })
    return out


def _fetch_ror_tr_pages(max_pages: int = 8, timeout: float = 15.0) -> List[Dict[str, Any]]:
    all_items: List[Dict[str, Any]] = []
    for pg in range(1, max_pages + 1):
        u = f"https://api.ror.org/v2/organizations?query.advanced=locations.geonames_details.country_code:TR&page={pg}"
        txt = _fetch_url_text(u, timeout=timeout)
        data = json.loads(txt)
        batch = data.get("items") or []
        if not isinstance(batch, list) or not batch:
            break
        all_items.extend(batch)
        if len(batch) < 20:
            break
    return parse_ror_tr_organizations_json(all_items)


def parse_eventthing_tr_hotels_csv(csv_text: str) -> List[Dict[str, Any]]:
    """Parse eventthing-ai/venue-library `hotels.public.csv` for Turkish 4 & 5-star congress/resort hotels."""
    out: List[Dict[str, Any]] = []
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    for r in reader:
        if str(r.get("country") or "").strip() not in ("Türkiye", "Turkey", "TR"):
            continue
        if str(r.get("status") or "").strip().lower() == "closed":
            continue
        name = " ".join(str(r.get("name_en") or r.get("name_zh") or "").split()).strip()
        if not name:
            continue
        city = _normalize_tr_province(r.get("city") or "") or "İstanbul"
        stars = str(r.get("star_rating") or "5").strip()
        bgroup = " ".join(str(r.get("brand_group") or "").split()).strip()
        web = _normalize_http_url(r.get("website"))
        addr = " ".join(str(r.get("address_en") or "").split()).strip()
        hid = str(r.get("id") or _fold(f"{name}-{city}")[:32])
        out.append({
            "id": f"gh:hotel:{hid}",
            "name": name,
            "clean_name": name,
            "segment": "hotel_congress_venue",
            "category": f"{stars}★ Kongre & Kurumsal Otel" + (f" · {bgroup}" if bgroup else ""),
            "city": city,
            "district": "",
            "address": addr,
            "website": web,
            "phones": [],
            "emails": [],
            "source": "github:eventthing_hotels_venues",
            "repo_id": "eventthing_hotels_venues",
            "confidence": 0.95,
        })
    return out


# ---------------------------------------------------------------------------
# Live GitHub Fetch + 1.73M SQLite Cross-Enrichment & Indexing
# ---------------------------------------------------------------------------
def _fetch_url_text(url: str, timeout: float = 20.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Haritalar-Tier0-CommercialBuyerEngine/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def sync_github_commercial_repositories(
    db_path: pathlib.Path | str,
    timeout: float = 22.0,
) -> Dict[str, Any]:
    """Download verified Turkish GitHub corporate datasets, cross-enrich with 1.73M DB, and upsert into SQLite."""
    t0 = time.perf_counter()
    p = pathlib.Path(db_path)
    if not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)

    fetch_targets = {
        "pykap_bist": _REPO_BY_ID["pykap_bist"]["raw_url"],
        "bist_symbols": _REPO_BY_ID["bist_symbols"]["raw_url"],
        "turkclinics_health_tourism": _REPO_BY_ID["turkclinics_health_tourism"]["raw_url"],
        "tr_hospitals_json": _REPO_BY_ID["tr_hospitals_json"]["raw_url"],
        "bddk_turkish_banks": _REPO_BY_ID["bddk_turkish_banks"]["raw_url"],
        "commondata_tr_nace_banks": _REPO_BY_ID["commondata_tr_nace_banks"]["raw_url"],
        "turkiye_avm_listesi": _REPO_BY_ID["turkiye_avm_listesi"]["raw_url"],
        "tr_universities_json": _REPO_BY_ID["tr_universities_json"]["raw_url"],
        "turkiye_brand_db": _REPO_BY_ID["turkiye_brand_db"]["raw_url"],
        "eventthing_hotels_venues": _REPO_BY_ID["eventthing_hotels_venues"]["raw_url"],
    }

    raw_blobs: Dict[str, str] = {}
    errors: Dict[str, str] = {}
    ror_records: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        futs = {pool.submit(_fetch_url_text, u, timeout): k for k, u in fetch_targets.items()}
        fut_ror = pool.submit(_fetch_ror_tr_pages, 10, min(14.0, timeout))
        for fut in concurrent.futures.as_completed(futs):
            k = futs[fut]
            try:
                raw_blobs[k] = fut.result()
            except Exception as exc:
                errors[k] = str(exc)
        try:
            ror_records = fut_ror.result()
        except Exception as exc:
            errors["ror_tr_research_corps"] = str(exc)

    parsed_records: List[Dict[str, Any]] = []
    counts_by_repo: Dict[str, int] = {}

    def _collect(repo_key: str, items: List[Dict[str, Any]]) -> None:
        counts_by_repo[repo_key] = len(items)
        parsed_records.extend(items)

    if "pykap_bist" in raw_blobs:
        _collect("pykap_bist", parse_pykap_bist_json(json.loads(raw_blobs["pykap_bist"])))
    if "bist_symbols" in raw_blobs:
        _collect("bist_symbols", parse_bist_symbols_json(json.loads(raw_blobs["bist_symbols"])))
    if "turkclinics_health_tourism" in raw_blobs:
        _collect("turkclinics_health_tourism", parse_turkclinics_csv(raw_blobs["turkclinics_health_tourism"]))
    if "tr_hospitals_json" in raw_blobs:
        _collect("tr_hospitals_json", parse_tr_hospitals_json(json.loads(raw_blobs["tr_hospitals_json"]), private_only=True))
    if "bddk_turkish_banks" in raw_blobs:
        _collect("bddk_turkish_banks", parse_turkish_banks_json(json.loads(raw_blobs["bddk_turkish_banks"])))
    if "commondata_tr_nace_banks" in raw_blobs:
        _collect("commondata_tr_nace_banks", parse_commondata_tr_banks_csv(raw_blobs["commondata_tr_nace_banks"]))
    if "turkiye_avm_listesi" in raw_blobs:
        _collect("turkiye_avm_listesi", parse_turkiye_avm_json(json.loads(raw_blobs["turkiye_avm_listesi"])))
    if "tr_universities_json" in raw_blobs:
        _collect("tr_universities_json", parse_tr_universities_json(json.loads(raw_blobs["tr_universities_json"])))
    if "turkiye_brand_db" in raw_blobs:
        _collect("turkiye_brand_db", parse_turkiye_brand_db_json(json.loads(raw_blobs["turkiye_brand_db"])))
    if "eventthing_hotels_venues" in raw_blobs:
        _collect("eventthing_hotels_venues", parse_eventthing_tr_hotels_csv(raw_blobs["eventthing_hotels_venues"]))
    if ror_records:
        _collect("ror_tr_research_corps", ror_records)

    # Also pull TİTCK / İEİS / AİFD Turkish pharma registry if pharma_health_engine is present
    if _pharma is not None:
        try:
            ph_reg = _pharma.load_or_refresh_tr_pharma_registry(force_refresh=False, include_ilaclardb=True)
            ph_items: List[Dict[str, Any]] = []
            for idx, pr in enumerate(ph_reg):
                nm = str(pr.get("company_name") or "").strip()
                if not nm:
                    continue
                city = _normalize_tr_province(pr.get("city") or "İstanbul") or "İstanbul"
                raw_cat = str(pr.get("category") or "İlaç ve Biyoteknoloji Sanayi")
                f_ph_check = _fold(f"{nm} {raw_cat}")
                is_hosp_entry = any(
                    hk in f_ph_check for hk in ("hastane", "hospital", "saglik grubu", "tip merkezi", "poliklinik", "klinik")
                ) and not any(pk in f_ph_check for pk in ("ilac", "pharma", "farma", "biotech", "biyoteknoloji", "ecza"))
                ph_items.append({
                    "id": f"gh:{'trhosp_grp' if is_hosp_entry else 'titck'}:{re.sub(r'[^a-z0-9]+', '-', _fold(nm))[:40].strip('-') or idx}",
                    "name": nm,
                    "clean_name": nm,
                    "segment": "private_hospital_health_tourism" if is_hosp_entry else "pharma_congress",
                    "category": "Özel Hastane & Sağlık Grubu" if is_hosp_entry else raw_cat,
                    "city": city,
                    "district": "",
                    "address": str(pr.get("address") or ""),
                    "website": _normalize_http_url(pr.get("website")),
                    "phones": [x for x in (_normalize_tr_phone(ph) for ph in (pr.get("phones") or [])) if x],
                    "emails": [str(e).strip().lower() for e in (pr.get("emails") or []) if catalog.is_usable_commercial_email(str(e))],
                    "source": "github:tr_hospitals_json" if is_hosp_entry else "github:titck_ilaclardb",
                    "repo_id": "tr_hospitals_json" if is_hosp_entry else "titck_ilaclardb",
                    "confidence": 0.97,
                })
            _collect("titck_ilaclardb", ph_items)
        except Exception as exc:
            errors["titck_ilaclardb"] = str(exc)

    upserted = 0
    cross_enriched = 0
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    con = sqlite3.connect(str(p), timeout=30.0)
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA busy_timeout=30000")
        con.executescript(catalog.SCHEMA)
        con.execute(
            "CREATE INDEX IF NOT EXISTS places_github_source ON places(source) "
            "WHERE source LIKE 'github:%' OR source IN ('ieis','aifd','titck')"
        )
        has_fts = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name='places_fts'").fetchone())
        has_ins_trig = bool(
            con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='trigger' AND tbl_name='places' AND sql LIKE '%places_fts%'"
            ).fetchone()
        )

        # Build fast lookup over existing rich Turkish records with contacts/websites for instant cross-enrichment
        existing_by_brand: Dict[str, Tuple[str, List[str], List[str]]] = {}
        stop_corp = frozenset({
            "anonim", "sirketi", "limited", "sanayi", "ticaret", "ve", "as", "ltd", "sti",
            "holding", "grup", "group", "turkiye", "ozel", "hastanesi", "universitesi", "avm",
        })
        for nm, web, raw_em, raw_ph in con.execute(
            "SELECT p.name, p.website, m.emails, m.phones "
            "FROM places p JOIN place_meta m ON m.place_id = p.id "
            "WHERE (p.website != '' OR m.emails != '[]' OR m.phones != '[]') "
            "AND p.region LIKE '%Türkiye%' LIMIT 250000"
        ):
            toks = [t for t in _fold(nm).split() if len(t) >= 3 and t not in stop_corp]
            if not toks:
                continue
            bkey = " ".join(toks[:2])
            if bkey not in existing_by_brand:
                ems = catalog._loads_list(raw_em) if raw_em else []
                phs = catalog._loads_list(raw_ph) if raw_ph else []
                existing_by_brand[bkey] = (str(web or ""), ems, phs)

        with con:
            for rec in parsed_records:
                clean_nm = rec.get("clean_name") or rec["name"]
                toks = [t for t in _fold(clean_nm).split() if len(t) >= 3 and t not in stop_corp]
                bkey = " ".join(toks[:2]) if toks else ""
                ex_match = existing_by_brand.get(bkey) if bkey else None

                web = rec.get("website") or ""
                ems = list(rec.get("emails") or [])
                phs = list(rec.get("phones") or [])
                if ex_match:
                    ex_web, ex_ems, ex_phs = ex_match
                    if (not web or "kap.org.tr" in web) and ex_web:
                        web = ex_web
                    if not ems and ex_ems:
                        ems = prioritize_procurement_emails(ex_ems, web)[:6]
                    else:
                        ems = prioritize_procurement_emails(ems, web)[:6]
                    if not phs and ex_phs:
                        phs = list(ex_phs)[:4]
                    if ex_web or ex_ems or ex_phs:
                        cross_enriched += 1

                seg_info = BUYER_SEGMENTS.get(rec["segment"], BUYER_SEGMENTS["bist_holding_plaza"])
                prod_tags = " ".join(seg_info["products"])
                city = rec["city"] or "İstanbul"
                region = f"{city}, Türkiye"
                search_blob = " " + _fold(
                    f"{rec['name']} {rec['category']} {seg_info['label']} {prod_tags} kahve hucresi karsilama bankosu {city} turkiye"
                ) + " "
                prov_json = json.dumps(
                    [{"dataset": rec["source"], "segment": rec["segment"], "kap": rec.get("website") if "kap.org.tr" in str(rec.get("website")) else ""}],
                    ensure_ascii=False,
                )

                con.execute(
                    """INSERT INTO places(id,name,category,search_text,region,address,lat,lon,website,confidence,operating,source,imported,provenance)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(id) DO UPDATE SET
                         name=excluded.name,
                         category=excluded.category,
                         search_text=excluded.search_text,
                         region=excluded.region,
                         address=CASE WHEN excluded.address != '' THEN excluded.address ELSE places.address END,
                         website=CASE WHEN excluded.website != '' THEN excluded.website ELSE places.website END,
                         confidence=excluded.confidence,
                         source=excluded.source,
                         provenance=excluded.provenance""",
                    (
                        rec["id"],
                        rec["name"],
                        rec["category"],
                        search_blob,
                        region,
                        rec.get("address") or "",
                        float(rec.get("lat") or 39.0),
                        float(rec.get("lon") or 35.0),
                        web,
                        float(rec.get("confidence") or 0.92),
                        "open",
                        rec["source"],
                        now_iso,
                        prov_json,
                    ),
                )
                con.execute(
                    """INSERT INTO place_meta(place_id,province,district,emails,phones)
                       VALUES(?,?,?,?,?)
                       ON CONFLICT(place_id) DO UPDATE SET
                         province=excluded.province,
                         district=CASE WHEN excluded.district != '' THEN excluded.district ELSE place_meta.district END,
                         emails=CASE WHEN excluded.emails != '[]' THEN excluded.emails ELSE place_meta.emails END,
                         phones=CASE WHEN excluded.phones != '[]' THEN excluded.phones ELSE place_meta.phones END""",
                    (
                        rec["id"],
                        city,
                        rec.get("district") or "",
                        json.dumps(prioritize_procurement_emails(ems, web)[:6], ensure_ascii=False),
                        json.dumps(sorted(set(phs)), ensure_ascii=False),
                    ),
                )
                if has_fts and not has_ins_trig:
                    rid_row = con.execute("SELECT rowid FROM places WHERE id=?", (rec["id"],)).fetchone()
                    if rid_row:
                        con.execute("DELETE FROM places_fts WHERE rowid=?", (rid_row[0],))
                        con.execute("INSERT INTO places_fts(rowid, search_text) VALUES(?, ?)", (rid_row[0], search_blob))
                upserted += 1
    finally:
        con.close()

    with _BUYER_QUERY_CACHE_LOCK:
        _BUYER_QUERY_CACHE.clear()
    if hasattr(catalog, "_PORTFOLIO_CACHE") and hasattr(catalog, "_CATALOG_CACHE_LOCK"):
        with catalog._CATALOG_CACHE_LOCK:
            catalog._PORTFOLIO_CACHE.clear()

    summary = {
        "synced_at": now_iso,
        "total_parsed": len(parsed_records),
        "upserted": upserted,
        "cross_enriched_with_1_73m": cross_enriched,
        "counts_by_repo": counts_by_repo,
        "errors": errors,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }
    try:
        (p.parent / "commercial_github_sync_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError:
        LOGGER.debug("Could not write sync summary file", exc_info=True)
    return summary


# ---------------------------------------------------------------------------
# High-Speed Commercial Buyer Query & Payment-Intent Scorer
# ---------------------------------------------------------------------------
def get_github_repositories_catalog(db_path: Optional[pathlib.Path | str] = None) -> Dict[str, Any]:
    """Return all 12 verified Turkish/Global GitHub repositories with live indexed counts."""
    indexed_counts: Dict[str, int] = {}
    sync_meta: Dict[str, Any] = {}
    if db_path:
        p = pathlib.Path(db_path)
        meta_file = p.parent / "commercial_github_sync_summary.json"
        if meta_file.is_file():
            try:
                sync_meta = json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                sync_meta = {}
        if p.is_file() and p.stat().st_size > 0:
            con = sqlite3.connect(str(p), timeout=5.0)
            try:
                for src, cnt in con.execute(
                    "SELECT source, count(*) FROM places "
                    "WHERE source LIKE 'github:%' OR source IN ('ieis','aifd','titck') GROUP BY source"
                ):
                    rk = str(src).partition(":")[2] if str(src).startswith("github:") else "titck_ilaclardb"
                    indexed_counts[rk] = indexed_counts.get(rk, 0) + int(cnt)
            except sqlite3.Error:
                LOGGER.debug("GitHub count query skipped", exc_info=True)
            finally:
                con.close()

    repos_out: List[Dict[str, Any]] = []
    for repo in VERIFIED_TR_GITHUB_REPOS:
        rid = repo["id"]
        repos_out.append({
            **repo,
            "indexed_in_db": indexed_counts.get(rid, 0),
        })
    return {
        "repositories": repos_out,
        "products": list(COMMERCIAL_PRODUCTS.values()),
        "segments": [
            {
                "id": seg["id"],
                "label": seg["label"],
                "products": seg["products"],
                "departments": seg["departments"],
                "estimated_scope": seg["estimated_scope"],
            }
            for seg in BUYER_SEGMENTS.values()
        ],
        "last_sync": sync_meta,
    }


def score_commercial_buyer(
    name: str,
    category: str,
    source: str,
    website: str,
    emails: Sequence[str],
    phones: Sequence[str],
    forced_segment: str = "",
) -> Dict[str, Any]:
    """Compute 0-100 payment-intent & commercial fit-out score, recommended products, and buyer unit."""
    f_nm_only = _fold(name)
    is_clear_hospital = any(
        hk in f_nm_only for hk in ("hastane", "hospital", "saglik grubu", "tip merkezi", "klinik", "medical park", "medicana", "memorial", "acibadem")
    ) and not any(pk in f_nm_only for pk in ("ilac", "pharma", "farma", "biotech", "biyoteknoloji", "ecza"))

    seg_id = forced_segment if forced_segment in BUYER_SEGMENTS else classify_bist_or_corporate_segment(name, category)
    if is_clear_hospital and seg_id == "pharma_congress":
        seg_id = "private_hospital_health_tourism"
    if not seg_id or seg_id not in BUYER_SEGMENTS:
        seg_id = "bist_holding_plaza"
    seg = BUYER_SEGMENTS[seg_id]

    score = int(seg["base_budget_score"])
    f_all = _fold(f"{name} {category}")
    src_str = str(source or "")

    is_gh = src_str.startswith("github:") or src_str in ("ieis", "aifd", "titck")
    repo_id = src_str.partition(":")[2] if src_str.startswith("github:") else ("titck_ilaclardb" if src_str in ("ieis", "aifd", "titck") else "")
    if is_clear_hospital and repo_id == "titck_ilaclardb":
        repo_id = "tr_hospitals_json"
    repo_meta = _REPO_BY_ID.get(repo_id)

    if is_gh:
        score += 12
    if "bist:" in name.lower() or repo_id in ("pykap_bist", "bddk_turkish_banks", "titck_ilaclardb"):
        score += 8
    if catalog.is_efatura_company(name, emails):
        score += 6

    has_corp_mail = any(
        "@" in em and em.partition("@")[2].lower() not in (
            "gmail.com", "hotmail.com", "yahoo.com", "outlook.com", "yandex.com", "yandex.com.tr", "icloud.com", "mynet.com"
        )
        for em in emails
    )
    if emails and phones:
        score += 10
    elif emails or phones:
        score += 5
    if has_corp_mail:
        score += 4
    if website and "kap.org.tr" not in website:
        score += 3

    # High-repeat / multi-branch multiplier
    if seg_id in ("fitout_architect_ocs_channel", "pharma_congress", "bist_holding_plaza", "bank_finance_law_hq") or any(
        w in f_all for w in ("holding", "zincir", "grup", "genel mudurluk", "5*", "5 yildiz", "vakif universite", "osb")
    ):
        score += 4

    final_score = min(100, max(40, score))
    if final_score >= 86:
        budget_tier = "Tier-A+ Ultra Bütçe (Çoklu Ünite / Seri)"
    elif final_score >= 74:
        budget_tier = "Tier-A Yüksek Kurumsal Bütçe"
    else:
        budget_tier = "Tier-B Ticari Proje Bütçesi"

    prod_objs = [
        {"id": pid, "short": COMMERCIAL_PRODUCTS[pid]["short"], "label": COMMERCIAL_PRODUCTS[pid]["label"]}
        for pid in seg["products"]
        if pid in COMMERCIAL_PRODUCTS
    ]
    clean_company = re.sub(r"\s*\(BIST:\s*[A-Z0-9]+\)\s*", "", name).strip()
    cat_clean = re.sub(r"\s+", " ", str(category or "").replace("_", " ")).strip()
    scope_specific = (
        f"{cat_clean} — {seg['estimated_scope']}"
        if cat_clean and _fold(cat_clean) not in _fold(seg["estimated_scope"])
        else seg["estimated_scope"]
    )
    return {
        "segment_id": seg_id,
        "segment_label": seg["label"],
        "payment_intent_score": final_score + (3 if any(is_procurement_email(e) for e in emails) and final_score <= 97 else 0),
        "budget_tier": budget_tier,
        "recommended_products": prod_objs,
        "product_ids": list(seg["products"]),
        "target_departments": seg["departments"],
        "estimated_scope": scope_specific,
        "is_github_verified": is_gh,
        "github_badge": repo_meta["badge"] if repo_meta else ("GH:TİTCK/İEİS" if is_gh else ""),
        "github_repo_url": repo_meta["repo_url"] if repo_meta else "",
        "harvest_query": f"{clean_company} {seg['harvest_dept']}".strip(),
    }


def query_commercial_buyers(
    store: Any,
    product: str = "",
    segment: str = "",
    source_filter: str = "all",
    province: str = "",
    contact_mode: str = "all",
    search_q: str = "",
    offset: int = 0,
    limit: int = 100,
) -> Dict[str, Any]:
    """Query high-payment-intent Turkish commercial buyers across 12 GitHub datasets + 1.73M SQLite FTS5."""
    t0 = time.perf_counter()
    offset_i = max(0, int(offset))
    limit_i = max(1, min(500, int(limit)))
    prod_clean = str(product or "").strip()
    seg_clean = str(segment or "").strip()
    src_clean = str(source_filter or "all").strip()
    prov_clean = _normalize_tr_province(province) if province and province not in ("__all__", "Tüm Türkiye") else ""
    q_fold = _fold(search_q)

    db_path_obj = getattr(store, "path", None)
    db_sig = ""
    if db_path_obj:
        dp = pathlib.Path(str(db_path_obj))
        try:
            st_db = dp.stat()
            wal_p = dp.with_name(dp.name + "-wal")
            st_wal = wal_p.stat() if wal_p.exists() else None
            db_sig = f"{st_db.st_size}:{st_db.st_mtime_ns}:{st_wal.st_size if st_wal else 0}:{st_wal.st_mtime_ns if st_wal else 0}"
        except OSError:
            db_sig = ""

    with store.db() as c:
        sig = db_sig or str(c.execute("SELECT coalesce(max(rowid), 0) FROM places").fetchone()[0])
        cache_key = (
            str(getattr(store, "path", id(store))),
            sig,
            prod_clean,
            seg_clean,
            src_clean,
            prov_clean,
            contact_mode,
            q_fold,
            offset_i,
            limit_i,
        )
        with _BUYER_QUERY_CACHE_LOCK:
            cached = _BUYER_QUERY_CACHE.get(cache_key)
            if cached is not None:
                return dict(cached)

        clauses: List[str] = ["(p.region LIKE '%, Türkiye' OR p.region = 'Türkiye')"]
        args: List[Any] = []

        if prov_clean:
            clauses.append("(p.region = ? OR m.province = ?)")
            args.extend([f"{prov_clean}, Türkiye", prov_clean])

        if src_clean == "github_only":
            base_sql = (
                "SELECT p.id, p.name, p.category, p.region, p.address, p.website, "
                "p.confidence, p.source, p.provenance, m.province, m.district, m.emails, m.phones "
                "FROM places p LEFT JOIN place_meta m ON m.place_id = p.id "
                "WHERE (p.source LIKE 'github:%' OR p.source IN ('ieis','aifd','titck')) "
                "AND (p.region LIKE '%, Türkiye' OR p.region = 'Türkiye')"
            )
            q_args: List[Any] = []
            if prov_clean:
                base_sql += " AND (p.region = ? OR m.province = ?)"
                q_args.extend([f"{prov_clean}, Türkiye", prov_clean])
            if q_fold:
                base_sql += " AND p.search_text LIKE ?"
                q_args.append(f"%{q_fold}%")
        elif src_clean in _REPO_BY_ID:
            if src_clean == "titck_ilaclardb":
                base_sql = (
                    "SELECT p.id, p.name, p.category, p.region, p.address, p.website, "
                    "p.confidence, p.source, p.provenance, m.province, m.district, m.emails, m.phones "
                    "FROM places p LEFT JOIN place_meta m ON m.place_id = p.id "
                    "WHERE (p.source = 'github:titck_ilaclardb' OR p.source IN ('ieis','aifd','titck')) "
                    "AND (p.region LIKE '%, Türkiye' OR p.region = 'Türkiye')"
                )
                q_args = []
            else:
                base_sql = (
                    "SELECT p.id, p.name, p.category, p.region, p.address, p.website, "
                    "p.confidence, p.source, p.provenance, m.province, m.district, m.emails, m.phones "
                    "FROM places p LEFT JOIN place_meta m ON m.place_id = p.id "
                    "WHERE p.source = ? AND (p.region LIKE '%, Türkiye' OR p.region = 'Türkiye')"
                )
                q_args = [f"github:{src_clean}"]
            if prov_clean:
                base_sql += " AND (p.region = ? OR m.province = ?)"
                q_args.extend([f"{prov_clean}, Türkiye", prov_clean])
            if q_fold:
                base_sql += " AND p.search_text LIKE ?"
                q_args.append(f"%{q_fold}%")
        else:
            if seg_clean and seg_clean in BUYER_SEGMENTS:
                cat_expr = BUYER_SEGMENTS[seg_clean]["catalog_query"]
            elif prod_clean in COMMERCIAL_PRODUCTS:
                matching_segs = [s for s in BUYER_SEGMENTS.values() if prod_clean in s["products"]]
                cat_expr = "|".join(s["catalog_query"] for s in matching_segs)
            else:
                cat_expr = (
                    "ilaç|biyoteknoloji|holding|organize sanayi|özel hastane|otel|avm|banka|"
                    "veri merkezi|yazılım|otomotiv sanayi|demir çelik|petrokimya|savunma sanayi|mimar"
                )
            t_list = catalog.terms(cat_expr)
            extra_filter = ""
            extra_args: List[Any] = []
            if prov_clean:
                extra_filter += " AND (p.region = ? OR m.province = ?)"
                extra_args.extend([f"{prov_clean}, Türkiye", prov_clean])
            if q_fold:
                extra_filter += " AND p.search_text LIKE ?"
                extra_args.append(f"%{q_fold}%")

            if t_list and catalog.HAS_FTS5:
                # Indexed UNION avoids full 1.73M table scan caused by OR across source + FTS5
                fts_expr = catalog._fts_match_expression(t_list[:48])
                base_sql = (
                    "SELECT p.id, p.name, p.category, p.region, p.address, p.website, "
                    "p.confidence, p.source, p.provenance, m.province, m.district, m.emails, m.phones "
                    "FROM ("
                    "  SELECT rowid AS rid FROM places WHERE source LIKE 'github:%' OR source IN ('ieis','aifd','titck') "
                    "  UNION "
                    "  SELECT rowid AS rid FROM places_fts WHERE places_fts MATCH ?"
                    ") cand "
                    "JOIN places p ON p.rowid = cand.rid "
                    "LEFT JOIN place_meta m ON m.place_id = p.id "
                    "WHERE (p.region LIKE '%, Türkiye' OR p.region = 'Türkiye')"
                    + extra_filter
                )
                q_args = [fts_expr, *extra_args]
            else:
                base_sql = (
                    "SELECT p.id, p.name, p.category, p.region, p.address, p.website, "
                    "p.confidence, p.source, p.provenance, m.province, m.district, m.emails, m.phones "
                    "FROM places p LEFT JOIN place_meta m ON m.place_id = p.id "
                    "WHERE (p.region LIKE '%, Türkiye' OR p.region = 'Türkiye')"
                    + extra_filter
                )
                q_args = extra_args

        excluded = {r[0] for r in c.execute("SELECT email FROM suppression")}
        extra_emails: Dict[str, Set[str]] = {}
        for pid, em in c.execute(
            "SELECT l.place_id, t.email FROM place_jobs l JOIN contacts t ON t.job_id=l.job_id "
            "WHERE t.mx NOT IN ('nxdomain', 'null_mx')"
        ):
            if em not in excluded:
                extra_emails.setdefault(pid, set()).add(em)
        extra_phones: Dict[str, Set[str]] = {}
        for pid, ph in c.execute("SELECT l.place_id, t.phone FROM place_jobs l JOIN job_phones t ON t.job_id=l.job_id"):
            extra_phones.setdefault(pid, set()).add(ph)

        prev_rf = c.row_factory
        c.row_factory = None
        total = gh_count = coffee_cnt = desk_cnt = congress_cnt = both_cnt = 0
        prov_counts: Dict[str, int] = {}
        seg_counts: Dict[str, int] = {}
        target_k = offset_i + limit_i
        top_heap: List[Tuple[Any, ...]] = []

        try:
            cur = c.execute(base_sql, q_args)
            for idx, r in enumerate(cur):
                pid, name, cat, reg, addr, web, conf, src, prov_raw, prov, dist, raw_em, raw_ph = r
                f_nc = _fold(f"{name} {cat}")

                # Suppress low-budget/irrelevant noise (pest control, neighborhood retail pharmacies, rural ASMs)
                if any(bad in f_nc for bad in ("ilaclama", "bocek", "hasere", "pest control", "aile sagligi merkezi", "saglik ocagi")):
                    continue
                if any(ek in f_nc for ek in ("eczane", "eczanesi", "drugstore")) and not any(
                    ok in f_nc for ok in ("ecza deposu", "ilac", "pharma", "farma", "biotech", "holding", "sanayi")
                ):
                    continue

                forced_seg = ""
                if prov_raw and str(src).startswith("github:"):
                    try:
                        p_arr = json.loads(prov_raw)
                        if isinstance(p_arr, list) and p_arr and isinstance(p_arr[0], dict):
                            forced_seg = str(p_arr[0].get("segment") or "")
                    except Exception:
                        forced_seg = ""

                ems_set = set(catalog._loads_list(raw_em)) if raw_em and raw_em != "[]" else set()
                if pid in extra_emails:
                    ems_set |= extra_emails[pid]
                ems = prioritize_procurement_emails(ems_set - excluded, web or "")

                phs_set = set(catalog._loads_list(raw_ph)) if raw_ph and raw_ph != "[]" else set()
                if pid in extra_phones:
                    phs_set |= extra_phones[pid]
                phs = sorted(phs_set)

                intel = score_commercial_buyer(name, cat, src, web or "", ems, phs, forced_segment=forced_seg)
                if seg_clean and intel["segment_id"] != seg_clean:
                    continue
                if prod_clean and prod_clean not in intel["product_ids"]:
                    continue

                he, hp = bool(ems), bool(phs)
                if contact_mode == "both" and not (he and hp):
                    continue
                if contact_mode == "email" and not he:
                    continue
                if contact_mode == "phone" and not hp:
                    continue
                if contact_mode == "tier_a_plus" and intel["payment_intent_score"] < 86:
                    continue

                total += 1
                if intel["is_github_verified"]:
                    gh_count += 1
                if "kahve_hucresi" in intel["product_ids"]:
                    coffee_cnt += 1
                if "karsilama_bankosu" in intel["product_ids"]:
                    desk_cnt += 1
                if "kongre_fuar_stand" in intel["product_ids"]:
                    congress_cnt += 1
                if he and hp:
                    both_cnt += 1

                city_lbl = prov or _normalize_tr_province(str(reg).split(",")[0]) or "İstanbul"
                prov_counts[city_lbl] = prov_counts.get(city_lbl, 0) + 1
                seg_counts[intel["segment_id"]] = seg_counts.get(intel["segment_id"], 0) + 1

                has_proc_em = int(bool(ems) and is_procurement_email(ems[0]))
                rank_key = (
                    int(he and hp and (intel["is_github_verified"] or has_proc_em)),
                    has_proc_em,
                    intel["payment_intent_score"],
                    int(he and hp),
                    int(intel["is_github_verified"]),
                    int(he),
                    int(hp),
                    int(bool(web)),
                    float(conf or 0.0),
                )
                entry = (rank_key, -idx, r, ems, phs, city_lbl, intel)
                if len(top_heap) < target_k:
                    heapq.heappush(top_heap, entry)
                elif entry > top_heap[0]:
                    heapq.heapreplace(top_heap, entry)
        finally:
            c.row_factory = prev_rf

        top_heap.sort(reverse=True)
        rows_out: List[Dict[str, Any]] = []
        for _, _, r, ems, phs, city_lbl, intel in top_heap[offset_i:target_k]:
            pid, name, cat, reg, addr, web, conf, src, _, _, dist, _, _ = r
            wa_num = next((ph for ph in phs if catalog.is_whatsapp_phone(ph)), "")
            nace_code, nace_title = catalog.resolve_nace(cat, name)
            rows_out.append({
                "id": pid,
                "name": name,
                "category": str(cat or "").replace("_", " "),
                "city": city_lbl,
                "district": dist or "",
                "address": addr or "",
                "website": web or "",
                "emails": ems,
                "phones": phs,
                "whatsapp_url": catalog.whatsapp_url(wa_num) if wa_num else "",
                "nace_code": nace_code,
                "nace_title": nace_title,
                "source": src,
                **intel,
            })

    result = {
        "total": total,
        "github_verified": gh_count,
        "coffee_pod_buyers": coffee_cnt,
        "reception_desk_buyers": desk_cnt,
        "congress_spenders": congress_cnt,
        "with_both_contacts": both_cnt,
        "top_provinces": sorted(prov_counts.items(), key=lambda kv: kv[1], reverse=True)[:16],
        "segment_counts": seg_counts,
        "rows": rows_out,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }
    with _BUYER_QUERY_CACHE_LOCK:
        if len(_BUYER_QUERY_CACHE) >= 64:
            _BUYER_QUERY_CACHE.clear()
        _BUYER_QUERY_CACHE[cache_key] = result
    return dict(result)


# ---------------------------------------------------------------------------
# Excel (.xlsx) & CSV Export for Commercial Fit-Out Buyers
# ---------------------------------------------------------------------------
def _safe_cell(val: Any) -> str:
    s = str(val if val is not None else "").strip()
    if s.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + s
    return s


def export_commercial_buyers_csv_bytes(rows: Sequence[Dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow([
        "Kurum / Fabrika / Plaza",
        "Ödeme Gücü Skoru",
        "Bütçe Sınıfı",
        "Hedef Sektör",
        "Önerilen Ticari Ürünler",
        "Tahmini Proje / Ünite Kapsamı",
        "Hedef Karar Verici Birim",
        "İl",
        "İlçe",
        "Telefonlar",
        "WhatsApp",
        "Kurumsal E-postalar",
        "Web Sitesi / KAP",
        "NACE Kodu",
        "GitHub / Veri Kaynağı",
    ])
    for r in rows:
        prods = " | ".join(p.get("short", "") for p in (r.get("recommended_products") or []))
        writer.writerow([
            _safe_cell(r.get("name")),
            str(r.get("payment_intent_score", "")),
            _safe_cell(r.get("budget_tier")),
            _safe_cell(r.get("segment_label")),
            _safe_cell(prods),
            _safe_cell(r.get("estimated_scope")),
            _safe_cell(r.get("target_departments")),
            _safe_cell(r.get("city")),
            _safe_cell(r.get("district")),
            _safe_cell(", ".join(r.get("phones") or [])),
            _safe_cell(r.get("whatsapp_url")),
            _safe_cell(", ".join(r.get("emails") or [])),
            _safe_cell(r.get("website")),
            _safe_cell(r.get("nace_code")),
            _safe_cell(r.get("github_badge") or r.get("source")),
        ])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def export_commercial_buyers_xlsx(rows: Sequence[Dict[str, Any]], dest_path: pathlib.Path | str) -> None:
    if _xlsxwriter is None:
        pathlib.Path(dest_path).write_bytes(export_commercial_buyers_csv_bytes(rows))
        return
    wb = _xlsxwriter.Workbook(str(dest_path))
    ws = wb.add_worksheet("Ticari Urun Alicilari")
    hdr_fmt = wb.add_format({"bold": True, "bg_color": "#0F172A", "font_color": "#FFFFFF", "border": 1})
    cell_fmt = wb.add_format({"border": 1, "valign": "top"})
    headers = [
        "Kurum / Fabrika / Plaza",
        "Ödeme Gücü (0-100)",
        "Bütçe Sınıfı",
        "Sektör",
        "Önerilen Ürünler (Kahve Hücresi / Banko)",
        "Tahmini Ünite Kapsamı",
        "Muhatap Departman",
        "İl",
        "İlçe",
        "Telefonlar",
        "WhatsApp",
        "Kurumsal E-postalar",
        "Web Sitesi",
        "NACE Rev. 2",
        "GitHub / Kaynak",
    ]
    for col, h in enumerate(headers):
        ws.write(0, col, h, hdr_fmt)
        ws.set_column(col, col, 24 if col not in (1, 7, 8, 13) else 14)
    ws.set_column(0, 0, 38)
    ws.set_column(4, 5, 34)

    for r_idx, r in enumerate(rows, start=1):
        prods = " · ".join(p.get("short", "") for p in (r.get("recommended_products") or []))
        vals = [
            _safe_cell(r.get("name")),
            int(r.get("payment_intent_score") or 0),
            _safe_cell(r.get("budget_tier")),
            _safe_cell(r.get("segment_label")),
            _safe_cell(prods),
            _safe_cell(r.get("estimated_scope")),
            _safe_cell(r.get("target_departments")),
            _safe_cell(r.get("city")),
            _safe_cell(r.get("district")),
            _safe_cell(", ".join(r.get("phones") or [])),
            _safe_cell(r.get("whatsapp_url")),
            _safe_cell(", ".join(r.get("emails") or [])),
            _safe_cell(r.get("website")),
            _safe_cell(r.get("nace_code")),
            _safe_cell(r.get("github_badge") or r.get("source")),
        ]
        for col, v in enumerate(vals):
            ws.write(r_idx, col, v, cell_fmt)
    wb.close()
