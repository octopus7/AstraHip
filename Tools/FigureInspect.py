"""Round-trip check on both finished FBXs. Run in Blender 5.2 background mode."""
import json
from pathlib import Path

import bpy
import numpy as np
from io_scene_fbx import parse_fbx


out = Path(__file__).resolve().parents[1]/"Art"/"Figure"
ref = json.loads((out/"Validation.json").read_text(encoding="utf-8"))
reference_pose = None
checks = {}
for name, mats in [("Figure",["Skin","Swim","Trim"]),("Guide",ref["guide_slots"])]:
    file = str(out/(name+".fbx"))
    raw, version = parse_fbx.parse(file)
    meta = {p.props[0].decode():p.props[4] for g in raw.elems if g.id==b"GlobalSettings"
            for c in g.elems if c.id==b"Properties70" for p in c.elems}
    assert (meta['UnitScaleFactor'],meta['UpAxis'],meta['FrontAxis'])==(1.,2,0)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = .01
    # Mirror the UE import without scene conversion. Read the raw axes as-is.
    bpy.ops.import_scene.fbx(filepath=file,use_manual_orientation=True,
                             axis_forward="Y",axis_up="Z",use_anim=False)
    ob, = [m for m in bpy.data.objects if m.type=="MESH"]
    arm, = [m for m in bpy.data.objects if m.type=="ARMATURE"]
    assert arm.name=="Armature" and ob.parent==arm
    assert [m.name for m in ob.data.materials]==mats
    pose = {b.name:np.array(arm.matrix_world@b.matrix_local) for b in arm.data.bones}
    assert set(pose)==set(ref['bone_heads_cm'])
    if reference_pose is None:
        reference_pose = pose
    delta = max(float(np.abs(m-reference_pose[k]).max()) for k,m in pose.items())
    head_error = max(float(np.linalg.norm(pose[k][:3,3]-v)) for k,v in ref['bone_heads_cm'].items())
    assert delta<1.e-5 and head_error<.001
    mesh = ob.data
    points = np.empty(3*len(mesh.vertices),dtype=np.float32)
    mesh.vertices.foreach_get('co',points)
    points = points.reshape(-1,3)
    assert np.isfinite(points).all()
    bounds = [points.min(axis=0).tolist(),points.max(axis=0).tolist()]
    if name=="Figure":
        assert np.allclose(bounds,ref["bounds_cm"],atol=1.e-4)
    assert len(mesh.uv_layers)==1
    uv = np.empty(2*len(mesh.loops),dtype=np.float32)
    mesh.uv_layers.active.data.foreach_get('uv',uv)
    assert np.isfinite(uv).all()
    triangles = uv.reshape(-1,3,2)
    e = triangles[:,1:,:]-triangles[:,:1,:]
    area = np.abs(e[:,0,0]*e[:,1,1]-e[:,0,1]*e[:,1,0])
    if name=="Figure":
        # Resolve all loops at a shared surface vertex onto the texture torus.
        # There must be no abrupt change in U at the hip/leg junction.
        loops = np.empty(len(mesh.loops),dtype=np.int32)
        mesh.loops.foreach_get('vertex_index',loops)
        ref_uv = np.empty((len(points),2))
        ref_uv[loops] = uv.reshape(-1,2)
        delta_uv = uv.reshape(-1,2)-ref_uv[loops]
        region = (np.abs(points[loops,1])>3.) & (np.abs(points[loops,2]-80.)<5.)
        seam_error = np.abs(delta_uv[region]-np.round(delta_uv[region])).max()
        assert seam_error<1.e-5, seam_error
    if (area<1.e-10).any():
        bad=area<1.e-10
        print('Collapsed UV triangles',name,int(bad.sum()),flush=True)
        bad_loops=np.empty(len(mesh.loops),dtype=np.int32)
        mesh.loops.foreach_get('vertex_index',bad_loops)
        print(points[bad_loops.reshape(-1,3)[bad]][:4],triangles[bad][:4],flush=True)
        raise ValueError('Collapsed UV triangles')
    rec = dict(file=name+".fbx",version=version,cm_per_unit=meta["UnitScaleFactor"],
               triangles=len(triangles),materials=mats,bones=len(pose),
               bone_head_max_error_cm=head_error,rest_transform_max_difference=delta,
               uv_zero_area_triangles=int((area<1.e-10).sum()),bounds_cm=bounds)
    if name=='Figure':
        rec['hip_uv_seam_error'] = float(seam_error)
    print(rec,flush=True)
    checks[name] = rec
(out/"RoundTrip.json").write_text(json.dumps(checks,indent=2)+"\n",encoding="utf-8")
