"""Launch a fresh content-only UE 5.9 commandlet project for a verified asset."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from simready import Network, Problem, cache_dir, fetch, MIB, require


def check_editor(editor):
    exe = editor.resolve()
    require(exe.is_file() and exe.name == "UnrealEditor-Cmd.exe", "Select UnrealEditor-Cmd.exe")
    version = json.loads((exe.parents[2] / "Build/Build.version").read_bytes())
    require((version["MajorVersion"], version["MinorVersion"]) == (5, 9), "Requires UE 5.9")
    return exe


def create_project(lab):
    (lab / "Content").mkdir()
    project = lab / "SimReadyLab.uproject"
    project.write_text(json.dumps({"FileVersion": 3, "EngineAssociation": "5.9",
        "Plugins": [{"Name": name, "Enabled": True} for name in
                    ("PythonScriptPlugin", "EditorScriptingUtilities", "USDImporter")]}))
    return project


def run_editor(exe, project, worker):
    lab = project.parent
    script = Path(__file__).with_name(worker).resolve()
    code = subprocess.call([str(exe), str(project), "-run=pythonscript", f"-script={script.as_posix()}",
                            "-unattended", "-nop4", "-nosplash", "-nosound", "-nullrhi",
                            "-NoAnalytics", "-NoAutoSave", "-NoLiveCoding", "-NoCrashDialog",
                            "-NoPythonPipInstall", "-NoLoadStartupPackages", "-ddc=NoShared",
                            "-NoShaderCompile", "-NoAssetRegistryCache",
                            "-NoRemoteControl", "-corelimit=4"],
                           cwd=lab, creationflags=(subprocess.CREATE_NO_WINDOW |
                               subprocess.BELOW_NORMAL_PRIORITY_CLASS) if os.name == "nt" else 0,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    report = lab / "result.json"
    require(code == 0 and report.exists(), f"UE exit {code}. Inspect {lab / 'Saved/Logs'}")
    return json.loads(report.read_bytes())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pin")
    p.add_argument("--cache")
    p.add_argument("--editor", type=Path, required=True)
    args = p.parse_args()
    exe = check_editor(args.editor)
    cache = cache_dir(args.cache)
    asset = fetch(Network(True), cache, args.pin, True, 256*MIB)
    require(len(asset["roots"]) == 1, "Lab supports one USD root")
    lab = Path(tempfile.mkdtemp(prefix="SimReadyLab_", dir=cache))
    project = create_project(lab)
    (lab / "input.json").write_text(json.dumps(asset))
    print(lab, flush=True)
    data = run_editor(exe, project, "ue_probe.py")
    print(json.dumps(data, indent=2))
    require(data["meshes"] and list((lab / "Content/SimReady").rglob("*.uasset")), "No saved mesh import")


if __name__ == "__main__":
    try:
        main()
    except Problem as exc:
        raise SystemExit(str(exc))
