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

    def test_camelcase_splitting_subdomain_blacklist_and_reacher_role_smtp(self) -> None:
        import asyncio

        spaced1, toks1 = marketplace_engine.split_merchant_brand_words("BayNuvolaMutfak", keyword="mutfak")
        self.assertEqual(toks1, ["bay", "nuvola", "mutfak"])
        self.assertIn("Nuvola", spaced1)

        _sp2, toks2 = marketplace_engine.split_merchant_brand_words("hanendemutfak", keyword="mutfak")
        self.assertEqual(toks2, ["hanende", "mutfak"])

        _sp3, toks3 = marketplace_engine.split_merchant_brand_words("DiscountCabinetCenter", keyword="cabinet")
        self.assertEqual(toks3, ["discount", "cabinet", "center"])

        # Subdomain blacklist must reject tr.pinterest.com and www.careerjet.com.tr
        self.assertTrue(keyword_harvester._is_skipped_crawl_host("tr.pinterest.com"))
        self.assertTrue(keyword_harvester._is_skipped_crawl_host("www.careerjet.com.tr"))
        self.assertTrue(keyword_harvester._is_skipped_crawl_host("nomad.sahibinden.com"))
        self.assertFalse(keyword_harvester._is_skipped_crawl_host("atasoygroup.com.tr"))

        # Reacher B2B role-account deliverable vs SMTP-rejected risky payload accuracy
        class _FakeResp:
            def __init__(self, status_code: int, payload: object) -> None:
                self.status_code = status_code
                self._payload = payload

            def json(self) -> object:
                return self._payload

        class _FakeAsyncClient:
            def __init__(self, payload: object) -> None:
                self._payload = payload

            async def __aenter__(self) -> "_FakeAsyncClient":
                return self

            async def __aexit__(self, *_: object) -> None:
                return None

            async def post(self, *_: object, **__: object) -> _FakeResp:
                return _FakeResp(200, self._payload)

        role_ok_payload = [{
            "is_reachable": "risky",
            "misc": {"is_role_account": True},
            "mx": {"accepts_mail": True},
            "smtp": {"can_connect_smtp": True, "is_catch_all": False, "is_deliverable": True},
        }]
        with patch("keyword_harvester.httpx.AsyncClient", side_effect=lambda **_: _FakeAsyncClient(role_ok_payload)):
            st_ok, conf_ok, _m = asyncio.run(
                keyword_harvester.verify_email_via_sidecars_or_smtp(
                    "satinalma@firma.example.com.tr", sidecar_url="", reacher_url="http://127.0.0.1:18080", mx_host="mx.example"
                )
            )
        self.assertEqual(st_ok, "deliverable")
        self.assertGreaterEqual(conf_ok, 0.95)

        role_bad_payload = [{
            "is_reachable": "risky",
            "misc": {"is_role_account": True},
            "mx": {"accepts_mail": True},
            "smtp": {"can_connect_smtp": True, "is_catch_all": False, "is_deliverable": False},
        }]
        with patch("keyword_harvester.httpx.AsyncClient", side_effect=lambda **_: _FakeAsyncClient(role_bad_payload)):
            st_bad, conf_bad, _m2 = asyncio.run(
                keyword_harvester.verify_email_via_sidecars_or_smtp(
                    "info@firma.example.com.tr", sidecar_url="", reacher_url="http://127.0.0.1:18080", mx_host="mx.example"
                )
            )
        self.assertEqual(st_bad, "undeliverable")
        self.assertEqual(conf_bad, 0.0)

    def test_phone_barcode_rejection_b2b_title_cleaning_and_directory_guard(self) -> None:
        # Invalid Turkish area/operator codes (SKU/barcodes) must be rejected, real ones accepted
        self.assertIsNone(keyword_harvester.normalize_phone("5617680199", default_country="TR"))
        self.assertIsNone(keyword_harvester.normalize_phone("03155583051", default_country="TR"))
        self.assertIsNone(keyword_harvester.normalize_phone("02036077372", default_country="TR"))
        valid_izmir = keyword_harvester.normalize_phone("0232 441 10 60", default_country="TR")
        self.assertIsNotNone(valid_izmir)
        self.assertEqual(valid_izmir["e164"], "+902324411060")

        # Global B2B marketplace titles must extract legal entity or clean URL slug instead of 'Company Overview'
        self.assertEqual(
            marketplace_engine.clean_marketplace_seller_name(
                "Company Overview - Hangzhou Vermon Houzz Furniture Co., Ltd.",
                "https://vermonhouzz.en.alibaba.com/company_profile.html",
            ),
            "Hangzhou Vermon Houzz Furniture Co., Ltd.",
        )
        self.assertEqual(
            marketplace_engine.clean_marketplace_seller_name(
                "Kitchen Cabinet - Foshan Kino Kitchen & Bath Technology Co., Ltd.",
                "https://kinokitchen.en.alibaba.com/company_profile.html",
            ),
            "Foshan Kino Kitchen & Bath Technology Co., Ltd.",
        )
        self.assertEqual(
            marketplace_engine.clean_marketplace_seller_name(
                "Kitchen Cabinet - Wooden Kitchen Cabinets Manufacturer from Ahmedabad",
                "https://www.indiamart.com/patelwoodcraft/",
            ),
            "Patelwoodcraft",
        )

        # Business directories must never be accepted as a seller's official domain
        self.assertTrue(keyword_harvester._is_directory_aggregator_host("yerel.infobel.com.tr"))
        self.assertTrue(keyword_harvester._is_directory_aggregator_host("find.com.tr"))
        self.assertTrue(keyword_harvester._is_directory_aggregator_host("www.bizapedia.com"))
        self.assertFalse(keyword_harvester._is_directory_aggregator_host("hanendemutfak.com"))

    def test_sahibinden_corporate_store_extraction_and_dorks(self) -> None:
        plat_sh = marketplace_engine.PLATFORM_BY_KEY["sahibinden"]
        # Individual classifieds & system subdomains must be rejected; corporate stores accepted
        self.assertFalse(marketplace_engine.is_valid_storefront_hit("https://www.sahibinden.com/ilan/emlak-konut-12345/detay", plat_sh))
        self.assertFalse(marketplace_engine.is_valid_storefront_hit("https://banaozel.sahibinden.com/", plat_sh))
        self.assertTrue(marketplace_engine.is_valid_storefront_hit("https://temmakina.sahibinden.com/", plat_sh))

        prof1 = marketplace_engine.extract_sahibinden_corporate_profile(
            "İstanbul Maltepe TEMEL MAKİNA A.Ş. İş Makineleri & Sanayi ilanları sahibinden.com'da!",
            "TEMEL MAKİNA A.Ş. - Sahibinden ve seçkin mağazalardan ikinci el iş makinaları",
            "https://temmakina.sahibinden.com/",
        )
        self.assertEqual(prof1["seller_name"], "TEMEL MAKİNA A.Ş.")
        self.assertEqual(prof1["legal_company_name"], "TEMEL MAKİNA A.Ş.")
        self.assertEqual(prof1["city"], "İstanbul")
        self.assertEqual(prof1["district"], "Maltepe")
        self.assertEqual(prof1["store_slug"], "temmakina")

        prof2 = marketplace_engine.extract_sahibinden_corporate_profile(
            "sahibinden.com - İstanbul Bağcılar GALERİ DOĞAN OTO CENTER Vasıta İlanları",
            "İstanbul Bağcılar GALERİ DOĞAN OTO CENTER satılık ve kiralık en güncel Vasıta ilanları",
            "https://galeridoganotocenter.sahibinden.com/",
        )
        self.assertEqual(prof2["seller_name"], "GALERİ DOĞAN OTO CENTER")
        self.assertEqual(prof2["city"], "İstanbul")
        self.assertEqual(prof2["district"], "Bağcılar")
        self.assertEqual(prof2["store_slug"], "galeridoganotocenter")

        dorks = marketplace_engine.build_marketplace_dorks("makina", scope="tr", platform_keys=["sahibinden"])
        self.assertGreaterEqual(len(dorks), 2)
        self.assertTrue(all("-site:www.sahibinden.com" in q for _p, q, _l in dorks))

    def test_sahibinden_hizmetler_business_and_owner_extraction(self) -> None:
        plat_hiz = marketplace_engine.PLATFORM_BY_KEY["sahibinden_hizmetler"]
        self.assertEqual(
            marketplace_engine.match_marketplace_platform("https://www.sahibinden.com/hizmetler/p/cam-mutfak-arif-burak-zengi")["key"],
            "sahibinden_hizmetler",
        )
        self.assertFalse(marketplace_engine.is_valid_storefront_hit("https://www.sahibinden.com/hizmetler/sss", plat_hiz))
        self.assertFalse(marketplace_engine.is_valid_storefront_hit("https://www.sahibinden.com/hizmetler/p/hizmetler-magazasi-hizmet-magazasi", plat_hiz))
        self.assertTrue(marketplace_engine.is_valid_storefront_hit("https://www.sahibinden.com/hizmetler/p/cam-mutfak-arif-burak-zengi", plat_hiz))

        h1 = marketplace_engine.extract_sahibinden_hizmetler_profile(
            "Tezgah Arası Cam Mutfak - Sahibinden",
            "CamMutfak olarak firmamız mutfak tezgah arası 3d cam üretimi yapmaktadır.",
            "https://www.sahibinden.com/hizmetler/p/cam-mutfak-arif-burak-zengi",
        )
        self.assertEqual(h1["seller_name"], "Tezgah Arası Cam Mutfak")
        self.assertEqual(h1["owner_name"], "Arif Burak Zengi")
        self.assertEqual(h1["store_slug"], "cammutfak")

        h2 = marketplace_engine.extract_sahibinden_hizmetler_profile(
            "Didim Mutfak-Sadık Zeybek - Sahibinden",
            "Didim Mutfak-Sadık Zeybek hakkında detaylı bilgi almak için tıklayın!",
            "https://www.sahibinden.com/hizmetler/p/didim-mutfak-sadik-zeybek",
        )
        self.assertEqual(h2["seller_name"], "Didim Mutfak")
        self.assertEqual(h2["owner_name"], "Sadık Zeybek")
        self.assertEqual(h2["city"], "Aydın")

        scope_info = keyword_harvester.resolve_country_scope("tr", "Türkiye", "")
        leads, _q = keyword_harvester._marketplace_merchants_to_leads(
            [{
                "platform_key": "sahibinden_hizmetler",
                "platform_name": "Sahibinden Hizmetler",
                "marketplace_region": "tr",
                "storefront_url": "https://www.sahibinden.com/hizmetler/p/didim-mutfak-sadik-zeybek",
                "seller_name": h2["seller_name"],
                "legal_company_name": "",
                "owner_name": h2["owner_name"],
                "store_slug": h2["store_slug"],
                "external_website": "",
                "emails": [],
                "phones": [],
                "corporate_ids": {"vkn": "", "mersis": "", "kep": "", "eu_vat": ""},
                "country": "Türkiye",
                "city": h2["city"],
                "district": "",
                "address": "",
            }],
            "mutfak",
            scope_info,
            resolve_domains=False,
            include_bare_stores=True,
        )
        self.assertEqual(len(leads), 1)
        self.assertEqual(leads[0]["decision_makers"][0]["name"], "Sadık Zeybek")
        self.assertTrue(leads[0]["decision_makers"][0]["is_target_role"])

    def test_two_stage_compound_entity_department_query_holding_satinalma(self) -> None:
        prof = keyword_harvester.expand_keyword_profile("holding satın alma")
        self.assertTrue(prof["is_compound_entity_dept"])
        self.assertEqual(prof["entity_terms"], ["holding"])
        self.assertIn("satın alma", prof["matched_profiles"])

        pure_dept = keyword_harvester.expand_keyword_profile("satın alma")
        self.assertFalse(pure_dept["is_compound_entity_dept"])

        scope_tr = keyword_harvester.resolve_country_scope("tr", "Türkiye", "")
        dorks = keyword_harvester.build_osint_dorks(prof, scope_tr)
        self.assertTrue(all("holding" in q.lower() for _k, q, _r in dorks))

        # 1. Non-holding company with satinalma@ must FAIL Stage-1
        non_holding = keyword_harvester._score_and_enrich_lead({
            "company_name": "ABC Plastik Sanayi Ltd. Şti.",
            "website": "https://abcplastik.example.com.tr",
            "domain": "abcplastik.example.com.tr",
            "country": "Türkiye",
            "category": "holding satın alma",
            "emails": ["satinalma@abcplastik.example.com.tr"],
            "phones": ["+902124440101"],
            "decision_makers": [],
        }, prof)
        self.assertFalse(keyword_harvester._passes_compound_two_stage_gate(non_holding, prof))

        # 2. Holding company WITHOUT purchasing department info (only generic info@) must FAIL Stage-2
        bare_holding = keyword_harvester._score_and_enrich_lead({
            "company_name": "Örnek Yatırım Holding A.Ş.",
            "website": "https://ornekyatirimholding.example.com.tr",
            "domain": "ornekyatirimholding.example.com.tr",
            "country": "Türkiye",
            "category": "Holding",
            "emails": ["info@ornekyatirimholding.example.com.tr"],
            "phones": ["+902123332211"],
            "decision_makers": [],
        }, prof)
        self.assertFalse(keyword_harvester._passes_compound_two_stage_gate(bare_holding, prof))

        # 3. Holding company WITH satinalma@ or Purchasing Manager must PASS both Stage-1 and Stage-2
        valid_holding = keyword_harvester._score_and_enrich_lead({
            "company_name": "Anadolu Endüstri Holding A.Ş.",
            "website": "https://anadoluholding.example.com.tr",
            "domain": "anadoluholding.example.com.tr",
            "country": "Türkiye",
            "category": "Holding",
            "emails": ["satinalma@anadoluholding.example.com.tr"],
            "phones": ["+902165788500"],
            "decision_makers": [],
        }, prof)
        self.assertTrue(keyword_harvester._passes_compound_two_stage_gate(valid_holding, prof))

        # 4. Department-labelled contact block on the holding's own contact page must PASS Stage-2
        page_text = (
            "Genel Müdürlük Tel: 0212 555 10 10 info@anadoluholding.example.com.tr\n"
            "Satın Alma Müdürlüğü\nTel: 0216 578 85 22 E-posta: tedarikci@anadoluholding.example.com.tr\n"
            "Kişisel Verilerin Korunması: kvkk@anadoluholding.example.com.tr"
        )
        blocks = keyword_harvester._extract_department_contact_blocks(page_text, prof, "TR")
        self.assertIn("tedarikci@anadoluholding.example.com.tr", blocks["emails"])
        self.assertNotIn("kvkk@anadoluholding.example.com.tr", blocks["emails"])
        self.assertNotIn("info@anadoluholding.example.com.tr", blocks["emails"])
        self.assertIn("+902165788522", [p["e164"] for p in blocks["phones"]])
        ctx_holding = keyword_harvester._score_and_enrich_lead({
            "company_name": "Anadolu Endüstri Holding A.Ş.",
            "website": "https://anadoluholding.example.com.tr",
            "domain": "anadoluholding.example.com.tr",
            "country": "Türkiye",
            "category": "Holding",
            "emails": ["tedarikci@anadoluholding.example.com.tr", "info@anadoluholding.example.com.tr"],
            "phones": [p for p in blocks["phones"]],
            "decision_makers": [],
            "dept_contacts": blocks,
        }, prof)
        self.assertTrue(keyword_harvester._passes_compound_two_stage_gate(ctx_holding, prof))
        roles = {ed["email"]: ed["role"] for ed in ctx_holding["email_details"]}
        self.assertTrue(roles["tedarikci@anadoluholding.example.com.tr"].startswith("🎯"))


if __name__ == "__main__":
    unittest.main()
