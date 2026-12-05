"""Tests for 100% API-free Quality & Trust Feedback UI and XLSX export."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class QualityFeedbackApiFreeTests(unittest.TestCase):
    def test_hosting_has_zero_external_rating_api_dependencies(self) -> None:
        for rel in ("hosting/index.html", "hosting/app.js", "hosting/style.css", "hosting/xlsx-engine.js"):
            raw = (ROOT / rel).read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"BOM found in {rel}")
            txt = raw.decode("utf-8")
            self.assertNotIn("places.googleapis.com", txt)
            self.assertNotIn("placesKeyDialog", txt)
            self.assertNotIn("fetchRatingsBtn", txt)

        html = (ROOT / "hosting/index.html").read_text(encoding="utf-8")
        self.assertIn("Kalite &amp; Feedback", html)
        self.assertIn("feedbackFilterSelect", html)
        self.assertIn("sortFeedbackBtn", html)
        self.assertIn("kpiGoodFeedbackBtn", html)

    def test_xlsx_engine_exports_api_free_quality_columns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_xlsx = Path(tmp) / "quality_firmalar.xlsx"
            node_script = f"""
            const fs = require('fs');
            require({json.dumps(str(ROOT / 'hosting' / 'xlsx-engine.js'))});
            (async () => {{
              const blob = await globalThis.XlsxEngine.generateFirmalarXlsx([{{
                name: 'Adana Test Mobilya A.Ş.',
                category: 'Mobilya Mağazası',
                city: 'Adana',
                district: 'Seyhan',
                emails: ['info@adanamobilya.com.tr'],
                phones: ['+905324441122'],
                website: 'https://adanamobilya.com.tr',
                address: 'Seyhan, Adana',
                quality_score: 96,
                feedback_label: 'İyi · Güvenilir (%96)'
              }}]);
              fs.writeFileSync({json.dumps(str(out_xlsx))}, Buffer.from(await blob.arrayBuffer()));
            }})();
            """
            subprocess.run(["node", "-e", node_script], check=True, timeout=10)
            with zipfile.ZipFile(out_xlsx) as zf:
                sh_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
                self.assertIn("Kalite Skoru", sh_xml)
                self.assertIn("Kalite Feedback", sh_xml)
                self.assertIn("İyi · Güvenilir (%96)", sh_xml)
                self.assertNotIn("Yıldız Puanı", sh_xml)
                self.assertNotIn("Yorum Sayısı", sh_xml)

    def test_cdn_shard_loader_has_timeout_retry_and_manifest_recovery(self) -> None:
        js = (ROOT / "hosting/app.js").read_text(encoding="utf-8")
        self.assertIn("async function ensureManifestLoaded", js)
        self.assertIn("async function loadCdnShard(slug, externalSignal = null)", js)
        self.assertIn("const maxAttempts = 3;", js)
        self.assertIn("loadCdnShard(slug, searchCtrl.signal)", js)


if __name__ == "__main__":
    unittest.main()
