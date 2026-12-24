"""Comprehensive unit & HTTP integration tests for Tier-0 Streaming Keyword Contact Harvester."""
from __future__ import annotations

import gzip
import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
import keyword_harvester  # noqa: E402
from scripts.index_shards_sqlite import build_sqlite_from_shards  # noqa: E402


class KeywordHarvesterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = pathlib.Path(self.tmp.name)
        self.shards_dir = self.tmp_path / "shards"
        self.shards_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.tmp_path / "test_leads.sqlite3"

        shard_tr = {
            "city": "İstanbul",
            "region": "İstanbul, Türkiye",
            "cats": ["İmalat & Makine", "Tekstil"],
            "dists": ["Başakşehir", "Dudullu"],
            "rows": [
                [
                    "Anadolu Hassas Makine Sanayi A.Ş.",
                    0,
                    0,
                    "https://anadolumakine.example.com.tr",
                    ["satinalma@anadolumakine.example.com.tr", "info@anadolumakine.example.com.tr"],
                    ["+90 212 555 11 22", "+90 532 555 33 44"],
                    "İkitelli OSB İstanbul",
                    41.07,
                    28.80,
                    95,
                ],
                [
                    "Global Export Tekstil A.Ş.",
                    1,
                    1,
                    "https://globaltekstil.example.com.tr",
                    ["export@globaltekstil.example.com.tr"],
                    ["+90 216 444 88 99"],
                    "Dudullu OSB İstanbul",
                    41.00,
                    29.16,
                    90,
                ],
            ],
        }
        shard_de = {
            "city": "Berlin",
            "region": "Berlin, Almanya",
            "cats": ["Industrial Equipment"],
            "dists": ["Mitte"],
            "rows": [
                [
                    "RheinWerk Procurement GmbH",
                    0,
                    0,
                    "https://rheinwerk.example.de",
                    ["purchasing@rheinwerk.example.de"],
                    ["+49 30 12345678"],
                    "Friedrichstrasse Berlin",
                    52.52,
                    13.40,
                    92,
                ]
            ],
        }
        with gzip.open(self.shards_dir / "tr_istanbul.json.gz", "wb") as f:
            f.write(json.dumps(shard_tr, ensure_ascii=False).encode("utf-8"))
        with gzip.open(self.shards_dir / "de_berlin.json.gz", "wb") as f:
            f.write(json.dumps(shard_de, ensure_ascii=False).encode("utf-8"))

        self.index_stats = build_sqlite_from_shards(self.shards_dir, self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_shard_indexer_and_fts5_speed_yield(self) -> None:
        self.assertEqual(self.index_stats["rows"], 3)
        profile = keyword_harvester.expand_keyword_profile("satın alma")
        scope_info = keyword_harvester.resolve_country_scope("hybrid", "Türkiye", "")
        t0 = time.perf_counter()
        rows = keyword_harvester.search_local_sqlite_by_keyword(self.db_path, profile, scope_info, limit=50)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertLess(elapsed_ms, 200.0)
        names = [r["company_name"] for r in rows]
        self.assertIn("Anadolu Hassas Makine Sanayi A.Ş.", names)
        self.assertIn("RheinWerk Procurement GmbH", names)

    def test_decision_maker_ner_and_email_permutation(self) -> None:
        sample = "Satın Alma Müdürü: Ahmet Yılmaz | Procurement Director - Sarah Weber"
        dms = keyword_harvester.extract_decision_makers_tier0(sample, keyword_harvester.expand_keyword_profile("satın alma"))
        dm_names = [d["name"] for d in dms]
        self.assertIn("Ahmet Yılmaz", dm_names)
        inf = keyword_harvester.infer_corporate_email_pattern(["m.kaya@demofirma.com.tr"], "demofirma.com.tr")
        self.assertEqual(inf, "{f}.{last}")
        perms = keyword_harvester.generate_email_permutations(
            "demofirma.com.tr", dms, keyword_harvester.expand_keyword_profile("satın alma"), inferred_pattern=inf
        )
        perm_emails = [p["email"] for p in perms]
        self.assertIn("a.yilmaz@demofirma.com.tr", perm_emails)
        self.assertIn("satinalma@demofirma.com.tr", perm_emails)

    def test_cfemail_ssrf_and_vkn(self) -> None:
        # 'a@b.com' with XOR key 0x2a: 2a ^ ord('a')=4b, ^ '@' =6a, ^ 'b'=48, ^ '.'=04, ^ 'c'=49, ^ 'o'=45, ^ 'm'=47
        enc = "2a4b6a4804494547"
        self.assertEqual(keyword_harvester.decode_cfemail(enc), "a@b.com")

        self.assertFalse(keyword_harvester.is_ssrf_safe_url("http://127.0.0.1:8080/")[0])
        self.assertFalse(keyword_harvester.is_ssrf_safe_url("http://169.254.169.254/latest/meta-data")[0])
        self.assertFalse(keyword_harvester.is_ssrf_safe_url("file:///etc/passwd")[0])

        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
            self.assertTrue(keyword_harvester.is_ssrf_safe_url("https://example.org/iletisim")[0])

    def test_pymupdf_pdf_extraction(self) -> None:
        fitz = keyword_harvester._pymupdf
        if fitz is None:
            self.skipTest("PyMuPDF yüklü değil")
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text(
            (50, 72),
            "Tedarikci Rehberi\nSatinalma Muduru: Kemal Demir\nTel: +90 212 555 00 11\nMail: tedarik@pdfkatalog.com.tr\n",
        )
        pdf_bytes = doc.tobytes()
        doc.close()
        extracted = keyword_harvester.extract_contacts_from_pdf_bytes(
            pdf_bytes, source_url="https://pdfkatalog.com.tr/katalog.pdf", profile=keyword_harvester.expand_keyword_profile("satın alma")
        )
        self.assertIsNotNone(extracted)
        assert extracted is not None
        self.assertIn("tedarik@pdfkatalog.com.tr", extracted["emails"])
        self.assertIn("+902125550011", [p["e164"] for p in extracted["phones"]])

    def test_phase1_and_phase2_http_streaming_and_exports(self) -> None:
        store = app.Store(self.db_path)
        server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        server.store = store  # type: ignore[attr-defined]
        server.discovery = threading.BoundedSemaphore(1)  # type: ignore[attr-defined]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{server.server_port}/"
        try:
            def _req(path: str, payload=None, headers=None, raw: bool = False):
                hdrs = dict(headers or {})
                body = None
                if payload is not None:
                    hdrs["Content-Type"] = "application/json"
                    body = json.dumps(payload).encode("utf-8")
                r = urllib.request.Request(base + path, data=body, headers=hdrs)
                with urllib.request.urlopen(r, timeout=10) as resp:
                    data = resp.read()
                    return data if raw else json.loads(data)

            sess = _req("api/session", headers={"Origin": "https://haritalar.77.216.202.133.sslip.io"})
            token = sess["token"]
            self.assertIn("https://haritalar.77.216.202.133.sslip.io", app.Handler.CLOUD_ORIGINS)

            with self.assertRaises(urllib.error.HTTPError) as ctx:
                _req("api/session", headers={"Origin": "https://evil.example.com"})
            self.assertEqual(ctx.exception.code, 403)

            with patch("keyword_harvester.search_web_osint_dorks", return_value=([], [])), \
                 patch("keyword_harvester.search_github_osint", return_value=[]):
                p1 = _req(
                    "api/keyword/harvest",
                    payload={"keyword": "satın alma", "scope": "tr", "use_web": True, "use_github": True, "fast_phase1": True},
                    headers={"X-Local-Token": token},
                )
            self.assertEqual(p1["engine_tier"], "Tier-0-Enterprise-v11")
            self.assertGreaterEqual(p1["summary"]["total_companies"], 1)
            self.assertIn("satinalma@anadolumakine.example.com.tr", p1["all_emails"])

            async def _fake_crawl(url, profile, default_country="TR", source_channel="Web", snippet=""):
                return {
                    "company_name": "Canlı Akış Endüstri A.Ş.",
                    "website": url,
                    "domain": "canliakis.example.com.tr",
                    "country": "Türkiye",
                    "city": "Bursa",
                    "district": "Nilüfer",
                    "address": "",
                    "category": "satın alma",
                    "emails": ["satinalma@canliakis.example.com.tr"],
                    "phones": [keyword_harvester.normalize_phone("+90 224 555 99 00", "TR")],
                    "decision_makers": [{"name": "Murat Çelik", "first_slug": "murat", "last_slug": "celik", "title": "Satın Alma Müdürü", "source": "Mock"}],
                    "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""},
                    "permuted_emails": [{"email": "m.celik@canliakis.example.com.tr", "pattern": "{f}.{last}", "person": "Murat Çelik", "smtp_status": "deliverable", "confidence": 0.98}],
                    "source_channel": source_channel,
                    "waterfall_stages": ["L3:HTTP2", "L6:Reacher-SMTP"],
                    "snippet": "",
                    "matched_keyword": "satın alma",
                }

            with patch("keyword_harvester.crawl_site_for_contacts", side_effect=_fake_crawl), \
                 patch("keyword_harvester.permute_and_verify_missing_contacts", return_value=[]), \
                 patch("keyword_harvester.verify_domain_mx_fast", return_value={"has_mx": True, "provider": "Microsoft 365", "mx_host": "mx.example"}):
                b = _req(
                    "api/keyword/enrich_batch",
                    payload={
                        "keyword": "satın alma",
                        "targets": [{"url": "https://canliakis.example.com.tr", "source": "SearXNG", "snippet": ""}],
                        "scope": "tr",
                    },
                    headers={"X-Local-Token": token},
                )
            self.assertEqual(b["count"], 1)
            self.assertEqual(b["records"][0]["company_name"], "Canlı Akış Endüstri A.Ş.")

            xlsx_bytes = _req(
                "api/keyword/export.xlsx",
                payload={"keyword": "satın alma", "records": b["records"]},
                headers={"X-Local-Token": token},
                raw=True,
            )
            self.assertTrue(xlsx_bytes.startswith(b"PK\x03\x04"))

            latest = _req("api/keyword/latest", headers={"X-Local-Token": token})
            self.assertEqual(latest["keyword"], "satın alma")

            # Enterprise endpoints: telemetry, SSE job stream & cancel
            ent_st = _req("api/keyword/enterprise_status", headers={"X-Local-Token": token})
            self.assertTrue(ent_st["available"])

            import tier0_enterprise as ent
            jid = ent.create_stream_job("satın alma", "hybrid", "Türkiye")
            ent.emit_job_event(jid, "progress", {"pct": 50, "message": "Test SSE"})
            ent.emit_job_event(jid, "complete", {"enriched_count": 1})
            sse_raw = _req(f"api/keyword/stream?job_id={jid}", headers={"X-Local-Token": token}, raw=True).decode("utf-8")
            self.assertIn("event: progress", sse_raw)
            self.assertIn("event: complete", sse_raw)

            stop_res = _req("api/keyword/stop", payload={"job_id": jid}, headers={"X-Local-Token": token})
            self.assertTrue(stop_res["stopped"])
        finally:
            server.shutdown()
            server.server_close()
            t.join()

    def test_enterprise_engines_spa_catchall_hmac_and_flywheel(self) -> None:
        import tier0_enterprise as ent

        # 1. Next.js SPA Hydration & JS Challenge detection
        spa_html = (
            '<html><head><title>Test</title></head><body><div id="__next"></div>'
            '<script id="__NEXT_DATA__" type="application/json">'
            '{"props":{"team":[{"name":"Mehmet Arslan","jobTitle":"Satın Alma Müdürü"}]}}</script></body></html>'
        )
        self.assertTrue(ent.looks_like_js_spa_or_challenge(spa_html))
        hyd = ent.extract_spa_hydration_state(spa_html)
        self.assertEqual(hyd["people"][0]["name"], "Mehmet Arslan")

        # 2. Timing-safe n8n HMAC-SHA256 signing & verification
        body = b'{"job_id":"abc123","score":92}'
        sig, _ = ent.sign_n8n_webhook_payload(body, "secret-key")
        self.assertTrue(ent.verify_n8n_webhook_signature(body, sig, "secret-key"))
        self.assertFalse(ent.verify_n8n_webhook_signature(body, sig, "wrong-key"))

        # 3. Catch-All Resolver (M365 Directory + Gravatar + OpenPGP)
        async def _check_ca():
            with patch("tier0_enterprise.probe_m365_mailbox_exists", return_value=True), \
                 patch("tier0_enterprise.probe_gravatar_exists", return_value=True), \
                 patch("tier0_enterprise.probe_openpgp_exists", return_value=False):
                return await ent.resolve_catch_all_mailbox("m.arslan@catchall.example.com.tr", mx_provider="Microsoft 365")

        import asyncio
        st, conf, proof = asyncio.run(_check_ca())
        self.assertEqual(st, "resolved_verified")
        self.assertGreaterEqual(conf, 0.90)
        self.assertIn("M365-Directory", proof)

        # 4. Continuous Data Flywheel -> SQLite FTS5 self-enrichment
        fw_res = ent.persist_flywheel_records(
            [{
                "company_name": "Kuzey Hassas Lazer A.Ş.",
                "domain": "kuzeylazer.example.com.tr",
                "website": "https://kuzeylazer.example.com.tr",
                "country": "Türkiye",
                "city": "Bursa",
                "category": "satın alma",
                "emails": ["satinalma@kuzeylazer.example.com.tr"],
                "phone_numbers": ["+902245554433"],
                "decision_makers": [{"name": "Kemal Yıldız", "title": "Satın Alma Müdürü"}],
                "relevance_score": 96,
            }],
            keyword="satın alma",
            sqlite_path=self.db_path,
        )
        self.assertEqual(fw_res["sqlite_upserted"], 1)

        # Immediately searchable via Phase 1 SQLite FTS5 on the very next query!
        prof = keyword_harvester.expand_keyword_profile("kuzeylazer")
        scope_info = keyword_harvester.resolve_country_scope("tr", "Türkiye", "")
        hits = keyword_harvester.search_local_sqlite_by_keyword(self.db_path, prof, scope_info, limit=10)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["company_name"], "Kuzey Hassas Lazer A.Ş.")

        # 5. DLQ fail-closed persistence
        dlq_ent = ent.record_dlq_entry("TEST-ENG", "broken.example", "Timeout", sqlite_path=self.db_path)
        self.assertEqual(dlq_ent["status"], "NOT_MEASURED")
        self.assertGreaterEqual(ent.get_dlq_summary()["total"], 1)


if __name__ == "__main__":
    unittest.main()
