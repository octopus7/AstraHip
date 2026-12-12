"""Create the coast study in cm. Blender 5.2, --background --factory-startup --python Tools/Figure.py.

All measurements describe a standing adult of height 170 cm. Source coordinates are
+X anterior, +Y left and +Z superior. No scene files or reference meshes are read.
"""
import argparse
import json
import math
import runpy
import sys
from math import cos, pi, radians, sin
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector, Quaternion
from mathutils.bvhtree import BVHTree

OUT = Path(__file__).resolve().parents[1] / "Art" / "Figure"
OUT.mkdir(parents=True, exist_ok=True)
parser = argparse.ArgumentParser()
parser.add_argument("--draft", action="store_true", help="Use a lighter surface for studio checks")
parser.add_argument("--preview", action="store_true", help="Also render the studio contact sheets")
parser.add_argument("--fit", action="store_true", help="Only render the oblique fit check")
parser.add_argument("--quick", action="store_true", help="Check the full-resolution sculpt in clay without exporting")
parser.add_argument("--look", action="store_true", help="Review the complete follower in clay without exporting")
parser.add_argument("--follower-only", action="store_true", help="Keep the existing Figure FBX untouched")
params = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.01
scene.unit_settings.length_unit = 'CENTIMETERS'


def activate(ob):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def add_object(name, data):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    return ob


def new_material(name, color, rough):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1.0)
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = m.diffuse_color
    p.inputs["Roughness"].default_value = rough
    return m


skin = new_material("Skin", (.64, .315, .196), .51)
swim = new_material("Swim", (.005, .094, .108), .40)
trim = new_material("Trim", (.026, .245, .235), .40)


def skeleton():
    ob = add_object("Armature", bpy.data.armatures.new("Coast"))
    activate(ob)
    bpy.ops.object.mode_set(mode="EDIT")
    bones = ob.data.edit_bones

    def link(name, parent, head, tail):
        b = bones.new(name)
        b.head = head
        b.tail = tail
        if parent:
            b.parent = bones[parent]
        b.align_roll(Vector((0, 1, 0)))

    link("root", None, (0, 0, 0), (0, 0, 14))
    link("pelvis", "root", (0, 0, 94), (0, 0, 105))
    link("spine", "pelvis", (0, 0, 105), (0, 0, 143))
    link("neck", "spine", (0, 0, 143), (0, 0, 149))
    link("head", "neck", (0, 0, 149), (0, 0, 170))
    for s, suf in [(1, "_l"), (-1, "_r")]:
        # Put the joint centers inside the revised side silhouette. The knee
        # stays just ahead of the hip/ankle chord for the two-bone IK pole.
        hip = (-.40,s*8.61,91)
        knee = (-1.98,s*7.82,51)
        ankle = (-6.,s*6.95,9)
        link("thigh"+suf, "pelvis", hip, knee)
        link("calf"+suf, "thigh"+suf, knee, ankle)
        link("foot"+suf, "calf"+suf, ankle, (10.,s*7.75,4))
        link("upperarm"+suf, "spine", (-1, s*18.2, 139), (-4, s*22, 111.5))
        link("lowerarm"+suf, "upperarm"+suf, (-4, s*22, 111.5), (7.5, s*22.5, 89.5))
        link("hand"+suf, "lowerarm"+suf, (7.5, s*22.5, 89.5), (12.7, s*21.5, 80))
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.data.display_type = 'OCTAHEDRAL'
    return ob


rig = skeleton()


def smooth(a, b, t):
    k = min(1., max(0., (t-a)/(b-a)))
    return k*k*(3.-2.*k)


def weights(x, y, z):
    """Keep the midline on the pelvis. Release the adductors *below* the bridge."""
    s = "_l" if y > 0 else "_r"
    f = smooth(-1, 5, x)
    free = smooth(1.5+1.6*f, 7.+1.4*f, abs(y))
    # Release the inner edge gradually over a longer run on the front so
    # raising the leg cannot leave an isolated bulge below the fixed panel.
    release = smooth(73.-8.0*f, 80.+2.0*f, z)
    thigh = (1.-smooth(74.-1.5*f, 92.+.65*f, z)) * (1.-release*(1.-free))
    calf = 1.-smooth(44.+2.*f, 57.-1.*f, z)
    spine = smooth(100, 114, z)
    return {k:w for k,w in (("pelvis", 1.-thigh-spine), ("spine", spine),
                              ("thigh"+s, thigh-calf), ("calf"+s, calf)) if w > 1.e-8}


def scaffold():
    """Build a single quad surface. A short shared bridge changes two rings to one."""
    pts, faces = [], []

    def v(p):
        pts.append(p)
        return len(pts)-1

    # Cross sections fitted to the aligned 2720 x 1530 turnaround. In the
    # front and back views the axes are columns 340 and 2380. Row 1059 is the
    # knee pivot, with 8.25 px per cm. The profile faces left at column 1700.
    # z, AP center, lateral center, anterior, posterior, outer and inner radii.
    lower = [
        (38,   -1.08,8.10,5.35,5.44,4.96,5.03),
        (38.2, -1.06,8.10,5.42,5.55,5.06,5.08),
        (39.6,  -.91,8.14,5.36,5.52,5.02,4.94),
        (42,    -.53,8.10,5.27,5.32,4.74,4.81),
        (44.8,   .06,7.87,5.20,5.37,4.56,4.76),
        (46.8,   .51,7.55,5.29,5.58,4.77,4.78),
        (48.8,   .81,7.35,5.44,5.71,4.97,5.00),
        (50.6,   .96,7.26,5.35,5.75,5.14,5.08),
        (52.5,  1.02,7.28,5.40,5.80,5.21,5.10),
        (54.5,  1.00,7.43,5.67,5.88,5.30,5.10),
        (57,     .95,7.64,5.99,6.04,5.46,5.27),
        (60,     .84,7.97,6.37,6.45,5.68,5.74),
        (63,     .69,8.35,6.85,7.00,5.91,6.22),
        (66,     .49,8.68,7.42,7.61,6.17,6.67),
        (69,     .26,8.95,7.79,8.01,6.56,7.32),
        (73,    -.04,9.24,8.17,8.40,7.00,8.05),
        (76,    -.21,9.42,8.48,8.50,7.50,8.59),
        (78,    -.32,9.54,8.69,8.74,7.71,8.70),
        (79.5,  -.41,9.62,8.82,9.68,7.82,8.60),
        (80.55, -.46,9.67,8.86,10.53,7.84,8.43)]

    # Half-loops from the center front, around the hip, to the sacrum.
    # The crest and the greater trochanter are distinct landmarks. The latter
    # reaches the widest point below the apex of the posterior profile.
    contours = [
        (81.45, [(4.00,0),(5.73,3.87),(7.36,6.59),(8.41,9.83),(8.01,12.31),
                 (6.76,14.36),(4.84,16.09),(2.35,17.20),(-.48,17.57),
                 (-3.70,17.20),(-6.65,16.11),(-8.99,14.32),(-10.50,12.06),
                 (-11.18,9.24),(-10.97,6.51),(-9.12,3.76),(-4.23,0)]),
        (82.8, [(6.27,0),(6.01,2.98),(7.30,5.89),(8.40,9.64),(8.05,12.42),
                (6.8,14.48),(4.88,16.21),(2.45,17.23),(-.44,17.57),
                (-3.63,17.23),(-6.56,16.15),(-8.89,14.33),(-10.67,11.86),
                (-11.73,8.59),(-11.61,5.52),(-10.20,2.49),(-6.68,0)]),
        (85, [(7.76,0),(7.52,2.22),(7.07,4.59),(8.04,8.53),(8.16,11.94),
              (6.96,14.25),(4.86,15.99),(2.40,17.09),(-.52,17.44),
              (-3.91,17.04),(-6.81,15.98),(-9.17,14.03),(-11.24,11.65),
              (-12.38,8.45),(-12.43,5.45),(-11.51,2.33),(-8.53,0)]),
        (88.5,[(8.48,0),(8.33,2.39),(7.88,4.91),(7.79,8.04),(7.78,11.17),
               (6.54,13.45),(4.79,15.38),(2.13,16.57),(-.87,16.99),
               (-4.13,16.59),(-7.15,15.31),(-9.68,13.38),(-11.45,10.73),
               (-12.78,7.70),(-12.87,4.95),(-12.00,2.10),(-10.41,0)]),
        (92, [(9.09,0),(8.94,2.52),(8.52,5.13),(8.28,8.13),(7.82,10.98),
              (6.51,13.03),(4.56,14.74),(1.99,15.79),(-.82,16.28),
              (-4.03,15.83),(-6.93,14.65),(-9.27,12.81),(-11.27,10.26),
              (-12.29,7.42),(-12.30,4.65),(-11.68,2.25),(-10.73,0)]),
        (95.5, [(9.62,0),(9.51,2.67),(9.08,5.17),(8.68,7.86),(7.67,10.64),
                (6.36,12.49),(4.61,14.21),(2.17,15.16),(-.31,15.58),
                (-3.58,15.15),(-6.34,14.03),(-8.56,12.25),(-9.95,9.80),
                (-10.83,7.18),(-10.95,4.59),(-10.71,2.20),(-10.30,0)]),
        (98.5, [(9.94,0),(9.81,2.69),(9.35,5.13),(8.77,7.69),(7.38,10.26),
                (6.02,12.13),(4.18,13.58),(2.23,14.43),(.24,14.80),
                (-2.81,14.41),(-5.37,13.43),(-7.14,11.73),(-8.51,9.45),
                (-9.09,6.98),(-9.19,4.46),(-9.05,2.27),(-8.94,0)]),
    ]
    upper = [(101, 1.10, 8.84, 8.87, 14.10), (103.5, 1.52, 8.38, 8.69, 13.13),
             (106, 1.41, 8.71, 8.87, 11.87), (108.5,1.27, 9.05, 9.20, 10.99),
             (110.5,1.12,9.31, 9.29, 10.93), (113.65,1.05,9.44,9.51, 11.40),
             (114, 1.03,9.41,9.43, 11.44)]
    for z, center, a, b, r in upper:
        contours.append((z, [(center+(a if i<8 else b)*cos(i*pi/16),
                              r*sin(i*pi/16)) for i in range(17)]))
    mid = {}
    tops = []
    for s in [1,-1]:
        prev = None

        def band(ring, closed):
            nonlocal prev
            if prev is not None:
                for i in range(len(ring) if closed else len(ring)-1):
                    j = (i+1)%len(ring)
                    q = [prev[i], prev[j], ring[j], ring[i]]
                    faces.append(q if s==1 else q[::-1])
            prev = ring

        for z, cx, cy, a, b, l, m in lower:
            row = []
            for i in range(20):
                theta = (i-3)*pi/10.
                u,t = cos(theta),sin(theta)
                x = cx + (a if u>0 else b)*u
                y = cy + (l if t>0 else m)*t
                row.append(v((x,s*y,z)))
            if prev is None:
                faces.append(row[::-1] if s==1 else row[:])
            band(row, True)
        for z, data in contours:
            row = []
            for i, (x,y) in enumerate(data):
                zz = z
                if z == contours[0][0] and i in (0,16):
                    zz = 81.95
                if i in (0,16):
                    if s == 1:
                        mid[z,i] = v((x,0,zz))
                    row.append(mid[z,i])
                else:
                    row.append(v((x,s*y,zz)))
            if z == contours[0][0]:
                for i,x in enumerate((-2.46,-.15,2.12),17):
                    if s==1:
                        mid[z,i] = v((x,0,81.46 if i==18 else 81.51))
                    row.append(mid[z,i])
            band(row,z==contours[0][0])
        tops.append(prev)
    faces.append(tops[0]+tops[1][-2:0:-1])

    mesh = bpy.data.meshes.new("Surface")
    mesh.from_pydata(pts,[],faces)
    mesh.update()
    ob = add_object("Surface",mesh)
    activate(ob)
    sub = ob.modifiers.new("Continuous surface", "SUBSURF")
    sub.levels = 2 if params.draft else 3
    bpy.ops.object.modifier_apply(modifier=sub.name)
    points = np.empty(len(ob.data.vertices)*3,dtype=np.float32)
    ob.data.vertices.foreach_get("co", points)
    points = points.reshape(-1,3).astype(float)
    polys = [tuple(p.vertices) for p in ob.data.polygons]
    bpy.data.objects.remove(ob,do_unlink=True)
    return points, polys


def smooth_curve(x, knots, values):
    """Cubic interpolation with a common tangent on both sides of each knot."""
    k, v = np.array(knots), np.array(values)
    slope = np.gradient(v,k)
    slope[0] = slope[-1] = 0.
    i = np.clip(np.searchsorted(k,x)-1, 0, len(k)-2)
    h = k[i+1]-k[i]
    t = np.clip((x-k[i])/h,0,1)
    return (v[i]+(v[i+1]-v[i])*t*t*(3.-2.*t)
            + h*t*(1.-t)*((1.-t)*slope[i]-t*slope[i+1]))


def sculpt(p):
    """Local relief in cm placed on the smooth anatomical planes of the cage."""
    x, yy, z = p.T.copy()
    y, sign = np.abs(yy), np.sign(yy)

    def gauss(d, spread):
        return np.exp(-.5*(d/spread)**2)

    def gate(a, b, t):
        k = np.clip((t-a)/(b-a),0,1)
        return k*k*(3.-2.*k)

    def spot(y0,z0,u,v):
        return gauss(y-y0,u)*gauss(z-z0,v)

    front, back = gate(.7,5.4,x), gate(-1,-5.3,x)
    # The depth image has a high central abdomen and a shallow hollow on
    # either side, then a distinct pair of crests on the normal sheet.
    crest = gauss(y-10.08-.28*(z-98.7),1.91)*gauss(z-98.7,3.14)
    abdomen = (.40*spot(0,99.66,4.3,3.17) - .16*spot(0,109.2,.77,4.1)
               - .18*gauss(y-5.81+.091*(z-104),1.08)*gauss(z-103.8,5.7)
               - .64*spot(0,103.55,.41,.67) + .105*spot(0,103.06,.57,.28))
    dx = front*(abdomen + .94*crest - .19*spot(9.14,102.86,2.16,1.94))
    dy = .28*front*crest

    # A short, transversely rounded support under the center of the front
    # panel. The two thigh heads can project forwards independently below it.
    levels = [81.5,82.7,84,85,86.5,88.5,92,95.5,99]
    arch = smooth_curve(z,levels,[4.45,6.85,7.63,7.93,8.16,8.45,9.03,9.65,10.04])
    curve = smooth_curve(z,levels,[.051,.049,.037,.032,.027,.023,.021,.021,.021])
    support = gate(81.52,83.7,z)*gate(97.,92.,z)*gate(6.6,3.95,y)*front
    dx += (arch-curve*y*y-x-dx)*support

    # Sacral groove and rear dimples above the waistband. The fold below
    # the seat fades laterally into the long, convex outside of the thigh.
    dx += back*(.42*spot(4.85,100.61,.96,.88)
                + .52*spot(0,105.72,1.05,5.2) - .23*spot(3.33,107,1.52,4.85)
                - .145*spot(6.43,85.38,3.73,3.61) - .49*spot(6.88,81.76,3.48,1.35))
    dy += gauss(x+.2,3.65)*(-.10*spot(16.2,93.76,1.6,1.97)
                            + .07*spot(17.,82.87,1.61,3.6))

    # Patella, tendon, medial teardrop, sweep of vastus lateralis. Surface
    # relief follows the asymmetry in the normal reference around the knee.
    quad = gauss(y-9.68-.12*(z-68),2.14)*gauss(z-67,7.73)
    knee = gauss(y-7.26,1.67)*gauss(z-50.60,1.67)
    dx += front*(.54*quad + .64*spot(4.16,55.85,1.45,2.88)
                 + .37*spot(11.40,59.78,1.73,4.63)
                 - .22*spot(7.03,54.12,1.81,1.13)
                 + .77*knee - .22*spot(7.18,48.02,1.93,.76)
                 - .56*spot(4.47,50.75,.70,1.94)
                 - .61*spot(10.24,51.10,.81,2.32)
                 + .33*spot(7.51,45.91,1.05,2.34))
    dx += back*(.43*spot(7.64,50.12,2.32,1.96)
                -.32*spot(10.16,54.24,1.16,3.57) - .32*spot(5.37,55.01,1.26,4.66)
                -.32*spot(6.35,40.94,1.65,3.05))
    dy += gauss(x-1.66,3.08)*(.27*spot(15.,66.41,2.38,6.25)
                             -.19*spot(2.18,51.52,1.36,1.5)
                             -.42*spot(2.19,56.22,1.69,2.42))
    # Transfer the backward sweep of the leg in profile to the entire section,
    # before computing fabric thickness, UVs and rest-space bone influences.
    sweep = smooth_curve(z, [35,38,42,46,51,54,60,66,72,77,82],
                         [-4.69,-4.38,-4.05,-3.70,-3.35,-2.81,-2.22,-1.45,-.53,-.07,0.])
    p[:,0] += dx+sweep
    p[:,1] += sign*dy
    return p


def fair_junction(points, quads):
    """Distribute the change of ring valence over the upper thigh.

    The last transverse leg loops are closer together than the hip loops.
    Relax the two transitions before cutting the fabric to avoid imprinting
    that sampling change in both surfaces and in their shared normals.
    """
    faces = np.asarray(quads)
    i, j = faces.ravel(), np.roll(faces,-1,axis=1).ravel()
    x,y,z = points.T
    f = .5+.5*np.tanh(x/2.)
    rate = np.exp(-.5*((z-81.5)/(2.2+1.18*f))**2) * (.17+.66*f)
    # Protect the outer outline, the underside of the bridge and the crease.
    rate *= .34+.66*np.clip((np.abs(x)-1.)/4.,0.,1.)
    active = (rate>.002)
    index = np.flatnonzero(active)
    mask = active[i]
    i, j = np.searchsorted(index,i[mask]), j[mask]
    degree = np.bincount(i).astype(float)
    for _ in range(13 if params.draft else 52):
        average = np.stack([np.bincount(i,weights=c[j])/degree for c in points.T],axis=1)
        points[index] += rate[index,None]*(average-points[index])

    # On the posterior reference, the fold descends from row 811 near
    # the midline to 824 under the seat, then vanishes before the flank.
    # Restore this small feature after smoothing, without a transverse seam.
    u = np.abs(y)
    rear = np.clip((-x-1.0)/4.7,0.,1.)
    rear = rear*rear*(3.-2.*rear)
    distance = z-79.36-.034*(u-7.15)**2
    fold = rear*np.exp(-.5*((u-5.46)/3.60)**2)
    x += fold*(.91*np.exp(-.5*(distance/.54)**2)
               + .18*np.exp(-.5*((distance+.35)/1.04)**2)
               - .10*np.exp(-.5*((distance-1.32)/.91)**2))


def surface_normals(points, quads):
    idx = np.asarray(quads)
    a,b,c,d = (points[i] for i in idx.T)
    n = np.cross(c-a, d-b)
    normals = np.zeros_like(points)
    for i in idx.T:
        np.add.at(normals, i, n)
    return normals / np.linalg.norm(normals,axis=1)[:,None]


def fabric_fields(x, y, z):
    # Green-channel seam transitions in the front and back sheets are at
    # rows 706 and 665, converging at row 676 near the side. The two curves
    # of each leg opening meet the flank together at row 711.
    t = np.abs(y)/15.78
    rear = .5-.5*np.tanh((x+.28)/3.55)
    waist = 93.60 + 3.82*t*t + rear*(5.02-1.72*t*t-3.30*t**4)
    front_edge = 79.26+t*(23.41+t*(-8.86+t*(-7.52+6.94*t)))
    back_edge = 79.43+t*(6.78+t*(-9.96+t*(45.21-28.08*t)))
    leg = front_edge + rear*(back_edge-front_edge)
    return waist-z, z-leg


def fit_relief(points, quads):
    """Integrate local gradients on the existing quad rings with a soft anchor.

    Retain the side profiles, silhouette, cloth contact and the skin bridge.
    The fitted variable is the residual along X in cm. Each oriented quad edge
    contributes a measurement of the difference of its two end displacements.
    """
    x, y, z = points.T
    u = np.abs(y)
    nx = surface_normals(points,quads)[:,0]
    a = np.asarray(quads).ravel()
    b = np.roll(np.asarray(quads),-1,axis=1).ravel()
    with np.load(OUT/"ReferenceSlopes.npz") as ref:
        for view, sign in (("front",1.),("back",-1.)):
            def ramp(t,low,high):
                v = np.clip((t-low)/(high-low),0.,1.)
                return v*v*(3.-2.*v)

            # Ignore every pixel in or near a garment, a cut plane or a grazing view.
            w, h = fabric_fields(x,y,z)
            exposed = np.maximum(ramp(-w,.28,1.47),ramp(-h,1.5,4.6))
            exposed *= ramp(z,38.3,42.)*ramp(z,113.8,111.)*ramp(sign*nx,.39,.80)
            exposed *= np.maximum(ramp(z,81.2,74.),ramp(z,97.,101.))
            ids = np.flatnonzero(exposed>.002)
            lookup = np.full(len(x),-1,dtype=np.int32)
            lookup[ids] = np.arange(len(ids))
            keep = (lookup[a]>=0)&(lookup[b]>=0)
            i,j = lookup[a[keep]],lookup[b[keep]]
            # Registered maps were measured in pairs of pixels by MeasureFigure.
            field = ref[view].astype(float)/1024.
            px = np.clip((8.25*u[ids]-1.)/2.,0.,field.shape[1]-1.01)
            py = np.clip((1479.75-8.25*z[ids]-529.)/2.,0.,field.shape[0]-1.01)
            ix, iy = px.astype(int), py.astype(int)
            def mix(t,first,second):
                return first+t[:,None]*(second-first)
            du,dz,coverage = mix(py-iy,
                mix(px-ix,field[iy,ix],field[iy,ix+1]),
                mix(px-ix,field[iy+1,ix],field[iy+1,ix+1])).T
            def diff(v):
                return v[ids[j]]-v[ids[i]]
            change = .5*((du[i]+du[j])*diff(u)+(dz[i]+dz[j])*diff(z))
            error = np.clip(sign*change-diff(x),-.27,.27)
            edge = np.minimum(coverage[i],coverage[j])
            error *= edge
            # Symmetric directed edges permit a single neighbor sum per step.
            count = np.bincount(i,minlength=len(ids))
            bias = np.bincount(i,weights=-error,minlength=len(ids))
            # Screen the low frequencies. Keep the original bony landmarks
            # and use reference shading only for the intermediate-scale forms.
            d = np.zeros(len(ids))
            denom = count + (.30 if params.draft else .077)
            for _ in range(25 if params.draft else 92):
                d = (bias+np.bincount(i,weights=d[j],minlength=len(ids)))/denom
            weight = exposed[ids]*coverage*(.67+.18*ramp(z[ids],62.,54.))
            x[ids] += weight*.54*np.tanh(d/.54)


def swimsuit(points, quads):
    """Cut the outer layer on the sculpt and wrap the hems back towards it.

    Cache the edge roots across adjacent faces so each opening is one editable
    continuous loop. Every edge and the lining share the same weight field.
    """
    nrm = surface_normals(points, quads)
    w, h = fabric_fields(*points.T)
    field = np.minimum(w, h)
    field[np.abs(field)<.012] = 0.
    ids, coords, norms = {}, [], []
    faces, edges = [], {}

    def sample(i,j):
        if field[i] == 0:
            j = i
        elif field[j] == 0:
            i = j
        key = (i,j) if i<=j else (j,i)
        if key in ids:
            return ids[key]
        t = 0 if i==j else field[i]/(field[i]-field[j])
        ids[key] = idx = len(coords)
        coords.append(points[i] + t*(points[j]-points[i]))
        norms.append(nrm[i] + t*(nrm[j]-nrm[i]))
        return idx

    candidates = np.max(field[np.asarray(quads)],axis=1)>=0
    for n in np.flatnonzero(candidates):
        q = quads[n]
        poly = []
        for i,j in zip(q, q[1:]+q[:1]):
            if field[i]>=0:
                poly.append(sample(i,i))
            if field[i]*field[j]<0:
                poly.append(sample(i,j))
        if len(poly) < 3:
            continue
        faces.append(poly)
        for i,j in zip(poly, poly[1:]+poly[:1]):
            if (j,i) in edges:
                del edges[j,i]
            else:
                edges[i,j] = None
    patch_count = len(faces)
    coords, norms = np.array(coords), np.array(norms)
    norms /= np.linalg.norm(norms,axis=1)[:,None]
    x,y,z = coords.T
    w,h = fabric_fields(x,y,z)
    rear = .5-.5*np.tanh(x/4.)
    # Bridge the sacral valley with a taut layer rather than indenting the fabric.
    taut = .88*rear*np.exp(-.5*(y/1.60)**2-.5*((z-86.2)/5.4)**2)
    # The front follows the rounded support, with gentle tension at the turn.
    bridge = .31*np.exp(-.5*((x-5.9)/2.56)**2-.5*(y/2.04)**2-.5*((z-82.32)/1.33)**2)
    hem = np.minimum(w,h)
    # Narrow rolled edge and inset welt. Nearly flat across the central panel.
    welt = .044*np.exp(-.5*((hem-.71)/.18)**2)
    pull = (.063*np.exp(-.5*((w-1.46+.29*(np.abs(y)-11))/.34)**2)
            - .032*np.exp(-.5*((w-1.98+.29*(np.abs(y)-11))/.37)**2))
    gather = .038*np.sin(w*3.62+.076*y*y+.44*np.cos(w*1.74))*np.exp(-.5*((w-3.12)/2.2)**2)
    thickness = (.175 + .037*np.exp(-.5*(hem/.32)**2) + welt
                 + pull*np.exp(-.5*((np.abs(y)-10.8)/2.32)**2)
                 + rear*gather*np.exp(-.5*(y/3.25)**2))
    layer = coords + thickness[:,None]*norms
    layer[:,0] += bridge-taut
    stitched = list(layer)
    ring = dict(edges.keys())
    assert len(ring) == len(edges) == len(set(ring.values()))
    openings = []
    while ring:
        loop = [next(iter(ring))]
        while True:
            nxt = ring.pop(loop[-1])
            if nxt == loop[0]:
                break
            loop.append(nxt)
        openings.append(len(loop))
        center = coords[loop]
        normal = norms[loop]
        tangent = np.roll(center,-1,axis=0)-center
        tangent /= np.linalg.norm(tangent,axis=1)[:,None]
        out = np.cross(tangent + np.roll(tangent,1,axis=0),normal)
        out /= np.linalg.norm(out,axis=1)[:,None]
        prev = loop
        for step in range(1,7):
            t = pi*step/6
            v = (center + (layer[loop]-center-.067*normal)*(.5+.5*cos(t))
                 + .067*normal + out*(.205*sin(t)))
            strip = list(range(len(stitched),len(stitched)+len(loop)))
            stitched.extend(v)
            for j in range(len(loop)):
                faces.append([prev[j],prev[j-1],strip[j-1],strip[j]])
            prev = strip
    assert len(openings)==3, openings
    return np.asarray(stitched), faces, patch_count, openings


def UV0(mesh):
    """32 cm per tile vertically. Integer wraps keep longitudinal seams tileable."""
    verts = np.empty(3*len(mesh.vertices),dtype=np.float32)
    mesh.vertices.foreach_get("co",verts)
    verts = verts.reshape(-1,3)
    loops = np.empty(len(mesh.loops),dtype=np.int32)
    mesh.loops.foreach_get("vertex_index",loops)
    start = np.empty(len(mesh.polygons),dtype=np.int32)
    mesh.polygons.foreach_get("loop_start",start)
    count = np.diff(np.r_[start,loops.size])
    x,y,z = verts[loops].T
    def repeat_mean(v):
        return np.repeat(np.add.reduceat(v,start)/count,count)
    # Add the two polar angles so a circuit wraps twice around either leg and
    # four times around the pelvis. The same field covers both regions. Moving
    # the branch cuts to the inner thighs keeps the visible outer arcs continuous.
    side = np.where(repeat_mean(y) >= 0.,1.,-1.)
    near = .5*pi - np.arctan2(x-.25,side*y-8.8)
    far = np.arctan2(side*y+8.8,x-.25)
    u = 2.+side*(near+far)/pi
    jump = np.maximum.reduceat(u,start)-np.minimum.reduceat(u,start)
    # A face straddling a cut must interpolate along the short arc.
    u += np.where((np.repeat(jump,count)>1.) & (u<2.+side),2.,0.)
    v = z/32.
    # Horizontal cut surfaces and the saddle need planar charts.
    flat = ((repeat_mean(z)>113.80) | (repeat_mean(z)<38.05)
            | ((np.abs(repeat_mean(y))<1.35)&(np.abs(repeat_mean(z)-81.46)<.44)))
    uv = np.stack([np.where(flat,x/32.,u), np.where(flat,y/32.,v)],axis=-1)
    mesh.uv_layers.new(name="UV0").data.foreach_set("uv",uv.astype(np.float32).reshape(-1))


def bind_mesh(name, vertices, polys, materials, spans, groups):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],polys)
    mesh.update()
    for mat in materials:
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index",np.repeat(np.arange(len(spans),dtype=np.int32),spans))
    mesh.polygons.foreach_set("use_smooth",np.ones(len(mesh.polygons),dtype=bool))
    assert not mesh.validate(verbose=True)
    UV0(mesh)
    ob = add_object(name,mesh)
    ob.parent = rig
    ob.modifiers.new("Skeleton","ARMATURE").object = rig
    lookup = {b.name:ob.vertex_groups.new(name=b.name) for b in rig.data.bones}
    for i, group in enumerate(groups):
        assert abs(sum(group.values())-1.)<1.e-6
        for bone, weight in group.items():
            lookup[bone].add([i],weight,"REPLACE")
    return ob


def figure():
    points, quads = scaffold()
    sculpt(points)
    fair_junction(points,quads)
    fit_relief(points,quads)
    fabric, patches, n, openings = swimsuit(points,quads)
    offset = len(points)
    all_points = np.vstack((points,fabric))
    all_polys = quads+[[offset+i for i in q] for q in patches]
    ob = bind_mesh("Figure",all_points,all_polys,[skin,swim,trim],
                   [len(quads),n,len(patches)-n],(weights(*p) for p in all_points))
    return ob, offset, openings


def follower(body):
    sculptor = runpy.run_path(str(Path(__file__).with_name("Follower.py")))
    return sculptor["create"](positions(body.data), bind_mesh, new_material, skin, swim, trim)


def pose(thigh, calf):
    # Rotate on the anatomical mediolateral axis in the parent frame.
    for name, deg in [("thigh_l",thigh),("calf_l",calf)]:
        bone = rig.pose.bones[name]
        basis = bone.bone.matrix_local.to_quaternion()
        bone.rotation_mode = "QUATERNION"
        bone.rotation_quaternion = basis.conjugated() @ Quaternion((0,1,0),radians(deg)) @ basis
    bpy.context.view_layer.update()


def evaluated(ob):
    return ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data


def positions(mesh):
    xyz = np.empty(len(mesh.vertices)*3,dtype=np.float32)
    mesh.vertices.foreach_get("co",xyz)
    return xyz.reshape(-1,3)


def validate(ob, guide_ob, offset, openings):
    mesh = ob.data
    mesh.calc_loop_triangles()
    tri = np.empty(len(mesh.loop_triangles)*3,dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices",tri)
    tri = tri.reshape(-1,3)
    body = tri[tri[:,0]<offset]
    suit = tri[tri[:,0]>=offset]-offset
    rest = positions(mesh)
    x,y,z = rest.T
    fixed = (np.abs(y)<3.0)&(x>5.6)&(z>82.)&(z<99.)
    high = (np.abs(y)<2.8)&(x>5.5)&(z>85)&(z<92.)
    central = np.flatnonzero(fixed)
    assert len(central)>50
    err = max(1.-ob.vertex_groups["pelvis"].weight(int(i)) for i in central)
    assert err<1.e-6
    assert np.isfinite(rest).all()
    assert all(len(v.groups) in (1,2) for v in mesh.vertices)
    assert all(1<=len(v.groups)<=4 and abs(sum(g.weight for g in v.groups)-1)<1.e-5
               for v in guide_ob.data.vertices)
    assert 113.9<float(z.max())<114.1 and 37.9<float(z.min())<38.1
    report = dict(body_vertices=offset,garment_vertices=len(x)-offset,triangles=len(tri),
                  slot_names=[m.name for m in mesh.materials],
                  guide_vertices=len(guide_ob.data.vertices),
                  guide_slots=[m.name for m in guide_ob.data.materials],
                  guide_bounds_cm=[positions(guide_ob.data).min(0).tolist(),positions(guide_ob.data).max(0).tolist()],
                  bounds_cm=[rest.min(axis=0).tolist(),rest.max(axis=0).tolist()],
                  bone_heads_cm={b.name:list(b.head_local) for b in rig.data.bones},
                  opening_edge_counts=openings, fixed_anterior_vertices=len(central),
                  min_anterior_pelvis_weight=1.-err,
                  profile_y_cm=list(range(-4,5)),profile_cm={},swim_profile_cm={},poses=[])
    for thigh, calf in [(0,0),(-22,31),(11,19),(-31,46)]:
        pose(thigh, calf)
        verts = positions(evaluated(ob))
        assert np.isfinite(verts).all()
        skin_bvh = BVHTree.FromPolygons(verts[:offset].tolist(),body.tolist(),all_triangles=True)
        suit_bvh = BVHTree.FromPolygons(verts[offset:].tolist(),suit.tolist(),all_triangles=True)
        if thigh == 0:
            # Test the signed curvature of both surfaces, independently. The
            # earlier absolute tolerance let a hollow of the wrong sign pass.
            for label, tree in [("profile_cm",skin_bvh),("swim_profile_cm",suit_bvh)]:
                for level in range(85,94):
                    section = np.array([tree.ray_cast((32,y0,level),(-1,0,0))[0].x
                                        for y0 in report["profile_y_cm"]])
                    report[label][str(level)] = [round(float(n),3) for n in section]
                    if level in (85,86,89,93):
                        print(label,level,report[label][str(level)],flush=True)
                    # The central surface must project gently beyond each side,
                    # with no reversal or pointed ridge within the first 4 cm.
                    assert np.all(section>0.), "Ray reached the back panel"
                    assert np.min(np.diff(section[:5]))>0
                    assert np.max(np.diff(section[4:]))<0
                    assert .02<section[4]-section[6]<.28
                    assert .15<section[4]-section[8]<.80
        cross = skin_bvh.overlap(suit_bvh)
        body_overlaps = sum(1 for i,j in skin_bvh.overlap(skin_bvh)
                            if i<j and not set(body[i]).intersection(body[j]))
        overlaps = sum(1 for i,j in suit_bvh.overlap(suit_bvh)
                       if i<j and not set(suit[i]).intersection(suit[j]))
        covered = 0
        for y0 in (-2.,-1.,0.,1.,2.):
            for z0 in range(83,94):
                origin = (32.,y0,z0)
                skin_distance = skin_bvh.ray_cast(origin,(-1,0,0))[3]
                fabric_distance = suit_bvh.ray_cast(origin,(-1,0,0))[3]
                covered += int(fabric_distance is not None and fabric_distance<skin_distance)
        assert covered == 55
        delta = np.linalg.norm(verts-rest,axis=1)
        result = dict(thigh_y_deg=thigh,calf_y_deg=calf,skin_suit_intersections=len(cross),
                      skin_self_intersections=body_overlaps,garment_self_intersections=overlaps,
                      covered_of_55_front_probes=covered,
                      central_front_max_motion_cm=round(float(delta[fixed].max()),5),
                      central_front_mean_motion_cm=round(float(delta[high].mean()),5),
                      knee_motion_cm=round(float(delta[(y>6)&(np.abs(z-51.)<1)].max()),3))
        print("Check",result,flush=True)
        if cross:
            print("Intersection samples", [verts[body[i]].mean(0).tolist() for i,j in cross[:3]],flush=True)
        report["poses"].append(result)
        assert result["central_front_max_motion_cm"]<.0002
        if thigh==-22:
            assert result["knee_motion_cm"]>13.
    pose(0,0)
    return report


def studio():
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 7 if params.draft else 16
    scene.cycles.max_bounces = 3
    scene.cycles.use_denoising = True
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.color = (.23,.26,.29)
    camera = add_object("Study",bpy.data.cameras.new("Study"))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 190
    camera.data.clip_end = 2000
    camera.location = (420,0,85)
    camera.rotation_euler = (Vector((0,0,85))-camera.location).to_track_quat("-Z","Y").to_euler()
    scene.camera = camera
    for name,pos,watts,size,tint in [
        ("Window", (125,-106,208), 940000, 128,(1.,.88,.77)),
        ("Bounce", (140,162,93), 385000, 152,(.69,.85,1.)),
        ("Edge", (-95,85,180), 1130000,108,(.81,.95,1.))]:
        lamp = add_object(name,bpy.data.lights.new(name,"AREA"))
        lamp.data.energy = watts
        lamp.data.shape = "DISK"
        lamp.data.size = size
        lamp.data.color = tint
        lamp.location = pos
        lamp.rotation_euler = (Vector((0,0,80))-lamp.location).to_track_quat("-Z","Y").to_euler()
    return camera


def preview(ob, guide_ob, camera, name, views, full=False):
    # All views include the unbroken opaque outer layer. No skin-only renders.
    ob.hide_render = guide_ob.hide_render = True
    sources = [ob,guide_ob] if full else [ob]
    copies = []
    for source in sources:
        data = evaluated(source).copy()
        for delta, yaw in views:
            item = add_object("Preview",data)
            item.matrix_world = Matrix.Translation((0,delta,0)) @ Matrix.Rotation(radians(yaw),4,'Z')
            copies.append(item)
    camera.location.z = 85 if full else 76
    camera.data.ortho_scale = 216 if full else 178
    ratio = (183 if full else 85)/camera.data.ortho_scale
    scene.render.resolution_x = 1280 if params.draft else 1920
    scene.render.resolution_y = round(ratio*scene.render.resolution_x)
    scene.render.filepath = str(OUT/(name+".png"))
    bpy.ops.render.render(write_still=True)
    for item in copies:
        bpy.data.objects.remove(item,do_unlink=True)
    ob.hide_render = guide_ob.hide_render = False


def export(ob):
    activate(rig)
    ob.select_set(True)
    # The source is already in X-forward Z-up centimeters. Do not rotate it
    # from Blender's usual Y-forward authoring space a second time.
    bpy.ops.export_scene.fbx(filepath=str(OUT/(ob.name+".fbx")),use_selection=True,
        object_types={'ARMATURE','MESH'}, global_scale=1.0, apply_unit_scale=True,
        apply_scale_options='FBX_SCALE_NONE', axis_forward='X',axis_up='Z',
        use_space_transform=False, bake_space_transform=False, use_triangles=True,
        use_mesh_modifiers=False, mesh_smooth_type='FACE',use_tspace=True,
        use_armature_deform_only=False, add_leaf_bones=False,bake_anim=False)


def main():
    ob, offset, openings = figure()
    guide_ob = follower(ob)
    if params.look:
        runpy.run_path(str(Path(__file__).with_name("SolidStudy.py")))
        return
    report = validate(ob,guide_ob,offset,openings)
    if params.quick:
        runpy.run_path(str(Path(__file__).with_name("SolidStudy.py")))
        return
    camera = studio()
    if not params.draft and not params.fit:
        assert all(p["skin_suit_intersections"]==p["garment_self_intersections"]==p["skin_self_intersections"]==0
                   for p in report["poses"])
        if not params.follower_only:
            export(ob)
        export(guide_ob)
        (OUT/"Validation.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
        activate(ob)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.context.preferences.filepaths.file_preview_type = "NONE"
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Figure.blend"),compress=True)
    if params.preview or params.fit:
        # Keep the same lighting and oblique angle as view 2 of the Rest sheet.
        ob.hide_render = guide_ob.hide_render = True
        item = add_object("Fit",evaluated(ob).copy())
        item.matrix_world = Matrix.Translation((0,-21,0)) @ Matrix.Rotation(radians(46),4,'Z')
        camera.data.ortho_scale = 31.18
        camera.location = (420,-19.2,91.60)
        scene.render.resolution_x, scene.render.resolution_y = 912,810
        scene.render.filepath = str(OUT/"Fit.png")
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(item,do_unlink=True)
        ob.hide_render = guide_ob.hide_render = False
        camera.location.y = 0
    if params.preview:
        preview(ob,guide_ob,camera,"Rest",[(-66,0),(-21,46),(20,90),(64,180)])
        pose(-22,31)
        preview(ob,guide_ob,camera,"Stride",[(-66,0),(-21,-53),(21,-90),(64,180)])
        preview(ob,guide_ob,camera,"Guide",[(-71,0),(4,-90),(71,155)],True)


main()
