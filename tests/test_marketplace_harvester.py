"""Unit and HTTP integration tests for Turkish & Global Marketplace Merchant Intelligence."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app
import engine
import keyword_harvester
import marketplace_engine


class MarketplaceHarvesterTests(unittest.TestCase):
    """Verify Turkish + Global marketplace discovery, legal extraction, domain bridge, and API."""

    def test_platform_registry_covers_tr_and_global_major_marketplaces(self) -> None:
        keys = {p["key"] for p in marketplace_engine.MARKETPLACE_PLATFORMS}
        for req_tr in ("trendyol", "hepsiburada", "n11", "ciceksepeti", "pazarama", "pttavm", "sahibinden", "idefix"):
            self.assertIn(req_tr, keys)
        for req_global in ("amazon", "alibaba", "made_in_china", "indiamart", "ebay", "etsy", "mercadolibre", "allegro", "otto", "europages", "kompass"):
            self.assertIn(req_global, keys)

        self.assertEqual(marketplace_engine.match_marketplace_platform("https://www.trendyol.com/magaza/x-m-12")["key"], "trendyol")
        self.assertEqual(marketplace_engine.match_marketplace_platform("https://nomad.sahibinden.com/")["key"], "sahibinden")
        self.assertEqual(marketplace_engine.match_marketplace_platform("https://www.amazon.de/sp?seller=A123")["key"], "amazon")
        self.assertEqual(marketplace_engine.match_marketplace_platform("https://foo.en.made-in-china.com/contact-info.html")["key"], "made_in_china")
        self.assertTrue(marketplace_engine.is_valid_storefront_hit("https://nomadmobilmutfak.sahibinden.com/", marketplace_engine.PLATFORM_BY_KEY["sahibinden"]))
        self.assertFalse(marketplace_engine.is_valid_storefront_hit("https://www.sahibinden.com/hazir-mutfak-mutfak-mobilya", marketplace_engine.PLATFORM_BY_KEY["sahibinden"]))
        self.assertTrue(marketplace_engine.is_valid_storefront_hit("https://www.indiamart.com/shreeganeshmetalindustries/kitchen.html", marketplace_engine.PLATFORM_BY_KEY["indiamart"]))
        self.assertFalse(marketplace_engine.is_valid_storefront_hit("https://dir.indiamart.com/impcat/kitchen.html", marketplace_engine.PLATFORM_BY_KEY["indiamart"]))

        dorks_both = marketplace_engine.build_marketplace_dorks("mutfak", scope="hybrid", regions=("tr", "global"))
        dork_blob = " ".join(q for _p, q, _l in dorks_both)
        self.assertIn("site:trendyol.com/magaza", dork_blob)
        self.assertIn("site:n11.com/magaza", dork_blob)
        self.assertIn("site:amazon.de/sp", dork_blob)
        self.assertIn("site:alibaba.com/company_profile", dork_blob)
        self.assertIn("site:europages.com/companies", dork_blob)

    def test_n11_seller_json_mersis_vkn_and_operator_guard(self) -> None:
        n11_html = """
        <!DOCTYPE html><html lang="tr"><head><title>eMutfak - n11</title></head><body>
        <script>
        window.__STATE__ = {"score":"100","seller":{"businessName":"E MUTFAK ENDÜSTRİYEL MUTFAK ÜRÜNLERİ LİMİTED ŞİRKETİ","companyName":"E MUTFAK ENDÜSTRİYEL MUTFAK ÜRÜNLERİ LİMİTED ŞİRKETİ","id":1944606,"mersisNo":"0323055760100001","nickName":"eMutfak","registeredEmail":"emutfak@hs01.kep.tr"}};
        </script>
        <div>Destek: destek@n11.com | Satış: satis@emutfak.example.com.tr | Tel: +90 212 555 44 33</div>
        </body></html>
        """
        parsed = marketplace_engine.parse_marketplace_storefront_html(
            n11_html, "https://www.n11.com/magaza/emutfak", marketplace_engine.PLATFORM_BY_KEY["n11"]
        )
        self.assertEqual(parsed["legal_company_name"], "E MUTFAK ENDÜSTRİYEL MUTFAK ÜRÜNLERİ LİMİTED ŞİRKETİ")
        self.assertEqual(parsed["corporate_ids"]["mersis"], "0323055760100001")
        self.assertEqual(parsed["corporate_ids"]["vkn"], "3230557601")
        self.assertEqual(parsed["corporate_ids"]["kep"], "emutfak@hs01.kep.tr")
        self.assertIn("satis@emutfak.example.com.tr", parsed["emails"])
        self.assertNotIn("emutfak@hs01.kep.tr", parsed["emails"])
        self.assertNotIn("destek@n11.com", parsed["emails"])
        self.assertFalse(engine.is_usable_commercial_email("destek@trendyol.com"))
        self.assertFalse(engine.is_usable_commercial_email("noreply@amazon.de"))

        # Operator legal block on Ciceksepeti must never hijack seller name
        cs_html = """
        <html><head><title>CicekSepeti.com</title></head><body>
        <script type="application/ld+json">{"legalName": "Çiçeksepeti İnternet Hiz. A.Ş.", "taxID": "253 075 95 03"}</script>
        <div>{"merchantName":"Çiçeksepeti"}</div>
        </body></html>
        """
        cs_parsed = marketplace_engine.parse_marketplace_storefront_html(
            cs_html, "https://www.ciceksepeti.com/tum-urunler?sellerName=x", marketplace_engine.PLATFORM_BY_KEY["ciceksepeti"]
        )
        self.assertEqual(cs_parsed["legal_company_name"], "")
        self.assertEqual(cs_parsed["seller_name"], "")

    def test_global_dsa_and_made_in_china_storefront_parsing(self) -> None:
        amz_de_html = """
        <!DOCTYPE html><html><head><title>KuechenProfi GmbH @ Amazon.de</title></head><body>
        <div>Business Name: KuechenProfi GmbH Business Address: Industriestr. 14, Berlin, Deutschland
        USt-IdNr.: DE123456789 Phone: +49 30 9876543 Email: export@kuechenprofi.de</div>
        <div>Contact amazon.de: impressum@amazon.de</div>
        </body></html>
        """
        res_de = marketplace_engine.parse_marketplace_storefront_html(
            amz_de_html, "https://www.amazon.de/sp?seller=A999", marketplace_engine.PLATFORM_BY_KEY["amazon"]
        )
        self.assertEqual(res_de["legal_company_name"], "KuechenProfi GmbH")
        self.assertEqual(res_de["corporate_ids"]["eu_vat"], "DE123456789")
        self.assertEqual(res_de["country"], "Almanya")
        self.assertIn("export@kuechenprofi.de", res_de["emails"])
        self.assertNotIn("impressum@amazon.de", res_de["emails"])
        self.assertTrue(any("+49" in p for p in res_de["phones"]))

        n11_search_html = '<a href="/magaza/emutfak">eMutfak</a><a href="https://www.n11.com/magaza/mutfak-merkezi">Mutfak</a>'
        s_parsed = marketplace_engine.parse_marketplace_storefront_html(
            n11_search_html, "https://www.n11.com/arama?q=mutfak", marketplace_engine.PLATFORM_BY_KEY["n11"]
        )
        self.assertEqual(s_parsed["seller_name"], "")
        self.assertIn("https://www.n11.com/magaza/emutfak", s_parsed["discovered_store_urls"])

    def test_merchant_to_direct_website_bridge_and_no_domain_collision_merge(self) -> None:
        import sqlite3
        import catalog

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = pathlib.Path(tmpdir) / "mkt_test.sqlite3"
            con = sqlite3.connect(str(db_path))
            con.executescript(catalog.SCHEMA)
            con.execute(
                """
                INSERT INTO places(id, name, category, search_text, region, address, lat, lon, website, confidence, operating, source, imported, provenance)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "anadolu-1",
                    "Anadolu Makine Mühendislik Ltd. Şti.",
                    "makina imalatı",
                    "anadolu makine muhendislik istanbul endustriyel anadolumakine.example.com.tr",
                    "İstanbul, Türkiye",
                    "İkitelli OSB İstanbul",
                    41.07,
                    28.80,
                    "https://anadolumakine.example.com.tr",
                    0.95,
                    "active",
                    "seed",
                    "2026-12-24",
                    "test",
                ),
            )
            con.execute(
                "INSERT INTO place_meta(place_id, province, district, emails, phones) VALUES (?, ?, ?, ?, ?)",
                ("anadolu-1", "İstanbul", "Başakşehir", '["satis@anadolumakine.example.com.tr"]', '["+902125558899"]'),
            )
            con.commit()
            con.close()

            merchants = [
                {
                    "platform_key": "n11",
                    "platform_name": "N11",
                    "marketplace_region": "tr",
                    "storefront_url": "https://www.n11.com/magaza/anadolumakine",
                    "seller_name": "Anadolu Makine",
                    "legal_company_name": "Anadolu Makine Mühendislik Ltd. Şti.",
                    "external_website": "",
                    "emails": [],
                    "phones": [],
                    "corporate_ids": {"vkn": "3230557601", "mersis": "0323055760100001", "kep": "", "eu_vat": ""},
                    "country": "Türkiye",
                    "city": "İstanbul",
                    "address": "",
                },
                {
                    "platform_key": "trendyol",
                    "platform_name": "Trendyol",
                    "marketplace_region": "tr",
                    "storefront_url": "https://www.trendyol.com/magaza/beta-mutfak-m-2",
                    "seller_name": "Beta Mutfak Sanayi",
                    "legal_company_name": "Beta Mutfak Sanayi A.Ş.",
                    "external_website": "",
                    "emails": ["satis@betamutfak.example.com.tr"],
                    "phones": ["+90 232 444 00 11"],
                    "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""},
                    "country": "Türkiye",
                    "city": "İzmir",
                    "address": "",
                },
            ]
            scope_info = keyword_harvester.resolve_country_scope("tr", "Türkiye", "")
            leads, queue = keyword_harvester._marketplace_merchants_to_leads(
                merchants,
                "endüstriyel",
                scope_info,
                effective_db=db_path,
                searxng_url="",
                resolve_domains=True,
                include_bare_stores=True,
            )
            self.assertEqual(len(leads), 2)
            # First seller resolved against sample FTS5 catalog -> attached domain + queued for crawl
            self.assertEqual(leads[0]["domain"], "anadolumakine.example.com.tr")
            self.assertTrue(any("anadolumakine.example.com.tr" in q["url"] for q in queue))

            merged = keyword_harvester._merge_leads(leads)
            self.assertEqual(len(merged), 2)

    def test_http_marketplaces_search_and_enterprise_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = pathlib.Path(tmpdir)
            for rel in ("index.html", "style.css", "app.js"):
                (root / rel).write_text("ok", encoding="utf-8")
            store = app.Store(root / "leads.sqlite3")
            server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
            server.store = store  # type: ignore[attr-defined]
            server.web = root  # type: ignore[attr-defined]
            server.export_sem = threading.BoundedSemaphore(2)  # type: ignore[attr-defined]
            server.discovery = threading.BoundedSemaphore(1)  # type: ignore[attr-defined]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}/"
            try:
                with urllib.request.urlopen(base + "api/session", timeout=5) as r:
                    token = json.loads(r.read())["token"]
                headers = {"X-Local-Token": token, "Content-Type": "application/json"}

                with urllib.request.urlopen(urllib.request.Request(base + "api/keyword/enterprise_status", headers=headers), timeout=8) as r:
                    st = json.loads(r.read())
                self.assertTrue(st["enterprise"]["marketplace_engines_active"])
                self.assertGreaterEqual(st["enterprise"]["marketplace_platforms_count"], 24)
                self.assertGreaterEqual(len(st["marketplaces"]), 24)

                mock_mkt = {
                    "merchants": [
                        {
                            "platform_key": "n11",
                            "platform_name": "N11",
                            "marketplace_region": "tr",
                            "storefront_url": "https://www.n11.com/magaza/emutfak",
                            "seller_name": "E Mutfak Endüstriyel Ltd. Şti.",
                            "legal_company_name": "E Mutfak Endüstriyel Ltd. Şti.",
                            "external_website": "https://emutfak.example.com.tr",
                            "emails": ["info@emutfak.example.com.tr"],
                            "phones": ["+90 212 555 00 11"],
                            "corporate_ids": {"vkn": "3230557601", "mersis": "0323055760100001", "kep": "", "eu_vat": ""},
                            "country": "Türkiye",
                            "city": "İstanbul",
                            "address": "İkitelli OSB",
                        }
                    ],
                    "platforms_used": ["L2:Pazaryeri-N11 (1)"],
                    "direct_stores_parsed": 1,
                }
                with patch("marketplace_engine.fetch_marketplace_merchants_intelligence", return_value=mock_mkt), \
                     patch("keyword_harvester._phase1_micro_crawl_async", return_value=[]):
                    req = urllib.request.Request(
                        base + "api/keyword/marketplaces_search",
                        data=json.dumps({"query": "mutfak", "regions": ["tr", "global"], "crawl_sites": True}).encode("utf-8"),
                        headers=headers,
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=10) as r:
                        res = json.loads(r.read())
                self.assertEqual(res["summary"]["total_companies"], 1)
                self.assertEqual(res["records"][0]["marketplace_platform"], "N11")
                self.assertEqual(res["records"][0]["corporate_ids"]["vkn"], "3230557601")

                xlsx_path = root / "mkt.xlsx"
                keyword_harvester.export_harvest_xlsx(res["records"], "mutfak", xlsx_path)
                self.assertTrue(xlsx_path.exists() and xlsx_path.stat().st_size > 1000)
                csv_bytes = keyword_harvester.export_harvest_csv_bytes(res["records"], "mutfak")
                self.assertIn(b"Pazaryeri / Ma\xc4\x9faza", csv_bytes)
                self.assertIn(b"N11", csv_bytes)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
