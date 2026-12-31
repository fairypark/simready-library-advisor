"""Optional diagnostic render for the disposable editor only."""
import unreal as ue


def capture(world, actors, root):
    target = next(a for a in actors.get_all_level_actors() if a.actor_has_tag("SimReadyID_Box01"))
    target.prestream_textures(120., True)
    matte = ue.EditorAssetLibrary.load_asset("/Engine/BasicShapes/BasicShapeMaterial")
    center, extent = target.get_actor_bounds(False)
    helpers = []

    def spawn(asset, position, rotation):
        spawn_fn = actors.spawn_actor_from_class if isinstance(asset, type) else actors.spawn_actor_from_object
        a = spawn_fn(asset, position, rotation, True)
        assert a
        helpers.append(a)
        return a

    try:
        plane = ue.EditorAssetLibrary.load_asset("/Engine/BasicShapes/Cube")
        floor = spawn(plane, ue.Vector(center.x, center.y, center.z-extent.z-5), ue.Rotator())
        floor.set_actor_scale3d(ue.Vector(24, 24, .1))
        floor.static_mesh_component.set_material(0, matte)
        for pitch, yaw, intensity, color in [(-48, 146, 4., (1, .94, .88)),
                                             (-25, 55, 1.5, (.77, .88, 1)),
                                             (-25, -50, 1., (.84, .92, 1))]:
            light = spawn(ue.DirectionalLight, center+ue.Vector(0, 0, 240), ue.Rotator(pitch=pitch, yaw=yaw))
            comp = light.get_component_by_class(ue.DirectionalLightComponent)
            comp.set_mobility(ue.ComponentMobility.MOVABLE)
            comp.set_cast_shadows(yaw == 146)
            comp.set_intensity(intensity)
            comp.set_light_color(ue.LinearColor(*color, 1))
        eye = center+ue.Vector(-5, -240, 117)
        cam = spawn(ue.SceneCapture2D, eye, ue.MathLibrary.find_look_at_rotation(eye, center))
        lens = cam.get_component_by_class(ue.SceneCaptureComponent2D)
        rt = ue.RenderingLibrary.create_render_target2d(world, 1080, 720, ue.TextureRenderTargetFormat.RTF_RGBA8_SRGB)
        lens.set_editor_property("texture_target", rt)
        lens.set_editor_property("capture_source", ue.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
        lens.set_editor_property("fov_angle", 38)
        lens.set_editor_property("capture_every_frame", False)
        pp = lens.get_editor_property("post_process_settings")
        for name, value in [("auto_exposure_method", ue.AutoExposureMethod.AEM_MANUAL),
                            ("auto_exposure_bias", -1.15), ("vignette_intensity", .27)]:
            pp.set_editor_property("override_"+name, True)
            pp.set_editor_property(name, value)
        lens.set_editor_property("post_process_settings", pp)
        lens.capture_scene()
        ue.RenderingLibrary.export_render_target(world, rt, str(root), "placement.png")
        return {"render": "placement.png", "actor": target.get_path_name(), "camera": [eye.x, eye.y, eye.z],
                "mesh": target.static_mesh_component.static_mesh.get_path_name()}
    finally:
        for a in reversed(helpers):
            actors.destroy_actor(a)
