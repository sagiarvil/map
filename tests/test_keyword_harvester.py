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

            # Direct Live Maps HTTP endpoint (/api/keyword/maps_search -> Tab 1 + Tab 8 shape)
            mock_maps_direct = {
                "merged_pois": [
                    {
                        "name": "Canlı Harita Mutfak Ltd.",
                        "phone": "+90 232 555 77 66",
                        "phones": ["+90 232 555 77 66"],
                        "website": "https://haritamutfak.example.com.tr",
                        "email": "satis@haritamutfak.example.com.tr",
                        "city": "İzmir",
                        "district": "Bornova",
                        "address": "Kazımdirik Mah. İzmir",
                        "category": "Mutfak",
                        "lat": 38.4567,
                        "lon": 27.2134,
                        "source": "Yandex-Harita",
                    }
                ],
                "engines_used": ["L2:Yandex-Harita (1)"],
            }
            with patch("keyword_harvester._query_smart_maps_sync", return_value=mock_maps_direct), \
                 patch("keyword_harvester._phase1_micro_crawl_async", return_value=[]):
                m_res = _req(
                    "api/keyword/maps_search",
                    payload={"query": "YEŞİLAY MUTFAK", "country": "Türkiye", "city": "İZMİR"},
                    headers={"X-Local-Token": token},
                )
            self.assertEqual(m_res["total"], 1)
            self.assertEqual(m_res["rows"][0]["name"], "Canlı Harita Mutfak Ltd.")
            self.assertEqual(m_res["rows"][0]["emails"], ["satis@haritamutfak.example.com.tr"])
            self.assertAlmostEqual(m_res["rows"][0]["lat"], 38.4567, places=3)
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

    def test_turkish_uppercase_city_brand_search_regression(self) -> None:
        """Regression for Turkish İ/I/ü case bugs, OSM Photon, unquoted dorks & Phase-1 inline brand crawl."""
        shard_izmir = {
            "city": "İzmir",
            "region": "İzmir, Türkiye",
            "cats": ["Mutfak Mobilya & Dolap"],
            "dists": ["Bornova"],
            "rows": [
                [
                    "Ege Mutfak Tasarım A.Ş.",
                    0,
                    0,
                    "https://egemutfak.example.com.tr",
                    ["info@egemutfak.example.com.tr"],
                    ["+90 232 555 44 11"],
                    "Bornova Sanayi Sitesi İzmir",
                    38.45,
                    27.20,
                    91,
                ]
            ],
        }
        with gzip.open(self.shards_dir / "tr_izmir.json.gz", "wb") as f:
            f.write(json.dumps(shard_izmir, ensure_ascii=False).encode("utf-8"))
        build_sqlite_from_shards(self.shards_dir, self.db_path)

        # 1. Turkish uppercase 'İZMİR' + 'Türkiye' + scope='tr' must resolve to TR
        sc = keyword_harvester.resolve_country_scope("tr", "Türkiye", "İZMİR")
        self.assertEqual(sc["scope"], "tr")
        self.assertEqual(sc["iso"], "TR")
        self.assertTrue(sc["is_tr"])
        self.assertEqual(sc["country"], "Türkiye")

        # 2. Turkish İ title-casing & folded tokens
        prof = keyword_harvester.expand_keyword_profile("YEŞİLAY MUTFAK")
        self.assertIn("yesilay", prof["raw_tokens_folded"])
        self.assertIn("mutfak", prof["raw_tokens_folded"])
        self.assertEqual(prof["joined_nospace"], "yesilaymutfak")
        self.assertNotIn("i\u0307", prof["decision_maker_titles"][0])

        # 3. Placeholder email filtering
        self.assertIsNone(keyword_harvester.clean_email("ornek@alanadi.com"))

        # 4. SQLite LIKE Unicode İ case insensitivity via search_text
        local_hits = keyword_harvester.search_local_sqlite_by_keyword(self.db_path, prof, sc, limit=20)
        self.assertTrue(any(r["company_name"] == "Ege Mutfak Tasarım A.Ş." for r in local_hits))

        # 5. Unquoted brand+city query must come FIRST in OSINT dorks
        dorks = keyword_harvester.build_osint_dorks(prof, sc)
        self.assertEqual(dorks[0][1], "YEŞİLAY MUTFAK İZMİR")

        # 6. Smart Map Parsers: Yandex SSR state-view JSON + Bing Local Pack + Base64 CK unmasker
        import base64
        import tier0_enterprise as ent
        yandex_html = (
            '<html><body><script class="state-view" type="application/json">'
            + json.dumps({
                "search": {
                    "results": {
                        "items": [
                            {
                                "title": "Yeşilay Mutfak",
                                "phones": [{"number": "+90 532 426 17 88", "value": "+905324261788"}],
                                "urls": [],
                                "address": "İzmir, Buca, Yaylacık Mah., Gazi Osman Paşa Cad., 199",
                                "coordinates": [27.180655, 38.392079],
                                "categories": [{"name": "Mobilya fabrikaları"}],
                            }
                        ]
                    }
                }
            })
            + '</script></body></html>'
        )
        y_pois = ent.parse_yandex_maps_state_json(yandex_html)
        self.assertEqual(len(y_pois), 1)
        self.assertEqual(y_pois[0]["phones"], ["+905324261788"])
        self.assertAlmostEqual(y_pois[0]["lat"], 38.392079, places=4)

        dec_payload = "https://www.bing.com/alink/link?url=https%3A%2F%2Fyesilaymutfak.example.com%2F"
        b64_u = "a1" + base64.urlsafe_b64encode(dec_payload.encode()).decode().rstrip("=")
        bing_html = (
            f'<html><body><div class="b_maglistcard" data-type="Business" data-n="YEŞİLAY MUTFAK">'
            f'<a href="https://www.bing.com/ck/a?!&&u={b64_u}">Website</a>'
            f'<div class="b_factrow">Furniture manufacturers</div>'
            f'<div class="b_factrow">1084/2. Sokak 1, Buca · +90 232 441 10 60</div>'
            f'</div></body></html>'
        )
        b_pois = ent.parse_bing_local_cards(bing_html)
        self.assertEqual(len(b_pois), 1)
        self.assertEqual(b_pois[0]["website"], "https://yesilaymutfak.example.com/")
        self.assertEqual(b_pois[0]["phones"], ["+90 232 441 10 60"])

        # 7. Entity Graph Merger unifies phone-matched Yandex POI + website-matched Bing/Web lead
        mock_maps = {
            "merged_pois": [*y_pois, *b_pois],
            "engines_used": ["L2:Yandex-Harita (1)", "L2:Bing-Harita (1)"],
        }
        mock_legal = {"gleif": [], "wikidata": []}

        async def _fake_micro(targets, profile, default_country="TR"):
            return [
                {
                    "company_name": "Yeşilay Mutfak İzmir Özel Ölçü",
                    "website": "https://yesilaymutfak.example.com",
                    "domain": "yesilaymutfak.example.com",
                    "country": "Türkiye",
                    "city": "",
                    "district": "",
                    "address": "",
                    "category": "YEŞİLAY MUTFAK",
                    "emails": ["yesilaymutfak@gmail.com"],
                    "phones": [keyword_harvester.normalize_phone("+905324261788", "TR")],
                    "whatsapp_urls": ["https://wa.me/905324261788"],
                    "decision_makers": [],
                    "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""},
                    "source_channel": "Doğrudan Marka Alan Adı",
                    "waterfall_stages": ["L1:Canlı-Mikro-Tarama"],
                    "snippet": "İzmir özel ölçü mutfak dolabı",
                    "matched_keyword": "YEŞİLAY MUTFAK",
                    "text_blob": "izmir ozel olcu mutfak dolabi",
                }
            ]

        with patch("keyword_harvester.search_web_osint_dorks", return_value=([], [])), \
             patch("keyword_harvester.search_github_osint", return_value=[]), \
             patch("keyword_harvester._query_legal_registries_sync", return_value=mock_legal), \
             patch("keyword_harvester._query_smart_maps_sync", return_value=mock_maps), \
             patch("keyword_harvester._phase1_micro_crawl_async", side_effect=_fake_micro):
            res = keyword_harvester.harvest_phase1_instant(
                "YEŞİLAY MUTFAK", scope="tr", country="Türkiye", city="İZMİR", db_path=self.db_path, target_limit=50
            )

        recs = res["records"]
        names = [r["company_name"] for r in recs]
        self.assertGreaterEqual(len(recs), 2)
        self.assertEqual(recs[0]["company_name"], "Yeşilay Mutfak İzmir Özel Ölçü")
        self.assertEqual(recs[0]["city"], "İzmir")
        self.assertIn("+905324261788", recs[0]["phone_numbers"])
        self.assertIn("+902324411060", recs[0]["phone_numbers"])
        self.assertIn("yesilaymutfak@gmail.com", recs[0]["emails"])
        self.assertIn("Birebir Marka Eşleşmesi", recs[0]["match_reasons"])
        self.assertIn("Ege Mutfak Tasarım A.Ş.", names)

    def test_commercial_email_quality_and_kep_filtering(self) -> None:
        """Strictly strip .kep.tr legal relays, system bots, broken/corrupted, dummy, and dead-MX emails."""
        import engine
        import catalog

        bad_emails = [
            "ibb@hs01.kep.tr",
            "bekir.oncel.1@hs01.kep.tr",
            "resmi@hs02.kep.tr",
            "u002finfo@yemeksepeti.com",
            "merkez@kep.tr",
            "noreply@firma.com.tr",
            "no-reply@sirket.com",
            "donotreply@xcorp.com",
            "mailer-daemon@domain.net",
            "postmaster@company.org",
            "bounce+id12@mailer.com",
            "abuse@hosting.com",
            "ornek@alanadi.com",
            "test@test.com",
            "deneme@firma.com",
            "123456@gmail.com",
            "a@b.com",
            "u003einfo@sirket.com.tr",
            "style@index.php",
            "logo@2x.png",
            "9f86d081884c7d659a2feaa0@sentry.io",
            "user@mailinator.com",
            "builtin@search-engine-record.com",
        ]
        good_emails = [
            "satinalma@anadolumakine.com.tr",
            "yesilaymutfak@gmail.com",
            "export@rheinwerk.de",
            "ahmet.yilmaz@egeplastik.com.tr",
            "info@kut-si.com.tr",
        ]
        for bad in bad_emails:
            self.assertFalse(engine.is_usable_commercial_email(bad), f"engine accepted bad email: {bad}")
            self.assertIsNone(keyword_harvester.clean_email(bad), f"harvester accepted bad email: {bad}")
        for good in good_emails:
            self.assertTrue(engine.is_usable_commercial_email(good), f"engine rejected good email: {good}")
            self.assertEqual(keyword_harvester.clean_email(good), good, f"harvester rejected good email: {good}")

        # _score_and_enrich_lead drops dead-MX (has_mx=False) & invalid SMTP while keeping usable emails
        prof = keyword_harvester.expand_keyword_profile("mutfak")
        lead = {
            "company_name": "Örnek Makine A.Ş.",
            "website": "https://ornek.com.tr",
            "domain": "ornek.com.tr",
            "emails": ["info@canli.com.tr", "olu@bozukdomain.tr", "iptal@canli.com.tr", "resmi@hs01.kep.tr"],
            "permuted_emails": [{"email": "iptal@canli.com.tr", "smtp_status": "invalid"}],
            "phones": ["+902325551122"],
            "decision_makers": [],
            "corporate_ids": {"vkn": "", "mersis": "", "kep": "resmi@hs01.kep.tr", "eu_vat": ""},
        }

        def _mock_mx(dom: str, timeout: float = 1.5):
            if dom == "bozukdomain.tr":
                return {"has_mx": False, "provider": "", "mx_host": ""}
            return {"has_mx": True, "provider": "Kurumsal MX", "mx_host": "mail.canli.com.tr"}

        with patch("keyword_harvester.verify_domain_mx_fast", side_effect=_mock_mx):
            scored = keyword_harvester._score_and_enrich_lead(lead, prof, verify_mx=True)
        self.assertEqual(scored["emails"], ["info@canli.com.tr"])

        # catalog.portfolio_listing excludes .kep.tr and junk emails from SQLite output rows
        shard_kep = {
            "city": "İstanbul",
            "region": "İstanbul, Türkiye",
            "cats": ["Belediye & Kurum"],
            "dists": ["Fatih"],
            "rows": [
                [
                    "İstanbul Test Kurum A.Ş.",
                    0,
                    0,
                    "https://kurumtest.com.tr",
                    ["ibb@hs01.kep.tr", "noreply@kurumtest.com.tr", "satinalma@kurumtest.com.tr"],
                    ["+90 212 555 99 88"],
                    "Fatih İstanbul",
                    41.01,
                    28.95,
                    90,
                ]
            ],
        }
        with gzip.open(self.shards_dir / "tr_kep_filter.json.gz", "wb") as f:
            f.write(json.dumps(shard_kep, ensure_ascii=False).encode("utf-8"))
        build_sqlite_from_shards(self.shards_dir, self.db_path)

        import app as app_mod
        store = app_mod.Store(self.db_path)
        try:
            listing = catalog.portfolio_listing(store, region="İstanbul, Türkiye", sector="")
            kurum_row = next(r for r in listing["rows"] if r["name"] == "İstanbul Test Kurum A.Ş.")
            self.assertEqual(kurum_row["emails"], ["satinalma@kurumtest.com.tr"])
            self.assertTrue(kurum_row["efatura"])
        finally:
            store.close()

    def test_brand_title_country_inference_and_phone_fix(self) -> None:
        """Prevent /iletisim subpage titles, malformed +0232 phones, and wrong ABD fallback on .com TR brands."""
        import asyncio
        import sqlite3

        # 1. Malformed +0232... normalizes cleanly to +90232...
        norm_p = keyword_harvester.normalize_phone("+02324415661", "TR")
        self.assertIsNotNone(norm_p)
        self.assertEqual(norm_p["e164"], "+902324415661")

        # 2. Subpage /iletisim title with og:site_name & .com domain infers Yeşilay Mutfak + Türkiye (even when default='US')
        subpage_html = (
            '<!doctype html><html lang="tr"><head>'
            '<title>İletişim &amp; Buca Showroom Yol Tarifi | Yeşilay Mutfak</title>'
            '<meta property="og:site_name" content="Yeşilay Mutfak">'
            '</head><body><p>Buca İzmir Telefon: 0532 426 17 88 | yesilaymutfak@gmail.com</p></body></html>'
        )
        prof = keyword_harvester.expand_keyword_profile("YEŞİLAY MUTFAK")
        with patch("keyword_harvester._fetch_page_fast", return_value=(200, subpage_html)), \
             patch("tier0_enterprise.fetch_rdap_domain_intel", return_value={}):
            crawled = asyncio.run(
                keyword_harvester.crawl_site_for_contacts(
                    "https://yesilaymutfak.example.com/iletisim/",
                    prof,
                    default_country="US",
                )
            )
        self.assertIsNotNone(crawled)
        self.assertEqual(crawled["company_name"], "Yeşilay Mutfak")
        self.assertEqual(crawled["country"], "Türkiye")
        self.assertIn("yesilaymutfak@gmail.com", crawled["emails"])

        # 3. Stale SQLite ABD row with +90 phone auto-corrects country to Türkiye in _sqlite_row_to_lead
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        con.execute(
            "INSERT INTO places (id, name, category, search_text, region, address, lat, lon, website, confidence, operating, source, imported, provenance) "
            "VALUES (?, ?, ?, ?, ?, ?, 0.0, 0.0, ?, 0.9, 'yes', 'tier0_flywheel', '2026-12-24', 'test')",
            ("stale1", "Yeşilay Mutfak", "Mutfak", "yesilay mutfak izmir", "ABD", "Buca İzmir", "https://yesilaymutfak.example.com"),
        )
        con.execute(
            "INSERT INTO place_meta (place_id, province, district, emails, phones) VALUES (?, ?, ?, ?, ?)",
            ("stale1", "İzmir", "Buca", '["yesilaymutfak@gmail.com"]', '["+905324261788"]'),
        )
        con.commit()
        con.close()
        hits = keyword_harvester.search_local_sqlite_by_keyword(
            self.db_path, prof, keyword_harvester.resolve_country_scope("hybrid", "Türkiye", ""), limit=20
        )
        ym = next(r for r in hits if r["company_name"] == "Yeşilay Mutfak")
        self.assertEqual(ym["country"], "Türkiye")

        # 4. Brand query must NOT fabricate brand@competitor-domain.com.tr permutations on catch-all
        perms_brand = keyword_harvester.generate_email_permutations("krommutfak.com.tr", [], prof)
        self.assertFalse(any("yesilay" in p["email"] for p in perms_brand))
        lead_ca = {"domain": "krommutfak.com.tr", "emails": ["info@krommutfak.com.tr"], "decision_makers": []}
        with patch("keyword_harvester.verify_domain_mx_fast", return_value={"has_mx": True, "provider": "Kurumsal MX", "mx_host": "mx.krommutfak.com.tr"}), \
             patch("keyword_harvester.verify_email_via_sidecars_or_smtp", return_value=("catch_all", 0.72, "reacher-catch-all")):
            asyncio.run(keyword_harvester.permute_and_verify_missing_contacts(lead_ca, prof, "", "", {}))
        self.assertEqual(lead_ca["emails"], ["info@krommutfak.com.tr"])

    def test_turkey_priority_over_cloudflare_en_us_and_generic_com_tld(self) -> None:
        """Ensure +90, TR geo/schema signals, Cloudflare IPs, and generic .com TLDs never misclassify TR brands as ABD/US."""
        import asyncio
        import sqlite3

        # 1. Unknown country scope must never silently default to US
        unk_scope = keyword_harvester.resolve_country_scope("country", "BilinmeyenUlke", "")
        self.assertEqual(unk_scope["iso"], "")

        # 2. ABD OSINT dorks must NOT emit site:com (generic gTLD leaks Turkish .com domains)
        us_scope = keyword_harvester.resolve_country_scope("country", "ABD", "")
        prof = keyword_harvester.expand_keyword_profile("kitchen renovation")
        us_dorks = keyword_harvester.build_osint_dorks(prof, us_scope)
        self.assertFalse(any("site:com " in q for _, q, _ in us_dorks))

        # 3. Cloudflare Anycast proxy IPs must be flagged as CDN proxy, never US origin
        self.assertTrue(keyword_harvester.is_cloudflare_proxy_ip("188.114.96.3"))
        self.assertTrue(keyword_harvester.is_cloudflare_proxy_ip("188.114.97.3"))
        self.assertFalse(keyword_harvester.is_cloudflare_proxy_ip("8.8.8.8"))

        # 4. /en/ page with og:locale=en_US + <html lang="en"> + TR geo/schema/+90 resolves to Türkiye
        en_tr_html = (
            '<!doctype html><html lang="en"><head>'
            '<meta property="og:locale" content="en_US">'
            '<meta property="og:locale:alternate" content="tr_TR">'
            '<meta name="geo.region" content="TR-35">'
            '<meta property="og:site_name" content="Yeşilay Mutfak">'
            '<script type="application/ld+json">{"@type":"LocalBusiness","address":{"addressCountry":"TR"}}</script>'
            '</head><body><p>Buca İzmir, <a href="https://wa.me/905324261788">WhatsApp</a> +90 532 426 17 88</p></body></html>'
        )
        with patch("keyword_harvester._fetch_page_fast", return_value=(200, en_tr_html)), \
             patch("tier0_enterprise.fetch_rdap_domain_intel", return_value={}):
            res_en = asyncio.run(
                keyword_harvester.crawl_site_for_contacts(
                    "https://yesilaymutfak.example.com/en/",
                    prof,
                    default_country="US",
                )
            )
        self.assertIsNotNone(res_en)
        self.assertEqual(res_en["country"], "Türkiye")

        # 5. Empty or United States SQLite row with +90 phone / İzmir address resolves to Türkiye
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        con.execute(
            "INSERT INTO places (id, name, category, search_text, region, address, lat, lon, website, confidence, operating, source, imported, provenance) "
            "VALUES (?, ?, ?, ?, ?, ?, 0.0, 0.0, ?, 0.9, 'yes', 'tier0_flywheel', '2026-12-24', 'test')",
            ("stale_us", "Yesilay EN Test", "Mutfak", "yesilay en test izmir", "United States", "Gaziler Buca İzmir", "https://yesilayen.example.com"),
        )
        con.execute(
            "INSERT INTO place_meta (place_id, province, district, emails, phones) VALUES (?, ?, ?, ?, ?)",
            ("stale_us", "İzmir", "Buca", '["yesilaymutfak@gmail.com"]', '["+905324261788"]'),
        )
        con.commit()
        con.close()
        hits = keyword_harvester.search_local_sqlite_by_keyword(
            self.db_path, keyword_harvester.expand_keyword_profile("yesilay en test"), keyword_harvester.resolve_country_scope("world", "Dünya Geneli", ""), limit=20
        )
        en_row = next(r for r in hits if r["company_name"] == "Yesilay EN Test")
        self.assertEqual(en_row["country"], "Türkiye")

        # 6. Empty region + generic .com + no US phone must NOT blindly stamp ABD
        self.assertEqual(
            keyword_harvester.normalize_lead_country("", domain="unknownsite.com", phones=[], scope_country="ABD"),
            "—",
        )


if __name__ == "__main__":
    unittest.main()
