"""Blender 5.2 --background --factory-startup --python Tools/Rabbit.py -- --preview

Build the head on the existing centimetre rig. Only the Rabbit object and
Armature are exported. The studio render shows the actual triangulated pile.
"""
import sys
from math import pi
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from numpy import cos, sin, sqrt


ART = Path(__file__).resolve().parents[1] / "Art"
OUT = ART / "Figure"
SWATCHES = [
    ("Plush", (.88, .76, .60), .81),
    ("Blush", (.94, .35, .35), .77),
    ("Cocoa", (.046, .015, .011), .70),
    ("Glass", (.017, .008, .012), .16),
    ("Gleam", (1., .98, .93), .24),
    ("Berry", (.59, .072, .103), .49),
    ("Ribbon", (.008, .265, .253), .55),
]
PLUSH, BLUSH, COCOA, GLASS, GLEAM, BERRY, RIBBON = range(7)
X, Y, Z = np.eye(3)
rng = np.random.default_rng(250417)


def vec(*args):
    return np.stack(np.broadcast_arrays(*args), axis=-1)


def unit(p):
    return p / np.maximum(1.e-10, np.linalg.norm(p, axis=-1, keepdims=True))


def grid(n, m):
    return np.linspace(0., 1., n)[:, None], np.arange(m)[None, :] * (2*pi/m)


def gauss(t, width):
    return np.exp(-(t / width)**2)


def ramp(t):
    t = np.clip(t, 0., 1.)
    return t*t*(3.-2.*t)


def signed(t, exponent):
    return np.sign(t)*abs(t)**exponent


class Tailor:
    def __init__(self):
        self.points = []
        self.normals = []
        self.faces = [[] for _ in SWATCHES]
        self.charts = [[] for _ in SWATCHES]
        self.count = 0
        self.ears = []

    def store(self, p, f, uv, mat, normals=None):
        self.points.append(p)
        self.faces[mat].append(f+self.count)
        self.charts[mat].append(uv)
        self.normals.append(np.zeros_like(p) if normals is None else normals)
        self.count += len(p)

    def cloth(self, p, mat, turns=1, length=None, pile=0., comb=None):
        """Stitch adjacent rings and fan both caps. UV0 tiles every 16 cm."""
        n, m = p.shape[:2]
        if length is None:
            height = np.linalg.norm(np.diff(p, axis=0), axis=-1).mean(axis=1)
            length = np.r_[0., np.cumsum(height)][:, None]
        ids = np.arange(n*m).reshape(n, m)
        nxt = np.roll(ids, -1, axis=1)
        quads = vec(ids[:-1], nxt[:-1], nxt[1:], ids[1:]).reshape(-1, 4)
        f = np.vstack((quads[:, [0, 1, 2]], quads[:, [0, 2, 3]],
                       vec(nxt[0], ids[0], n*m), vec(ids[-1], nxt[-1], n*m+1)))
        rings = p
        p = np.vstack([p.reshape(-1, 3), p[[0, -1]].mean(axis=1)])
        uv = np.vstack([vec(np.arange(m)[None, :]/m, length/16.).reshape(-1, 2),
                        (0., length[0].mean()/16.-.004), (0., length[-1].mean()/16.+.004)])[f]
        u = uv[..., 0]
        u[-2*m:, 2] = u[-2*m:, 0]
        u -= np.rint(u-u[:, :1])
        u[-2*m:, 2] = u[-2*m:, :2].mean(axis=1)
        u *= turns
        self.store(p, f, uv, mat)
        if pile:
            # Groom from the underlying cloth so that fibres follow a folded
            # ear around its tip instead of always pointing down in world Z.
            g = np.gradient(rings, axis=0) if comb is None else comb
            g = np.vstack([unit(g).reshape(-1, 3), np.zeros((2, 3))])
            edges = p[f[:, 1:]]-p[f[:, :1]]
            cross = np.cross(edges[:, 0], edges[:, 1])
            normals = np.zeros_like(p)
            for col in f.T:
                np.add.at(normals, col, cross)
            area = .5*np.linalg.norm(cross, axis=1)
            idx = rng.choice(len(f), round(area.sum()*pile), p=area/area.sum())
            w = rng.dirichlet((1., 1., 1.), size=len(idx))
            interp = lambda arr: np.einsum('ij,ijk->ik', w, arr)
            self.nap(interp(p[f[idx]]), unit(interp(unit(normals)[f[idx]])),
                     interp(g[f[idx]]), interp(uv[idx]), mat)

    def nap(self, base, n, comb, uv, mat):
        """Tapered three-sided tufts. Comb direction, length and curl vary.

        Tilt the tuft normals towards the cloth normal. This softens the
        highlights while leaving a physical fuzzy silhouette in every view.
        """
        x, y, z = base.T
        size = rng.uniform(.72, 1.32, len(x))
        if mat == PLUSH:
            face = (x > 7.) & (z < 169.)
            groom = np.maximum(gauss(abs(y)-7.1, 3.5)*gauss(z-158.7, 3.3),
                               gauss(y, 4.2)*gauss(z-155., 2.8))
            groom = np.maximum(groom, gauss(abs(y)-10., 3.8)*gauss(z-155., 2.2))
            size *= 1.-.85*face*groom
            # The pink felt sits in a shallow recessed channel inside each ear.
            size *= 1.-.68*((z > 173.) & (n[:, 0] > .35))
        else:
            size *= .34
        size = size[:, None]
        c = comb - n*np.sum(comb*n, axis=1, keepdims=True)
        side = np.cross(n, c)
        flow = unit(c + side*(.23*sin(1.82*y+.53*z)+rng.normal(0., .46, len(x)))[:, None])
        tilt = rng.uniform(.15, .39, (len(x), 1))
        tip = base + size*(n*tilt + flow*rng.uniform(.19, .56, (len(x), 1)))
        # The three roots sink below the fabric. Their UVs wrap around the
        # strand in three strips, preserving tangent space along its length.
        along = unit(np.cross(n, flow))
        a = rng.uniform(0., 2*pi, (len(x), 1, 1)) + np.arange(3)[None, :, None]*(2*pi/3.)
        fan = along[:, None]*cos(a) - flow[:, None]*sin(a)
        roots = (base-.043*n)[:, None] + fan*(.043*sqrt(size))[:, None]
        verts = np.concatenate((roots, tip[:, None]), axis=1).reshape(-1, 3)
        normals = unit(np.concatenate((n[:, None]+.24*fan, (n+.11*flow)[:, None]), axis=1))
        tri = np.array([[0, 1, 3], [1, 2, 3], [2, 0, 3]]) + 4*np.arange(len(x))[:, None, None]
        self.fibre_distance = uv[:,1].copy()*16.
        uv -= np.floor(uv)
        chart = np.tile(uv[:, None, None], (1, 3, 3, 1))
        chart[..., 0] += (.004*(np.arange(3)[:, None]+[0., 1., .5]))
        chart[:, :, 2, 1] += .032*size
        self.store(verts, tri.reshape(-1, 3), chart.reshape(-1, 3, 2), mat, normals.reshape(-1, 3))

    def bead(self, center, radii, mat, n=12, m=20, basis=None):
        u, a = grid(n, m)
        b = (u-.5)*(pi-.13)
        p = vec(cos(b)*cos(a), cos(b)*sin(a), sin(b))*radii
        if basis is not None:
            p = p @ basis
        self.cloth(center+p, mat)

    def stitch(self, path, radius, mat=COCOA, sides=10):
        tangent = unit(np.gradient(path, axis=0))
        lateral = unit(np.cross(tangent, X))
        depth = np.cross(tangent, lateral)
        a = (2*pi/sides)*np.arange(sides)[None, :, None]
        r = np.broadcast_to(radius, (len(path),))
        section = lateral[:, None]*cos(a) + depth[:, None]*sin(a)
        self.cloth(path[:, None]+r[:, None, None]*section, mat)


def profile(z):
    h = (z-159.6)/15.15
    r = np.maximum(0., 1.-abs(h)**2.38)**.446
    width = (18.15+.89*gauss(z-154., 4.9)-.94*h)*r
    return width, 16.33*r


def relief(y, z):
    # Fill on each side of the muzzle and under the cheekbones, then recess
    # each eye where the button presses into the batting.
    d = abs(y)
    return (1.15*gauss(y, 5.4)*gauss(z-155.1, 3.9)
            + .65*gauss(d-2.12, 1.84)*gauss(z-154.93, 1.86)
            + .66*gauss(d-9.92, 3.66)*gauss(z-155., 2.54)
            - .52*gauss(d-7.1, 2.45)*gauss(z-158.9, 2.62))


def front(y, z):
    width, depth = profile(z)
    return -.52+depth*sqrt(1.-(y/width)**2)+relief(y, z)


def head(t):
    u, a = grid(75, 136)
    a += pi  # Keep the longitudinal seam on the back of the hood.
    b = (u-.5)*(pi-.04)
    z = 159.6+15.15*sin(b)
    width, depth = profile(z)
    y = width*sin(a)
    x = -.52+depth*cos(a)+ramp(cos(a)/.49)*relief(y, z)
    p = vec(x, y, z)
    comb = -unit(np.gradient(p, axis=0)) + vec(-.09, .46*sin(a), 0.)
    t.cloth(p, PLUSH, turns=7, pile=6.61, comb=comb)

    for s in (-1, 1):
        y, z = 7.1*s, 158.91
        center = vec(front(y, z), y, z)
        basis = np.array([unit(vec(1., s*.297, .015)), unit(vec(-s*.297, 1., 0.)), Z])
        basis[2] = np.cross(*basis[:2])
        t.bead(center+X*.03, (1.02, 1.84, 2.16), COCOA, 17, 30, basis)
        t.bead(center+X*.225, (1.15, 1.72, 2.04), GLASS, 20, 36, basis)
        for dy, dz, radius in [(-.52, .79, .394), (.55, -.46, .17)]:
            dx = 1.15*sqrt(1.-(dy/1.72)**2-(dz/2.04)**2)
            t.bead(center+X*.225+vec(dx, dy, dz)@basis, (.13, radius, radius), GLEAM, 9, 16, basis)

        # Appliqués conform to the stuffed cheeks, including their upper rims.
        u, a = grid(17, 36)
        b = (u-.5)*(pi-.1)
        y = s*10.45+2.47*cos(b)*sin(a)
        z = 155.16+1.13*sin(b)+.103*(y*s-10.45)
        x = front(y, z)+.063+.174*cos(b)*cos(a)
        t.cloth(vec(x, y, z), BLUSH, pile=5.15)
        for i in (-1, 0, 1):
            f = np.linspace(-1., 1., 6)
            y = 10.45*s+.63*i+.144*f
            z = 155.16+.052*i*s+.29*f
            t.stitch(vec(front(y, z)+.244, y, z), .063-.044*f**4, GLEAM, 7)

        # The curved embroidered mouth is slightly pinched between stitches.
        f = np.linspace(0., 1., 35)
        y = s*(.018+2.87*f)
        z = 154.62-.97*sin(f*pi)+.18*f
        t.stitch(vec(front(y, z)+.122, y, z),
                 (.166+.012*cos(25*pi*f))*(1.-.71*f**18))

    z = np.linspace(154.51, 155.96, 14)
    t.stitch(vec(front(0., z)+.13, 0., z), .142)
    u, a = grid(15, 32)
    b = (u-.5)*(pi-.1)
    y = 1.24*signed(cos(b), .81)*sin(a)*(1.+.36*sin(b))
    z = 155.92+.868*sin(b)-.075*gauss(y, .38)
    t.cloth(vec(front(y, z)+.22+.63*cos(b)*cos(a), y, z), BERRY)


def ear(t, side):
    length = 30.8
    start_index = t.count
    distances = []

    def shape(h, a, pad=0.):
        distance = length*h
        if side < 0:
            pivot = vec(-1.05+1.7*h*h, -6.05-5.47*h+.41*sin(2*pi*h), 168.8+distance)
            across, forward = vec(.12, .98, .17), vec(.99, -.12, 0.)
        else:
            # Circular bend after the upright stem. Transport both axes around
            # the bend so the channel folds over with the rest of the ear.
            run, radius = 13.56, 5.22
            start, stop = .147, 2.68
            angle = np.clip(start+(distance-run)/radius, start, stop)
            lead = np.minimum(distance, run)
            tail = np.maximum(0., distance-run-radius*(stop-start))
            dz = lead*cos(start)+radius*(sin(angle)-sin(start))+tail*cos(stop)
            dr = lead*sin(start)+radius*(cos(start)-cos(angle))+tail*sin(stop)
            bend, hinge = vec(.72, .694, 0.), vec(-.694, .72, 0.)
            pivot = vec(-1., 6.55, 168.8)+dr[..., None]*bend+dz[..., None]*Z
            radial = cos(angle)[..., None]*bend-sin(angle)[..., None]*Z
            across, forward = .694*radial+.72*hinge, .72*radial-.694*hinge
        scale = np.maximum(0., 4.*h*(1.-h))**.418
        width = 5.05*scale*(.85+.32*h)
        thick = 3.03*scale*(.93+.12*h)
        d = ((h-.544)/.381)**2+(sin(a)/.643)**2
        x = thick*cos(a) - ramp(cos(a)*3.)*(
            .99*ramp((1.24-d)*2.)-.155*gauss(d-1.35, .24))
        return pivot+(width*sin(a))[..., None]*across+(x+pad)[..., None]*forward

    u, a = grid(59, 52)
    h = .5-.4995*cos(u*pi)
    # Store arc length at each ring, including the vertices in each tuft.
    # The hanging part of the folded ear cannot be located by height alone.
    def capture():
        # nap() saves the length at the root before wrapping UVs.
        distances.append(np.r_[np.repeat(h[:, 0]*length, a.size),
                               h[[0,-1],0]*length, np.repeat(t.fibre_distance,4)])
    t.cloth(shape(h, a+pi), PLUSH, turns=2, length=length*h, pile=5.94)
    capture()
    # Use a second surface for a continuous, oval edge on the inset felt.
    u, a = grid(45, 21)
    h = .544-.381*cos(.986*pi*u+.007*pi)
    theta = np.arcsin(.643*sqrt(1.-((h-.544)/.381)**2)*sin(a))
    p = shape(h, theta, .052+.261*cos(a))
    t.cloth(p, BLUSH, length=length*h, pile=5.15)
    capture()
    s = np.concatenate(distances)[:,None]
    assert len(s) == t.count-start_index
    pivots = shape(np.array([[6.1/length],[13.5/length]]),
                   np.array([[0.,pi/2,pi,1.5*pi]])).mean(axis=1)
    t.ears.append((slice(start_index, t.count), s, pivots))


def bend_keys(t, ob, p):
    """Paired rotations keep the cross section and shading of both cloth layers."""
    ob.shape_key_add(name="Basis")
    for label, (indices, distance, pivots) in zip(("Tall", "Flop"), t.ears):
        for joint, pivot in enumerate(pivots):
            # Root seam and hood stay rigid. The distal bend overlaps the
            # first hinge, travelling around the U turn with the inset felt.
            weight = ramp((distance-(5.6 if joint==0 else 11.5))/(8.2 if joint==0 else 10.6))
            for axis, name in ((Y, "Pitch"), (X, "Roll")):
                v = p[indices]-pivot
                flat = v-(v@axis)[:,None]*axis
                for sign, suffix in ((1,"P"),(-1,"N")):
                    a = sign*.26*weight
                    q = p.copy()
                    q[indices] += (cos(a)-1.)*flat+sin(a)*np.cross(axis, v)
                    key = ob.shape_key_add(name=f"{label}{joint}{name}{suffix}", from_mix=False)
                    key.data.foreach_set("co", q.ravel())


def bow(t):
    """A soft teal grosgrain bow tucked against the base of one ear."""
    center = vec(9., -8.3, 171.)
    b = -.286
    along = unit(vec(.595, .803, 0.))
    up = unit(np.cross(vec(.55, -.4, .75), along))
    normal = np.cross(along, up)
    frame = np.array([normal, cos(b)*along+sin(b)*up, -sin(b)*along+cos(b)*up])
    for s in (-1, 1):
        u, a = grid(25, 28)
        h = (u-.5)*(pi-.06)
        y = s*(2.64+2.17*signed(sin(h), .66))
        scale = cos(h)**.52*(1.+.42*sin(h))
        z = s*2.06*scale*sin(a)
        x = 1.08*scale*cos(a)-.35*u+.23*sin(h)-.32*gauss(z, .44)*gauss(u-.35, .41)
        t.cloth(center+vec(x, y, -z)@frame, RIBBON)
    t.bead(center+.39*normal, (1., 1.27, 1.44), RIBBON, 15, 24, frame)
    t.bead(center+1.29*normal, (.32, .52, .52), GLEAM, 10, 16, frame)


def assemble(rig):
    t = Tailor()
    head(t)
    ear(t, -1)
    ear(t, +1)
    bow(t)
    p = np.vstack(t.points).astype('f')
    f = np.vstack([np.vstack(g) for g in t.faces])
    uv = np.vstack([np.vstack(g) for g in t.charts]).astype('f')
    lengths = [sum(map(len, g)) for g in t.faces]
    d = uv[:, 1:]-uv[:, :1]
    assert np.min(abs(d[:, 0, 0]*d[:, 1, 1]-d[:, 1, 0]*d[:, 0, 1])) > 1.e-10
    print("Bounds in cm", p.min(0), p.max(0), "triangles", len(f), lengths, flush=True)
    mesh = bpy.data.meshes.new("Rabbit")
    mesh.from_pydata(p.tolist(), [], f.tolist())
    mesh.update()
    for name, color, rough in SWATCHES:
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = (*color, 1.)
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = mat.diffuse_color
        bsdf.inputs["Roughness"].default_value = rough
        if name in ("Plush", "Blush"):
            bsdf.inputs["Sheen Weight"].default_value = .23
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", np.repeat(np.arange(len(lengths), dtype='i'), lengths))
    mesh.polygons.foreach_set("use_smooth", np.ones(len(f), dtype=bool))
    mesh.uv_layers.new(name="UV0").data.foreach_set("uv", uv.ravel())
    mesh.normals_split_custom_set_from_vertices(np.vstack(t.normals).tolist())
    assert not mesh.validate(verbose=True)
    ob = bpy.data.objects.new("Rabbit", mesh)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = rig
    ob.modifiers.new("Skeleton", "ARMATURE").object = rig
    groups = {b.name: ob.vertex_groups.new(name=b.name) for b in rig.data.bones}
    groups["head"].add(list(range(len(p))), 1., "REPLACE")
    bend_keys(t, ob, p)
    return ob


def export(rig, ob):
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=str(OUT/"Rabbit.fbx"), use_selection=True,
        object_types={'ARMATURE','MESH'}, global_scale=1.0, apply_unit_scale=True,
        apply_scale_options='FBX_SCALE_NONE', axis_forward='X', axis_up='Z',
        use_space_transform=False, bake_space_transform=False, use_triangles=True,
        use_mesh_modifiers=False, mesh_smooth_type='FACE', use_tspace=True,
        use_armature_deform_only=False, add_leaf_bones=False, bake_anim=False)


def studio(scene):
    camera = scene.camera
    camera.location = (420., -54., 180.)
    camera.rotation_euler = (Vector((0., 0., 164.))-camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.ortho_scale = 81.
    scene.render.resolution_x, scene.render.resolution_y = 900, 1080
    scene.cycles.samples = 10
    scene.world.color = (.126, .234, .254)
    scene.render.filepath = str(ART/"Studies"/"Rabbit.png")
    bpy.ops.render.render(write_still=True)


def verify(rig, ob):
    """Reimport with the same centimetre and axis convention as the body."""
    bind = {b.name: np.array(rig.matrix_world@b.matrix_local) for b in rig.data.bones}
    triangle_count = len(ob.data.polygons)
    assert triangle_count < 160000
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = .01
    bpy.ops.import_scene.fbx(filepath=str(OUT/"Rabbit.fbx"), use_manual_orientation=True,
                             axis_forward="Y", axis_up="Z", use_anim=False)
    arm, = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    item, = [o for o in bpy.data.objects if o.type == 'MESH']
    assert item.parent == arm and arm.name == "Armature" and item.name == "Rabbit"
    rest = {b.name: np.array(arm.matrix_world@b.matrix_local) for b in arm.data.bones}
    assert bind.keys() == rest.keys() and len(rest) == 17
    delta = max(np.max(abs(rest[k]-bind[k])) for k in rest)
    assert delta < .001
    mesh = item.data
    assert len(mesh.polygons) == triangle_count
    assert mesh.shape_keys and len(mesh.shape_keys.key_blocks)==17
    coords = np.empty((len(mesh.vertices),3), dtype='f')
    mesh.vertices.foreach_get("co",coords.ravel())
    for key in list(mesh.shape_keys.key_blocks)[1:]:
        moved = np.empty_like(coords)
        key.data.foreach_get("co",moved.ravel())
        displacement = np.linalg.norm(moved-coords,axis=1)
        assert 1. < displacement.max() < 8.
        assert displacement[coords[:,2]<170.].max() < .001
    print("Verified 16 paired ear bends and rigid face", flush=True)
    assert [m.name for m in mesh.materials] == [s[0] for s in SWATCHES]
    group = item.vertex_groups["head"].index
    assert all(len(v.groups) == 1 and v.groups[0].group == group and v.groups[0].weight == 1.
               for v in mesh.vertices)
    uv = np.empty(2*len(mesh.loops), dtype='f')
    mesh.uv_layers.active.data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 3, 2)
    d = uv[:, 1:]-uv[:, :1]
    area = abs(d[:, 0, 0]*d[:, 1, 1]-d[:, 1, 0]*d[:, 0, 1])
    assert np.isfinite(uv).all() and area.min() > 1.e-10
    print("Round trip verified", len(rest), "bones, bind max error", delta,
          "cm, head weights", len(mesh.vertices), "minimum UV determinant", area.min(), flush=True)


bpy.ops.wm.open_mainfile(filepath=str(OUT/"Figure.blend"))
armature = bpy.data.objects["Armature"]
rabbit = assemble(armature)
if "--draft" not in sys.argv:
    export(armature, rabbit)
if "--preview" in sys.argv:
    studio(bpy.context.scene)
if "--draft" not in sys.argv:
    verify(armature, rabbit)
