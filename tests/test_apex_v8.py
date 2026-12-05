import base64
import contextlib
import json
import os
import pathlib
import sqlite3
import tempfile
import unittest
import urllib.error
import urllib.request
import threading
from http.server import ThreadingHTTPServer

import app
import apex_v8_engine


class ApexV8EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(pathlib.Path(self.tmp_dir.name) / "test_leads.sqlite3")
        self.store = app.Store(self.db_path)
        self.packager = apex_v8_engine.VeriBankasiFulfillmentPackager(db_path=self.db_path)
        self.packager.ensure_v8_schema()

    def tearDown(self):
        self.store.close()
        self.tmp_dir.cleanup()

    def test_vkn_checksum(self):
        def make_valid_vkn(prefix9: str) -> str:
            total = 0
            for i in range(9):
                d = int(prefix9[i])
                tmp = (d + (9 - i)) % 10
                val = 9 if tmp == 9 else ((tmp * (2 ** (9 - i))) % 9)
                total += val
            cd = (10 - (total % 10)) % 10
            return prefix9 + str(cd)

        valid_vkn = make_valid_vkn("123456789")
        self.assertTrue(apex_v8_engine.verify_turkish_vkn_checksum(valid_vkn))
        self.assertFalse(apex_v8_engine.verify_turkish_vkn_checksum("1234567891"))
        self.assertFalse(apex_v8_engine.verify_turkish_vkn_checksum("0000000000"))

    def test_cfemail_deobfuscation(self):
        raw = "contact@domain.com"
        key = 0x55
        hex_str = f"{key:02x}" + "".join(f"{ord(c) ^ key:02x}" for c in raw)
        decoded = apex_v8_engine.decode_cloudflare_cfemail(hex_str)
        self.assertEqual(decoded, raw)

    def test_nace_classification(self):
        clf = apex_v8_engine.SemanticNaceClassifier()
        res = clf.classify("Anadolu Mobilya Sanayi Ticaret", "Ofis ve mağaza mobilyaları üretimi ahşap dolap")
        self.assertTrue(res["nace_code"].startswith("31.") or res["nace_code"].startswith("16."))
        self.assertIn("similarity", res)

    def test_packager_export_bundle(self):
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute(
                "INSERT INTO places (id, name, category, search_text, region, address, lat, lon, website, confidence, operating, source, imported, provenance) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("p1", "Ege Mobilya Ltd", "Mobilya", "ege mobilya izmir", "İzmir", "Sanayi Cad. No:5", 38.4, 27.1, "https://egemobilya.com.tr", 0.9, "yes", "manual", "2026-11-17", "test"),
            )
            conn.execute(
                "INSERT INTO place_emails (place_id, email, mx, smtp_status, confidence) VALUES (?, ?, ?, ?, ?)",
                ("p1", "info@egemobilya.com.tr", "mail.egemobilya.com.tr", "deliverable", 0.98),
            )
            conn.execute(
                "INSERT INTO place_phones (place_id, phone, line_type, whatsapp_url) VALUES (?, ?, ?, ?)",
                ("p1", "+902321234567", "FIXED_LINE", "https://wa.me/902321234567"),
            )

        export_dir = str(pathlib.Path(self.tmp_dir.name) / "bundle_out")
        res = self.packager.export_full_bundle(
            output_dir=export_dir,
            package_title="İzmir Mobilya Test Paketi",
            quota=10,
            city_filter="İzmir",
            sector_query="Mobilya",
        )
        self.assertEqual(res["delivered_count"], 1)
        self.assertTrue(pathlib.Path(res["files"]["csv"]).exists())
        self.assertTrue(pathlib.Path(res["files"]["crm_html"]).exists())
        self.assertTrue(pathlib.Path(res["files"]["merge_json"]).exists())

    def test_http_v8_endpoints(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        server.store = self.store  # type: ignore[attr-defined]
        server.discovery = threading.BoundedSemaphore(1)  # type: ignore[attr-defined]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}/"
            with urllib.request.urlopen(base + "api/session", timeout=5) as r:
                token = json.loads(r.read())["token"]
            headers = {"X-Local-Token": token}

            # Health endpoint
            req_health = urllib.request.Request(base + "api/v8/health", headers=headers)
            with urllib.request.urlopen(req_health, timeout=5) as r:
                data = json.loads(r.read())
            self.assertEqual(data["engine"], "Apex-V8-Enterprise")
            for k in ("duckdb", "crawl4ai", "scrapling", "patchright", "libpostal", "usearch_hnsw", "fastembed", "model2vec", "quackosm", "overture_schema", "docling", "mlx_lm", "mlx_model_cached"):
                self.assertTrue(data.get(k), f"{k} must be True in /api/v8/health")
            self.assertTrue(all(data["projectdiscovery"].values()))

            # NACE Classify GET & POST (live Apple Silicon MLX)
            req_cls = urllib.request.Request(
                base + "api/v8/classify-nace?name=Bursa%20CNC%20Torna&summary=talasli%20imalat%20metal",
                headers=headers,
            )
            with urllib.request.urlopen(req_cls, timeout=25) as r:
                cls_data = json.loads(r.read())
            self.assertEqual(cls_data["nace"]["nace_code"], "25.62")
            self.assertEqual(cls_data["qualification"]["engine_used"], "mlx-lm-apple-silicon")

            post_cls_req = urllib.request.Request(
                base + "api/industrial/classify_nace",
                data=json.dumps({"name": "Anadolu Yazilim A.S.", "summary": "ERP CRM bulut yazilim SaaS platformu"}).encode("utf-8"),
                headers={**headers, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(post_cls_req, timeout=25) as r:
                pcls = json.loads(r.read())
            self.assertEqual(pcls["nace"]["nace_code"], "62.01")
            self.assertEqual(pcls["qualification"]["business_role"], "Hizmet/Yazılım")

            # Export CRM endpoint
            req_crm = urllib.request.Request(base + "api/v8/export-crm.html?quota=10", headers=headers)
            with urllib.request.urlopen(req_crm, timeout=5) as r:
                html_crm = r.read().decode("utf-8")
            self.assertIn("html&amp;html Veri Bankası Yerel Satış Takip CRM", html_crm)
        finally:
            server.shutdown()
            server.server_close()
            t.join()

    def test_libpostal_turkish_osb_address_parsing(self):
        parsed = apex_v8_engine.normalize_b2b_address("Organize Sanayi Bölgesi 5. Cadde No:12 16140 Nilüfer / Bursa")
        self.assertEqual(parsed["parser_engine"], "libpostal-c")
        self.assertEqual(parsed["city"], "Bursa")
        self.assertEqual(parsed["district"], "Nilüfer")
        self.assertEqual(parsed["postcode"], "16140")
        self.assertIn("Organize Sanayi", parsed["industrial_zone"])

    def test_fastembed_neural_nace_accuracy_across_sectors(self):
        clf = apex_v8_engine.SemanticNaceClassifier(embedding_backend="fastembed")
        r_cnc = clf.classify("Örnek Makina Sanayi", "CNC torna freze talaşlı imalat kalıp metal işleme")
        r_sw = clf.classify("Bulut Teknoloji A.Ş.", "ERP CRM yazılım geliştirme SaaS")
        r_med = clf.classify("Ege Diş ve Sağlık Polikliniği", "doktor hastane sağlık tıbbi tedavi")
        self.assertEqual(r_cnc["engine"], "fastembed-potion-usearch-hnsw")
        self.assertEqual(r_cnc["nace_code"], "25.62")
        self.assertEqual(r_sw["nace_code"], "62.01")
        self.assertEqual(r_med["nace_code"], "86.21")

        clf_m2v = apex_v8_engine.SemanticNaceClassifier(embedding_backend="model2vec")
        r_m2v = clf_m2v.classify("Örnek Makina Sanayi", "CNC torna freze metal işleme")
        self.assertEqual(r_m2v["engine"], "model2vec-potion-usearch-hnsw")
        self.assertEqual(r_m2v["nace_code"], "25.62")

        clf_tri = apex_v8_engine.SemanticNaceClassifier(embedding_backend="trigram")
        self.assertEqual(clf_tri.classify("Anadolu Mobilya")["engine"], "usearch-hnsw-simd")

    def test_overture_socials_ingestion_and_portfolio_roundtrip(self):
        import catalog

        fc = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": "ov-soc-1",
                    "geometry": {"type": "Point", "coordinates": [29.01, 41.01]},
                    "properties": {
                        "id": "ov-soc-1",
                        "names": {"primary": "Sosyal Mobilya Tasarım A.Ş."},
                        "taxonomy": {"primary": "furniture_store"},
                        "websites": ["https://sosyalmobilya.com.tr"],
                        "socials": ["https://www.linkedin.com/company/sosyal-mobilya", "https://instagram.com/sosyalmobilya"],
                        "emails": ["info@sosyalmobilya.com.tr"],
                        "phones": ["+902125551122"],
                        "addresses": [{"freeform": "Modoko 1. Sokak", "locality": "Ümraniye", "country": "TR"}],
                        "confidence": 0.94,
                    },
                }
            ],
        }
        res_in = catalog.ingest(self.store, fc, "İstanbul, Türkiye")
        self.assertEqual(res_in["valid"], 1)
        port = catalog.portfolio_listing(self.store, sector="mobilya", region="İstanbul, Türkiye")
        self.assertEqual(port["total"], 1)
        self.assertEqual(
            port["rows"][0]["socials"],
            ["https://www.linkedin.com/company/sosyal-mobilya", "https://instagram.com/sosyalmobilya"],
        )

    def test_crawl4ai_scrapling_gleif_and_http_path_traversal_guards(self):
        import io
        from scrapling.fetchers import Fetcher, StealthyFetcher
        from scrapling.parser import Selector

        self.assertTrue(hasattr(Fetcher, "get") and hasattr(StealthyFetcher, "fetch"))
        self.assertTrue(apex_v8_engine.HAS_SCRAPLING)

        self.assertTrue(apex_v8_engine.needs_spa_escalation('<div id="root"></div><script></script>', [], []))
        self.assertFalse(apex_v8_engine.needs_spa_escalation('<div class="cf-browser-verification">verify you are human</div>', [], []))
        sel = Selector("<html><body><a href='mailto:satis@testmobilya.com.tr'>Bize Ulaşın</a></body></html>")
        self.assertEqual(sel.css("a::attr(href)").getall(), ["mailto:satis@testmobilya.com.tr"])

        gleif_csv = io.StringIO(
            "LEI,Entity.LegalName,Entity.LegalAddress.Country,Entity.LegalAddress.City,"
            "Entity.LegalAddress.FirstAddressLine,Entity.LegalAddress.PostalCode,Registration.RegistrationStatus\n"
            "5493001KJTIIGC8Y1R12,ANADOLU MAKINA A.S.,TR,Bursa,Nilufer OSB 1. Cad,16140,ISSUED\n"
            "5493001KJTIIGC8Y1R99,ESKI FIRMA LTD,TR,Bursa,Test,16140,LAPSED\n"
        )
        ents = apex_v8_engine.GlobalDiscoveryEngine.parse_gleif_golden_copy_csv(gleif_csv, country_codes={"TR"}, city_filter="Bursa")
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0].company_name, "ANADOLU MAKINA A.S.")
        self.assertEqual(apex_v8_engine.validate_corporate_identifier("5493001KJTIIGC8Y1R12")["type"], "ISO_LEI")

        # HTTP local-file traversal guard test
        with self.assertRaises(ValueError):
            apex_v8_engine.assert_safe_http_local_file("/etc/hosts", (".pdf", ".csv"))
        resp_code, _, _ = apex_v8_engine.handle_apex_http_request(
            "GET", "/api/v8/pdf-extract", {"path": ["/etc/hosts.pdf"]}
        )
        self.assertEqual(resp_code, 400)

    def test_docling_real_pdf_extraction_and_ssrf_guard(self):
        pdf_path = pathlib.Path(self.tmp_dir.name) / "kurumsal_katalog.pdf"
        text_stream = b"BT /F1 12 Tf 72 720 Td (Teklif: teklif@pdfsanayi.com.tr Tel: 0232 444 55 66 VKN: 1234567890) Tj ET"
        objs = [
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
            f"4 0 obj << /Length {len(text_stream)} >> stream\n".encode() + text_stream + b"\nendstream endobj\n",
            b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        ]
        pdf_bytes = bytearray(b"%PDF-1.4\n")
        offsets = []
        for obj in objs:
            offsets.append(len(pdf_bytes))
            pdf_bytes.extend(obj)
        xref_pos = len(pdf_bytes)
        pdf_bytes.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
        for off in offsets:
            pdf_bytes.extend(f"{off:010d} 00000 n \n".encode())
        pdf_bytes.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
        pdf_path.write_bytes(bytes(pdf_bytes))

        parsed_pdf = apex_v8_engine.parse_corporate_pdf_with_docling(str(pdf_path))
        self.assertTrue(parsed_pdf["success"])
        self.assertIn("teklif@pdfsanayi.com.tr", parsed_pdf["emails"])
        self.assertIn("+902324445566", parsed_pdf["phones"])
        self.assertIn("1234567890", parsed_pdf["verified_vkns"])

        with self.assertRaises(ValueError):
            apex_v8_engine.parse_corporate_pdf_with_docling("http://127.0.0.1/secret.pdf")

    def test_projectdiscovery_duckdb_extensions_and_aftership_live(self):
        import duckdb
        import industrial_engine
        import subprocess
        import time
        from overture.schema.places import Place

        self.assertIn("socials", Place.model_fields)
        for tool in ("dnsx", "httpx", "katana"):
            self.assertTrue(apex_v8_engine.resolve_external_binary(tool), f"{tool} binary missing")
        with self.assertRaises(ValueError):
            apex_v8_engine.probe_domain_projectdiscovery("http://127.0.0.1:8765")

        c = duckdb.connect(":memory:")
        try:
            for ext in ("spatial", "fts", "vss", "h3"):
                c.execute(f"LOAD {ext}")
            cell = c.execute("SELECT h3_latlng_to_cell(41.0082, 28.9784, 7)").fetchone()[0]
            self.assertTrue(cell)
        finally:
            c.close()

        st = industrial_engine.get_engine_status(force_selftest=True)
        self.assertEqual(st["active_engines"], 9)
        v8_ext = st.get("v8_and_oss_engines", {})
        self.assertTrue(v8_ext["libpostal_c"]["installed"])
        self.assertTrue(v8_ext["scrapling"]["installed"])
        self.assertTrue(v8_ext["duckdb_extensions"]["spatial"])
        self.assertTrue(v8_ext["duckdb_extensions"]["h3"])

        bin_path = pathlib.Path(__file__).resolve().parents[1] / "sidecars" / "aftership_verifier"
        if bin_path.is_file():
            deliv = apex_v8_engine.LiveDeliverabilityEngine(aftership_sidecar_url="http://127.0.0.1:8089")
            proc = None
            if not deliv.sidecar_healthy(timeout=0.3):
                proc = subprocess.Popen([str(bin_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                for _ in range(25):
                    if deliv.sidecar_healthy(timeout=0.3):
                        break
                    time.sleep(0.15)
            try:
                self.assertTrue(deliv.sidecar_healthy(timeout=1.0), "AfterShip Go sidecar failed to respond on /healthz")
                import asyncio
                bad = asyncio.run(deliv.verify_email("fake@yokboylebirfirma123456.com.tr"))
                self.assertEqual(bad.smtp_status, "undeliverable")
                self.assertEqual(bad.verification_engine, "aftership-go-mit")
            finally:
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=3)

    def test_quackosm_and_pyosmium_real_osm_pbf(self):
        import osmium

        pbf_path = pathlib.Path(self.tmp_dir.name) / "bursa_osb.osm.pbf"
        writer = osmium.SimpleWriter(str(pbf_path))
        try:
            writer.add_node(
                osmium.osm.mutable.Node(
                    id=2001,
                    location=(28.9784, 41.0082),
                    tags={
                        "name": "Marmara Precision CNC A.Ş.",
                        "industrial": "factory",
                        "website": "https://marmaracnc.example",
                        "addr:city": "Bursa",
                        "addr:district": "Nilüfer",
                        "addr:street": "OSB 7. Cadde",
                        "addr:country": "TR",
                    },
                )
            )
        finally:
            writer.close()

        py_ents = apex_v8_engine.GlobalDiscoveryEngine.scan_osm_industrial_pbf(str(pbf_path), limit=10)
        self.assertEqual(len(py_ents), 1)
        self.assertEqual(py_ents[0].company_name, "Marmara Precision CNC A.Ş.")
        self.assertEqual(py_ents[0].source, "osm:pyosmium-pbf")

        qk_ents = apex_v8_engine.GlobalDiscoveryEngine.scan_osm_pbf_via_quackosm(str(pbf_path), limit=10)
        self.assertEqual(len(qk_ents), 1)
        self.assertEqual(qk_ents[0].company_name, "Marmara Precision CNC A.Ş.")
        self.assertEqual(qk_ents[0].source, "osm:quackosm-duckdb")
        self.assertEqual(qk_ents[0].city, "Bursa")
        self.assertEqual(qk_ents[0].district, "Nilüfer")
        self.assertAlmostEqual(qk_ents[0].latitude, 41.0082, places=3)

    def test_real_apple_silicon_mlx_llm_qualification(self):
        snap = apex_v8_engine._find_cached_hf_snapshot("mlx-community/Qwen2.5-7B-Instruct-4bit")
        self.assertTrue(snap, "mlx-community/Qwen2.5-7B-Instruct-4bit must be cached locally")
        qual = apex_v8_engine.LocalStructuredQualifier()
        res_ind = qual.qualify_text_with_mlx(
            "Bursa Nilüfer OSB fabrikamızda ISO 9001 ve CE belgeli CNC torna üretimi yapıyoruz; 25 ülkeye ihracat ve Genel Müdür Ahmet Yılmaz."
        )
        self.assertEqual(res_ind["engine_used"], "mlx-lm-apple-silicon")
        self.assertIn(res_ind["business_role"], ("Üretici", "İhracatçı"))
        self.assertTrue(res_ind["export_active"])

        # Semantic accuracy: SaaS software must NOT be misclassified as Üretici
        res_sw = qual.qualify_text_with_mlx(
            "B2B Haritalar bulut tabanlı SaaS yazılım platformumuz kurumsal firmalara veri analitiği hizmeti sunar."
        )
        self.assertEqual(res_sw["engine_used"], "mlx-lm-apple-silicon")
        self.assertEqual(res_sw["business_role"], "Hizmet/Yazılım")
        self.assertTrue(apex_v8_engine._MLX_MODEL_CACHE)

    def test_http_pdf_upload_batch_smtp_and_frontend_v8_wiring(self):
        server = app.IndustrialHTTPServer(("127.0.0.1", 0), app.Handler)
        server.store = self.store  # type: ignore[attr-defined]
        server.discovery = threading.BoundedSemaphore(2)  # type: ignore[attr-defined]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}/"
            with urllib.request.urlopen(base + "api/session", timeout=5) as r:
                token = json.loads(r.read())["token"]
            headers = {"X-Local-Token": token, "Content-Type": "application/json"}

            # 1. Valid minimal PDF base64 upload via /api/industrial/pdf_extract
            text_stream = b"BT /F1 12 Tf 72 720 Td (Teklif: upload@katalogpdf.example Tel: 0216 555 44 33) Tj ET"
            objs = [
                b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
                b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
                b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
                f"4 0 obj << /Length {len(text_stream)} >> stream\n".encode() + text_stream + b"\nendstream endobj\n",
                b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
            ]
            pdf_bytes = bytearray(b"%PDF-1.4\n")
            offsets = []
            for obj in objs:
                offsets.append(len(pdf_bytes))
                pdf_bytes.extend(obj)
            xref_pos = len(pdf_bytes)
            pdf_bytes.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
            for off in offsets:
                pdf_bytes.extend(f"{off:010d} 00000 n \n".encode())
            pdf_bytes.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
            b64_payload = "data:application/pdf;base64," + base64.b64encode(bytes(pdf_bytes)).decode("ascii")

            req_up = urllib.request.Request(
                base + "api/industrial/pdf_extract",
                data=json.dumps({"file_b64": b64_payload, "filename": "fiyat_listesi.pdf"}).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req_up, timeout=45) as resp:
                up_json = json.loads(resp.read())
            self.assertEqual(up_json["source"], "fiyat_listesi.pdf")
            self.assertIn("upload@katalogpdf.example", up_json["emails"])
            self.assertIn("+902165554433", up_json["phones"])

            # Non-PDF base64 upload must be rejected (HTTP 400)
            req_bad = urllib.request.Request(
                base + "api/industrial/pdf_extract",
                data=json.dumps({"file_b64": base64.b64encode(b"NOT_A_PDF").decode("ascii")}).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req_bad, timeout=5)
            self.assertEqual(ctx.exception.code, 400)
            ctx.exception.close()

            # 2. Batch email verify endpoint
            req_batch = urllib.request.Request(
                base + "api/industrial/verify_email",
                data=json.dumps({"emails": ["satis@mailinator.com", "invalid-syntax", "satis@mailinator.com"]}).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req_batch, timeout=15) as resp:
                b_json = json.loads(resp.read())
            self.assertEqual(b_json["count"], 2)
            statuses = {x["normalized_email"]: x["smtp_status"] for x in b_json["results"]}
            self.assertEqual(statuses["satis@mailinator.com"], "undeliverable")
            self.assertEqual(statuses["invalid-syntax"], "undeliverable")
        finally:
            server.shutdown()
            server.server_close()

        # 3. Frontend UI wiring completeness check (zero disconnected V8 engines)
        root = pathlib.Path(__file__).resolve().parents[1]
        html_src = (root / "hosting" / "index.html").read_text(encoding="utf-8")
        js_src = (root / "hosting" / "app.js").read_text(encoding="utf-8")
        for ui_id in ("verifySmtpBatchBtn", "exportCrmHtmlBtn", "exportBundleBtn", "pdfExtractBtn", "naceClassifyBtn"):
            self.assertIn(ui_id, html_src)
            self.assertIn(ui_id, js_src)
        for v8_route in ("industrial/pdf_extract", "industrial/classify_nace", "industrial/verify_email", "v8/health", "v8/export-crm.html", "export.bundle"):
            self.assertIn(v8_route, js_src)
        self.assertIn("email_deliverability_map", js_src)
        self.assertIn("r.socials", js_src)
