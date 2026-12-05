"""Tests for non-breaking star rating, review count cache, JSON-LD AggregateRating, and feedback export."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
import catalog  # noqa: E402
import industrial_engine  # noqa: E402


class RatingsAndFeedbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = app.Store(Path(self.tmp.name) / "ratings_test.db")

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_extract_aggregate_rating_from_html_variants(self) -> None:
        html_tr = """
        <html><head>
        <script type="application/ld+json">
        {"@context":"https://schema.org","@type":"FurnitureStore","name":"Örnek Mobilya",
         "aggregateRating":{"@type":"AggregateRating","ratingValue":"4,7","bestRating":"5","reviewCount":"142"}}
        </script></head><body><h1>Örnek</h1></body></html>
        """
        parsed = industrial_engine.extract_aggregate_rating_from_html(html_tr)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed["rating"], 4.7)
        self.assertEqual(parsed["review_count"], 142)
        self.assertEqual(parsed["source"], "Site JSON-LD")

        html_10 = """
        <script type="application/ld+json">
        {"@type":"LocalBusiness","aggregateRating":{"ratingValue":9.0,"bestRating":10,"ratingCount":40}}
        </script>
        """
        parsed_10 = industrial_engine.extract_aggregate_rating_from_html(html_10)
        self.assertIsNotNone(parsed_10)
        assert parsed_10 is not None
        self.assertEqual(parsed_10["rating"], 4.5)
        self.assertEqual(parsed_10["review_count"], 40)

        self.assertIsNone(industrial_engine.extract_aggregate_rating_from_html("<html><body>Yıldız yok</body></html>"))

    def test_node_extract_corporate_html_aggregate_rating(self) -> None:
        script = r"""
        const assert = require('node:assert');
        const fn = require('./functions/index.js');
        const html = `<html><head><title>Test Mobilya</title>
        <script type="application/ld+json">{"@type":"LocalBusiness","aggregateRating":{"ratingValue":"4.6","reviewCount":"58"}}</script>
        </head><body><p>Tel: +90 232 444 11 22</p></body></html>`;
        const out = fn.extractCorporateHtml(html, 'https://testmobilya.com.tr');
        assert.strictEqual(out.aggregate_rating.rating, 4.6);
        assert.strictEqual(out.aggregate_rating.review_count, 58);
        console.log('NODE_RATING_OK');
        """
        proc = subprocess.run(["node", "-e", script], cwd=str(ROOT), capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("NODE_RATING_OK", proc.stdout)

    def test_sqlite_place_ratings_cache_and_http_endpoint(self) -> None:
        catalog.ingest(
            self.store,
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [35.34136, 36.99096]},
                        "properties": {
                            "id": "p-adana-1",
                            "names": {"primary": "Örnek Adana Mobilya"},
                            "taxonomy": {"primary": "furniture_store"},
                            "websites": ["https://ornekadana.com.tr"],
                            "confidence": 0.92,
                            "addresses": [{"freeform": "Seyhan, Adana", "locality": "Seyhan"}],
                        },
                    }
                ],
            },
            "Adana, Türkiye",
        )

        srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        srv.store = self.store  # type: ignore[attr-defined]
        srv.discovery = threading.BoundedSemaphore(1)  # type: ignore[attr-defined]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        base = f"http://127.0.0.1:{srv.server_port}/api/"
        try:
            sess = json.load(urllib.request.urlopen(base + "session", timeout=5))
            self.assertIn("places_key_configured", sess)
            tok = sess["token"]

            def post_json(path: str, body: dict) -> dict:
                req = urllib.request.Request(
                    base + path,
                    data=json.dumps(body).encode("utf-8"),
                    headers={"X-Local-Token": tok, "Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=10) as r:
                    return json.load(r)

            item = {
                "key": catalog.rating_cache_key("Örnek Adana Mobilya", "Adana", 36.99096, 35.34136),
                "place_id": "p-adana-1",
                "name": "Örnek Adana Mobilya",
                "city": "Adana",
                "district": "Seyhan",
                "lat": 36.99096,
                "lon": 35.34136,
            }

            # 1. Without API key, fetch_live does NOT fabricate ratings
            with mock.patch.dict("os.environ", {"GOOGLE_PLACES_API_KEY": ""}, clear=False):
                no_key_res = post_json("places/ratings", {"items": [item], "fetch_live": True})
                self.assertTrue(no_key_res["needs_api_key"])
                self.assertEqual(no_key_res["live_fetched"], 0)
                self.assertEqual(no_key_res["ratings"], {})

            # 2. Mocked live Places API response fetches & caches rating
            fake_places_json = json.dumps({
                "places": [
                    {
                        "id": "ChIJ123",
                        "displayName": {"text": "Örnek Adana Mobilya"},
                        "rating": 4.8,
                        "userRatingCount": 86,
                        "googleMapsUri": "https://maps.google.com/?cid=123",
                    }
                ]
            }).encode("utf-8")

            class _FakeResp(io.BytesIO):
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    self.close()

            with mock.patch("app.urlopen", return_value=_FakeResp(fake_places_json)) as mocked_open:
                live_res = post_json("places/ratings", {"items": [item], "fetch_live": True, "api_key": "dummy-key"})
                self.assertFalse(live_res["needs_api_key"])
                self.assertEqual(live_res["live_fetched"], 1)
                self.assertEqual(mocked_open.call_count, 1)
                rk = item["key"]
                self.assertEqual(live_res["ratings"][rk]["rating"], 4.8)
                self.assertEqual(live_res["ratings"][rk]["review_count"], 86)

                # 3. Second lookup hits SQLite cache without network call
                cached_res = post_json("places/ratings", {"items": [item], "fetch_live": True, "api_key": "dummy-key"})
                self.assertEqual(cached_res["cached_hits"], 1)
                self.assertEqual(cached_res["live_fetched"], 0)
                self.assertEqual(mocked_open.call_count, 1)

            # 4. Portfolio listing automatically enriches from place_ratings cache
            port = catalog.portfolio_listing(self.store, "Mobilya", "Adana, Türkiye")
            self.assertEqual(port["total"], 1)
            self.assertEqual(port["rows"][0]["rating"], 4.8)
            self.assertEqual(port["rows"][0]["review_count"], 86)
            self.assertEqual(port["rows"][0]["rating_source"], "Google Places")
        finally:
            srv.shutdown()
            srv.server_close()
            th.join()

    def test_xlsx_engine_and_bom_free_utf8_hosting(self) -> None:
        for rel in ("hosting/index.html", "hosting/app.js", "hosting/style.css", "hosting/xlsx-engine.js", "app.py", "catalog.py", "industrial_engine.py"):
            raw = (ROOT / rel).read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"BOM found in {rel}")
            raw.decode("utf-8")

        out_xlsx = Path(self.tmp.name) / "feedback_firmalar.xlsx"
        node_script = f"""
        const fs = require('fs');
        require({json.dumps(str(ROOT / 'hosting' / 'xlsx-engine.js'))});
        (async () => {{
          const blob = await globalThis.XlsxEngine.generateFirmalarXlsx([{{
            name: 'Adana Test Mobilya',
            category: 'Mobilya Mağazası',
            city: 'Adana',
            district: 'Seyhan',
            emails: ['info@adanamobilya.com.tr'],
            phones: ['+903224441122'],
            website: 'https://adanamobilya.com.tr',
            address: 'Seyhan, Adana',
            rating: 4.7,
            review_count: 142,
            feedback_label: 'Çok İyi (4.7★ · 142 yorum)'
          }}]);
          fs.writeFileSync({json.dumps(str(out_xlsx))}, Buffer.from(await blob.arrayBuffer()));
        }})();
        """
        subprocess.run(["node", "-e", node_script], check=True, timeout=10)
        with zipfile.ZipFile(out_xlsx) as zf:
            sh_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
            self.assertIn("Yıldız Puanı", sh_xml)
            self.assertIn("Yorum Sayısı", sh_xml)
            self.assertIn("Kalite Feedback", sh_xml)
            self.assertIn("Çok İyi (4.7★ · 142 yorum)", sh_xml)


if __name__ == "__main__":
    unittest.main()
