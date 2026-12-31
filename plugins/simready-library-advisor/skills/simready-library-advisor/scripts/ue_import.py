"""Organize verified SimReady static props in a closed UE 5.9 project, offline."""
import argparse
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from catalog import (MIB, Network, PACKAGE, Problem, SHA, atomic, categories, digest,
                     local, origin, require, safe_path, split_pin)
from simready import cache_dir, fetch
from ue_lab import check_editor, create_project, run_editor

ROOT = "/Game/SimReady/"
MANIFEST = "SimReady/manifest.json"
KINDS = {"StaticMesh", "MaterialInstanceConstant", "Texture2D"}


def labels_for(cache, pin):
    """Use the offline category tree only for a pin listed at this snapshot."""
    dataset, asset, commit = split_pin(pin)
    tree = local(cache, "catalog/tree.json")
    if not tree.is_file():
        return []
    rev = json.loads(tree.read_bytes())["sha"]
    require(re.fullmatch(SHA, rev), "Invalid catalog revision")
    ns = dataset.split("/")[0]
    labels = local(cache, f"catalog/{rev}/namespaces/{ns}.categories.json")
    listing = local(cache, f"catalog/{rev}/submissions/{dataset}")
    if labels.is_file() and listing.is_file():
        if origin(pin)+PACKAGE in listing.read_text(encoding="utf-8-sig").splitlines():
            return sorted(categories(json.loads(labels.read_bytes())).get(dataset+"/"+asset, []))
    return []


def choose_category(name, labels, override=None):
    if override:
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", override)
                and override.lower() != "shared", "Unsafe or reserved category")
        return safe_path(override)
    words = re.sub("([a-z])([A-Z])", r"\1 \2", name)
    tokens = set(re.findall("[a-z]+", words.lower()))
    for category, names in (
        ("Construction", {"construction", "trafficcone", "scaffolding", "barricade"}),
        ("Electronics", {"monitor", "computer", "laptop", "electronics", "keyboard", "television"}),
        ("Furniture", {"chair", "armchair", "sofa", "desk", "table", "furniture", "couch"}),
    ):
        if tokens & names:
            return category
    mapping = {"warehouse": "Warehouse", "machines": "Machines", "tools": "Tools",
               "appliances": "Appliances", "furnishing": "Furniture", "furniture": "Furniture",
               "construction": "Construction", "electronics": "Electronics", "lighting": "Lighting",
               "office": "Office", "equipment": "Equipment", "kitchen": "Kitchen",
               "safety": "Safety", "hardware": "Hardware", "hospital": "Hospital"}
    for label in sorted(labels):
        for part in label.lower().split("/"):
            if part in mapping:
                return mapping[part]
    if {"warehouse", "pallet", "cardboard", "crate", "forklift"} & tokens:
        return "Warehouse"
    if {"traffic", "cone"} <= tokens:
        return "Construction"
    return "Other"


def target_for(pin, labels, override=None):
    dataset, asset, commit = split_pin(pin)
    category = choose_category(asset, labels, override)
    slug = "_".join(s[0].upper()+s[1:] for s in re.findall("[a-zA-Z0-9]+", asset))[:42]
    identity = digest(f"{dataset}/{asset}".encode())[:8]
    return f"{ROOT}{category}/{slug or 'Asset'}_{identity}/V_{commit[:12]}"


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def package_file(project, path):
    require(path.startswith(ROOT) and re.fullmatch("[A-Za-z0-9_/]+", path[len(ROOT):]),
            "Invalid managed package path")
    return local(project, "Content/" + path[len("/Game/"):] + ".uasset")


def read_state(project):
    path = local(project, MANIFEST)
    if not path.exists():
        return {"schema": 1, "versions": {}, "active": {}, "resources": {}}
    state = json.loads(path.read_bytes())
    require(state["schema"] == 1, "Unsupported SimReady manifest")
    for package, entry in state["resources"].items():
        file = package_file(project, package)
        require(entry["class"] in KINDS and file.is_file() and file_hash(file) == entry["sha256"],
                "Managed package missing or edited. Restore or review before import: " + package)
    for pin, entry in state["versions"].items():
        split_pin(pin)
        require(entry["meshes"] and set(entry["resources"]) <= state["resources"].keys()
                and set(entry["meshes"]) <= set(entry["resources"]), "Broken version record")
    for logical, pin in state["active"].items():
        require(pin in state["versions"] and pin.split("@")[0] == logical, "Broken version selection")
    return state


def project_dir(path):
    path = path.resolve()
    require(path.is_file() and path.suffix.lower() == ".uproject", "Select a .uproject")
    desc = json.loads(path.read_text(encoding="utf-8-sig"))
    require(desc.get("EngineAssociation") in ("5.9", "5.9.0"), "Requires a UE 5.9 project")
    plugins = {p["Name"]: p.get("Enabled") for p in desc.get("Plugins", [])}
    require(plugins.get("USDCore", plugins.get("USDImporter")) is True,
            "Target must already enable USDCore or USDImporter. No configuration was changed")
    require(local(path.parent, "Content").is_dir(), "Missing Content directory")
    return path.parent


def save_state(project, state):
    atomic(local(project, MANIFEST), (json.dumps(state, ensure_ascii=False, indent=2,
                                               sort_keys=True)+"\n").encode())


def prepare(cache, pin, category=None, state=None):
    source = fetch(Network(True), cache, pin, True, 256*MIB)
    require(len(source["roots"]) == 1, "One USD root required")
    receipt = json.loads(Path(source["receipt"]).read_bytes())
    labels = labels_for(cache, pin)
    metadata = {k: receipt[k] for k in ("package_id", "source", "license", "license_url",
                                       "publisher", "author", "credit", "bom_sha256", "notice_sha256")}
    if state and not category:
        active = state["active"].get(pin.split("@")[0])
        if active:
            category = state["versions"][active]["target"].removeprefix(ROOT).split("/")[0]
    return {"pin": pin, "target": target_for(pin, labels, category), "input": source,
            "metadata": dict(metadata, categories=labels, changes="UE 5.9 static import, PreviewSurface")}


@contextmanager
def scratch(cache):
    root = Path(tempfile.mkdtemp(prefix="SRA_", dir=cache))
    try:
        yield create_project(root)
    except Exception as exc:
        raise Problem(f"{exc} (retained scratch project: {root})") from exc
    else:
        require(root.parent == cache and root.name.startswith("SRA_")
                and not root.is_symlink() and not root.is_junction(), "Unexpected scratch path")
        shutil.rmtree(root)


def worker(exe, project, job):
    (project.parent/"job.json").write_text(json.dumps(job))
    return run_editor(exe, project, "ue_organize.py")


def audit(exe, cache, project, resources, pending=None):
    """Restart UE with only the exact managed packages and no source-stage UAssets."""
    pending = pending or {}
    with scratch(cache) as test:
        for package, record in resources.items():
            source = pending.get(package) or package_file(project, package)
            dest = package_file(test.parent, package)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
            require(file_hash(dest) == record["sha256"], "Package changed during audit")
        result = worker(exe, test, {"operation": "audit", "resources": resources})
        require(result["checked"].keys() == resources.keys(), "Incomplete reload audit")
        return result


def merge(project, stage, state, job, output):
    pin, target = job["pin"], job["target"]
    require(pin not in state["versions"], "Already managed")
    require(not any(v["target"].lower() == target.lower() for v in state["versions"].values()),
            "Version path collision")
    pending, reused = {}, []
    for path, info in output["resources"].items():
        require(info["class"] in KINDS and (path.startswith(target+"/") or
                (path.startswith(ROOT+"Shared/") and info["signature"])), "Unexpected resource")
        dest = package_file(project, path)
        if path in state["resources"]:
            old = state["resources"][path]
            require(info["signature"] and info == {k: v for k, v in old.items() if k != "sha256"},
                    "Shared resource identity mismatch")
            reused.append(path)
            continue
        require(not dest.exists() and not dest.with_suffix(".umap").exists(),
                f"Unmanaged destination exists: {path}")
        source = package_file(stage, path)
        require(source.is_file() and not any(source.with_suffix(e).exists()
                for e in (".ubulk", ".uexp", ".uptnl")), "Requires single-file editor UAssets")
        pending[path] = source
        state["resources"][path] = dict(info, sha256=file_hash(source))
    require(output["meshes"] and all(p in pending and p.startswith(target+"/StaticMeshes/")
                                    for p in output["meshes"]), "Missing new meshes")
    state["versions"][pin] = dict(job["metadata"], target=target, meshes=output["meshes"],
                                  resources=sorted(output["resources"]))
    state["active"][pin.split("@")[0]] = pin
    return pending, reused


def publish(project, before, state, pending):
    """Publish only new packages. Never replace an existing mesh or shared object."""
    lock = local(project, "SimReady/import.lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    owned = []
    try:
        lock.touch(exist_ok=False)
    except FileExistsError:
        raise FileExistsError(f"Busy or interrupted import. Inspect {lock}") from None
    try:
        require(read_state(project) == before, "Project changed during import")
        for package, source in pending.items():
            target = package_file(project, package)
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as src, target.open("xb") as dest:
                owned.append(target)
                shutil.copyfileobj(src, dest)
            require(file_hash(target) == state["resources"][package]["sha256"], "Copy mismatch")
        save_state(project, state)
    except BaseException:
        for path in reversed(owned):
            path.unlink(missing_ok=True)
        raise
    finally:
        lock.unlink()


def install(exe, cache, project, job, *, commit=publish):
    before = read_state(project)
    pin = job["pin"]
    if pin in before["versions"]:
        entry = before["versions"][pin]
        require(entry["bom_sha256"] == job["metadata"]["bom_sha256"]
                and entry["package_id"] == job["metadata"]["package_id"], "Immutable pin changed")
        return {"status": "already_installed", "pin": pin, "target": entry["target"],
                "meshes": entry["meshes"], "created": [], "reused": entry["resources"]}
    state = deepcopy(before)
    with scratch(cache) as stage:
        output = worker(exe, stage, dict(operation="build", **job))
        pending, reused = merge(project, stage.parent, state, job, output)
        checked = audit(exe, cache, project, state["resources"], pending)
        commit(project, before, state, pending)
        return {"status": "installed", "pin": pin, "target": job["target"], "meshes": output["meshes"],
                "created": sorted(pending), "reused": reused, "reloaded": len(checked["checked"])}


def select_version(project, before, pin):
    require(pin in before["versions"], "Version not installed")
    state = deepcopy(before)
    state["active"][pin.split("@")[0]] = pin
    publish(project, before, state, {})
    return {"selected": pin, "meshes": state["versions"][pin]["meshes"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "import", "list", "select", "resolve", "audit"))
    parser.add_argument("pin", nargs="?", help="Exact pin, or namespace/dataset/asset for resolve")
    parser.add_argument("--project", required=True, type=Path, help="Closed target .uproject")
    parser.add_argument("--editor", type=Path, help="UE 5.9 UnrealEditor-Cmd.exe")
    parser.add_argument("--cache")
    parser.add_argument("--category", help="Explicit category for a new version")
    args = parser.parse_args()
    project = project_dir(args.project)
    if args.action in ("select", "import"):
        require(not local(project, "Saved/SimReadyAdvisor/active.json").exists(),
                "Live connection detected. Use ue_live.py for this editor or verify a stale session.")
    before = read_state(project)
    if args.action in ("plan", "import", "select"):
        require(args.pin, "Provide a pinned package")
        split_pin(args.pin)
    if args.action == "list":
        result = {"active": before["active"], "versions": before["versions"]}
    elif args.action == "resolve":
        require(args.pin in before["active"], "Provide an installed namespace/dataset/asset")
        pin = before["active"][args.pin]
        result = {"selected": pin, "meshes": before["versions"][pin]["meshes"]}
    elif args.action == "select":
        result = select_version(project, before, args.pin)
    else:
        cache = cache_dir(args.cache)
        if args.action == "plan":
            job = prepare(cache, args.pin, args.category, before)
            entry = before["versions"].get(args.pin)
            result = {"target": entry["target"] if entry else job["target"],
                      "already_installed": bool(entry), **job["metadata"]}
        else:
            require(args.editor, "Provide --editor")
            exe = check_editor(args.editor)
            if args.action == "audit":
                require(before["resources"], "No managed assets")
                result = audit(exe, cache, project, before["resources"])
            else:
                result = install(exe, cache, project, prepare(cache, args.pin, args.category, before))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Problem as exc:
        raise SystemExit(str(exc))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise SystemExit(f"Project, metadata or disk error: {exc}") from None
