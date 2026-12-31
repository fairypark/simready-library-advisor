"""Offline checks for the data-only live handoff, conflict handling and dispatch."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                      "plugins/simready-library-advisor/skills/simready-library-advisor/scripts"))
import ue_live as live

ui = live.ui
PIN = "nvidia/simready-assets/box_cardboard_a01@" + "e"*40
TARGET = ui.target_for(PIN, ["Warehouse"])
MESH = TARGET+"/StaticMeshes/Box"
LEVEL = "/Game/Maps/Test"


class Live(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name).resolve()
        self.job = self.root/"job"
        self.project = self.root/"project"
        (self.project/"Content").mkdir(parents=True)
        self.descriptor = self.project/"Test.uproject"
        self.descriptor.write_text(json.dumps({"EngineAssociation": "5.9",
            "Plugins": [{"Name": "USDImporter", "Enabled": True}]}))
        self.before = ui.read_state(self.project)
        self.after = deepcopy(self.before)
        meta = {"source": ui.origin(PIN)+ui.PACKAGE, "license": "CC-BY-4.0",
                "package_id": "pkg", "bom_sha256": "c"*64}
        self.file = ui.package_file(self.job, MESH)
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(b"verified")
        ui.merge(self.project, self.job, self.after, {"pin": PIN, "target": TARGET, "metadata": meta},
                 {"meshes": [MESH], "resources": {MESH: {"class": "StaticMesh",
                                                         "signature": None, "bindings": []}}})
        self.delta = live.changes(self.before, self.after, PIN)

    def commit(self, available=True):
        return live.commit_staged(self.project, self.job, PIN, self.delta, lambda p: available)

    def test_verified_handoff(self):
        self.assertEqual(self.commit(), self.after)
        self.assertEqual(ui.read_state(self.project), self.after)
        with self.assertRaises(live.Problem):
            self.commit()
        self.assertEqual(ui.read_state(self.project), self.after)

    def test_concurrent_change(self):
        self.delta["base"] = "a"*64
        with self.assertRaisesRegex(live.Problem, "changed during"):
            self.commit()
        self.assertEqual(ui.read_state(self.project), self.before)

    def test_registry_collision(self):
        with self.assertRaisesRegex(live.Problem, "collision"):
            self.commit(False)
        self.assertFalse(ui.package_file(self.project, MESH).exists())

    def test_tamper_before_publish(self):
        self.file.write_bytes(b"changed")
        with self.assertRaisesRegex(live.Problem, "hash mismatch"):
            self.commit()
        self.assertEqual(ui.read_state(self.project), self.before)
        self.assertFalse(ui.package_file(self.project, MESH).exists())

    def test_wrong_source_license_target(self):
        for key, value in [("license", "CC-BY-NC-4.0"), ("target", "/Game/Other"),
                           ("source", "https://example.invalid/fake")]:
            with self.subTest(key=key), patch.dict(self.delta["entry"], {key: value}):
                with self.assertRaises(live.Problem):
                    self.commit()
        self.assertFalse(ui.package_file(self.project, MESH).exists())

    def test_forged_extra_resource(self):
        self.delta["added"]["/Game/Other/Unexpected"] = {}
        with self.assertRaises(live.Problem):
            self.commit()
        self.assertFalse(ui.package_file(self.project, MESH).exists())

    def test_context_guard(self):
        good = dict(level=LEVEL, has_map_file=True, persistent=True, pie=False, busy=False)
        live.validate_context(good, LEVEL)
        for key, value in dict(level=LEVEL+"2", has_map_file=False, persistent=False,
                               pie=True, busy=True).items():
            with self.subTest(key=key), self.assertRaises(live.Problem):
                live.validate_context(dict(good, **{key: value}), LEVEL)

    def test_placement_fields(self):
        args = dict(key="Box_01", at=[125, -50, 0], yaw=-30, scale=1.3, mesh_index=None)
        self.assertEqual(live.placement(**args), args)
        for field, invalid in [("key", "Box | quit"), ("key", "../file"), ("scale", 0),
                               ("scale", float("nan")), ("at", [0, float("inf"), 0]),
                               ("at", [0, 5]), ("mesh_index", -1), ("yaw", 5000)]:
            with self.subTest(field=field), self.assertRaises(live.Problem):
                live.placement(**dict(args, **{field: invalid}))

    def test_explicit_mesh_and_active_pin(self):
        self.assertEqual(live.resolve_mesh(self.after, PIN, None), MESH)
        self.after["versions"][PIN]["meshes"].append(MESH+"2")
        with self.assertRaisesRegex(live.Problem, "Multiple meshes"):
            live.resolve_mesh(self.after, PIN, None)
        with self.assertRaisesRegex(live.Problem, "index"):
            live.resolve_mesh(self.after, PIN, 3)
        self.assertEqual(live.resolve_mesh(self.after, PIN, 0), MESH)
        self.after["active"].clear()
        with self.assertRaisesRegex(live.Problem, "not selected"):
            live.resolve_mesh(self.after, PIN, 0)

    def session(self):
        sid = "1"*32
        base = self.project/live.MAIL
        (base/sid).mkdir(parents=True)
        info = dict(project=str(self.descriptor), session=sid, version=live.VERSION)
        (base/"active.json").write_bytes(live.encode(info))
        return base, info

    def test_stale_or_wrong_session(self):
        base, info = self.session()
        with self.assertRaisesRegex(live.Problem, "Session changed"):
            live.send(self.project, "2"*32, {"action": "status"})
        for key, value in [("version", "old"), ("session", "../escape"),
                           ("project", str(self.root/"Elsewhere.uproject"))]:
            with self.subTest(key=key):
                (base/"active.json").write_bytes(live.encode(dict(info, **{key: value})))
                with self.assertRaises(live.Problem):
                    live.descriptor(self.project)

    def test_no_delayed_edits_on_timeout(self):
        base, info = self.session()
        with self.assertRaisesRegex(live.Problem, "cancelled before"):
            live.send(self.project, info["session"], {"action": "place"}, timeout=-1)
        self.assertEqual(list((base/info["session"]).iterdir()), [])

    def test_claimed_timeout_retains_job_for_diagnosis(self):
        base, info = self.session()
        def claim(path, data):
            path.with_name(path.stem).joinpath("claimed.json").write_bytes(data)
        with patch.object(live, "atomic", claim), self.assertRaisesRegex(live.Problem, "Outcome unknown"):
            live.send(self.project, info["session"], {"action": "place"}, timeout=-1)
        self.assertEqual(len(list((base/info["session"]).glob("*/claimed.json"))), 1)

    def test_wrong_response_cannot_confirm_placement(self):
        _, info = self.session()
        def reply(path, data):
            path.with_name(path.stem).joinpath("reply.json").write_bytes(live.encode(
                dict(request="0"*32, session=info["session"], ok=True, result={"status": "placed"})))
        with patch.object(live, "atomic", reply), self.assertRaisesRegex(live.Problem, "Unexpected editor"):
            live.send(self.project, info["session"], {"action": "place"})

    def test_commandlet_must_belong_to_active_engine(self):
        import argparse
        _, info = self.session()
        reply = dict(info, pid=100, level=LEVEL, editor_cmd="different.exe",
                     pie=False, persistent=True, has_map_file=True, busy=False)
        args = argparse.Namespace(action="import", pin=PIN, level=LEVEL, project=self.descriptor,
                                  editor=Path("other.exe"), cache=str(self.root/"cache"))
        with patch.object(live, "send", return_value=reply), patch.object(ui, "check_editor", side_effect=lambda p: p):
            with self.assertRaisesRegex(live.Problem, "match the attached engine"):
                live.execute(args)

    def test_wrong_project_file_in_same_folder(self):
        import argparse
        _, info = self.session()
        wrong = self.project/"Wrong.uproject"
        wrong.write_bytes(self.descriptor.read_bytes())
        args = argparse.Namespace(action="status", project=wrong)
        with patch.object(live, "send", return_value=info), self.assertRaisesRegex(live.Problem, "Unexpected editor"):
            live.execute(args)

    def test_cannot_run_closed_mutation_when_attached(self):
        self.session()
        for action in ("select", "import"):
            with patch.object(sys, "argv", ["ue_import.py", action, PIN, "--project", str(self.descriptor)]):
                with self.assertRaisesRegex(live.Problem, "Live connection"):
                    ui.main()

    def test_version_and_connect(self):
        manifest = Path(live.__file__).resolve().parents[3]/".codex-plugin/plugin.json"
        self.assertEqual(json.loads(manifest.read_bytes())["version"], live.VERSION)
        self.assertEqual(live.connect_command(), f'py "{Path(live.__file__).with_name("ue_bridge.py").as_posix()}"')


if __name__ == "__main__":
    unittest.main()
