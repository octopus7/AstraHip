"""Blender-only UV, garment clearance and MikkTSpace stages for BikiniBake.py."""
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


OUT = Path(__file__).resolve().parents[1] / "Saved" / "Bikini" / "Bake"
SLOTS = ("Skin", "Swim", "Hair", "Eyes", "Mouth")
COLORS = ((.51, .24, .14), (.82, .81, .8), (.044, .013, .008), (.09, .037, .018), (.21, .037, .025))
bpy.ops.wm.read_factory_settings(use_empty=True)


def fit_swim(v, f, mat, zone):
    # Keep a copy of the original sampling positions for the high-poly
    # projection. Garment clearance must not offset that reference surface.
    y = v[f].mean(1)[:, 1]
    trunk = f[((zone == 1) | (zone == 2) | (zone == 3) | (zone == 4) |
               ((zone == 5) & (y > .91)) | ((zone == 6) & (y > .91))) & (y > .44)]
    swim = f[mat == 1]
    points = np.unique(swim)
    skin = BVHTree.FromPolygons(v, trunk, all_triangles=True)
    def collisions():
        layer = BVHTree.FromPolygons(v, swim, all_triangles=True)
        return np.unique([j for i, j in skin.overlap(layer)]).astype(int)
    def project(ids, clearance):
        result = [skin.find_nearest(q) for q in v[ids]]
        n = np.array([tuple(x[1]) for x in result])
        delta = v[ids]-np.array([tuple(x[0]) for x in result])
        signed = (delta*n).sum(1)
        valid = (np.linalg.norm(delta, axis=1) < .014)
        v[ids] += n*np.where(valid, np.maximum(0., clearance-signed), 0.)[:, None]

    original = v.copy()
    print("Intersecting swim faces before clearance:", len(collisions()), flush=True)
    project(points, .0014)
    for _ in range(12):
        hits = collisions()
        if not len(hits):
            break
        ids = np.unique(swim[hits])
        normals = np.array([tuple(skin.find_nearest(v[i])[1]) for i in ids])
        v[ids] += .00055*normals
    residual = collisions()
    print("Intersecting swim faces after clearance:", len(residual), "max shift",
          np.linalg.norm(v-original, axis=1).max(), flush=True)
    if len(residual):
        print(v[swim[residual[:6]]].mean(1))


def make_mesh(v, f, mat, seam):
    mesh = bpy.data.meshes.new("BikiniLow")
    mesh.from_pydata(v[:, [0, 2, 1]] * np.array([1., -1., 1.]), [], f.tolist())
    ob = bpy.data.objects.new("BikiniLow", mesh)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    for slot, color in zip(SLOTS, COLORS):
        m = bpy.data.materials.new(slot)
        m.diffuse_color = (*color, 1.)
        mesh.materials.append(m)
    mesh.polygons.foreach_set("material_index", mat.astype(np.int32))
    mesh.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
    mesh.edges.foreach_set("use_edge_sharp", np.zeros(len(mesh.edges), bool))
    cuts = {tuple(sorted(pair)) for pair in seam}
    for edge in mesh.edges:
        edge.use_seam = tuple(sorted(edge.vertices)) in cuts
    mesh.uv_layers.new(name="UVMap", do_init=False)
    mesh.update()
    assert not mesh.has_custom_normals
    return ob


def unwrap():
    data = np.load(OUT / "Geometry.npz")
    v, f, mat, zone, seams = (data[k] for k in ("vertices", "faces", "material", "zone", "seams"))
    fit_swim(v, f, mat, zone)
    ob = make_mesh(v, f, mat, seams)
    mesh = ob.data
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.mesh.select_mode(type="FACE")
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh.polygons.foreach_set("select", zone > 0)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.select_all(action="SELECT")
    # Blender may also attempt connected trim and finger shells in this
    # pass. Their provisional UVs are discarded before packing.
    bpy.ops.uv.unwrap(method="MINIMUM_STRETCH", fill_holes=True, no_flip=True, iterations=20, margin=.0005)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.empty(6*len(f), dtype=np.float32)
    mesh.uv_layers.active.uv.foreach_get("vector", uv)
    uv = uv.reshape(-1, 3, 2)
    uv[zone == 0] = 0.
    a, b, c = uv[zone > 0].transpose(1, 0, 2)
    assert (((b-a)[:, 0]*(c-a)[:, 1]-(b-a)[:, 1]*(c-a)[:, 0]) > 0).all()
    print("Anatomical triangles solved:", len(a), "reserved for xatlas:", int((zone == 0).sum()))
    np.savez(OUT / "Unwrap.npz", vertices=v, uv=uv)


def save_uv():
    data = np.load(OUT / "Atlas.npz")
    v, f, mat, seam, uv = (data[k] for k in ("vertices", "faces", "material", "seams", "uv"))
    ob = make_mesh(v, f, mat, seam)
    mesh = ob.data
    mesh.uv_layers.active.uv.foreach_set("vector", uv.astype(np.float32).ravel())
    mesh.update()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "LowUV.blend"))
    mesh.calc_tangents(uvmap="UVMap")
    n = np.empty((len(mesh.loops), 3), np.float32)
    t = np.empty_like(n)
    s = np.empty(len(n), np.float32)
    mesh.loops.foreach_get("normal", n.ravel())
    mesh.loops.foreach_get("tangent", t.ravel())
    mesh.loops.foreach_get("bitangent_sign", s)
    np.savez(OUT / "Frames.npz", normals=n[:, [0, 2, 1]] * (1, 1, -1),
             tangents=t[:, [0, 2, 1]] * (1, 1, -1), signs=s)


if __name__ == "__main__":
    {"unwrap": unwrap, "save": save_uv}[sys.argv[-1]]()
