"""Managed imports and explicit placement in an already running UE 5.9 Editor.

Only the editor that opted in can commit packages or change the active level.
Requests are data in a short-lived local mailbox. No TCP server or executable payload.
"""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import re
import shutil
import time
import uuid

import ue_import as ui
from catalog import CC, Problem, atomic, digest, local, require, split_pin

VERSION = "0.3.0"
MAIL = "Saved/SimReadyAdvisor"
ID = r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}"
GUID = r"[0-9a-f]{32}"


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def descriptor(project):
    path = local(project, MAIL+"/active.json")
    require(path.is_file(), "No live session. Run connect and execute the printed command in the intended editor.")
    info = json.loads(path.read_bytes())
    target = Path(info["project"])
    require(info["version"] == VERSION and re.fullmatch(GUID, info["session"])
            and target.is_absolute() and target.suffix.lower() == ".uproject"
            and target.resolve().parent == project, "Wrong editor or version. Reconnect.")
    return info


def send(project, session, body, files=None, timeout=30):
    folder = local(project, MAIL+"/"+session)
    require(descriptor(project)["session"] == session and folder.is_dir(), "Session changed. Recheck status.")
    req = uuid.uuid4().hex
    job = folder/req
    job.mkdir()
    ready = folder/(req+".request")
    reply = job/"reply.json"
    cleanup = True
    try:
        for package, source in (files or {}).items():
            target = ui.package_file(job, package)
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        expires = time.time()+timeout
        packet = encode(dict(body, session=session, request=req, expires=expires))
        require(len(packet) <= 4*ui.MIB, "Request too large")
        atomic(ready, packet)
        cleanup = False
        while not reply.is_file():
            if time.time() > expires:
                try:
                    ready.unlink()
                except FileNotFoundError:
                    raise Problem(f"Editor claimed request {req}. Outcome unknown. Inspect status and actor ID before retrying.")
                cleanup = True
                raise Problem("Editor unavailable or busy. Request cancelled before execution. Check the editor and reconnect.")
            time.sleep(.08)
        result = json.loads(reply.read_bytes())
        cleanup = True
        require(result["request"] == req and result["session"] == session, "Unexpected editor response")
        require(result["ok"], result.get("error", "Editor rejected the request"))
        return result["result"]
    finally:
        if cleanup and job.is_dir() and not job.is_junction() and not job.is_symlink():
            shutil.rmtree(job)
            if body.get("action") == "disconnect" and not ready.exists():
                try:
                    if not (folder.parent/"active.json").exists():
                        folder.rmdir()
                except OSError:
                    pass  # Never remove a folder containing other requests.


def validate_context(current, expected):
    require(not current["pie"], "PIE or simulation is running. No edit allowed.")
    require(current["persistent"] and current["has_map_file"] and current["level"] == expected
            and expected.startswith("/Game/"), "Target must match the open saved persistent /Game level")
    require(not current["busy"], "Editor busy: "+", ".join(current.get("reasons", ["check managed content"])))


def placement(key, at, yaw, scale, mesh_index):
    require(re.fullmatch(ID, key), "Use a short ASCII placement ID (letters, digits, _ or -)")
    require(len(at) == 3 and all(type(n) in (int, float) and math.isfinite(n)
            for n in [*at, yaw, scale]), "Expected finite placement values")
    require(max(map(abs, at)) <= 1e9 and abs(yaw) <= 360 and .001 <= scale <= 1000,
            "Out of range location, yaw or scale")
    require(mesh_index is None or type(mesh_index) is int and mesh_index >= 0, "Invalid mesh index")
    return dict(key=key, at=at, yaw=yaw, scale=scale, mesh_index=mesh_index)


def resolve_mesh(state, pin, index):
    split_pin(pin)
    require(state["active"].get(pin.split("@")[0]) == pin, "Pin is not selected. Check list/resolve first.")
    meshes = state["versions"][pin]["meshes"]
    require(index is not None or len(meshes) == 1, "Multiple meshes. Choose --mesh-index explicitly.")
    require(index is None or 0 <= index < len(meshes), "Invalid mesh index")
    mesh = meshes[index or 0]
    require(state["resources"][mesh]["class"] == "StaticMesh", "Not a managed mesh")
    return mesh


def changes(before, after, pin):
    entry = after["versions"][pin]
    new = {p: after["resources"][p] for p in entry["resources"] if p not in before["resources"]}
    return {"base": digest(encode(before)), "entry": entry, "added": new}


def commit_staged(project, job, pin, delta, available):
    """Reconstruct the append-only change. Never accept target filesystem paths from a caller."""
    split_pin(pin)
    before = ui.read_state(project)
    require(digest(encode(before)) == delta["base"] and pin not in before["versions"],
            "Managed project changed during conversion")
    entry, added = delta["entry"], delta["added"]
    target = entry["target"]
    require(target.startswith(ui.ROOT) and target == ui.target_for(pin, [], target[len(ui.ROOT):].split("/")[0])
            and entry["license"].strip().upper() in CC and entry["source"] == ui.origin(pin)+ui.PACKAGE,
            "Unexpected target or source")
    require(added and set(added) <= set(entry["resources"]) and not added.keys() & before["resources"].keys()
            and len(entry["resources"]) == len(set(entry["resources"])),
            "Unexpected package change")
    state = deepcopy(before)
    records = {}
    for path in entry["resources"]:
        item = added.get(path) or before["resources"][path]
        kind = {"StaticMesh": "StaticMeshes", "Texture2D": "Textures",
                "MaterialInstanceConstant": "Materials"}[item["class"]]
        ui.package_file(project, path)
        permitted = [target+"/"+kind]
        if item["signature"] and kind != "StaticMeshes":
            permitted.append(ui.ROOT+"Shared/"+kind)
        require(path.rsplit("/", 1)[0] in permitted and re.fullmatch("[A-Za-z0-9_]+", path.rsplit("/", 1)[1]),
                "Unexpected package folder")
        records[path] = {k: item[k] for k in ("class", "signature", "bindings")}
    change = {"target": target, "pin": pin,
              "metadata": {k: v for k, v in entry.items() if k not in {"target", "resources", "meshes"}}}
    pending, _ = ui.merge(project, job, state, change, {"resources": records, "meshes": entry["meshes"]})
    require(changes(before, state, pin) == delta and all(available(p) for p in pending),
            "Staging hash mismatch or editor package collision")
    ui.publish(project, before, state, pending)
    return state


def connect_command():
    bridge = Path(__file__).resolve().with_name("ue_bridge.py").as_posix()
    require(not any(ch in bridge for ch in '"\r\n|;'), "Move the plugin to a simple local path")
    return f'py "{bridge}"'


def execute(args):
    project = ui.project_dir(args.project)
    if args.action == "connect":
        return {"editor_console": connect_command(), "project": str(args.project.resolve()),
                "next": "Run once in that editor's Output Log (Cmd), then check status."}
    session = descriptor(project)["session"]

    def call(action, files=None, **kwargs):
        return send(project, session, {"action": action, **kwargs}, files,
                    timeout=8 if action in ("status", "disconnect") else 60)

    info = call("status")
    require(Path(info["project"]) == args.project.resolve() and info["version"] == VERSION
            and info["session"] == session,
            "Unexpected editor. Check project and plugin version.")
    if args.action == "status":
        return info
    if args.action == "disconnect":
        return call("disconnect")
    validate_context(info, args.level)
    common = {"level": args.level, "pid": info["pid"]}
    if args.action == "inspect":
        return call("inspect", key=args.id, **common)
    split_pin(args.pin)
    common["pin"] = args.pin
    if args.action == "select":
        return call("select", **common)
    if args.action == "place":
        return call("place", **common, **placement(args.id, args.at, args.yaw, args.scale, args.mesh_index))
    cache = ui.cache_dir(args.cache)
    exe = ui.check_editor(args.editor)
    require(exe == Path(info["editor_cmd"]), "The commandlet must match the attached engine")
    payload = ui.prepare(cache, args.pin, args.category, ui.read_state(project))
    live = {}

    def commit(root, before, after, pending):
        live.update(call("commit", pending, **common, delta=changes(before, after, args.pin)))

    result = ui.install(exe, cache, project, payload, commit=commit)
    if not live:
        live = call("register", **common)
    return {**result, "live": live, "level": args.level}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for action in ("connect", "status", "import", "select", "place", "inspect", "disconnect"):
        sub = commands.add_parser(action)
        sub.add_argument("--project", type=Path, required=True)
        if action in ("import", "select", "place", "inspect"):
            sub.add_argument("--level", required=True, help="Current saved level, e.g. /Game/Maps/Warehouse")
        if action in ("import", "select", "place"):
            sub.add_argument("pin")
        if action == "import":
            sub.add_argument("--editor", type=Path, required=True)
            sub.add_argument("--cache")
            sub.add_argument("--category")
        if action in ("place", "inspect"):
            sub.add_argument("--id", required=True, help="Stable instance ID in the loaded level")
        if action == "place":
            sub.add_argument("--at", type=float, nargs=3, required=True, metavar=("X", "Y", "Z"))
            sub.add_argument("--yaw", type=float, default=0)
            sub.add_argument("--scale", type=float, default=1)
            sub.add_argument("--mesh-index", type=int)
    print(json.dumps(execute(cli.parse_args()), indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (Problem, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SystemExit(f"Live operation stopped: {exc}") from None
