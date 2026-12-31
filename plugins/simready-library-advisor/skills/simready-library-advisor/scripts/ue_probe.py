"""Run only via ue_lab.py, inside Unreal's isolated Python commandlet."""
import json
from pathlib import Path
import unreal as ue
from pxr import Usd, UsdGeom, UsdPhysics, UsdUtils, UsdShade


def vector(v):
    if isinstance(v, ue.Vector):
        v = (v.x, v.y, v.z)
    return [round(float(v[i]), 5) for i in range(3)]


def inspect_source(path):
    layers, assets, unresolved = UsdUtils.ComputeAllDependencies(path)
    stage = Usd.Stage.Open(path)
    root = stage.GetDefaultPrim()
    t = Usd.TimeCode.Default()
    cache = UsdGeom.BBoxCache(t, ["default", "render"])
    bounds = cache.ComputeWorldBound(root).ComputeAlignedRange()
    cm = UsdGeom.GetStageMetersPerUnit(stage) * 100
    prims = list(Usd.PrimRange.Stage(stage, Usd.TraverseInstanceProxies()))
    return {"layers": len(layers), "assets": len(assets), "unresolved": list(unresolved),
            "up": UsdGeom.GetStageUpAxis(stage), "cm_per_unit": cm,
            "min_cm": vector(bounds.GetMin()*cm), "max_cm": vector(bounds.GetMax()*cm),
            "root_translation_cm": vector(UsdGeom.XformCache(t).GetLocalToWorldTransform(root).ExtractTranslation()*cm),
            "shaders": sorted({str(UsdShade.Shader(p).GetIdAttr().Get()) for p in prims if p.IsA(UsdShade.Shader)}),
            "meshes": sum(p.IsA(UsdGeom.Mesh) for p in prims),
            "rigid": sum(p.HasAPI(UsdPhysics.RigidBodyAPI) for p in prims),
            "authored_mass": [UsdPhysics.MassAPI(p).GetMassAttr().Get() for p in prims
                              if p.HasAPI(UsdPhysics.MassAPI)],
            "mass": sum(p.HasAPI(UsdPhysics.MassAPI) for p in prims),
            "collision": sum(p.HasAPI(UsdPhysics.CollisionAPI) for p in prims)}


def import_static(data, destination, lab):
    source = data["roots"][0]
    record = json.loads(Path(data["receipt"]).read_bytes())
    folder = Path(source).parents[len(Path(record["roots"][0]).parts)-1]
    allowed = {(folder / name).resolve() for name in record["dependencies"]}
    for layer in allowed:
        if layer.suffix.lower() in {".usd", ".usda", ".usdc"}:
            for refs in UsdUtils.ExtractExternalReferences(layer.as_posix()):
                for ref in refs:
                    if (":" in ref or ref.startswith(("/", chr(92))) or
                            (layer.parent / ref).resolve() not in allowed):
                        raise RuntimeError("External reference outside verified package")
    info = inspect_source(source)
    (lab/"source.json").write_text(json.dumps(info))
    if info["unresolved"]:
        raise RuntimeError("Unresolved USD dependencies")
    task = ue.AssetImportTask()
    options = ue.UsdStageImportOptions()
    settings = dict(import_actors=False, import_geometry=True, import_materials=True,
                    use_existing_asset_cache=False, render_context_to_import="")
    for key, value in settings.items():
        options.set_editor_property(key, value)
    for key, value in dict(filename=source, destination_path=destination, automated=True,
                           replace_existing=False, save=True, options=options,
                           factory=ue.UsdStageAssetImportFactory()).items():
        task.set_editor_property(key, value)
    ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return info, allowed


def probe():
    lab = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())).resolve()
    if not lab.name.startswith("SimReadyLab_") or (lab/"Content/SimReady").exists():
        raise RuntimeError("Requires a fresh lab")
    data = json.loads((lab/"input.json").read_bytes())
    source, _ = import_static(data, "/Game/SimReady", lab)
    report = {"source": source, "meshes": [], "assets": {}, "materials": []}
    lib = ue.EditorAssetLibrary
    lib.save_directory("/Game/SimReady", only_if_is_dirty=True, recursive=True)
    for path in lib.list_assets("/Game/SimReady", recursive=True):
        obj = lib.load_asset(path)
        report["assets"][obj.get_name()] = obj.get_class().get_name()
        if isinstance(obj, ue.StaticMesh):
            bounds = obj.get_bounds()
            body = obj.get_editor_property("body_setup")
            collision = {}
            if body:
                geom = body.get_editor_property("agg_geom")
                for kind in ("box_elems", "convex_elems", "sphere_elems", "sphyl_elems"):
                    collision[kind] = len(geom.get_editor_property(kind))
            report["meshes"].append({
                "mesh": obj.get_name(), "extent_cm": vector(bounds.box_extent),
                "center_cm": vector(bounds.origin), "vertices": obj.get_num_vertices(0),
                "materials": [m.material_interface.get_name() if m.material_interface else None
                              for m in obj.get_editor_property("static_materials")],
                "collision": collision,
                "collision_flag": str(body.get_editor_property("collision_trace_flag")) if body else None})
        if isinstance(obj, ue.MaterialInstanceConstant):
            report["materials"].append({"name": obj.get_name(),
                "parent": obj.get_editor_property("parent").get_path_name(),
                "textures": [v.parameter_value.get_name() for v in obj.get_editor_property("texture_parameter_values")
                             if v.parameter_value]})
    (lab/"result.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    probe()
