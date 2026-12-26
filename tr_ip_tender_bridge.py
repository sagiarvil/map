#!/usr/bin/env python3
"""Manual On-Demand Türkiye-IP Hybrid Sync Bridge (Zero Timer / Zero Background Daemon).

Runs ONLY when manually executed by the user from a Türkiye-IP machine:
    python3 tr_ip_tender_bridge.py --target https://haritalar.77.216.202.133.sslip.io

Harvests TR-GeoIP-fenced corporate investment disclosures (KAP BIST facility/hotel/hospital/factory
CAPEX announcements) and local Turkish institutional Doğrudan Temin / hidden-spec pages, then pushes
validated active records to POST /api/industrial/tenders_signals/ingest_bridge.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, List

import direct_procurement_spider as dt_spider

LOGGER = logging.getLogger("tr_ip_tender_bridge")

TR_GEO_BOARDS: tuple[tuple[str, str, str], ...] = (
    ("T.C. Çevre, Şehircilik ve İklim Değişikliği Bakanlığı Duyurular", "Ankara", "https://eced-duyuru.csb.gov.tr/"),
    ("Ankara Büyükşehir Belediyesi İhale Duyuruları", "Ankara", "https://www.ankara.bel.tr/ihale-duyurulari"),
    ("İstanbul Büyükşehir Belediyesi İhale Duyuruları", "İstanbul", "https://ibb.istanbul/gundem/duyurular"),
    ("İzmir Büyükşehir Belediyesi İhaleler", "İzmir", "https://www.izmir.bel.tr/tr/IhaleIlani/Liste"),
)

KAP_INVESTMENT_KEYWORDS: tuple[str, ...] = (
    "yeni fabrika", "yeni tesis", "otel yatirimi", "hastane yatirimi", "kampus",
    "hizmet binasi", "genel mudurluk binasi", "renovasyon", "tadilat", "modernizasyon",
    "kapasite artisi", "yeni magaza", "sube acilisi", "lojistik merkezi",
)


def _ssl_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def harvest_kap_tr_disclosures(timeout_s: float = 8.0) -> List[Dict[str, Any]]:
    """Fetches public KAP BIST disclosures from a Turkish residential/office IP (₺0 cost)."""
    req = urllib.request.Request(
        "https://www.kap.org.tr/tr/api/disclosures",
        headers={
            "Accept": "application/json",
            "Accept-Language": "tr-TR,tr;q=0.9",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/140.0.0.0 Safari/537.36",
        },
    )
    items: List[Dict[str, Any]] = []
    try:
        with urllib.request.urlopen(req, timeout=timeout_s, context=_ssl_ctx()) as resp:
            payload = json.loads(resp.read().decode("utf-8", "ignore"))
    except Exception as exc:
        LOGGER.info("KAP TR-IP endpoint not reachable from current network (%s)", exc)
        return items

    if not isinstance(payload, list):
        return items

    today_iso = dt.date.today().isoformat()
    for entry in payload[:250]:
        if not isinstance(entry, dict):
            continue
        basic = entry.get("basic") if isinstance(entry.get("basic"), dict) else entry
        comp = str(basic.get("companyName") or basic.get("title") or "").strip()
        subj = str(basic.get("title") or basic.get("subject") or basic.get("summary") or "").strip()
        summary = str(basic.get("summary") or "").strip()
        disc_idx = str(basic.get("disclosureIndex") or "").strip()
        blob = f"{comp} {subj} {summary}"
        f_blob = dt_spider._fold(blob)
        if not comp or not any(k in f_blob for k in KAP_INVESTMENT_KEYWORDS):
            continue
        hidden_items, is_hid = dt_spider.extract_hidden_spec_items(subj, summary)
        off_url = f"https://www.kap.org.tr/tr/Bildirim/{disc_idx}" if disc_idx else "https://www.kap.org.tr/tr/"
        items.append({
            "source_key": "kap_tr_bridge",
            "source_badge": "💼 KAP BIST Yeni Tesis & Yatırım Bildirimi",
            "unique_ref": f"kap_{disc_idx or subj[:80]}",
            "category_type": "ozel_yatirim_kongre",
            "ikn": f"KAP-{disc_idx}" if disc_idx else "KAP-YATIRIM",
            "title": f"{comp} — {subj}"[:200],
            "organization": comp,
            "province": dt_spider.infer_province_from_url_or_text("", blob) or "İstanbul",
            "tender_type": "BIST Özel Sektör Yeni Tesis / Otel / Fabrika Yatırımı",
            "tender_method": "Yatırım Satın Alma & Kurumsal Teklif (RFQ)",
            "tender_date_raw": today_iso,
            "tender_date_iso": today_iso,
            "quantity_summary": summary[:220] or subj,
            "spec_text": f"{subj} {summary}",
            "hidden_spec_items": hidden_items,
            "is_hidden_spec": is_hid,
            "official_url": off_url,
        })
    return items


def harvest_tr_geo_boards(timeout_s: float = 6.5) -> List[Dict[str, Any]]:
    found: List[Dict[str, Any]] = []
    for org, prov, url in TR_GEO_BOARDS:
        try:
            rows = dt_spider._crawl_single_dt_board(org, prov, url, timeout_s=timeout_s)
            found.extend(rows)
        except Exception as exc:
            LOGGER.debug("TR geo board [%s] skipped: %s", url, exc)
    return found


def push_to_haritalar_server(
    target_base: str,
    items: List[Dict[str, Any]],
    bridge_key: str = "",
    timeout_s: float = 20.0,
) -> Dict[str, Any]:
    base = target_base.rstrip("/")
    ctx = _ssl_ctx()
    sess_req = urllib.request.Request(
        f"{base}/api/session",
        headers={"Accept": "application/json", "User-Agent": "HaritalarTrBridge/12.9"},
    )
    with urllib.request.urlopen(sess_req, timeout=timeout_s, context=ctx) as s_resp:
        token = str(json.loads(s_resp.read().decode("utf-8", "ignore")).get("token") or "")

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Local-Token": token,
    }
    if bridge_key:
        headers["X-Bridge-Key"] = bridge_key

    req = urllib.request.Request(
        f"{base}/api/industrial/tenders_signals/ingest_bridge",
        data=json.dumps({"items": items}, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s, context=ctx) as resp:
        return dict(json.loads(resp.read().decode("utf-8", "ignore")))


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manuel Türkiye-IP İhale & KAP Yatırım Senkron Köprüsü (Zamanlayıcısız)")
    parser.add_argument(
        "--target",
        default=os.environ.get("HARITALAR_TARGET_URL", "https://haritalar.77.216.202.133.sslip.io"),
        help="Hedef Haritalar sunucu adresi (varsayılan: canlı VPS veya http://127.0.0.1:8765)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Sunucuya göndermeden yakalanan kayıtları ekrana yazdır")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    collected: List[Dict[str, Any]] = []
    collected.extend(harvest_kap_tr_disclosures())
    collected.extend(harvest_tr_geo_boards())

    # Deduplicate by unique_ref
    dedup: Dict[str, Dict[str, Any]] = {}
    for it in collected:
        ref = re.sub(r"\s+", " ", str(it.get("unique_ref") or it.get("title") or "")).strip()
        if ref and ref not in dedup:
            dedup[ref] = it
    final_items = list(dedup.values())

    if args.dry_run:
        print(json.dumps({"collected": len(final_items), "sample": final_items[:5]}, ensure_ascii=False, indent=2))
        return 0

    if not final_items:
        LOGGER.info("Bu ağ üzerinden gönderilecek yeni TR-IP özel kaydı bulunmadı (0 kayıt).")
        return 0

    res = push_to_haritalar_server(
        args.target,
        final_items,
        bridge_key=os.environ.get("HARITALAR_BRIDGE_KEY", ""),
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
