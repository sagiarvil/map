"""Unit & HTTP integration tests for Tier-0 Live Tender, TOKİ, School/Hospital & Subcontractor Engine."""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

import app
import catalog
import direct_procurement_spider
import tender_signal_engine


class TenderSignalEngineTests(unittest.TestCase):
    def test_relevance_filter_accepts_fitout_and_rejects_unrelated_consumables(self) -> None:
        self.assertTrue(
            tender_signal_engine._is_relevant_fitout_or_building_tender(
                "Etlik Şehir Hastanesi Kütüphanesi İçin Tefrişat Alımı",
                "ANKARA İL KÜLTÜR VE TURİZM MÜDÜRLÜĞÜ",
            )
        )
        self.assertTrue(
            tender_signal_engine._is_relevant_fitout_or_building_tender(
                "24 Derslikli İlkokul Yapım İşi",
                "İSTANBUL VALİLİĞİ YİKOB",
            )
        )
        self.assertTrue(
            tender_signal_engine._is_relevant_fitout_or_building_tender(
                "Rektörlük İdari Bina Karşılama Bankosu ve Kafeterya Mobilyası Alımı",
                "EGE ÜNİVERSİTESİ",
            )
        )
        # Hard noise exclusions
        self.assertFalse(
            tender_signal_engine._is_relevant_fitout_or_building_tender(
                "Hastane İçin 24 Aylık Tıbbi Sarf ve Reaktif Kit Alımı",
                "İL SAĞLIK MÜDÜRLÜĞÜ",
            )
        )
        self.assertFalse(
            tender_signal_engine._is_relevant_fitout_or_building_tender(
                "Okullar İçin Motorin ve Kömür Akaryakıt Alımı",
                "MİLLİ EĞİTİM MÜDÜRLÜĞÜ",
            )
        )
        self.assertFalse(
            tender_signal_engine._is_relevant_fitout_or_building_tender(
                "Belediye Asfalt Sathi Kaplama ve Kanalizasyon Hattı İşi",
                "BÜYÜKŞEHİR BELEDİYESİ",
            )
        )
        self.assertFalse(
            tender_signal_engine._is_relevant_fitout_or_building_tender(
                "Çevre Danışmanlık Hizmeti Alınacak",
                "KASTAMONU İL SAĞLIK MÜDÜRLÜĞÜ",
            )
        )

    def test_date_parser_contact_extractor_and_turkish_domain_gate(self) -> None:
        self.assertEqual(tender_signal_engine._parse_tr_date_to_iso("21.01.2027 15:00"), "2027-01-21")
        self.assertEqual(tender_signal_engine._parse_tr_date_to_iso("30 Aralık 2026 10:30"), "2026-12-30")
        self.assertEqual(tender_signal_engine._parse_tr_date_to_iso("2026-12-28"), "2026-12-28")

        phs, ems = tender_signal_engine._extract_contacts_from_text(
            "Telefon: 0 (312) 565 20 00, Cep: 0532 444 55 66, E-posta: satinalma@ankara.edu.tr ve kurum@hs01.kep.tr"
        )
        self.assertIn("+903125652000", phs)
        self.assertIn("+905324445566", phs)
        self.assertIn("satinalma@ankara.edu.tr", ems)
        self.assertNotIn("kurum@hs01.kep.tr", ems)

        # Foreign / spam / legal blog gate
        self.assertFalse(
            tender_signal_engine._is_trusted_turkish_signal_url(
                "https://v-ar.cz/random-spam",
                "Furniture design",
                "Czech interior site",
            )
        )
        self.assertFalse(
            tender_signal_engine._is_trusted_turkish_signal_url(
                "https://ornekavukat.com.tr/eser-sozlesmesinde-alt-yuklenici-nedir",
                "Eser Sözleşmesinde Alt Yüklenici Nedir? Yargıtay Kararları",
                "Hukuk bürosu makalesi",
            )
        )
        self.assertTrue(
            tender_signal_engine._is_trusted_turkish_signal_url(
                "https://satinalma.itu.edu.tr/ihale-duyurusu-mobilya-2026",
                "İTÜ Kampüs Kafeterya ve Tefrişat İhale Duyurusu 2026",
                "Üniversitemiz yerleşkesi için mobilya ve banko teklif isteme ilanı",
            )
        )

    def test_7_dimension_ppe_calculation_and_unit_estimation(self) -> None:
        ref_day = dt.date(2026, 12, 26)
        econ = tender_signal_engine.calculate_opportunity_economics(
            title="300 Yataklı Ek Hastane Binası Hasta Kabul Bankosu, Kafeterya ve Tefrişat Alımı",
            organization="ANKARA İL SAĞLIK MÜDÜRLÜĞÜ",
            category_type="hastane_saglik",
            source_key="ilan_gov_tr",
            ikn="2026/2665627",
            tender_date_iso="2026-12-31",
            quantity_summary="18 Kalem Hastane Banko ve Sabit Tefrişat",
            phones=["+903125554433"],
            emails=["satinalma@saglik.gov.tr"],
            official_url="https://www.ilan.gov.tr/ilan/2337438/ihale",
            city="Ankara",
            today=ref_day,
        )
        self.assertGreaterEqual(econ["ppe_score"], 90)
        self.assertEqual(sum(econ["ppe_breakdown"].values()), min(100, sum(econ["ppe_breakdown"].values())))
        self.assertEqual(econ["status_code"], "upcoming_urgent")
        self.assertIn("karsilama_bankosu", econ["product_ids"])
        self.assertIn("kahve_hucresi", econ["product_ids"])
        self.assertIn("2026/2665627", econ["manual_pitch_text"])
        self.assertIn("Hasta Kabul", econ["calculated_units_summary"])
        self.assertIn("18 Kalem", econ["calculated_units_summary"])
        self.assertNotIn("[INFERENCE]", econ["estimated_budget_band"])
        self.assertNotIn("[STRONG INFERENCE]", econ["estimated_budget_band"])
        self.assertNotIn("₺350B", econ["estimated_budget_band"])
        self.assertNotIn("1–4 Karşılama Bankosu", econ["calculated_units_summary"])

        toki_econ = tender_signal_engine.calculate_opportunity_economics(
            title="Mersin Tarsus 506 Adet Konut ve 9 Dükkanlı Ticaret Merkezi İnşaatı",
            organization="TOKİ Başkanlığı",
            category_type="toki_konut_sosyal",
            source_key="toki_gov_tr",
            ikn="2026/2349855",
            tender_date_iso="2026-12-30",
            status_hint="evaluation_subcontract",
            today=ref_day,
        )
        self.assertEqual(toki_econ["status_code"], "evaluation_subcontract")
        self.assertIn("506 Adet Konut", toki_econ["calculated_units_summary"])
        self.assertIn("4734 Açık İhale (TOKİ)", toki_econ["estimated_budget_band"])
        self.assertNotIn("[INFERENCE]", toki_econ["estimated_budget_band"])
        self.assertNotIn("[STRONG INFERENCE]", toki_econ["estimated_budget_band"])

        # Declared TL contract value must be extracted verbatim without inventing ranges
        declared_econ = tender_signal_engine.calculate_opportunity_economics(
            title="Mardin Şehir Hastanesi 6,27 Milyar TL Sözleşme Bedelli Yapım İşi",
            organization="Ahes İnşaat",
            category_type="taseron_muteahhit",
            source_key="awarded_winner_osint",
            ikn="SÖZLEŞME-YENİ",
            status_hint="awarded_subcontract",
            today=ref_day,
        )
        self.assertIn("6,27 Milyar TL", declared_econ["estimated_budget_band"])
        self.assertNotIn("[INFERENCE]", declared_econ["estimated_budget_band"])

        # 4734 Md. 22/d Doğrudan Temin must show real statutory regime & zero fake '1–4 Karşılama Bankosu'
        dt_econ = tender_signal_engine.calculate_opportunity_economics(
            title="Hizmet Binası Danışma Bankosu ve 12 Adet Büro Dolabı Alımı",
            organization="Çankaya Belediyesi Destek Hizmetleri Müdürlüğü",
            category_type="dogrudan_temin_direkt",
            source_key="spider_81_il_dt",
            ikn="26DT2584136",
            tender_date_iso="2026-12-30",
            city="Ankara",
            today=ref_day,
        )
        self.assertIn("4734 Md. 22/d Doğrudan Temin", dt_econ["estimated_budget_band"])
        self.assertIn("Ankara Büyükşehir Limiti İçi", dt_econ["estimated_budget_band"])
        self.assertNotIn("1–4 Karşılama Bankosu", dt_econ["calculated_units_summary"])
        self.assertNotIn("₺350B", dt_econ["estimated_budget_band"])
        self.assertNotIn("[INFERENCE]", dt_econ["estimated_budget_band"])

    def test_sqlite_bootstrap_cross_enrichment_and_http_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_file = pathlib.Path(tmp) / "ts_test.sqlite3"
            st = app.Store(db_file)
            server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
            server.store = st  # type: ignore[attr-defined]
            server.discovery = threading.BoundedSemaphore(1)  # type: ignore[attr-defined]
            th = threading.Thread(target=server.serve_forever, daemon=True)
            th.start()
            try:
                # Insert a local 1.73M contractor & private college record to verify cross-enrichment
                with st.db() as c:
                    c.execute(
                        "INSERT INTO places(id,name,category,search_text,region,address,lat,lon,website,confidence,operating,source,imported,provenance) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            "tr:contractor:ronesans",
                            "RÖNESANS İNŞAAT TAAHHÜT A.Ş.",
                            "İnşaat ve Müteahhitlik",
                            catalog.fold("RÖNESANS İNŞAAT TAAHHÜT A.Ş. ankara turkiye"),
                            "Ankara, Türkiye",
                            "Çankaya",
                            39.90,
                            32.85,
                            "https://www.ronesans.com",
                            0.98,
                            "open",
                            "local_1_73m",
                            "2026-12-26",
                            "[]",
                        ),
                    )
                    c.execute(
                        "INSERT INTO place_meta(place_id,province,district,emails,phones) VALUES (?,?,?,?,?)",
                        (
                            "tr:contractor:ronesans",
                            "Ankara",
                            "Çankaya",
                            '["satinalma@ronesans.com", "ihale@hs01.kep.tr"]',
                            '["+903124413141", "+905321112233"]',
                        ),
                    )
                    if catalog.HAS_FTS5:
                        c.execute("INSERT INTO places_fts(places_fts) VALUES('rebuild')")

                base = f"http://127.0.0.1:{server.server_port}/"
                token = json.loads(urllib.request.urlopen(base + "api/session", timeout=5).read())["token"]
                hdr = {"X-Local-Token": token, "Content-Type": "application/json"}

                # 1) Offline scan_live (include_network=False) enriches verified contractors & private school chains
                req_scan = urllib.request.Request(
                    base + "api/industrial/tenders_signals/scan_live",
                    data=json.dumps({"include_network": False}).encode("utf-8"),
                    headers=hdr,
                    method="POST",
                )
                scan_res = json.loads(urllib.request.urlopen(req_scan, timeout=15).read())
                self.assertTrue(scan_res["ok"])
                self.assertGreaterEqual(scan_res["total_indexed"], 25)
                self.assertGreaterEqual(scan_res["cross_enriched_contacts"], 1)

                # 2) Query subcontractor category in Ankara -> Rönesans must carry cross-enriched satinalma@ronesans.com & NO kep.tr!
                req_q = urllib.request.Request(
                    base + "api/industrial/tenders_signals",
                    data=json.dumps({
                        "category_type": "taseron_muteahhit",
                        "province": "Ankara",
                        "q": "Rönesans",
                    }).encode("utf-8"),
                    headers=hdr,
                    method="POST",
                )
                q_res = json.loads(urllib.request.urlopen(req_q, timeout=10).read())
                self.assertGreaterEqual(q_res["total"], 1)
                row0 = q_res["rows"][0]
                self.assertIn("satinalma@ronesans.com", row0["emails"])
                self.assertFalse(any(e.endswith(".kep.tr") for e in row0["emails"]))
                self.assertTrue(row0["whatsapp_url"].startswith("https://wa.me/"))

                # 3) Query private school chain category
                req_school = urllib.request.Request(
                    base + "api/industrial/tenders_signals",
                    data=json.dumps({"category_type": "okul_universite"}).encode("utf-8"),
                    headers=hdr,
                    method="POST",
                )
                school_res = json.loads(urllib.request.urlopen(req_school, timeout=10).read())
                self.assertGreaterEqual(school_res["total"], 5)

                # 4) CSV & XLSX export verification
                req_csv = urllib.request.Request(
                    base + "api/industrial/tenders_signals/export.csv",
                    data=json.dumps({"rows": q_res["rows"]}).encode("utf-8"),
                    headers=hdr,
                    method="POST",
                )
                csv_txt = urllib.request.urlopen(req_csv, timeout=10).read().decode("utf-8-sig")
                self.assertIn("Rönesans", csv_txt)
                self.assertIn("PPE Skoru", csv_txt)

                req_xlsx = urllib.request.Request(
                    base + "api/industrial/tenders_signals/export.xlsx",
                    data=json.dumps({"rows": q_res["rows"]}).encode("utf-8"),
                    headers=hdr,
                    method="POST",
                )
                xlsx_bytes = urllib.request.urlopen(req_xlsx, timeout=10).read()
                self.assertGreater(len(xlsx_bytes), 500)

                # 5) Query Direkt Alım & Doğrudan Temin (3-tier: Kamu + Yarı-Kamu + Özel/Holding)
                req_dt_priv = urllib.request.Request(
                    base + "api/industrial/tenders_signals",
                    data=json.dumps({
                        "category_type": "dogrudan_temin_direkt",
                        "ownership_tier": "ozel_holding",
                    }).encode("utf-8"),
                    headers=hdr,
                    method="POST",
                )
                dt_priv_res = json.loads(urllib.request.urlopen(req_dt_priv, timeout=10).read())
                self.assertGreaterEqual(dt_priv_res["total"], 10)
                self.assertTrue(all(r["ownership_tier"] == "ozel_holding" for r in dt_priv_res["rows"]))

                req_dt_semi = urllib.request.Request(
                    base + "api/industrial/tenders_signals",
                    data=json.dumps({
                        "category_type": "dogrudan_temin_direkt",
                        "ownership_tier": "yari_kamu",
                    }).encode("utf-8"),
                    headers=hdr,
                    method="POST",
                )
                dt_semi_res = json.loads(urllib.request.urlopen(req_dt_semi, timeout=10).read())
                self.assertGreaterEqual(dt_semi_res["total"], 6)
                self.assertTrue(all(r["ownership_tier"] == "yari_kamu" for r in dt_semi_res["rows"]))

                # 6) Verify expired records are strictly blocked at read & scan time
                with st.db() as c:
                    tender_signal_engine.ensure_tender_schema(c)
                    c.execute(
                        "INSERT INTO commercial_tenders_signals("
                        "signal_id,category_type,source_key,source_badge,ikn,title,organization,province,"
                        "tender_date_raw,tender_date_iso,status_code,status_label,ppe_score,updated_at"
                        ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            "sig_expired_test_01",
                            "dogrudan_temin_direkt",
                            "spider_81_il_dt",
                            "Eski Test",
                            "26DT0000001",
                            "Eski Tarihli Mobilya Alımı",
                            "Test Kurumu",
                            "Ankara",
                            "01.05.2026",
                            "2026-05-01",
                            "active_open",
                            "Açık",
                            90,
                            "2026-05-01T00:00:00Z",
                        ),
                    )
                tender_signal_engine._invalidate_query_cache()
                req_exp = urllib.request.Request(
                    base + "api/industrial/tenders_signals",
                    data=json.dumps({"q": "26DT0000001"}).encode("utf-8"),
                    headers=hdr,
                    method="POST",
                )
                exp_res = json.loads(urllib.request.urlopen(req_exp, timeout=10).read())
                self.assertEqual(exp_res["total"], 0)
            finally:
                server.shutdown()
                server.server_close()
                st.close()

    def test_direct_procurement_spider_3tier_and_zero_expired_gate(self) -> None:
        ref = dt.date(2026, 12, 26)
        # Expired dates & concluded notices MUST return True
        self.assertTrue(
            direct_procurement_spider.is_expired_or_concluded(
                tender_date_raw="24.12.2026 10:00",
                title="Mobilya Alımı İşi",
                today=ref,
            )
        )
        self.assertTrue(
            direct_procurement_spider.is_expired_or_concluded(
                title="14May 2026 Ofis Tefrişat İhale Sonucu",
                today=ref,
            )
        )
        self.assertTrue(
            direct_procurement_spider.is_expired_or_concluded(
                title="26DT1495705 Sonuçlanan Doğrudan Temin",
                url="https://cekmekoy.bel.tr/Files/doc.pdf",
                today=ref,
            )
        )
        self.assertTrue(
            direct_procurement_spider.is_expired_or_concluded(
                title="Doğrudan Temin Duyurusu",
                url="https://sur.meb.gov.tr/meb_iys_dosyalar/2026_07/duyuru.pdf",
                today=ref,
            )
        )
        # Upcoming / current active notices MUST return False (not expired)
        self.assertFalse(
            direct_procurement_spider.is_expired_or_concluded(
                tender_date_raw="29.12.2026 14:00",
                title="Karşılama Bankosu ve Büro Mobilyası Doğrudan Temin Alımı",
                url="https://ankaraism.saglik.gov.tr/TR-185202/dogrudan-temin.html",
                today=ref,
            )
        )
        self.assertFalse(
            direct_procurement_spider.is_expired_or_concluded(
                tender_date_raw="18.01.2027",
                title="Yeni Mahalle Ortaokulu Doğrudan Temin Duyurusu (Mobilya Mal Alımı)",
                url="https://cinar.meb.gov.tr/meb_iys_dosyalar/2026_12/26DT2504498.pdf",
                today=ref,
            )
        )

        # Relevance filter for direct procurement
        self.assertTrue(
            direct_procurement_spider.is_valid_direct_procurement_item(
                "Hizmet Binası Danışma Bankosu, Kafeterya ve Büro Mobilyası Doğrudan Temin Alımı",
                "4734 Md. 22/d kapsamında teklif mektubu",
                "https://sanliurfa.bel.tr/kategori/455/0/dogrudan-temin",
                tender_date_raw="30.12.2026",
                today=ref,
            )
        )
        self.assertFalse(
            direct_procurement_spider.is_valid_direct_procurement_item(
                "Hastane Geneli Perfüzör Enjektörü ve Hemogram Kan Tüpü Alımı",
                "Doğrudan Temin",
                "https://ankarasehir.saglik.gov.tr/TR-408391/dogrudan-temin-ilanlari.html",
                tender_date_raw="28.12.2026",
                today=ref,
            )
        )

        # 3-Tier ownership classification
        t_priv, _ = direct_procurement_spider.classify_buyer_ownership_tier(
            "Zorlu Holding A.Ş. Tedarikçi Masası", "https://www.zorlu.com.tr"
        )
        self.assertEqual(t_priv, "ozel_holding")
        t_semi, _ = direct_procurement_spider.classify_buyer_ownership_tier(
            "OSTİM Organize Sanayi Bölgesi Müdürlüğü", "https://www.ostim.org.tr"
        )
        self.assertEqual(t_semi, "yari_kamu")
        t_pub, _ = direct_procurement_spider.classify_buyer_ownership_tier(
            "T.C. Ankara İl Sağlık Müdürlüğü", "https://ankaraism.saglik.gov.tr"
        )
        self.assertEqual(t_pub, "kamu")
        t_vakif, _ = direct_procurement_spider.classify_buyer_ownership_tier(
            "İstanbul Gedik Üniversitesi Rektörlüğü", "https://www.gedik.edu.tr"
        )
        self.assertEqual(t_vakif, "yari_kamu")
        t_ted, _ = direct_procurement_spider.classify_buyer_ownership_tier(
            "TED Üniversitesi", "https://www.tedu.edu.tr"
        )
        self.assertEqual(t_ted, "yari_kamu")

        # Glued HTML cell dates (e.g. 'İŞİ08.12.2026Teklif') MUST parse and block expired rows
        self.assertEqual(
            direct_procurement_spider.parse_any_tr_date_iso(
                "M.E.MAMOGRAFİ CİHAZLARI BAKIM ONARIM İŞİ08.12.2026Teklif Cetveli"
            ),
            "2026-12-08",
        )
        self.assertFalse(
            direct_procurement_spider.is_valid_direct_procurement_item(
                "Bina Mobilya Tadilatı İŞİ08.12.2026Teklif Cetveli",
                "Doğrudan Temin",
                "https://ankaraism.saglik.gov.tr/TR-185202/dogrudan-temin.html",
                today=ref,
            )
        )
        # Lease/rental tenders ('işletme hakkı', 'kantin yeri kiralama') MUST be rejected
        self.assertFalse(
            tender_signal_engine._is_relevant_fitout_or_building_tender(
                "2 adet kafeterya alanı işletme hakkı ihalesi ilanı",
                "İSTANBUL GEDİK ÜNİVERSİTESİ REKTÖRLÜĞÜ",
            )
        )
        self.assertFalse(
            direct_procurement_spider.is_valid_direct_procurement_item(
                "Konya Ereğli Devlet Hastanesi Kantin Yeri Kiralama İhalesi",
                "Doğrudan Temin",
                "https://konyaism.saglik.gov.tr/TR-395843/kantin.html",
                tender_date_raw="30.12.2026",
                today=ref,
            )
        )

        # In-memory .docx 26DT parser
        import io
        import zipfile
        docx_buf = io.BytesIO()
        with zipfile.ZipFile(docx_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "word/document.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body><w:p><w:t>Doğrudan Temin Alım Kaydı 26DT2584136 "
                "İdarenin Adı: Çankaya Belediyesi Destek Hizmetleri Müdürlüğü "
                "İşin Adı: Karşılama Bankosu, Kahve Köşesi ve Büro Mobilyası Alımı "
                "Son Teklif Verme Tarihi: 30.12.2026 14:30 "
                "Telefon: 0312 458 89 00 E-posta: satinalma@cankaya.bel.tr</w:t></w:p></w:body></w:document>",
            )
        docx_meta = direct_procurement_spider.parse_docx_dogrudan_temin_bytes(docx_buf.getvalue(), "test.docx")
        self.assertEqual(docx_meta["dt_no"], "26DT2584136")
        self.assertEqual(docx_meta["deadline_iso"], "2026-12-30")
        self.assertIn("Karşılama Bankosu", docx_meta["isin_adi"])
        self.assertIn("+903124588900", docx_meta["phones"])
        self.assertIn("satinalma@cankaya.bel.tr", docx_meta["emails"])

    def test_apex_6_engines_hidden_spec_xlsx_boq_winner_nature_and_bridge(self) -> None:
        import io
        import zipfile

        # 1) Hidden spec item extraction inside generic renovation / hotel / holding / muhtelif titles
        hid_items, is_hid = direct_procurement_spider.extract_hidden_spec_items(
            "Merkez Kampüs Binası Bakım Onarım ve Muhtelif Mal Alımı İşi",
            "Teknik Şartname Madde 4: Giriş lobisi için 2 adet karşılama bankosu, 3 adet danışma masası, "
            "personel katı için modüler kahve köşesi, kafeterya mobilyası, sabit mobilya, vestiyer ve "
            "alüminyum cam bölme duvar imalatı yapılacaktır.",
        )
        self.assertTrue(is_hid)
        self.assertIn("Karşılama Bankosu", hid_items)
        self.assertIn("Danışma Masası", hid_items)
        self.assertIn("Kahve Köşesi", hid_items)
        self.assertTrue(any("Vestiyer" in x or "Sabit Mobilya" in x or "Kafeterya" in x for x in hid_items))

        # 2) In-memory .xlsx BOQ ("Birim Fiyat Teklif Cetveli") line-item reader
        xlsx_buf = io.BytesIO()
        with zipfile.ZipFile(xlsx_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"/>')
            zf.writestr(
                "xl/sharedStrings.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="6" uniqueCount="6">'
                "<si><t>Doğrudan Temin No: 27DT1002345 İşin Adı: İdari Bina Muhtelif Donanım Alımı</t></si>"
                "<si><t>Son Teklif Verme Tarihi: 15.02.2027 14:00</t></si>"
                "<si><t>Poz 1: Özel İmalat Karşılama Bankosu ve Danışma Masası (4 Adet)</t></si>"
                "<si><t>Poz 2: Personel Dinlenme Alanı Kahve Köşesi, Vestiyer ve Bölme Duvar</t></si>"
                "<si><t>İrtibat: 0212 333 44 55</t></si>"
                "<si><t>satinalma@ornekholding.com.tr</t></si>"
                "</sst>",
            )
            zf.writestr(
                "xl/worksheets/sheet1.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                '<row r="2"><c r="A2" t="s"><v>2</v></c></row>'
                '<row r="3"><c r="A3" t="s"><v>3</v></c></row>'
                '<row r="4"><c r="A4" t="s"><v>4</v></c><c r="B4" t="s"><v>5</v></c></row>'
                "</sheetData></worksheet>",
            )
        boq_meta = direct_procurement_spider.parse_xlsx_boq_bytes(xlsx_buf.getvalue(), "teklif_cetveli.xlsx")
        self.assertEqual(boq_meta["dt_no"], "27DT1002345")
        self.assertEqual(boq_meta["deadline_iso"], "2027-02-15")
        self.assertTrue(boq_meta["is_hidden_spec"])
        self.assertIn("Karşılama Bankosu", boq_meta["hidden_spec_items"])
        self.assertIn("+902123334455", boq_meta["phones"])
        self.assertIn("satinalma@ornekholding.com.tr", boq_meta["emails"])

        # 3) Winning contractor extractor (both ALL-CAPS and Title-Case headlines) & SHA-256 board snapshot diff
        winner_nm = direct_procurement_spider.extract_winning_contractor_name(
            "300 Yataklı Devlet Hastanesi Yapım İşi ihalesi sonucunda yüklenici: RÖNESANS İNŞAAT TAAHHÜT A.Ş. ile sözleşme imzalanmıştır."
        )
        self.assertIn("RÖNESANS", winner_nm.upper())
        winner_yda = direct_procurement_spider.extract_winning_contractor_name(
            "YDA İnşaat 5,58 Milyar TL'lik İhaleyi Kazandı! TOKİ Aile ve Sosyal Hizmetler Bakanlığı yeni hizmet binası sözleşmesi imzalandı."
        )
        self.assertEqual(winner_yda, "YDA İnşaat")
        winner_ark = direct_procurement_spider.extract_winning_contractor_name(
            "ARK İnşaat Sanayi ve Ticaret A.Ş. ile Sözleşme İmzalandı."
        )
        self.assertIn("ARK İnşaat", winner_ark)
        sha_a = direct_procurement_spider.compute_board_content_sha256([{"unique_ref": "1", "title": "A"}])
        sha_b = direct_procurement_spider.compute_board_content_sha256([{"unique_ref": "1", "title": "B"}])
        self.assertNotEqual(sha_a, sha_b)

        # 4) Strict signal_nature separation & ingest_bridge HTTP test
        future_iso = (dt.date.today() + dt.timedelta(days=14)).isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            db_file = pathlib.Path(tmp) / "ts_apex_test.sqlite3"
            st = app.Store(db_file)
            server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
            server.store = st  # type: ignore[attr-defined]
            server.discovery = threading.BoundedSemaphore(1)  # type: ignore[attr-defined]
            th = threading.Thread(target=server.serve_forever, daemon=True)
            th.start()
            try:
                with st.db() as c:
                    c.execute(
                        "INSERT INTO places(id,name,category,search_text,region,address,lat,lon,website,confidence,operating,source,imported,provenance) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            "tr:contractor:kalyon",
                            "KALYON İNŞAAT SANAYİ VE TİCARET A.Ş.",
                            "İnşaat",
                            catalog.fold("KALYON İNŞAAT SANAYİ VE TİCARET A.Ş. istanbul turkiye"),
                            "İstanbul, Türkiye",
                            "Üsküdar",
                            41.02,
                            29.04,
                            "https://www.kalyonholding.com",
                            0.99,
                            "open",
                            "local_1_73m",
                            "2026-12-27",
                            "[]",
                        ),
                    )
                    c.execute(
                        "INSERT INTO place_meta(place_id,province,district,emails,phones) VALUES (?,?,?,?,?)",
                        (
                            "tr:contractor:kalyon",
                            "İstanbul",
                            "Üsküdar",
                            '["satinalma@kalyonholding.com"]',
                            '["+902165556677"]',
                        ),
                    )
                    if catalog.HAS_FTS5:
                        c.execute("INSERT INTO places_fts(places_fts) VALUES('rebuild')")

                base = f"http://127.0.0.1:{server.server_port}/"
                token = json.loads(urllib.request.urlopen(base + "api/session", timeout=5).read())["token"]
                hdr = {"X-Local-Token": token, "Content-Type": "application/json"}

                # Seed baseline offline desks/contractors
                urllib.request.urlopen(
                    urllib.request.Request(
                        base + "api/industrial/tenders_signals/scan_live",
                        data=json.dumps({"include_network": False}).encode("utf-8"),
                        headers=hdr,
                        method="POST",
                    ),
                    timeout=15,
                ).read()

                # Before ingesting dated items: dated_live MUST be strictly 0 (zero static desk inflation!)
                q_dated_pre = json.loads(
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "api/industrial/tenders_signals",
                            data=json.dumps({"signal_nature": "dated_live"}).encode("utf-8"),
                            headers=hdr,
                            method="POST",
                        ),
                        timeout=10,
                    ).read()
                )
                self.assertEqual(q_dated_pre["total"], 0)

                # Ingest 1 dated hidden-spec hotel/holding tender + 1 awarded winning contractor via ingest_bridge
                bridge_payload = {
                    "items": [
                        {
                            "source_key": "tr_ip_bridge",
                            "unique_ref": "otel_renovasyon_2027_01",
                            "category_type": "dogrudan_temin_direkt",
                            "ikn": "27DT9988776",
                            "title": "5 Yıldızlı Kongre Oteli Genel Tadilat ve Muhtelif Donanım Alımı",
                            "organization": "Örnek Turizm ve Otelcilik Holding A.Ş.",
                            "province": "Antalya",
                            "tender_date_raw": future_iso,
                            "tender_date_iso": future_iso,
                            "spec_text": "Şartname kapsamında lobi karşılama bankosu, danışma masası, fuaye kahve köşesi, vestiyer ve sabit mobilya imal edilecektir.",
                            "official_url": "https://www.ornekotelholding.com.tr/ihale-duyurusu",
                        },
                        {
                            "source_key": "awarded_winner_osint",
                            "unique_ref": "winner_kalyon_kampus_01",
                            "category_type": "taseron_muteahhit",
                            "ikn": "SÖZLEŞME-YENİ",
                            "title": "Üniversite Kampüsü ve 400 Yataklı Hastane Yapım İşi Sözleşmesi",
                            "organization": "KALYON İNŞAAT SANAYİ VE TİCARET A.Ş.",
                            "contractor_name": "KALYON İNŞAAT SANAYİ VE TİCARET A.Ş.",
                            "province": "İstanbul",
                            "status_hint": "awarded_subcontract",
                            "quantity_summary": "Yeni sözleşme imzalandı, şantiye ince işler ve sabit mobilya taşeron alımı",
                            "official_url": "https://www.kalyonholding.com/duyuru",
                        },
                    ]
                }
                ing_res = json.loads(
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "api/industrial/tenders_signals/ingest_bridge",
                            data=json.dumps(bridge_payload).encode("utf-8"),
                            headers=hdr,
                            method="POST",
                        ),
                        timeout=10,
                    ).read()
                )
                self.assertTrue(ing_res["ok"])
                self.assertEqual(ing_res["ingested"], 2)

                # Verify dated_live returns ONLY the 1 real dated tender (zero undated static desks!)
                q_dated = json.loads(
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "api/industrial/tenders_signals",
                            data=json.dumps({"signal_nature": "dated_live"}).encode("utf-8"),
                            headers=hdr,
                            method="POST",
                        ),
                        timeout=10,
                    ).read()
                )
                self.assertEqual(q_dated["total"], 1)
                self.assertEqual(q_dated["rows"][0]["ikn"], "27DT9988776")
                self.assertTrue(q_dated["rows"][0]["is_hidden_spec"])
                self.assertIn("Karşılama Bankosu", q_dated["rows"][0]["hidden_spec_items"])
                self.assertTrue(q_dated["rows"][0]["is_newly_discovered"])

                # Verify hidden_spec filter
                q_hid = json.loads(
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "api/industrial/tenders_signals",
                            data=json.dumps({"signal_nature": "hidden_spec"}).encode("utf-8"),
                            headers=hdr,
                            method="POST",
                        ),
                        timeout=10,
                    ).read()
                )
                self.assertEqual(q_hid["total"], 1)

                # Verify winning contractor cross-enrichment from 1.73M SQLite
                q_win = json.loads(
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "api/industrial/tenders_signals",
                            data=json.dumps({"signal_nature": "awarded_winner", "q": "SÖZLEŞME-YENİ"}).encode("utf-8"),
                            headers=hdr,
                            method="POST",
                        ),
                        timeout=10,
                    ).read()
                )
                self.assertEqual(q_win["total"], 1)
                self.assertIn("satinalma@kalyonholding.com", q_win["rows"][0]["emails"])
                self.assertIn("+902165556677", q_win["rows"][0]["phones"])

                # Verify KPI card group filters (yari_kamu_ozel, kamu_toki_group, any_contact) + global_kpis persistence
                q_all_kpis = json.loads(
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "api/industrial/tenders_signals",
                            data=json.dumps({}).encode("utf-8"),
                            headers=hdr,
                            method="POST",
                        ),
                        timeout=10,
                    ).read()
                )
                gk = q_all_kpis["global_kpis"]
                self.assertEqual(gk["total"], q_all_kpis["total"])

                q_semi_priv = json.loads(
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "api/industrial/tenders_signals",
                            data=json.dumps({"ownership_tier": "yari_kamu_ozel"}).encode("utf-8"),
                            headers=hdr,
                            method="POST",
                        ),
                        timeout=10,
                    ).read()
                )
                self.assertEqual(q_semi_priv["total"], gk["semi_private_count"])
                self.assertEqual(q_semi_priv["global_kpis"]["total"], gk["total"])

                q_contact = json.loads(
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "api/industrial/tenders_signals",
                            data=json.dumps({"contact_mode": "any_contact"}).encode("utf-8"),
                            headers=hdr,
                            method="POST",
                        ),
                        timeout=10,
                    ).read()
                )
                self.assertEqual(q_contact["total"], gk["with_contact_count"])

                # 5) Noise gates for false-positive municipal waste / medical repair / bare portal titles
                self.assertFalse(
                    direct_procurement_spider.is_valid_direct_procurement_item(
                        "30.12.2026 AMELİYAT MASASI KUMANDA TAMİRİ Doğrudan Temin",
                        "Hastane satın alma",
                        "https://erudsim.erciyes.edu.tr/PurchaseList",
                    )
                )
                self.assertFalse(
                    direct_procurement_spider.is_valid_direct_procurement_item(
                        "Moloz ve Katı Atık Kaldırma Talebi | Ümraniye Belediyesi",
                        "Eski mobilya ve moloz toplama",
                        "https://umraniye.bel.tr/moloz",
                    )
                )
                self.assertFalse(
                    direct_procurement_spider.is_valid_direct_procurement_item(
                        "E-İhale - Esenler Belediyesi",
                        "Mefruşat ve tefrişat",
                        "https://esenler.bel.tr/e-ihale",
                    )
                )
            finally:
                server.shutdown()
                server.server_close()
                st.close()


if __name__ == "__main__":
    unittest.main()
