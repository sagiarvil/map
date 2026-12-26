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
            finally:
                server.shutdown()
                server.server_close()
                st.close()


if __name__ == "__main__":
    unittest.main()
