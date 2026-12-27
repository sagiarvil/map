"""Unit & HTTP integration tests for Tier-0 Commercial Product & High-Budget Buyer Engine."""
from __future__ import annotations

import json
import pathlib
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

import app
import catalog
import commercial_buyer_engine
import keyword_harvester


class CommercialBuyerEngineTests(unittest.TestCase):
    def test_verified_github_repos_and_product_segment_taxonomy(self) -> None:
        cat = commercial_buyer_engine.get_github_repositories_catalog()
        self.assertEqual(len(cat["repositories"]), 12)
        self.assertEqual(len(cat["products"]), 4)
        self.assertEqual(len(cat["segments"]), 12)
        for repo in cat["repositories"]:
            self.assertTrue(repo["repo_url"].startswith("https://github.com/"))
            self.assertGreater(repo["tr_records"], 0)

    def test_turkish_github_dataset_parsers_and_product_scoring(self) -> None:
        bist = commercial_buyer_engine.parse_pykap_bist_json([
            {"ticker": "ARCLK", "name": "ARÇELİK A.Ş.", "city": "İSTANBUL", "summary_page": "https://www.kap.org.tr/tr/sirket/arclk"},
            {"ticker": "DEVA", "name": "DEVA HOLDİNG A.Ş.", "city": "İSTANBUL", "summary_page": "https://www.kap.org.tr/tr/sirket/deva"},
            {"ticker": "KCHOL", "name": "KOÇ HOLDİNG A.Ş.", "city": "İSTANBUL", "summary_page": "https://www.kap.org.tr/tr/sirket/kchol"},
        ])
        self.assertEqual(len(bist), 3)
        seg_by_ticker = {r["ticker"]: r["segment"] for r in bist}
        self.assertEqual(seg_by_ticker["DEVA"], "pharma_congress")
        self.assertEqual(seg_by_ticker["KCHOL"], "bist_holding_plaza")

        banks = commercial_buyer_engine.parse_turkish_banks_json([
            {"slug": "akbank", "ad": "AKBANK T.A.Ş.", "kisa_ad": "AKBANK", "tur": "mevduat", "il": "İstanbul", "web": "http://www.akbank.com", "telefon": "(212)3855555", "adres": "Sabancı Center 4. Levent"}
        ])
        self.assertEqual(len(banks), 1)
        self.assertIn("+902123855555", banks[0]["phones"])
        self.assertEqual(banks[0]["segment"], "bank_finance_law_hq")

        avms = commercial_buyer_engine.parse_turkiye_avm_json([
            {"id": "15", "city_id": "34", "name": "İstinyePark", "address": "Sarıyer", "web": "https://istinyepark.com.tr"}
        ])
        self.assertEqual(avms[0]["city"], "İstanbul")
        self.assertEqual(avms[0]["segment"], "mall_cowork_gyo_airport")

        univs = commercial_buyer_engine.parse_tr_universities_json([
            {"id": 34, "province": "İSTANBUL", "universities": [
                {"name": "KOÇ ÜNİVERSİTESİ", "type": "Vakıf", "phone": "0 (212) 338 10 00", "website": "https://www.ku.edu.tr", "email": "rektorluk@ku.edu.tr", "adress": "Rumelifeneri Sarıyer"}
            ]}
        ])
        self.assertEqual(len(univs), 1)
        self.assertIn("+902123381000", univs[0]["phones"])
        self.assertIn("rektorluk@ku.edu.tr", univs[0]["emails"])

        clinics = commercial_buyer_engine.parse_turkclinics_csv(
            "name,province,district,address,type,type_en\n"
            "Özel DentGroup Ağız ve Diş Sağlığı Polikliniği,İstanbul,Kadıköy,Bağdat Cad.,Poliklinik,dental clinic\n"
        )
        self.assertEqual(clinics[0]["segment"], "dental_aesthetic_clinic")

        intel = commercial_buyer_engine.score_commercial_buyer(
            "Abdi İbrahim İlaç San. ve Tic. A.Ş.",
            "İlaç Sanayi",
            "github:titck_ilaclardb",
            "https://www.abdiibrahim.com.tr",
            ["satinalma@abdiibrahim.com.tr"],
            ["+902123668400"],
        )
        self.assertGreaterEqual(intel["payment_intent_score"], 86)
        self.assertIn("kongre_fuar_stand", intel["product_ids"])
        self.assertIn("kahve_hucresi", intel["product_ids"])
        self.assertIn("karsilama_bankosu", intel["product_ids"])

    def test_compound_facility_and_congress_roles_in_keyword_harvester(self) -> None:
        p_fm = keyword_harvester.expand_keyword_profile("holding idari işler")
        self.assertTrue(p_fm["is_compound_entity_dept"])
        self.assertEqual(p_fm["entity_terms"], ["holding"])
        self.assertIn("idariisler", p_fm["email_prefixes"])

        p_cg = keyword_harvester.expand_keyword_profile("ilaç kongre")
        self.assertTrue(p_cg["is_compound_entity_dept"])
        self.assertEqual(p_cg["entity_terms"], ["ilac"])
        self.assertIn("kongre", p_cg["email_prefixes"])

    def test_query_and_http_commercial_buyers_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_file = pathlib.Path(tmp) / "cb_test.sqlite3"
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
                            "gh:bist:deva",
                            "DEVA HOLDİNG A.Ş. (BIST: DEVA)",
                            "İlaç ve Biyoteknoloji Sanayi",
                            catalog.fold("DEVA HOLDİNG A.Ş. ilaç pharma kahve hucresi karsilama bankosu istanbul turkiye"),
                            "İstanbul, Türkiye",
                            "Küçükçekmece",
                            41.02,
                            28.80,
                            "https://www.deva.com.tr",
                            0.97,
                            "open",
                            "github:pykap_bist",
                            "2026-12-26",
                            json.dumps([{"dataset": "github:pykap_bist", "segment": "pharma_congress"}]),
                        ),
                    )
                    c.execute(
                        "INSERT INTO place_meta(place_id,province,district,emails,phones) VALUES (?,?,?,?,?)",
                        ("gh:bist:deva", "İstanbul", "Küçükçekmece", '["satinalma@deva.com.tr"]', '["+902126929292"]'),
                    )
                    if catalog.HAS_FTS5:
                        c.execute("INSERT INTO places_fts(places_fts) VALUES('rebuild')")

                base = f"http://127.0.0.1:{server.server_port}/"
                token = json.loads(urllib.request.urlopen(base + "api/session", timeout=5).read())["token"]
                hdr = {"X-Local-Token": token, "Content-Type": "application/json"}

                req = urllib.request.Request(
                    base + "api/industrial/commercial_buyers",
                    data=json.dumps({"product": "kongre_fuar_stand", "source_filter": "github_only"}).encode("utf-8"),
                    headers=hdr,
                    method="POST",
                )
                res = json.loads(urllib.request.urlopen(req, timeout=10).read())
                self.assertEqual(res["total"], 1)
                self.assertEqual(res["github_verified"], 1)
                self.assertEqual(res["rows"][0]["segment_id"], "pharma_congress")

                req_csv = urllib.request.Request(
                    base + "api/industrial/commercial_buyers/export.csv",
                    data=json.dumps({"rows": res["rows"]}).encode("utf-8"),
                    headers=hdr,
                    method="POST",
                )
                csv_raw = urllib.request.urlopen(req_csv, timeout=10).read().decode("utf-8-sig")
                self.assertIn("DEVA HOLDİNG", csv_raw)
                self.assertIn("Kahve Hücresi", csv_raw)
            finally:
                server.shutdown()
                server.server_close()
                st.close()

    def test_all_12_github_parsers_hospital_guard_and_persistent_session_token(self) -> None:
        bist_sym = commercial_buyer_engine.parse_bist_symbols_json([
            {"name": "ASELSAN ELEKTRONİK SANAYİ VE TİCARET A.Ş.", "symbol": "ASELS"},
        ])
        self.assertEqual(len(bist_sym), 1)
        self.assertEqual(bist_sym[0]["repo_id"], "bist_symbols")
        self.assertEqual(bist_sym[0]["segment"], "technopark_software_rd")

        cd_banks = commercial_buyer_engine.parse_commondata_tr_banks_csv(
            "code,name,type,digital_bank,fast_participant,website\n"
            "0010,T.C. ZİRAAT BANKASI A.Ş.,deposit_bank,false,true,http://www.ziraat.com.tr/\n"
        )
        self.assertEqual(len(cd_banks), 1)
        self.assertEqual(cd_banks[0]["repo_id"], "commondata_tr_nace_banks")
        self.assertEqual(cd_banks[0]["city"], "Ankara")

        ror_items = commercial_buyer_engine.parse_ror_tr_organizations_json([
            {
                "id": "https://ror.org/03gdf8x58",
                "names": [{"value": "ODTÜ Teknokent Ar-Ge Merkezi", "lang": "tr", "types": ["label", "ror_display"]}],
                "links": [{"type": "website", "value": "https://odtuteknokent.com.tr"}],
                "locations": [{"geonames_details": {"country_subdivision_name": "Ankara Province", "lat": 39.89, "lng": 32.78}}],
                "types": ["facility"],
            }
        ])
        self.assertEqual(len(ror_items), 1)
        self.assertEqual(ror_items[0]["repo_id"], "ror_tr_research_corps")
        self.assertEqual(ror_items[0]["city"], "Ankara")

        # Hospital groups must never be mislabeled as Pharma / GH:TİTCK-İlaç even if legacy provenance said pharma_congress
        mp_score = commercial_buyer_engine.score_commercial_buyer(
            "Medical Park Sağlık Grubu",
            "Özel Hastane",
            "github:titck_ilaclardb",
            "https://www.medicalpark.com.tr",
            ["info@medicalpark.com.tr"],
            ["+902122275555"],
            forced_segment="pharma_congress",
        )
        self.assertEqual(mp_score["segment_id"], "private_hospital_health_tourism")
        self.assertIn("ÖzelHastane", mp_score["github_badge"])

        # Persistent session token stability across restarts
        with tempfile.TemporaryDirectory() as tmp_d:
            p_dir = pathlib.Path(tmp_d)
            t1 = app._load_or_create_persistent_token(p_dir)
            t2 = app._load_or_create_persistent_token(p_dir)
            self.assertEqual(t1, t2)
            self.assertGreaterEqual(len(t1), 32)

        # Universal Procurement Email Priority: satinalma@ / purchasing@ / tedarik@ MUST rank #1,
        # while preserving all other reachable corporate emails (info@, iletisim@, etc.) right alongside
        import engine
        ranked = engine.prioritize_procurement_emails(
            [
                "info@ornekholding.com.tr",
                "iletisim@ornekholding.com.tr",
                "muhasebe@ornekholding.com.tr",
                "satinalma@ornekholding.com.tr",
                "idariisler@ornekholding.com.tr",
                "kurum@hs01.kep.tr",
            ],
            "https://www.ornekholding.com.tr",
        )
        self.assertEqual(ranked[0], "satinalma@ornekholding.com.tr")
        self.assertEqual(ranked[1], "idariisler@ornekholding.com.tr")
        self.assertIn("info@ornekholding.com.tr", ranked)
        self.assertIn("iletisim@ornekholding.com.tr", ranked)
        self.assertNotIn("kurum@hs01.kep.tr", ranked)

        # Zero fake guessed unit ranges like '(3–12 ünite)' in commercial buyer estimated_scope
        self.assertNotIn("3–12 ünite", mp_score["estimated_scope"])
        self.assertNotIn("4–20 ünite", mp_score["estimated_scope"])

        # Header menu ribbon removal check in hosting/index.html
        html_txt = (pathlib.Path(__file__).resolve().parent.parent / "hosting" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('class="netsis-menu-ribbon', html_txt)


if __name__ == "__main__":
    unittest.main()
