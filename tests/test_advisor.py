import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
from urllib.error import HTTPError
from urllib.request import Request

ROOT = Path(__file__).resolve().parents[1]
NAME = "simready-library-advisor"
PLUGIN = ROOT/"plugins"/NAME
SCRIPTS = PLUGIN/"skills"/NAME/"scripts"
sys.path.insert(0, str(SCRIPTS))
import catalog as cat
import simready as cli

PIN = cat.DEFAULT + "/carton@" + "a"*40
DATA = b"sample"
FILES = {"box.usda": DATA, "sub/copy.png": DATA, ".thumbs/preview.png": b"preview"}


class FakeNet:
    def __init__(self, license="CC-BY-4.0"):
        self.calls = []
        bom = json.dumps({"format_version": "1.0", "items": [
            {"relative_path": name, "size": len(data), "hash": {"sha256": cat.digest(data)}}
            for name, data in FILES.items()]}).encode()
        pkg = {"format_version": "1.0", "package_id": "test.1", "license": license,
               "metadata": [{"name": cat.BOM, "hash": {"sha256": cat.digest(bom)}}]}
        self.data = {**FILES, cat.PACKAGE: json.dumps(pkg).encode(), ".metadata/"+cat.BOM: bom,
                     ".metadata/"+cat.ROOTS: b'{"entries":["box.usda"]}', ".metadata/LICENSE.txt": b"notice"}

    def get(self, url, limit=None, sha=None):
        self.calls.append(url)
        data = self.data[url.removeprefix(cat.origin(PIN))]
        cat.require(not sha or cat.digest(data) == sha, "Bad digest")
        return data


class TestAdvisor(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.net = FakeNet()

    def fetch(self, verify=False, limit=100):
        if not verify:
            cat.details(self.net, self.root, PIN, listed=True)
        return cli.fetch(cat.Network(True) if verify else self.net, self.root, PIN, verify, limit)

    def test_pin(self):
        self.assertEqual(cat.as_pin(cat.origin(PIN)+cat.PACKAGE), PIN)
        for pin in (PIN[:-1], PIN+"x", PIN.replace("carton", "../carton"), "latest"):
            with self.assertRaises(cat.Problem):
                cat.split_pin(pin)

    def test_paths(self):
        for bad in ("../a", "/test", "C:/bad", "a//b", "CON.txt", "a\\b", "x:ads", "a./b", "a/.."):
            with self.subTest(bad=bad), self.assertRaises(cat.Problem):
                cat.safe_path(bad)

    def test_conflicting_bom(self):
        j = json.loads(self.net.data[".metadata/"+cat.BOM])
        j["items"][1]["relative_path"] = "BOX.usda"
        with self.assertRaises(cat.Problem):
            cat.parse_files(j)

    def test_filter(self):
        tree = [{"Warehouse": [{"Props": [PIN.split("@")[0]]}]}]
        cats = cat.categories(tree)
        self.assertEqual(cat.rank([PIN], cats, "Carton", "warehouse/props"), [PIN])
        self.assertFalse(cat.rank([PIN], cats, "", "hospital"))
        self.assertFalse(cat.rank([PIN], cats, "", "", [PIN[:-1]+"b"]))

    def test_metadata_only(self):
        row, _ = cat.details(self.net, self.root, PIN, listed=True)
        self.assertEqual(len(self.net.calls), 2)
        self.assertTrue(row["thumbnail"].endswith("preview.png"))
        self.assertEqual(row["payload_files"], 2)
        self.assertEqual(row["unique_bytes"], len(DATA))

    def test_search_and_show_without_cache_writes(self):
        rev = "b"*40
        key = "submissions/" + cat.DEFAULT
        self.net.data[cat.TREE] = json.dumps({
            "sha": rev, "tree": [{"path": key, "type": "blob"}]}).encode()
        self.net.data[cat.RAW+rev+"/"+key] = (cat.origin(PIN)+cat.PACKAGE).encode()
        self.net.bytes = self.net.requests = self.net.retries = 0
        for command in (["search", "carton"], ["show", PIN]):
            with self.subTest(command=command), patch("simready.Network", return_value=self.net), \
                    patch("catalog.atomic", side_effect=AssertionError("unexpected cache write")), \
                    patch.object(sys, "argv", ["simready.py", *command, "--no-cache"]), \
                    patch("sys.stdout", new_callable=io.StringIO) as out:
                cli.run()
                body = json.loads(out.getvalue())
                row = body["results"][0] if command[0] == "search" else body
                self.assertEqual(row["estimated_transfer_bytes"], len(DATA))
                self.assertEqual(row["transfer_basis"], "empty_cache")
                self.assertEqual(row["transfer_files"], 1)
                self.assertEqual(row["payload_bytes"], 2*len(DATA))
        self.assertEqual(len(self.net.calls), 8)

    def test_estimate_matches_download_and_warm_cache(self):
        before = cat.describe(self.net, self.root, PIN, listed=True)
        fetched = self.fetch()
        self.assertEqual(before["estimated_transfer_bytes"], fetched["payload_received"])
        self.assertEqual(fetched["estimated_transfer_bytes"], fetched["payload_received"])
        warm = cat.describe(self.net, self.root, PIN)
        self.assertEqual(warm["estimated_transfer_bytes"], 0)
        self.assertEqual(warm["unique_bytes"], len(DATA))
        self.assertEqual(warm["transfer_basis"], "verified_cache")
        self.assertNotIn("estimated_transfer_bytes", json.loads(Path(fetched["receipt"]).read_bytes()))
        self.assertTrue(self.fetch(True)["cache_hit"])

    def test_partial_cache_reuses_later_duplicate_and_rejects_corruption(self):
        path = Path(self.fetch()["roots"][0])
        path.unlink()
        self.assertEqual(cat.describe(self.net, self.root, PIN)["estimated_transfer_bytes"], 0)
        (path.parent/"sub/copy.png").write_bytes(b"broken")
        estimate = cat.describe(self.net, self.root, PIN)
        self.assertEqual(estimate["estimated_transfer_bytes"], len(DATA))
        self.assertEqual(self.fetch()["payload_received"], estimate["estimated_transfer_bytes"])

    def test_thumbnails_excluded_before_dedup(self):
        def item(name, data):
            return {"relative_path": name, "size": len(data), "hash": {"sha256": cat.digest(data)}}
        bom = json.loads(self.net.data[".metadata/"+cat.BOM])
        bom["items"].extend([item("nested/.THUMBS/Preview.JPEG", DATA),
                             item("thumbnail_dark.webp", b"image"),
                             item("textures/wood.png", b"unique")])
        raw = json.dumps(bom).encode()
        self.net.data[".metadata/"+cat.BOM] = raw
        pkg = json.loads(self.net.data[cat.PACKAGE])
        pkg["metadata"][0]["hash"]["sha256"] = cat.digest(raw)
        self.net.data[cat.PACKAGE] = json.dumps(pkg).encode()
        row = cat.describe(self.net, self.root, PIN, listed=True)
        self.assertEqual(row["estimated_transfer_bytes"], len(DATA)+len(b"unique"))
        self.assertEqual(row["transfer_files"], 2)
        self.assertEqual(row["preview_files_skipped"], 3)
        self.assertEqual(row["payload_files"], 3)

    def test_reject_conflicting_digest_sizes(self):
        bom = json.loads(self.net.data[".metadata/"+cat.BOM])
        bom["items"][1]["size"] += 1
        with self.assertRaisesRegex(cat.Problem, "Conflicting sizes"):
            cat.parse_files(bom)

    def test_license(self):
        for name in ("CC-BY-NC-4.0", "Custom", None):
            with tempfile.TemporaryDirectory() as root:
                net = FakeNet(name)
                result, _ = cat.details(net, Path(root), PIN, listed=True)
                self.assertFalse(result["commercial_candidate"])
                with self.assertRaisesRegex(cat.Problem, "License"):
                    cli.fetch(net, Path(root), PIN, False, 100)
                self.assertEqual(len(net.calls), 2)

    def test_spdx_case(self):
        row, _ = cat.details(FakeNet("cc-by-4.0"), self.root, PIN, listed=True)
        self.assertEqual(row["license"], "cc-by-4.0")
        self.assertTrue(row["commercial_candidate"])
        self.assertEqual(row["license_url"], cat.CC["CC-BY-4.0"])

    def test_dedup_and_offline(self):
        result = self.fetch()
        self.assertEqual(result["downloaded_files"], 1)
        self.assertEqual(result["local_copies"], 1)
        self.assertTrue(self.fetch(True)["cache_hit"])
        self.assertTrue(self.fetch()["cache_hit"])
        self.assertEqual(len(self.net.calls), 5)

    def test_corruption_repair(self):
        path = Path(self.fetch()["roots"][0])
        path.write_bytes(b"broken")
        with self.assertRaises(cat.Problem):
            self.fetch(True)
        self.assertEqual(self.fetch()["local_copies"], 1)
        self.assertEqual(path.read_bytes(), DATA)

    def test_metadata_corruption(self):
        receipt = Path(self.fetch()["receipt"])
        (receipt.parent/cat.PACKAGE).write_text("{}")
        with self.assertRaises(cat.Problem):
            self.fetch(True)

    def test_bad_bom_digest(self):
        self.net.data[".metadata/"+cat.BOM] += b" "
        with self.assertRaises(cat.Problem):
            self.fetch()

    def test_caps(self):
        with self.assertRaisesRegex(cat.Problem, "exceeds"):
            self.fetch(limit=1)
        with patch("simready.shutil.disk_usage", return_value=Mock(free=1)):
            with self.assertRaisesRegex(cat.Problem, "disk"):
                self.fetch()
        self.assertFalse((self.root / "assets").exists() and list((self.root/"assets").rglob("*.usda")))

    def test_disallow_script(self):
        with self.assertRaises(cat.Problem):
            cli.transfer(self.net, self.root, "", {"bad.py": (1, "a"*64)}, False, 2)

    @patch("catalog.time.sleep")
    @patch("catalog.build_opener")
    def test_transient_and_digest_retry(self, opener, sleep):
        net = cat.Network()
        opener.return_value.open.side_effect = [HTTPError(cat.TREE, 503, "", {}, None),
                                                io.BytesIO(b"wrong"), io.BytesIO(DATA)]
        self.assertEqual(net.get(cat.TREE, 10, cat.digest(DATA)), DATA)
        self.assertEqual(net.retries, 2)
        self.assertEqual(sleep.call_count, 2)

    @patch("catalog.build_opener")
    def test_no_retry_404(self, opener):
        opener.return_value.open.side_effect = HTTPError(cat.TREE, 404, "", {}, None)
        with self.assertRaisesRegex(cat.Problem, "404"):
            cat.Network().get(cat.TREE)
        self.assertEqual(opener.return_value.open.call_count, 1)

    def test_redirect(self):
        with self.assertRaises(cat.Problem):
            cat.Redirects().redirect_request(Request(cat.HF), None, 302, "", {}, "https://invalid.test/a")

    def test_unlisted(self):
        with patch("catalog.index", return_value=({}, {}, {})):
            with self.assertRaisesRegex(cat.Problem, "absent"):
                cli.fetch(self.net, self.root, PIN, False, 100)
        self.assertFalse(self.net.calls)

    def test_cli_rejects_unpinned(self):
        p = subprocess.run([sys.executable, "-B", SCRIPTS/"simready.py", "fetch", "latest"],
                           text=True, capture_output=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("40-hex", p.stderr)

    def test_plugin(self):
        mp = json.loads((ROOT/".agents/plugins/marketplace.json").read_bytes())
        manifest = json.loads((PLUGIN/".codex-plugin/plugin.json").read_bytes())
        self.assertEqual(ROOT/mp["plugins"][0]["source"]["path"], PLUGIN)
        self.assertTrue((PLUGIN/manifest["skills"]/manifest["name"]/"SKILL.md").is_file())
        self.assertNotIn("mcpServers", manifest)


if __name__ == "__main__":
    unittest.main()
