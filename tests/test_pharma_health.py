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


if __name__ == "__main__":
    unittest.main()
