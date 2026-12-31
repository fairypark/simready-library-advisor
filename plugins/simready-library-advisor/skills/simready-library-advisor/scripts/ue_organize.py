"""UE 5.9 commandlet worker and reusable asset reference checks."""
import hashlib
import json
from pathlib import Path
import re
import sys

import unreal as ue

LIB = ue.EditorAssetLibrary
ROOT = "/Game/SimReady"
INBOX = "/Game/SRA_Incoming"
MEL = ue.MaterialEditingLibrary


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def signature(data):
    value = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(value.encode()).hexdigest()


def package(obj):
    return obj.get_path_name().split(".")[0]


def prop(obj, name):
    return obj.get_editor_property(name)


def texture_key(obj, allowed):
    filenames = list(prop(obj, "asset_import_data").extract_filenames())
    if len(filenames) != 1:
        return None
    src = Path(filenames[0]).resolve()
    if src not in allowed or src.suffix.lower() not in {".png", ".jpg", ".jpeg", ".tga", ".bmp"}:
        return None
    settings = ("srgb", "compression_settings", "lod_group", "mip_gen_settings", "address_x",
                "address_y", "filter", "flip_green_channel", "never_stream", "virtual_texture_streaming",
                "power_of_two_mode", "compression_no_alpha", "max_texture_size", "lod_bias")
    with src.open("rb") as f:
        content = hashlib.file_digest(f, "sha256").hexdigest()
    return signature(["Texture2D-v1", content, {k: str(prop(obj, k)) for k in settings}])


def material_key(obj):
    parent = prop(obj, "parent")
    if not parent or not package(parent).startswith("/USDCore/Materials/UsdPreviewSurface"):
        return None
    params = {}
    for kind in ("scalar", "vector", "texture"):
        entries = {}
        for entry in prop(obj, kind + "_parameter_values"):
            key = prop(entry, "parameter_info").export_text()
            check(key not in entries, "Ambiguous material parameters")
            value = prop(entry, "parameter_value")
            if kind == "texture" and value:
                if not package(value).startswith(ROOT + "/Shared/Textures/"):
                    return None
                value = package(value)
            elif kind == "vector":
                value = [value.r, value.g, value.b, value.a]
            entries[key] = value
        params[kind] = entries
    switches = {str(k): MEL.get_material_instance_static_switch_parameter_value(obj, k)
                for k in MEL.get_static_switch_parameter_names(parent)}
    overrides = prop(obj, "base_property_overrides").export_text()
    return signature(["PreviewSurface-v1", parent.get_path_name(), params, switches, overrides])


def bindings(obj):
    if isinstance(obj, ue.StaticMesh):
        return [package(x.material_interface) if x.material_interface else None
                for x in prop(obj, "static_materials")]
    if isinstance(obj, ue.MaterialInstanceConstant):
        return {prop(v, "parameter_info").export_text(): package(v.parameter_value) if v.parameter_value else None
                for v in prop(obj, "texture_parameter_values")}
    return {}


def organize(work, job):
    from ue_probe import import_static
    source, allowed = import_static(job["input"], INBOX, work)
    objects = [LIB.load_asset(p) for p in LIB.list_assets(INBOX, recursive=True)]
    check(objects and all(isinstance(o, (ue.Texture2D, ue.MaterialInstanceConstant, ue.StaticMesh))
                          for o in objects), "Only static meshes, material instances and 2D textures are supported")
    records, replacements, meshes = {}, {}, []
    target = job["target"]

    def store(obj, kind, prefix, key=None):
        if key:
            dest = f"{ROOT}/Shared/{kind}/{prefix}_{key[:20]}"
        else:
            name = re.sub(r"[^a-zA-Z0-9_]", "_", obj.get_name())[:42]
            dest = f"{target}/{kind}/{name}_{signature(package(obj))[:8]}"
        if dest in records:
            check(key and records[dest]["signature"] == key, "Unexpected collision")
            copy = LIB.load_asset(dest)
        else:
            check(not LIB.does_asset_exist(dest), "Unexpected existing asset in staging")
            copy = LIB.duplicate_asset(package(obj), dest)
            check(copy and package(copy) == dest, "Cannot duplicate " + dest)
            check(LIB.save_loaded_asset(copy, only_if_is_dirty=False), "Cannot save " + dest)
            check(bindings(copy) == bindings(obj), "Changed bindings in " + dest)
            records[dest] = {"class": copy.get_class().get_name(), "signature": key,
                             "bindings": bindings(copy)}
        replacements[package(obj)] = copy

    for obj in objects:
        if isinstance(obj, ue.Texture2D):
            role = ("Normal" if prop(obj, "compression_settings") == ue.TextureCompressionSettings.TC_NORMALMAP
                    else "Color" if prop(obj, "srgb") else "Linear")
            store(obj, "Textures", "T_" + role, texture_key(obj, allowed))
    for obj in objects:
        if isinstance(obj, ue.MaterialInstanceConstant):
            values = list(prop(obj, "texture_parameter_values"))
            for entry in values:
                texture = entry.parameter_value
                if texture and package(texture).startswith(INBOX + "/"):
                    entry.set_editor_property("parameter_value", replacements[package(texture)])
            obj.set_editor_property("texture_parameter_values", values)
            parent = prop(obj, "parent")
            role = "PreviewTwoSided" if parent and "TwoSided" in parent.get_name() else "Preview"
            store(obj, "Materials", "MI_" + role, material_key(obj))
    for obj in objects:
        if isinstance(obj, ue.StaticMesh):
            for i, slot in enumerate(prop(obj, "static_materials")):
                mat = slot.material_interface
                if mat and package(mat).startswith(INBOX + "/"):
                    obj.set_material(i, replacements[package(mat)])
            store(obj, "StaticMeshes", "SM")
            meshes.append(package(replacements[package(obj)]))
    check(meshes, "No static meshes produced")
    return {"resources": records, "meshes": sorted(meshes), "source": source}


def audit(resources, *, files=None):
    registry = ue.AssetRegistryHelpers.get_asset_registry()
    if files is None:
        registry.scan_paths_synchronous([ROOT], force_rescan=True)
    else:
        registry.scan_files_synchronous(files, force_rescan=True)
    options = ue.AssetRegistryDependencyOptions(include_soft_package_references=True,
                                                include_hard_package_references=True)
    checked = {}
    for path, expected in resources.items():
        obj = LIB.load_asset(path)
        check(obj and package(obj) == path and obj.get_class().get_name() == expected["class"],
              "Missing or redirected package " + path)
        actual = bindings(obj)
        check(actual == expected["bindings"], "Reload changed bindings for " + path)
        if isinstance(obj, ue.MaterialInstanceConstant) and expected["signature"]:
            check(material_key(obj) == expected["signature"], "Material changed on reload " + path)
        dependencies = sorted(str(d) for d in registry.get_dependencies(ue.Name(path), options) or []
                              if str(d).startswith("/Game/"))
        for dep in dependencies:
            check(dep in resources, "Unmanaged dependency " + dep)
        for ref in actual.values() if isinstance(actual, dict) else actual:
            if ref and ref.startswith("/Game/"):
                check(ref in resources and ref in dependencies, "Unresolved reference " + ref)
        checked[path] = {"dependencies": dependencies, "bindings": actual}
    return {"checked": checked}


def main():
    work = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())).resolve()
    job = json.loads((work/"job.json").read_bytes())
    test_read = work.name.startswith("ManagedTest_") and job["operation"] == "audit"
    check((test_read or work.name.startswith("SRA_")) and not (work/"result.json").exists(),
          "Requires scratch project")
    if job["operation"] == "audit":
        result = audit(job["resources"])
    else:
        check(not (work/"Content/SimReady").exists(), "Requires empty scratch project")
        result = organize(work, job)
    (work/"result.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()
