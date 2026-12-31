"""Offline management tests. See tools/validate_ue_import.py for the UE integration run."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                      "plugins/simready-library-advisor/skills/simready-library-advisor/scripts"))
import ue_import as ui

PIN = "nvidia/simready-assets/box_cardboard_a01@" + "a"*40
LABELS = ["Industrial/Warehouse/Containers"]
TARGET = ui.target_for(PIN, LABELS)
SHARED = ui.ROOT+"Shared/Textures/T_color"
MESH = TARGET+"/StaticMeshes/Box"


class ManagedImport(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.stage = self.root/"stage"
        self.project = self.root/"project"
        self.job = {"pin": PIN, "metadata": {"package_id": "pkg", "bom_sha256": "1"*64},
                    "target": TARGET}
        self.data = {"meshes": [MESH], "resources": {
            SHARED: {"class": "Texture2D", "signature": "f"*64, "bindings": {}},
            MESH: {"class": "StaticMesh", "signature": None, "bindings": []}}}
        for p in self.data["resources"]:
            dest = ui.package_file(self.stage, p)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(p.encode())

    def merge(self):
        before = ui.read_state(self.project)
        state = deepcopy(before)
        pending, reused = ui.merge(self.project, self.stage, state, self.job, self.data)
        self.assertFalse(reused)
        return before, state, pending

    def test_classification(self):
        for name, labels, expected in [
            ("box_cardboard_a01", LABELS, "Warehouse"),
            ("construction_trafficCone_doubleBand_b01", ["Industrial/Warehouse/Barriers"], "Construction"),
            ("officeChair_a01", ["Residential/Office"], "Furniture"),
            ("computer_monitor", [], "Electronics"), ("x", [], "Other")]:
            self.assertEqual(ui.choose_category(name, labels), expected)
        self.assertEqual(ui.choose_category("desk", [], "Custom"), "Custom")
        for override in ("Shared", "../Maps", "CON", "a:b", "X/Y"):
            with self.assertRaises(ui.Problem):
                ui.choose_category("box", [], override)

    def test_path_identity_and_version(self):
        other = ui.target_for(PIN.replace("nvidia/", "other/"), LABELS)
        version = ui.target_for(PIN.split("@")[0]+"@"+"b"*40, LABELS)
        self.assertNotEqual(other, TARGET)
        self.assertNotEqual(version, TARGET)
        self.assertEqual(version.rsplit("/", 1)[0], TARGET.rsplit("/", 1)[0])
        for p in ("/Game/Maps/P", ui.ROOT+"../escape", ui.ROOT+"C:/bad"):
            with self.assertRaises(ui.Problem):
                ui.package_file(self.project, p)

    def test_cached_labels_match_exact_pin(self):
        rev = "d"*40
        cat = self.root/"catalog"
        for rel, text in [("tree.json", json.dumps({"sha": rev})),
                          (rev+"/namespaces/nvidia.categories.json",
                           json.dumps([{"Warehouse": [PIN.split("@")[0]]}])),
                          (rev+"/submissions/nvidia/simready-assets",
                           "https://huggingface.co/datasets/nvidia/simready-assets/resolve/"
                           + "a"*40 + "/box_cardboard_a01/com.nvidia.simready.packaging.json\n")]:
            path = cat/rel
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(text)
        self.assertEqual(ui.labels_for(self.root, PIN), ["Warehouse"])
        self.assertEqual(ui.labels_for(self.root, PIN[:-1]+"b"), [])

    def test_plugin_not_enabled(self):
        project = self.root/"Test.uproject"
        project.write_text('{"EngineAssociation":"5.9"}')
        with self.assertRaises(ui.Problem):
            ui.project_dir(project)
        self.assertEqual(project.read_text(), '{"EngineAssociation":"5.9"}')

    def test_existing_pin_and_drift(self):
        ui.publish(self.project, *self.merge())
        result = ui.install(None, None, self.project, self.job)
        self.assertFalse(result["created"])
        file = ui.package_file(self.project, SHARED)
        file.write_bytes(b"modified")
        with self.assertRaisesRegex(ui.Problem, "edited"):
            ui.read_state(self.project)
        self.assertEqual(file.read_bytes(), b"modified")

    def test_late_collision_rolls_back_only_own_files(self):
        batch = self.merge()
        collision = ui.package_file(self.project, MESH)
        collision.parent.mkdir(parents=True)
        collision.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            ui.publish(self.project, *batch)
        self.assertEqual(collision.read_bytes(), b"original")
        self.assertFalse(ui.package_file(self.project, SHARED).exists())
        self.assertFalse((self.project/"SimReady/import.lock").exists())
        self.assertFalse((self.project/ui.MANIFEST).exists())

    def test_unmanaged_destination(self):
        target = ui.package_file(self.project, SHARED)
        target.parent.mkdir(parents=True)
        target.write_bytes(b"manual")
        with self.assertRaisesRegex(ui.Problem, "Unmanaged"):
            self.merge()

    def test_busy_and_stale_state(self):
        batch = self.merge()
        lock = self.project/"SimReady/import.lock"
        lock.parent.mkdir(parents=True)
        lock.touch()
        with self.assertRaises(FileExistsError):
            ui.publish(self.project, *batch)
        self.assertTrue(lock.exists())
        lock.unlink()
        ui.publish(self.project, *batch)
        with self.assertRaisesRegex(ui.Problem, "changed"):
            ui.publish(self.project, *batch)

    def test_manifest_write_failure(self):
        with patch("ue_import.save_state", side_effect=OSError("write failure")):
            with self.assertRaises(OSError):
                ui.publish(self.project, *self.merge())
        self.assertFalse(list(self.project.rglob("*.uasset")))

    def test_fingerprint_conflict(self):
        ui.publish(self.project, *self.merge())
        state = ui.read_state(self.project)
        self.job["pin"] = PIN[:-1]+"b"
        self.job["target"] = TARGET+"B"
        self.data["resources"][SHARED]["signature"] = "e"*64
        with self.assertRaisesRegex(ui.Problem, "identity"):
            ui.merge(self.project, self.stage, state, self.job, self.data)
