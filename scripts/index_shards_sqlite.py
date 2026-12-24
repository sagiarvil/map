"""Index all pre-built `.json.gz` CDN shards (1.73M+ rows) into SQLite FTS5 on server/VPS.

Indexes name, category, district, city, region, website domain, AND email addresses inside
`places_fts` so arbitrary department/role queries (`satın alma`, `satinalma@`, `ihracat`,
`ik@`, `tedarik`, `purchasing@`) resolve in <40ms across all 81 TR provinces + Global hubs.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import pathlib
import sqlite3
import sys
import time
import unicodedata

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import SCHEMA as APP_SCHEMA  # noqa: E402
from catalog import SCHEMA as CATALOG_SCHEMA  # noqa: E402

_TR_TRANS = str.maketrans("çğıöşüÇĞIİÖŞÜ", "cgiosuCGIIOSU")


def _fold(val: str) -> str:
    s = unicodedata.normalize("NFKD", (val or "").translate(_TR_TRANS))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return " ".join(s.lower().split())


def build_sqlite_from_shards(shards_dir: pathlib.Path, db_path: pathlib.Path) -> dict[str, int]:
    t0 = time.perf_counter()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = db_path.with_suffix(".building.sqlite3")
    if tmp_db.exists():
        tmp_db.unlink()

    con = sqlite3.connect(str(tmp_db))
    con.execute("PRAGMA journal_mode=OFF")
    con.execute("PRAGMA synchronous=OFF")
    con.execute("PRAGMA temp_store=MEMORY")
    con.execute("PRAGMA cache_size=-131072")
    con.executescript(APP_SCHEMA + "\n" + CATALOG_SCHEMA)

    # Drop triggers during bulk load, rebuild FTS5 once at the end (10x faster)
    for trig in ("places_ai", "places_ad", "places_au"):
        con.execute(f"DROP TRIGGER IF EXISTS {trig}")

    files = sorted(shards_dir.glob("*.json.gz"))
    total_rows = 0
    total_emails = 0
    total_phones = 0
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    for fp in files:
        with gzip.open(fp, "rb") as gz:
            data = json.loads(gz.read())
        city = str(data.get("city") or "")
        region = str(data.get("region") or city)
        cats = data.get("cats") or []
        dists = data.get("dists") or [""]
        rows = data.get("rows") or []

        place_batch = []
        meta_batch = []
        for idx, r in enumerate(rows):
            if not isinstance(r, list) or len(r) < 6:
                continue
            name = str(r[0] or "").strip()
            if not name:
                continue
            cat = str(cats[r[1]]) if isinstance(r[1], int) and r[1] < len(cats) else ""
            dist = str(dists[r[2]]) if isinstance(r[2], int) and r[2] < len(dists) else ""
            web = str(r[3] or "").strip()
            ems = r[4] if isinstance(r[4], list) else []
            phs = r[5] if isinstance(r[5], list) else []
            addr = str(r[6] or "").strip() if len(r) > 6 else ""
            lat = float(r[7]) if len(r) > 7 and r[7] is not None else 0.0
            lon = float(r[8]) if len(r) > 8 and r[8] is not None else 0.0
            conf = float(r[9]) / 100.0 if len(r) > 9 and r[9] is not None else 0.75

            if ems:
                total_emails += len(ems)
            if phs:
                total_phones += len(phs)

            em_tokens = " ".join(
                f"{e} {e.replace('@', ' ').replace('.', ' ').replace('-', ' ')}"
                for e in ems[:6]
            )
            search_text = _fold(f"{name} {cat} {dist} {city} {region} {web} {em_tokens}")
            pid = hashlib.sha1(f"{fp.stem}:{idx}:{name}:{web}".encode("utf-8")).hexdigest()[:24]

            place_batch.append((
                pid, name, cat, search_text, region, addr, lat, lon, web,
                conf, "yes", "cdn_shard", now_iso, fp.name,
            ))
            meta_batch.append((
                pid, city, dist,
                json.dumps(ems, ensure_ascii=False),
                json.dumps(phs, ensure_ascii=False),
            ))
            total_rows += 1

        con.executemany(
            "INSERT OR IGNORE INTO places "
            "(id, name, category, search_text, region, address, lat, lon, website, confidence, operating, source, imported, provenance) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            place_batch,
        )
        con.executemany(
            "INSERT OR IGNORE INTO place_meta (place_id, province, district, emails, phones) VALUES (?, ?, ?, ?, ?)",
            meta_batch,
        )
        con.commit()

    # Rebuild FTS5 index & restore triggers
    con.execute("INSERT INTO places_fts(places_fts) VALUES('rebuild')")
    con.executescript(
        """
        CREATE TRIGGER IF NOT EXISTS places_ai AFTER INSERT ON places BEGIN
         INSERT INTO places_fts(rowid, search_text) VALUES (new.rowid, new.search_text);
        END;
        CREATE TRIGGER IF NOT EXISTS places_ad AFTER DELETE ON places BEGIN
         INSERT INTO places_fts(places_fts, rowid, search_text) VALUES('delete', old.rowid, old.search_text);
        END;
        CREATE TRIGGER IF NOT EXISTS places_au AFTER UPDATE OF search_text ON places BEGIN
         INSERT INTO places_fts(places_fts, rowid, search_text) VALUES('delete', old.rowid, old.search_text);
         INSERT INTO places_fts(rowid, search_text) VALUES (new.rowid, new.search_text);
        END;
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=NORMAL;
        ANALYZE;
        """
    )
    con.close()
    tmp_db.replace(db_path)
    return {
        "shards": len(files),
        "rows": total_rows,
        "emails": total_emails,
        "phones": total_phones,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--shards", default="/var/www/haritalar/data")
    ap.add_argument("--db", default="/opt/haritalar-api/data/leads.sqlite3")
    args = ap.parse_args()
    stats = build_sqlite_from_shards(pathlib.Path(args.shards), pathlib.Path(args.db))
    print(json.dumps(stats))
