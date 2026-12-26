"""Unit tests for Tier-0 Pharmaceutical & Healthcare Vertical Engine and query parser."""
from __future__ import annotations

import unittest

import catalog
import keyword_harvester
import pharma_health_engine


class PharmaHealthEngineTests(unittest.TestCase):
    def test_intent_classification_and_pest_control_separation(self) -> None:
        p1 = pharma_health_engine.classify_pharma_health_intent("ilaç firmaları")
        self.assertTrue(p1["is_active"])
        self.assertEqual(p1["subvertical"], "pharma")
        self.assertFalse(p1["allow_pest_control"])

        p2 = pharma_health_engine.classify_pharma_health_intent("sağlık sektörü")
        self.assertTrue(p2["is_active"])
        self.assertEqual(p2["subvertical"], "hospital_clinic")

        p_pest = pharma_health_engine.classify_pharma_health_intent("böcek ilaçlama")
        self.assertTrue(p_pest["allow_pest_control"])
        self.assertFalse(p_pest["is_pharma"])

        self.assertTrue(pharma_health_engine.is_pest_or_agro_noise("Fidas Böcek İlaçlama", "pest control"))
        self.assertFalse(pharma_health_engine.is_pest_or_agro_noise("Abdi İbrahim İlaç San. ve Tic. A.Ş.", "pharmaceutical"))

    def test_ieis_aifd_and_titck_ilaclardb_parsers(self) -> None:
        ieis_html = '''
        <div class="card-news">
          <a href="https://www.abdiibrahim.com.tr/" target="_blank"></a>
          <div class="news-body">
            <h3>ABDİ İBRAHİM İLAÇ SAN. ve TİC. A.Ş.</h3>
            <p>Maslak - İSTANBUL<br />Tel/Phone : + 90 212 366 84 00<br /></p>
          </div>
        </div>
        '''
        ieis_rows = pharma_health_engine.parse_ieis_html(ieis_html)
        self.assertEqual(len(ieis_rows), 1)
        self.assertEqual(ieis_rows[0]["domain"], "abdiibrahim.com.tr")
        self.assertEqual(ieis_rows[0]["city"], "İstanbul")
        self.assertIn("+902123668400", ieis_rows[0]["phones"])

        aifd_html = '''
        <div id="acordeon-41" class="acordeon with-image">
          <div class="acordeon-title">Pfizer PFE İlaçları Anonim Şirketi</div>
          <div class="acordeon-body">
            <a href="https://www.pfizer.com.tr">Web</a>
            <p><strong>Adres:</strong> Levent, Şişli, İstanbul<br />
            <strong>Şehir:</strong> İstanbul<br />
            <strong>Telefon:</strong> +90 212 310 7000<br /></p>
          </div>
        </div>
        '''
        aifd_rows = pharma_health_engine.parse_aifd_html(aifd_html)
        self.assertEqual(len(aifd_rows), 1)
        self.assertEqual(aifd_rows[0]["domain"], "pfizer.com.tr")
        self.assertIn("+902123107000", aifd_rows[0]["phones"])

        titck_sample = [
            {
                "İlaç Bilgisi": {"İlaç Adı": "PAROL 500 MG"},
                "Satıcı Bilgisi": {"Firma Adı": "ATABAY KİMYA SANAYİ VE TİCARET A.Ş."},
                "Kategori Bilgisi": {"Category_1": "Sinir Sistemi"},
            },
            {
                "İlaç Bilgisi": {"İlaç Adı": "PAROL PLUS"},
                "Satıcı Bilgisi": {"Firma Adı": "ATABAY KİMYA SANAYİ VE TİCARET A.Ş."},
                "Kategori Bilgisi": {"Category_1": "Sinir Sistemi"},
            },
        ]
        titck_rows = pharma_health_engine.parse_titck_ilaclardb_json(titck_sample)
        self.assertEqual(len(titck_rows), 1)
        self.assertEqual(titck_rows[0]["drug_count"], 2)
        self.assertEqual(titck_rows[0]["domain"], "atabay.com")

    def test_qualifier_stripping_and_ontology_expansion_in_catalog_and_harvester(self) -> None:
        cat_ilac = catalog.terms("ilaç firmaları")
        self.assertIn("pharmaceutical", cat_ilac)
        self.assertIn("pharma", cat_ilac)
        self.assertNotIn("firmalari", cat_ilac)

        cat_saglik = catalog.terms("sağlık sektörü")
        self.assertIn("hospital", cat_saglik)
        self.assertNotIn("sektoru", cat_saglik)

        prof_ilac = keyword_harvester.expand_keyword_profile("ilaç firmaları")
        self.assertFalse(prof_ilac["is_compound_entity_dept"])
        self.assertIn("pharma", prof_ilac["synonyms_folded"])
        self.assertIn("pharmaceutical", prof_ilac["synonyms_folded"])
        self.assertIn("ilac", prof_ilac["synonyms_folded"])

        prof_comp = keyword_harvester.expand_keyword_profile("ilaç firmaları satın alma")
        self.assertTrue(prof_comp["is_compound_entity_dept"])
        self.assertEqual(prof_comp["entity_terms"], ["ilac"])
        self.assertTrue(keyword_harvester._matches_stage1_entity(
            {"company_name": "Novartis Pharma AG", "category": "Pharmaceutical", "domain": "novartis.com.tr"},
            prof_comp,
        ))

    def test_high_purchasing_power_b2b_ontology_nace_and_cross_engine_bridge(self) -> None:
        # 1. High-purchasing-power B2B sectors in catalog.py
        for query, expected in [
            ("savunma sanayi", "defense industry"),
            ("petrokimya firmaları", "petrochemical"),
            ("demir çelik fabrikaları", "iron and steel"),
            ("ecza deposu", "pharmaceutical wholesaler"),
            ("veri merkezi", "data center"),
            ("organize sanayi", "industrial park"),
            ("tersane", "shipyard"),
            ("havacılık", "aerospace"),
            ("beyaz eşya", "home appliances"),
            ("oluklu mukavva", "corrugated packaging"),
        ]:
            t_list = catalog.terms(query)
            self.assertIn(expected, t_list, f"Missing '{expected}' in catalog.terms('{query}'): {t_list}")

        # 2. Official NACE Rev. 2 resolution & reverse hints
        self.assertEqual(catalog.nace_to_sector_hint("21.20"), "ilaç")
        self.assertEqual(catalog.nace_to_sector_hint("30.40"), "savunma sanayi")
        self.assertEqual(catalog.nace_to_sector_hint("24.10.01"), "demir çelik")
        self.assertEqual(catalog.nace_to_sector_hint("64.20"), "holding")
        self.assertEqual(catalog.nace_to_sector_hint("63.11"), "veri merkezi")
        self.assertEqual(catalog.resolve_nace("Pharmaceutical", "Abdi İbrahim İlaç A.Ş.")[0], "21.20.01")
        self.assertEqual(catalog.resolve_nace("Savunma Sanayi", "ASELSAN A.Ş.")[0], "30.40.01")
        self.assertEqual(catalog.resolve_nace("Demir Çelik", "Erdemir Haddehane")[0], "24.10.01")

        # 3. Cross-engine propagation into Anahtar Kelime Avcısı & Pazaryerleri Avcısı
        prof_petro = keyword_harvester.expand_keyword_profile("petrokimya firmaları")
        self.assertIn("petrochemical", prof_petro["synonyms_folded"])
        self.assertIn("rafineri", prof_petro["synonyms_folded"])

        prof_steel_buy = keyword_harvester.expand_keyword_profile("demir çelik satın alma")
        self.assertTrue(prof_steel_buy["is_compound_entity_dept"])
        self.assertTrue(keyword_harvester._matches_stage1_entity(
            {"company_name": "Erdemir Iron and Steel Works", "category": "Haddehane", "domain": "erdemir.com.tr"},
            prof_steel_buy,
        ))
        self.assertFalse(keyword_harvester._matches_stage1_entity(
            {"company_name": "Mavi Butik Tekstil", "category": "Giyim", "domain": "mavibutik.com"},
            prof_steel_buy,
        ))

        prof_def_buy = keyword_harvester.expand_keyword_profile("savunma sanayi satın alma")
        self.assertTrue(prof_def_buy["is_compound_entity_dept"])
        self.assertTrue(keyword_harvester._matches_stage1_entity(
            {"company_name": "Rheinmetall Defense Systems GmbH", "category": "Defense", "domain": "rheinmetall.com"},
            prof_def_buy,
        ))
        self.assertFalse(keyword_harvester._matches_stage1_entity(
            {"company_name": "Yıldız Gıda Sanayi Ltd.", "category": "Gıda Sanayi", "domain": "yildizgida.com"},
            prof_def_buy,
        ))

        # 4. Corporate Purchasing Power Bonus in _score_and_enrich_lead
        scored_lead = keyword_harvester._score_and_enrich_lead(
            {
                "company_name": "İÇDAŞ Çelik Enerji Tersane ve Ulaşım San. A.Ş.",
                "category": "Demir Çelik",
                "domain": "icdas.com.tr",
                "website": "https://www.icdas.com.tr",
                "emails": ["satinalma@icdas.com.tr"],
                "phones": [{"e164": "+902124440235", "line_type": "fixed_line", "whatsapp_eligible": False}],
                "corporate_ids": {"vkn": "4700012345"},
            },
            prof_steel_buy,
            verify_mx=False,
        )
        self.assertIn("Kurumsal Alım Gücü", scored_lead["match_reasons"])

    def test_portfolio_listing_nace_filter_and_pest_suppression(self) -> None:
        import pathlib
        import tempfile
        import app

        with tempfile.TemporaryDirectory() as tmp:
            st = app.Store(pathlib.Path(tmp) / "test.sqlite3")
            try:
                with st.db() as c:
                    c.execute(
                        "INSERT INTO places(id,name,category,search_text,region,address,lat,lon,website,confidence,operating,source,imported,provenance) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            "ph1", "Abdi İbrahim İlaç San. ve Tic. A.Ş.", "İlaç Sanayi",
                            catalog.fold("Abdi İbrahim İlaç San. ve Tic. A.Ş. İlaç Sanayi pharmaceutical"),
                            "İstanbul, Türkiye", "Maslak, Sarıyer", 41.11, 29.02,
                            "https://www.abdiibrahim.com.tr", 0.96, "open", "ieis", "2026-12-26", "test",
                        ),
                    )
                    c.execute(
                        "INSERT INTO places(id,name,category,search_text,region,address,lat,lon,website,confidence,operating,source,imported,provenance) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            "pest1", "Böcek İlaçlama Servisi", "Böcek İlaçlama",
                            catalog.fold("Böcek İlaçlama Servisi pest control"),
                            "İstanbul, Türkiye", "Kadıköy", 40.99, 29.03,
                            "https://bocekilaclama.example", 0.70, "open", "osm", "2026-12-26", "test",
                        ),
                    )
                    c.execute(
                        "INSERT INTO places(id,name,category,search_text,region,address,lat,lon,website,confidence,operating,source,imported,provenance) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            "st1", "Erdemir Demir ve Çelik Fabrikaları T.A.Ş.", "Demir Çelik Haddehane",
                            catalog.fold("Erdemir Demir ve Çelik Fabrikaları T.A.Ş. iron and steel haddehane"),
                            "Zonguldak, Türkiye", "Ereğli", 41.28, 31.42,
                            "https://www.erdemir.com.tr", 0.98, "open", "iso500", "2026-12-26", "test",
                        ),
                    )
                    if catalog.HAS_FTS5:
                        c.execute("INSERT INTO places_fts(places_fts) VALUES('rebuild')")

                # Search strictly by NACE 21.20 (no sector text) -> returns pharma, excludes pest control & steel
                res_nace_pharma = catalog.portfolio_listing(st, sector="", region="Türkiye", nace="21.20")
                self.assertEqual(res_nace_pharma["total"], 1)
                self.assertEqual(res_nace_pharma["rows"][0]["name"], "Abdi İbrahim İlaç San. ve Tic. A.Ş.")
                self.assertEqual(res_nace_pharma["rows"][0]["nace_code"], "21.20.01")

                # Search strictly by NACE 24.10 -> returns steel mill
                res_nace_steel = catalog.portfolio_listing(st, sector="", region="Türkiye", nace="24.10")
                self.assertEqual(res_nace_steel["total"], 1)
                self.assertEqual(res_nace_steel["rows"][0]["name"], "Erdemir Demir ve Çelik Fabrikaları T.A.Ş.")
                self.assertEqual(res_nace_steel["rows"][0]["nace_code"], "24.10.01")

                # Regression guard: generic info@ emails in places_fts must NEVER pollute sector searches
                with st.db() as c:
                    c.execute(
                        "INSERT INTO places(id,name,category,search_text,region,address,lat,lon,website,confidence,operating,source,imported,provenance) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            "pub1", "Rovers Gastropub", "restaurant",
                            catalog.fold("Rovers Gastropub restaurant info roverspub com"),
                            "İstanbul, Türkiye", "Beşiktaş", 41.04, 29.00,
                            "https://roverspub.example", 0.90, "open", "osm", "2026-12-26", "test",
                        ),
                    )
                    c.execute(
                        "INSERT INTO place_meta(place_id,province,district,emails,phones) VALUES (?,?,?,?,?)",
                        ("pub1", "İstanbul", "Beşiktaş", '["info@roverspub.example"]', '["+902122223344"]'),
                    )
                    c.execute(
                        "INSERT INTO place_meta(place_id,province,district,emails,phones) VALUES (?,?,?,?,?)",
                        ("ph1", "İstanbul", "Sarıyer", '["info@abdiibrahim.com.tr"]', '["+902123668400"]'),
                    )
                    if catalog.HAS_FTS5:
                        c.execute("INSERT INTO places_fts(places_fts) VALUES('rebuild')")

                scope_tr = keyword_harvester.resolve_country_scope("tr", "Türkiye", "")
                prof_pharma = keyword_harvester.expand_keyword_profile("ilaç firmaları")
                hits_pharma = keyword_harvester.search_local_sqlite_by_keyword(pathlib.Path(tmp) / "test.sqlite3", prof_pharma, scope_tr, limit=50)
                hit_names = [h["company_name"] for h in hits_pharma]
                self.assertIn("Abdi İbrahim İlaç San. ve Tic. A.Ş.", hit_names)
                self.assertNotIn("Rovers Gastropub", hit_names)
            finally:
                st.close()


if __name__ == "__main__":
    unittest.main()
