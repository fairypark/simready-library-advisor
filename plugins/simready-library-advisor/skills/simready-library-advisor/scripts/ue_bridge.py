"""Run once with UE 5.9 Output Log's py command in the chosen editor."""
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import uuid

import unreal as ue


def load_helpers():
    # Confine standalone CLI imports to this directory without changing other editor scripts.
    root = Path(__file__).resolve().parent
    modules = ("ue_live", "ue_import", "catalog", "simready", "ue_lab", "ue_organize")
    occupied = {n: sys.modules[n] for n in modules if n in sys.modules}
    if any(Path(getattr(m, "__file__", "") or "").resolve().parent != root for m in occupied.values()):
        raise RuntimeError("Module name collision. Refusing to replace an existing Python module.")
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(root))
        import ue_live
        import ue_organize
        return ue_live, ue_organize
    finally:
        sys.path.remove(str(root))
        sys.dont_write_bytecode = previous
        for name in modules:
            if name not in occupied:
                sys.modules.pop(name, None)


live, assets = load_helpers()
ui, require = live.ui, live.require


def absolute(path):
    return Path(ue.Paths.convert_relative_path_to_full(path)).resolve()


def context(project):
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    pie = levels.is_in_play_in_editor() or bool(editor.get_game_world())
    if pie:
        return dict(pie=True, persistent=False, has_map_file=False, busy=True, level=None, map_dirty=None)
    world = editor.get_editor_world()
    current = levels.get_current_level()
    level = assets.package(world) if world else ""
    saved = level.startswith("/Game/") and (project/"Content"/(level[6:]+".umap")).is_file()
    persistent = bool(current and world and current.get_path_name() == world.get_path_name()+":PersistentLevel")
    dirty = ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()
    reasons = []
    if ue.AssetRegistryHelpers.get_asset_registry().is_loading_assets():
        reasons.append("Asset Registry loading")
    if any(obj.get_path_name().casefold().startswith(ui.ROOT.casefold()) for obj in dirty):
        reasons.append("unsaved SimReady package edits")
    if ui.local(project, "SimReady/import.lock").exists():
        reasons.append("project import lock")
    maps = ue.EditorLoadingAndSavingUtils.get_dirty_map_packages()
    return dict(pie=False, persistent=persistent, has_map_file=saved, busy=bool(reasons), reasons=reasons, level=level,
                map_dirty=any(obj.get_path_name() == level for obj in maps))


def find_actor(actors, key):
    require(re.fullmatch(live.ID, key), "Invalid placement ID")
    tag = "SimReadyID_"+key
    matches = [a for a in actors.get_all_level_actors() if a.actor_has_tag(ue.Name(tag))]
    require(len(matches) <= 1, "Ambiguous placement ID. Inspect the level.")
    return matches[0] if matches else None


def triple(v):
    return [float(v.x), float(v.y), float(v.z)]


def inspect_actor(actor, key):
    if not actor:
        return {"id": key, "found": False}
    require(isinstance(actor, ue.StaticMeshActor), "Placement ID is already used by another actor type")
    obj = actor.static_mesh_component.static_mesh
    rot = actor.get_actor_rotation()
    return dict(id=key, found=True, actor=actor.get_path_name(), label=actor.get_actor_label(),
                mesh=assets.package(obj) if obj else None, at=triple(actor.get_actor_location()),
                scale=triple(actor.get_actor_scale3d()), yaw=float(rot.yaw),
                pitch=float(rot.pitch), roll=float(rot.roll))


def place(actors, state, body):
    key, at, yaw, scale, idx = (body[k] for k in ("key", "at", "yaw", "scale", "mesh_index"))
    live.placement(key, at, yaw, scale, idx)
    mesh = live.resolve_mesh(state, body["pin"], idx)
    previous = find_actor(actors, key)

    def checked(actor, status):
        data = inspect_actor(actor, key)
        require(data["mesh"] == mesh and data["actor"].startswith(body["level"]+".")
                and max(abs(a-b) for a, b in zip(data["at"], at)) < .001
                and all(math.isclose(x, scale, rel_tol=1e-5) for x in data["scale"])
                and abs(math.remainder(data["yaw"]-yaw, 360)) < .001
                and abs(data["pitch"])+abs(data["roll"]) < .001,
                "Placement ID or transform conflict. Existing actors were not changed.")
        return dict(data, status=status, pin=body["pin"], level_saved_by_advisor=False)

    if previous:
        return checked(previous, "already_placed")
    obj = assets.LIB.load_asset(mesh)
    require(isinstance(obj, ue.StaticMesh) and assets.package(obj) == mesh, "Mesh missing or redirected")
    selection = actors.get_selected_level_actors()
    placed = None
    with ue.ScopedEditorTransaction("Place SimReady "+key) as transaction:
        try:
            placed = actors.spawn_actor_from_object(obj, ue.Vector(*at), ue.Rotator(yaw=yaw))
            require(placed, "Spawn failed")
            placed.modify()
            placed.set_actor_scale3d(ue.Vector(scale, scale, scale))
            placed.set_actor_label("SR_"+key)
            placed.set_editor_property("tags", [ue.Name("SimReadyID_"+key)])
            result = checked(placed, "placed")
            require(find_actor(actors, key) == placed, "Actor not found after placement")
        except Exception:
            if placed:
                require(actors.destroy_actor(placed), "Failed to recover new actor. Inspect the level.")
            transaction.cancel()
            raise
        finally:
            if actors.get_selected_level_actors() != selection:
                actors.set_selected_level_actors(selection)
    return result


def register(project, state, pin):
    paths = state["versions"][pin]["resources"]
    files = [ui.package_file(project, p).as_posix() for p in paths]
    records = {p: state["resources"][p] for p in paths}
    checked = assets.audit(records, files=files)["checked"]
    return {"pid": os.getpid(), "checked": len(checked), "meshes": state["versions"][pin]["meshes"]}


def attach():
    project = absolute(ue.Paths.project_dir())
    descriptor = absolute(ue.Paths.get_project_file_path())
    require(ue.SystemLibrary.get_engine_version().startswith("5.9.") and ui.project_dir(descriptor) == project,
            "Expected the intended UE 5.9 project with USD enabled")
    require(os.name == "nt" and not str(project).startswith("\\\\"), "Use a local Windows project")
    name = "_simready_live_stop"
    if hasattr(ue, name):
        getattr(ue, name)()
    session = uuid.uuid4().hex
    base = ui.local(project, live.MAIL)
    folder = base/session
    folder.mkdir(parents=True, exist_ok=False)
    active = base/"active.json"
    info = dict(project=str(descriptor), session=session, version=live.VERSION, pid=os.getpid(),
                editor_cmd=str(absolute(ue.Paths.engine_dir())/"Binaries/Win64/UnrealEditor-Cmd.exe"))
    last = 0.0
    running = False

    def clear_marker():
        if active.is_file() and json.loads(active.read_bytes()).get("session") == session:
            active.unlink()

    def stop():
        ue.unregister_slate_post_tick_callback(handle)
        ue.unregister_python_shutdown_callback(shutdown)
        if getattr(ue, name, None) == stop:
            delattr(ue, name)
        clear_marker()
        try:
            folder.rmdir()
        except OSError:
            pass  # An in-flight request still owns its job directory.
        ue.log("SimReady Advisor disconnected")

    def dispatch(body, job):
        action = body["action"]
        if action == "disconnect":
            return {"status": "disconnected"}
        current = context(project)
        if action == "status":
            return dict(info, **current)
        require(body["pid"] == os.getpid() and absolute(ue.Paths.project_dir()) == project,
                "Wrong editor process")
        live.validate_context(current, body["level"])
        actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
        if action == "inspect":
            return inspect_actor(find_actor(actors, body["key"]), body["key"])
        pin = body["pin"]
        live.split_pin(pin)
        if action == "commit":
            state = live.commit_staged(project, job, pin, body["delta"],
                                       lambda path: not assets.LIB.does_asset_exist(path))
            try:
                return register(project, state, pin)
            except Exception as exc:
                raise RuntimeError(f"Committed, but live registration failed: {exc}. Recheck before placing.") from exc
        state = ui.read_state(project)
        require(pin in state["versions"], "Pin not installed")
        if action == "register":
            return register(project, state, pin)
        if action == "select":
            return ui.select_version(project, state, pin)
        require(action == "place", "Unknown command")
        return place(actors, state, body)

    def tick(_):
        nonlocal running, last
        if running or time.monotonic()-last < .15:
            return
        last = time.monotonic()
        running = True
        try:
            if not folder.is_dir() or folder.is_symlink() or folder.is_junction():
                stop()
                return
            for request in folder.glob("*.request"):
                req = request.stem
                if not re.fullmatch(live.GUID, req):
                    continue
                job = ui.local(project, f"{live.MAIL}/{session}/{req}")
                claimed = job/"claimed.json"
                if not job.is_dir() or not request.is_file() or request.is_symlink() or claimed.exists():
                    continue
                try:
                    request.rename(claimed)
                except FileNotFoundError:
                    continue
                response = {"session": session, "request": req, "ok": False}
                disconnect = False
                try:
                    require(claimed.stat().st_size <= 4*ui.MIB, "Oversized request")
                    body = json.loads(claimed.read_bytes())
                    require(body["request"] == req and body["session"] == session
                            and 0 <= body["expires"]-time.time() <= 61, "Stale or invalid request")
                    require(live.descriptor(project)["session"] == session, "Session superseded")
                    response.update(ok=True, result=dispatch(body, job))
                    disconnect = body["action"] == "disconnect"
                except Exception as exc:
                    response["error"] = str(exc)[:1024]
                if disconnect:
                    stop()
                live.atomic(job/"reply.json", live.encode(response))
                break
        except Exception as exc:
            ue.log_error(f"SimReady mailbox stopped: {exc}")
            stop()
        finally:
            running = False

    handle = ue.register_slate_post_tick_callback(tick)
    shutdown = ue.register_python_shutdown_callback(clear_marker)
    setattr(ue, name, stop)
    live.atomic(active, live.encode(info))
    ue.log(f"SimReady Advisor {live.VERSION} connected to {descriptor.name}")


attach()
