"""Integration test against one verified package. Creates its own disposable UE 5.9 project."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

SCRIPTS = Path(__file__).resolve().parents[1]/"plugins/simready-library-advisor/skills/simready-library-advisor/scripts"
sys.path.insert(0, str(SCRIPTS))
from ue_import import (cache_dir, check_editor, create_project, digest, file_hash, install, prepare,
                       read_state, require, target_for, run_editor)

BOX = "nvidia/simready-assets/box_cardboard_a01@653d91e182011f357cf1644013cc94ddf194d349"


def derived(base, lab, revision):
    # Intentionally local test data, never inserted into the public catalog or shared cache.
    job = deepcopy(base)
    record = json.loads(Path(base["input"]["receipt"]).read_bytes())
    original = Path(base["input"]["roots"][0]).parents[1]
    folder = lab / "Fixtures" / revision
    for name in record["dependencies"]:
        dest = folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original/name, dest)
    layer = folder/"simready_usd/payloads/materials.usda"
    if revision == "B":
        raw = layer.read_bytes()
        updated = raw.replace(b"float inputs:clearcoat = 0\n", b"float inputs:clearcoat = 0.75\n")
        require(updated != raw, "Test fixture changed")
        layer.write_bytes(updated)
    if revision == "C":
        # Same filename, different bytes. Linear ORM data used here as a color input is a test only.
        textures = folder/"simready_usd/Textures"
        shutil.copyfile(textures/"T_Cardbox_A1_ORM_1.png", textures/"T_Cardbox_A1_Albedo_1.png")
    root = folder/"fixture.usda"
    root.write_text('#usda 1.0\n(defaultPrim = "Fixture"\n metersPerUnit = 1\n upAxis = "Z")\n'
                    'def Xform "Fixture" {\n    def Xform "Prop" (prepend references = @./'
                    +record["roots"][0]+'@) {\n        double3 xformOp:scale = (1.1, 1, 1)\n'
                    '        uniform token[] xformOpOrder = ["xformOp:scale"]\n    }\n}\n')
    dependencies = record["dependencies"] + [root.name]
    fingerprint = digest(json.dumps({p: file_hash(folder/p) for p in dependencies},
                                    sort_keys=True).encode())
    pin = "local/fixture/construction_box@"+fingerprint[:40]
    receipt = folder/"fixture.json"
    receipt.write_text(json.dumps({"roots": [root.name], "dependencies": dependencies}))
    job.update(pin=pin, target=target_for(pin, []),
               input={"receipt": str(receipt), "roots": [str(root)]})
    job["metadata"].update(package_id="local.fixture."+revision, bom_sha256=fingerprint,
                           categories=[], derived_from=BOX,
                           changes="Local fixture, scaled USD reference. B changes clearcoat. C substitutes a color input.")
    return job


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache")
    parser.add_argument("--editor", required=True, type=Path)
    args = parser.parse_args()
    cache, editor = cache_dir(args.cache), check_editor(args.editor)
    lab = Path(tempfile.mkdtemp(prefix="ManagedTest_", dir=cache))
    project = create_project(lab)
    print(project, flush=True)
    evidence = {}

    def cli(action, *pins):
        cmd = [sys.executable, "-B", str(SCRIPTS/"ue_import.py"), action, *pins,
               "--project", str(project), "--editor", str(editor), "--cache", str(cache)]
        return json.loads(subprocess.check_output(cmd))

    def log(key, data):
        evidence[key] = data
        (lab/"evidence.json").write_text(json.dumps(evidence, indent=2))
        print(key, data.get("status", "OK"), len(data.get("created", [])),
              len(data.get("reused", [])), flush=True)

    base = prepare(cache, BOX)
    initial = cli("import", BOX)
    log("initial", initial)
    require("/Warehouse/" in initial["target"] and len(initial["created"]) == 6, "Unexpected first import")
    prior = read_state(lab)
    again = cli("import", BOX)
    log("repeat", again)
    require(not again["created"] and read_state(lab) == prior, "Repeat changed packages")
    a = derived(base, lab, "A")
    first = install(editor, cache, lab, a)
    log("derived_A", first)
    require("/Construction/" in first["target"] and len(first["reused"]) == 5,
            "Identical materials and textures were not shared")
    b = derived(base, lab, "B")
    changed = install(editor, cache, lab, b)
    log("derived_B", changed)
    require(len(changed["reused"]) == 3 and all("/Textures/" in p for p in changed["reused"]),
            "Material variation must not merge")
    state = read_state(lab)
    require(state["active"]["local/fixture/construction_box"] == b["pin"], "New version not selected")
    c = derived(base, lab, "C")
    modified = install(editor, cache, lab, c)
    log("derived_C", modified)
    require(len(modified["reused"]) == 2 and sum("/Textures/" in p for p in modified["created"]) == 1,
            "Color and linear uses of identical bytes must remain distinct")
    state = read_state(lab)
    require(cli("resolve", "local/fixture/construction_box")["selected"] == c["pin"], "Wrong active version")
    log("select_A", cli("select", a["pin"]))
    result = cli("list")
    require(result["active"]["local/fixture/construction_box"] == a["pin"], "Rollback failed")
    require(cli("resolve", "local/fixture/construction_box")["meshes"] == first["meshes"], "Wrong mesh")
    require(len(result["versions"]) == 4 and all(state["resources"][p] == v
            for p, v in prior["resources"].items()), "Existing package modified")
    checked = cli("audit")
    require(len(checked["checked"]) == 14, "Unexpected final resource count")
    log("reload", checked)
    # Open only this freshly created test project, with its real on-disk registry.
    (lab/"job.json").write_text(json.dumps({"operation": "audit", "resources": state["resources"]}))
    direct = run_editor(editor, project, "ue_organize.py")
    require(direct == checked, "Destination project reload differs from offline audit")
    require(read_state(lab)["resources"] == state["resources"], "Reload changed stored content")
    log("summary", {"versions": len(result["versions"]), "counts":
        {kind: sum(r["class"] == kind for r in state["resources"].values())
         for kind in ("Texture2D", "MaterialInstanceConstant", "StaticMesh")},
        "package_bytes": sum(p.stat().st_size for p in (lab/"Content/SimReady").rglob("*.uasset"))})


if __name__ == "__main__":
    main()
