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
        self.assertIn("506 Konut", toki_econ["calculated_units_summary"])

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


if __name__ == "__main__":
    unittest.main()
