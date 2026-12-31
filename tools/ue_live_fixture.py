"""Only for validate_ue_live.py. Fixed test actions inside a new disposable editor."""
import json
import os
from pathlib import Path
import sys
import time
import traceback

import unreal as ue


def root_path():
    return Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())).resolve()


def start():
    root = root_path()
    if (not root.name.startswith("LiveTest_") or str(root) != os.environ.get("SRA_LAB_ROOT")
            or not (root / "SimReadyLab.uproject").exists()):
        raise RuntimeError("Expected an isolated SimReady live test")
    trigger = root/"fixture.in"
    answer = root/"fixture.json"
    level = "/Game/Maps/LiveTest"
    timer = time.monotonic()
    calls = []

    def tick(_dt):
        nonlocal timer
        if time.monotonic() < timer or not trigger.is_file() or answer.exists():
            return
        timer = time.monotonic() + 0.2
        action = trigger.read_text().strip()
        trigger.unlink()
        try:
            assert root_path() == root
            levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
            editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
            actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
            world = None if levels.is_in_play_in_editor() else editor.get_editor_world()
            data = {"pid": os.getpid(), "editor": ue.SystemLibrary.get_engine_version(),
                    "action": action, "python": sys.version.split()[0]}
            if action == "init":
                assert not (root/"Content/Maps/LiveTest.umap").exists()
                assert levels.new_level(level)
                world = editor.get_editor_world()
                marker = actors.spawn_actor_from_class(ue.TargetPoint, ue.Vector(-100, 0, 50))
                marker.set_actor_label("KeepMe")
                actors.set_selected_level_actors([marker])
                assert levels.save_current_level()
                data["methods"] = [n for n in dir(world) if "partition" in n or "level" in n]
            elif action == "connect":
                ue.SystemLibrary.execute_console_command(world, os.environ["SRA_LAB_CONNECT"])
            elif action == "dirty":
                marker = next(a for a in actors.get_all_level_actors() if a.get_actor_label() == "KeepMe")
                marker.set_actor_label("KeepMeUnsaved")
                actors.set_selected_level_actors([marker])
            elif action == "save":
                assert world.get_path_name().split(".")[0] == level and levels.save_current_level()
            elif action == "other":
                assert levels.new_level("/Game/Maps/Other")
            elif action == "reload":
                assert levels.load_level(level)
            elif action == "undo":
                ue.SystemLibrary.execute_console_command(world, "TRANSACTION UNDO")
            elif action == "play":
                levels.editor_play_simulate()
            elif action == "end":
                levels.editor_request_end_play()
            elif action == "inspect":
                data["actors"] = [{"label": a.get_actor_label(), "tags": list(map(str, a.tags)),
                                   "path": a.get_path_name()} for a in actors.get_all_level_actors()
                                  if a.get_actor_label().startswith("KeepMe") or a.tags]
                data["selection"] = [a.get_actor_label() for a in actors.get_selected_level_actors()]
                data["dirty"] = [x.get_name() for x in ue.EditorLoadingAndSavingUtils.get_dirty_map_packages()]
            elif action == "capture":
                import runpy
                helper = runpy.run_path(str(root/"Content/Python/ue_live_capture.py"))
                data.update(helper["capture"](world, actors, root))
            elif action == "quit":
                ue.unregister_slate_post_tick_callback(calls[0])
                ue.SystemLibrary.quit_editor()
            elif action != "ping":
                raise RuntimeError("Invalid test action")
            if action != "quit":
                data["pie"] = levels.is_in_play_in_editor()
                if not data["pie"]:
                    data["world"] = editor.get_editor_world().get_path_name()
                    data["level"] = levels.get_current_level().get_path_name()
        except Exception:
            data = {"error": traceback.format_exc()}
        tmp = root/"fixture.tmp"
        tmp.write_text(json.dumps(data))
        tmp.replace(answer)

    calls.append(ue.register_slate_post_tick_callback(tick))


start()
