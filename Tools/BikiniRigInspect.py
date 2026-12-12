"""Verify the bikini rig in Blender 5.2 after running BikiniRig.py.

blender -b --factory-startup --python-exit-code 1 -P Tools/BikiniRigInspect.py
Add -- --preview for a pose contact sheet.
"""
import json
import sys
from math import radians
from pathlib import Path

import bpy
import numpy as np
from io_scene_fbx import parse_fbx
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from BikiniRig import BAKE, OUT, REFERENCE, SLOTS, read, smooth_frames


ACTIONS = {"Rest": (0, 0, 0), "Shift": (1, 0, 0), "Step": (0, 1, 0), "Squat": (0, 0, 1)}


def weights(ob, names):
    result = np.zeros((len(ob.data.vertices), len(names)), np.float32)
    table = [names.index(g.name) for g in ob.vertex_groups]
    for vertex in ob.data.vertices:
        for g in vertex.groups:
            result[vertex.index, table[g.group]] = g.weight
    return result


def motion(rig, shift, step, squat, pulse=0.):
    """CoastPose.cpp in Blender component space, reflecting Unreal's Y axis."""
    def rotation(pitch, yaw=0., roll=0.):
        return (Quaternion((0, 0, 1), radians(-yaw)) @ Quaternion((0, 1, 0), radians(-pitch))
                @ Quaternion((1, 0, 0), radians(roll)))

    offset = Vector((-1.8*shift-1.6*step-7.5*squat, -4.4*shift-3.2*step-.45*pulse,
                     -1.6*shift-.68*step-6.1*squat+1.3*pulse))
    head = {b.name: b.head_local.copy() for b in rig.data.bones}
    frame = {"pelvis": rotation(-2*shift-6*squat, 3*step, -4*shift-1.5*step),
             "spine": rotation(-13*squat-3*step, -4*step, 3*shift), "head": rotation(-3*squat)}
    hips = head["pelvis"]+offset
    current = {"pelvis": hips}
    for suffix, sign in [("_l", 1.), ("_r", -1.)]:
        frame["upperarm"+suffix] = rotation(30*squat-10*sign*step)
        h, k, a = "thigh"+suffix, "calf"+suffix, "foot"+suffix
        thigh, shin = head[k]-head[h], head[a]-head[k]
        hip = hips+frame["pelvis"] @ (head[h]-head["pelvis"])
        target = head[a]+(Vector((10, 1.5, 5.7))*step if suffix == "_l" else Vector())
        line = target-hip
        axis = line.normalized()
        dist = min(thigh.length+shin.length-.00001, line.length)
        along = (thigh.length_squared-shin.length_squared+dist*dist)/(2.*dist)
        across = max(0., thigh.length_squared-along*along)**.5
        pole = thigh-thigh.project(thigh+shin)
        bend = (pole-pole.project(axis)).normalized()
        knee = hip+axis*along+bend*across
        foot = hip+axis*dist
        current.update({h: hip, k: knee, a: foot})
        frame[h] = thigh.rotation_difference(knee-hip)
        frame[k] = shin.rotation_difference(foot-knee)
        frame[a] = rotation(-7*step if suffix == "_l" else 0.)

    deltas = {}
    for bone in rig.data.bones:
        name = bone.name
        if bone.parent:
            parent = bone.parent.name
            frame.setdefault(name, frame[parent])
            current.setdefault(name, current[parent]+frame[parent] @ (head[name]-head[parent]))
        else:
            frame[name] = Quaternion()
            current[name] = head[name]
        deltas[name] = (Matrix.Translation(current[name]) @ frame[name].to_matrix().to_4x4()
                        @ Matrix.Translation(-head[name]))
    return deltas


def hood_clearance(p):
    """Conservative interior of the existing hood, before relief and pile (Rabbit.py)."""
    x, y, z = p.T
    h = (z-159.6)/15.15
    r = np.maximum(0., 1.-abs(h)**2.38)**.446
    width = (18.15+.89*np.exp(-((z-154.)/4.9)**2)-.94*h)*r
    depth = 16.33*r
    return depth*np.sqrt(np.maximum(0., 1.-(y/np.maximum(width, 1.e-5))**2))-abs(x+.52)


def rabbit_shell():
    """Also test the real cloth mesh if the optional local Rabbit FBX exists."""
    path = REFERENCE / "Rabbit.fbx"
    if not path.is_file():
        return None
    raw, _ = parse_fbx.parse(str(path))
    mesh = element(element(raw, b"Objects"), b"Geometry")
    points = np.array(element(mesh, b"Vertices").props[0]).reshape(-1, 3)
    faces = np.array(element(mesh, b"PolygonVertexIndex").props[0]).reshape(-1, 3)
    faces[:, 2] ^= -1
    # Rabbit.head starts with the 76 x 136 base rings and two end poles.
    cloth = faces[faces.max(1) < 76*136+2]
    return BVHTree.FromPolygons(points, cloth, all_triangles=True)


def check_poses(rig, points, faces, material, skinning):
    skin = faces[material == 0]
    suit = faces[material == 1]
    shoulder = skin[(points[skin, 2].mean(1) > 109.) & (points[skin, 2].mean(1) < 143.)]
    homogeneous = np.column_stack((points, np.ones(len(points))))
    head = (points[:, 2] >= 148.) | ((points[:, 2] > 147.) & (points[:, 0] > 5.))
    hood = rabbit_shell()
    facial = faces[head[faces].any(1)]
    poses, report = {}, {}
    tests = dict(ACTIONS)
    tests.update({name+"Pulse": (*params, -1.) for name, params in ACTIONS.items()})
    tests.update({name+"Half": tuple(.5*v for v in params) for name, params in ACTIONS.items() if name != "Rest"})
    for name, action in tests.items():
        delta = motion(rig, *action)
        transforms = np.array([np.array(a)[:3, :4] for a in delta.values()])
        blended = np.einsum("vb,bij->vij", skinning, transforms)
        q = np.einsum("vij,vj->vi", blended, homogeneous)
        if name in ACTIONS:
            poses[name] = q
        to_head = np.array(delta["head"].inverted())
        local = q @ to_head[:3, :3].T + to_head[:3, 3]
        clearance = float(hood_clearance(local[head]).min())
        body = BVHTree.FromPolygons(q, skin, all_triangles=True)
        swim = BVHTree.FromPolygons(q, suit, all_triangles=True)
        arm = BVHTree.FromPolygons(q, shoulder, all_triangles=True)
        folds = sum(1 for i, j in arm.overlap(arm)
                    if i < j and not set(shoulder[i]).intersection(shoulder[j]))
        hits = len(body.overlap(swim))
        report[name] = dict(skin_swim_intersections=hits, shoulder_intersections=folds,
                            hood_depth_clearance_cm=round(clearance, 4))
        assert not hits and not folds and clearance > .25, (name, report[name])
        if hood:
            face = BVHTree.FromPolygons(local, facial, all_triangles=True)
            assert not hood.overlap(face)
            nearest = min(hood.find_nearest(q)[3] for q in local[head])
            report[name]["hood_vertex_clearance_cm"] = round(nearest, 4)
    return poses, report


def element(node, name):
    return next(e for e in node.elems if e.id == name)


def bind_pose(raw):
    objects = element(raw, b"Objects")
    names = {e.props[0]: e.props[1].split(b"\x00")[0].decode()
             for e in objects.elems if e.id == b"Model"}
    return {names[element(e, b"Node").props[0]]: np.array(element(e, b"Matrix").props[0])
            for e in element(objects, b"Pose").elems if e.id == b"PoseNode"}


def exchange(name, keep, points, faces, material, frames, skinning, bones, original):
    """Check exact serialized arrays, then import through the standard Blender FBX loader."""
    path = str(OUT / (name+".fbx"))
    raw, version = parse_fbx.parse(path)
    meta = {p.props[0].decode(): p.props[4] for p in
            element(element(raw, b"GlobalSettings"), b"Properties70").elems}
    assert (meta["UnitScaleFactor"], meta["UpAxis"], meta["FrontAxis"]) == (1., 2, 0)
    matrices = bind_pose(raw)
    assert all(np.array_equal(matrices[k], original[k]) for k in bones)
    ids, ix = np.unique(faces[keep], return_inverse=True)
    geometry = element(element(raw, b"Objects"), b"Geometry")
    indices = np.array(element(geometry, b"PolygonVertexIndex").props[0]).reshape(-1, 3)
    indices[:, 2] ^= -1
    assert np.array_equal(indices, ix.reshape(-1, 3))
    normal, uv, tangent, bitangent = frames
    layer = element(geometry, b"LayerElementNormal")
    assert element(layer, b"MappingInformationType").props[0] == b"ByVertice"
    table = np.array(element(layer, b"Normals").props[0]).reshape(-1, 3)
    n = table[np.array(element(layer, b"NormalsIndex").props[0])]
    assert np.array_equal(n, normal[ids])
    for prop, expected in ((b"Tangent", tangent), (b"Binormal", bitangent)):
        layers = [e for e in geometry.elems if e.id == b"LayerElement"+prop]
        assert len(layers) == 2
        for i, item in enumerate(layers):
            vectors = np.array(element(item, prop+b"s").props[0]).reshape(-1, 3, 3)
            assert np.allclose(vectors, expected[i, keep], atol=1.e-6)
            assert np.allclose(np.linalg.norm(vectors, axis=-1), 1., atol=.0001)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = .01
    bpy.ops.import_scene.fbx(filepath=path, use_manual_orientation=True,
                             axis_forward="Y", axis_up="Z", use_anim=False)
    ob, = [o for o in bpy.data.objects if o.type == "MESH"]
    rig, = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    mesh = ob.data
    assert rig.name == "Armature" and ob.parent == rig and rig.data.bones.keys() == bones
    slots = [m.name for m in mesh.materials]
    assert slots == [SLOTS[i] for i in np.unique(material[keep])]
    assert np.array_equal(read(mesh.polygons, "material_index", 1, np.int32).ravel(), material[keep])
    assert np.array_equal(read(mesh.vertices, "co", 3), points[ids])
    assert np.array_equal(weights(ob, bones), skinning[ids])
    assert len(mesh.uv_layers) == 2
    for i, layer in enumerate(mesh.uv_layers):
        exported = read(layer.uv, "vector", 2).reshape(-1, 3, 2)
        assert np.array_equal(exported, uv[i, keep])
        d = exported[:, 1:].astype(float)-exported[:, :1]
        assert np.all(abs(d[:, 0, 0]*d[:, 1, 1]-d[:, 0, 1]*d[:, 1, 0]) > 1.e-10)
    record = dict(file=name+".fbx", version=version, vertices=len(ids), triangles=int(keep.sum()),
                  bones=len(bones), bind_pose_exact=True, materials=slots,
                  original_corner_normals_exact=True, uv_maps=mesh.uv_layers.keys(),
                  bounds_cm=[points[ids].min(0).tolist(), points[ids].max(0).tolist()])
    return ob, ids, record


def check_join(ob, ids, seam, motions, poses, borders):
    """Drive each imported armature and compare all evaluated boundary vertices."""
    rig = ob.parent
    pelvis = rig.data.bones["pelvis"].head_local
    for name, transforms in motions.items():
        delta = transforms.copy()
        # Blender's FBX loader infers a connected pelvis. Carry the translation
        # on its unweighted root so the pelvis can still move as it does in UE.
        if rig.data.bones["pelvis"].use_connect:
            delta["root"] = Matrix.Translation(delta["pelvis"] @ pelvis - pelvis)
        for bone in rig.pose.bones:
            rest = bone.bone.matrix_local
            local = delta[bone.name]
            if bone.parent:
                local = delta[bone.parent.name].inverted() @ local
            bone.matrix_basis = rest.inverted() @ local @ rest
        bpy.context.view_layer.update()
        result = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        points = read(result.data.vertices, "co", 3)
        assert np.max(np.linalg.norm(points-poses[name][ids], axis=1)) < .001
        ring = points[np.searchsorted(ids, seam)]
        assert np.array_equal(borders.setdefault(name, ring), ring)


def preview(mesh, poses):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 4
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 1
    scene.render.resolution_x, scene.render.resolution_y = 2016, 1224
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.color = (.20, .20, .20)
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"

    def link(name, data, location=None):
        item = bpy.data.objects.new(name, data)
        scene.collection.objects.link(item)
        if location:
            item.location = location
            item.rotation_euler = (-Vector(location)).to_track_quat('-Z', 'Y').to_euler()
        return item

    camera = link("Camera", bpy.data.cameras.new("Camera"), (750, 0, 0))
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = 630.
    camera.data.clip_end = 2000.
    camera.location.z = 181.
    scene.camera = camera
    for label, loc, power in [("Key", (1.3, -1.5, 2), 4.8), ("Fill", (1., .78, .05), .9),
                              ("Rim", (-1, .3, .87), 2.6)]:
        lamp = link(label, bpy.data.lights.new(label, 'SUN'), loc)
        lamp.data.energy = power
        lamp.data.angle = radians(32)
    for mat in mesh.materials:
        shader = mat.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = mat.diffuse_color
        shader.inputs["Roughness"].default_value = .52
        shader.inputs["Specular IOR Level"].default_value = .3
    bpy.data.objects["BikiniLow"].hide_render = True
    for i, (label, q) in enumerate(poses.items()):
        model = mesh.copy()
        model.vertices.foreach_set("co", q.astype(np.float32).ravel())
        model.update()
        for j, azimuth in enumerate([0, -37, -90, 180]):
            cur = link(label, model)
            offset = (0., -273+78*(j+4*(i%2)), 185*(1-i//2))
            cur.matrix_world = Matrix.Translation(offset) @ Matrix.Rotation(radians(azimuth), 4, 'Z')
    scene.render.filepath = str(OUT / "Poses.png")
    bpy.ops.render.render(write_still=True)


def main():
    bpy.ops.wm.open_mainfile(filepath=str(OUT / "BikiniRig.blend"), load_ui=False, use_scripts=False)
    ob = bpy.data.objects["BikiniLow"]
    mesh = ob.data
    assert not mesh.has_custom_normals
    maps = {im.name: im for im in bpy.data.images if im.packed_file}
    if maps:
        assert set(maps) == {"BaseColor.png", "Normal.png", "ORM.png"}
        for name, image in maps.items():
            assert image.packed_file.data == (BAKE / name).read_bytes()
            assert tuple(image.size) == (4096, 4096)
            assert image.colorspace_settings.name == ("sRGB" if name == "BaseColor.png" else "Non-Color")
    points = read(mesh.vertices, "co", 3)
    faces = read(mesh.loops, "vertex_index", 1, np.int32).reshape(-1, 3)
    material = read(mesh.polygons, "material_index", 1, np.int32).ravel()
    main_faces = read(mesh.attributes["Figure"].data, "value", 1, bool).ravel()
    frames = smooth_frames(mesh)
    with np.load(BAKE / "Atlas.npz") as atlas:
        assert np.array_equal(faces, atlas["faces"])
        assert np.array_equal(frames[1][0], atlas["uv"])
    bones = ob.parent.data.bones.keys()
    skinning = weights(ob, bones)
    assert np.isfinite(skinning).all() and 0. <= skinning.min() <= skinning.max() <= 1.
    error = float(abs(skinning.sum(1)-1.).max())
    influences = np.count_nonzero(skinning, axis=1)
    assert error < 1.e-6 and 1 <= influences.min() <= influences.max() <= 4
    seam = np.intersect1d(faces[main_faces], faces[~main_faces])
    assert (influences[seam] == 1).all()
    # Each border is a closed cycle in the skin, continuous modulo the
    # circumferential wetness period. No simulation mask reaches a cycle.
    body = faces[main_faces & (material == 0)]
    edges = np.stack([body, np.roll(body, -1, axis=1)], axis=-1).reshape(-1, 2)
    pairs, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    boundary, degree = np.unique(pairs[counts == 1], return_counts=True)
    assert np.array_equal(boundary, seam) and (degree == 2).all()
    z = points[seam, 2]
    assert (z < 43.).any() and (z > 112.).any() and ((z < 43.) | (z > 112.)).all()
    wet = frames[1][1]
    by_vertex = np.zeros((len(points), 2))
    by_vertex[faces] = wet
    mismatch = (by_vertex[body]-wet[main_faces & (material == 0)]).reshape(-1, 2)
    mismatch[:, 0] -= 2.*np.rint(mismatch[:, 0]/2.)
    assert abs(mismatch).max() < 1.e-5
    poses, results = check_poses(ob.parent, points, faces, material, skinning)
    motions = {name: motion(ob.parent, *action) for name, action in ACTIONS.items()}
    report = dict(vertices=len(points), triangles=len(faces), uv0_unchanged=True, packed=sorted(maps),
                  max_weight_sum_error=error, influence_counts=np.bincount(influences).tolist(),
                  shared_vertices=len(seam), lower_seam_cm=[z.min().item(), z[z < 43.].max().item()],
                  upper_seam_cm=[z[z > 112.].min().item(), z.max().item()], poses=results)
    if "--preview" in sys.argv:
        preview(mesh, poses)
    original = bind_pose(parse_fbx.parse(str(REFERENCE / "Figure.fbx"))[0])
    borders = {}
    for name, keep in (("Figure", main_faces), ("Guide", ~main_faces)):
        obj, ids, report[name] = exchange(name, keep, points, faces, material, frames, skinning, bones, original)
        check_join(obj, ids, seam, motions, poses, borders)
    report["exact_posed_joins"] = list(borders)
    print(json.dumps(report, indent=2), flush=True)
    (OUT / "Validation.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
