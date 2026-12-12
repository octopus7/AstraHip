"""Prepare and bake the supplied bikini_low / bikini_high GLB pair.

Run python Tools/BikiniBake.py all --input <directory containing both GLBs>.
Tested with Python 3.12, NumPy 2.2.2, SciPy 1.15.1, OpenCV 4.11 and xatlas 0.0.9.
Blender 5.2 handles the editable seam mesh, anatomical unwrap and MikkTSpace
tangent frames. Only Saved/Bikini/Bake receives generated data.
"""
from __future__ import annotations

import argparse
import json
import struct
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra


OUT = Path(__file__).resolve().parents[1] / "Saved" / "Bikini" / "Bake"
OUT.mkdir(exist_ok=True, parents=True)
SIZE = 4096
SLOTS = ("Skin", "Swim", "Hair", "Eyes", "Mouth")


def source(path):
    with path.open("rb") as f:
        magic, version, _, length, kind = struct.unpack("<4sIIII", f.read(20))
        assert magic == b"glTF" and version == 2 and kind == 0x4E4F534A
        info = json.loads(f.read(length))
        assert len(info["meshes"]) == 1 and not info.get("skins")
        f.read(8)
        binary = memoryview(f.read())

    def view(i):
        v = info["bufferViews"][i]
        offset = v.get("byteOffset", 0)
        return binary[offset:offset + v["byteLength"]]

    def attribute(i):
        a = info["accessors"][i]
        return np.frombuffer(view(a["bufferView"]), {5125: "<i4", 5126: "<f4"}[a["componentType"]],
                             offset=a.get("byteOffset", 0)).reshape(a["count"], -1)

    primitive, = info["meshes"][0]["primitives"]
    attrs = primitive["attributes"]
    return (attribute(attrs["POSITION"]), attribute(primitive["indices"]).reshape(-1, 3),
            attribute(attrs["NORMAL"]), attribute(attrs["TEXCOORD_0"]) if "TEXCOORD_0" in attrs else None,
            [view(v["bufferView"]) for v in info.get("images", [])])


def edges(f):
    return np.column_stack((f.ravel(), np.roll(f, -1, axis=1).ravel()))


def components(n, pairs):
    graph = coo_matrix((np.ones(len(pairs), np.uint8), pairs.T), shape=(n, n))
    _, labels = connected_components(graph, directed=False)
    return np.argsort(-np.bincount(labels)).argsort()[labels]


def face_vectors(v, f):
    a, b, c = v[f].transpose(1, 0, 2)
    return np.cross(b-a, c-a)


def length(x):
    return np.linalg.norm(x, axis=-1)


def unit(x):
    return x / np.maximum(1.e-18, length(x))[..., None]


def classify(v, f):
    # Use the original disconnected GLB shells before welding. The main skin
    # shell has detached patches on the calf, fingernails, toes, ears and navel.
    shell = components(len(v), edges(f))
    _, coincident = np.unique(v, axis=0, return_inverse=True)
    contact = np.isin(coincident, coincident[shell == 0])
    material = np.zeros(shell.max()+1, np.int32)
    for i in range(1, len(material)):
        mask = shell == i
        x, h, front = v[mask].mean(0)
        if h < .515 or contact[mask].mean() >= .5 or (h < .58 and abs(x) > .118):
            continue
        if h < 1.00:
            if .696 < h < .719:
                continue
            material[i] = 1
        elif 1.03 < h < 1.064 and abs(x) < .021 and front > .01:
            material[i] = 4
        elif 1.079 < h < 1.105 and .008 < abs(x) < .035 and front > .041:
            material[i] = 3
        else:
            material[i] = 2
    return material[shell], shell


def incidence(f):
    e = edges(f)
    lo, hi = np.sort(e, axis=1).T
    order = np.argsort(lo.astype(np.int64) * (f.max()+1) + hi)
    start = np.flatnonzero(np.r_[True, (np.diff(lo[order]) != 0) | (np.diff(hi[order]) != 0)])
    degree = np.diff(np.r_[start, len(order)])
    shared = start[degree == 2]
    return e, order[shared], order[shared+1], order[start[degree != 2]]


def orient(f, material):
    e, a, b, _ = incidence(f)
    flip = e[a, 0] == e[b, 0]
    adj = defaultdict(list)
    for i, j, turn in zip(a//3, b//3, flip):
        adj[i].append((j, turn))
        adj[j].append((i, turn))
    marked = np.full(len(f), -1, np.int8)
    for start in range(len(f)):
        if marked[start] != -1:
            continue
        marked[start] = 0
        region = [start]
        for src in region:
            for dst, turn in adj[src]:
                if marked[dst] == -1:
                    marked[dst] = marked[src] ^ turn
                    region.append(dst)
        if marked[region].sum()*2 > len(region):
            marked[region] ^= 1
    f[marked == 1] = f[marked == 1, ::-1]
    directed, i, j, _ = incidence(f)
    assert np.all(directed[i] == directed[j, ::-1]), "Inconsistent winding after joining the shells"
    print("Winding corrections", dict(zip(SLOTS, np.bincount(material[marked == 1], minlength=5).tolist())))


def separate_fold(v, f, part):
    """Keep the overlapping ribbon and waistband separate at the tucked end.

    The negative-X bow touches the band at two edges. Welding both creates
    a twisted cycle across the loop. On the opposite bow the inner contact
    is already separate. Split the same corner here without moving either side.
    """
    corner, = np.flatnonzero(length(v-[-.11085607, .65392101, .02059712]) < 1.e-6)
    shells = np.unique(part[(f == corner).any(axis=1)])
    assert len(shells) == 2
    bow = shells[np.argmax(np.bincount(part)[shells])]
    on_fold = (part[:, None] == bow) & (f == corner)
    assert on_fold.sum() == 2
    f[on_fold] = len(v)
    return np.vstack((v, v[corner]))


def boundary_report(v, f, material):
    e, _, _, lone = incidence(f)
    mask = lone[material[lone//3] == 0]
    near = e[mask]
    islands = components(len(v), near)
    for k in np.unique(islands[near[:, 0]]):
        ring = np.unique(near[islands[near[:, 0]] == k])
        print("Open skin", len(ring), (v[ring].min(0)*1000).round(1), (v[ring].max(0)*1000).round(1))


def close_skin(v, f, material, part):
    """Stitch the two missing strips beneath the swim top without capping natural openings."""
    e, _, _, lone = incidence(f)
    skin = lone[material[lone//3] == 0]
    h = v[e[skin]].mean(1)[:, 1]
    # The two degenerate toe triangles have an intermediate point on an
    # otherwise continuous border. Split the adjoining triangle at that point.
    extra = []
    for sign in (-1, 1):
        foot = skin[(h < .02) & (sign*v[e[skin, 0], 0] > 0)]
        i = foot[length(v[e[foot, 0]]-v[e[foot, 1]]).argmax()]
        a, b = e[i]
        mid, = set(e[foot].ravel()) - {a, b}
        c = f[i//3, (i % 3 + 2) % 3]
        f[i//3] = (a, mid, c)
        extra.append((mid, b, c))

        ring = e[skin[(h > .8) & (h < .9) & (sign*v[e[skin, 0], 0] > 0)]]
        assert len(ring) == 20
        next_vertex = dict(ring)
        start = ring[np.abs(v[ring[:, 0], 0]).argmin(), 0]
        chain = [start]
        for _ in range(len(ring)):
            chain.append(next_vertex[chain[-1]])
        end = np.abs(v[chain, 0]).argmax()
        # Follow the outer and inner ordered edge runs and choose the shorter
        # of the two possible bridge diagonals at each step.
        left, right = chain[:end+1], chain[end:][::-1]
        i = j = 1
        extra.append((left[1], start, right[1]))
        while i < len(left)-2 or j < len(right)-2:
            a, b = left[i], right[j]
            if j == len(right)-2 or (i < len(left)-2 and
                    length(v[left[i+1]]-v[b]) <= length(v[right[j+1]]-v[a])):
                i += 1
                extra.append((left[i], a, b))
            else:
                j += 1
                extra.append((right[j], a, b))
        extra.append((left[-1], left[-2], right[-2]))
    print("Added", len(extra), "skin triangles")
    return np.vstack((f, np.int32(extra))), np.pad(material, (0, len(extra))), np.pad(part, (0, len(extra)))


def anatomical_seams(v, f, mat):
    """Mark the garment line, shoulder, underarm, inseam and lateral torso cuts."""
    x, h, front = v[f].mean(1).T
    ax = np.abs(x)
    side = (x > 0).astype(np.int32)
    # The forearms hang alongside the hips. Use connectivity to separate the
    # two close surfaces below the shoulder instead of a spatial plane.
    elbow_zone = (v[:, 1] < .875) & (v[:, 1] > .413)
    e, a, b, _ = incidence(f)
    arm_links = e[elbow_zone[e].all(1) & (mat.repeat(3) == 0)]
    island = components(len(v), arm_links)
    arms = np.unique(island[(np.abs(v[:, 0]) > .145) & (v[:, 1] > .71) & (v[:, 1] < .77)])
    arm = np.isin(island[f], arms).sum(1) >= 2
    arm |= (h > .856) & (h < .992) & (ax > .096+.1*(h-.9))
    leg = h < (.528 + np.clip(ax, .02, .11)*.27)
    mid = np.interp(h, [.5, .59, .65, .71, .81, .91, .99], [0, -.012, -.006, .024, .024, -.007, 0])
    zone = 1 + (front < mid).astype(np.int32)
    zone[leg] = (3 + side)[leg]
    zone[arm] = (5 + side)[arm]
    zone[(h < .066) | (arm & (h < .567))] = 0
    zone[h > .997] = 7
    zone[(h > 1.028) & (front < -.005)] = 8
    zone[(h > 1.047) & (h < 1.112) & (ax > .050)] = 0
    zone[mat != 0] = 0
    cuts = zone[a//3] != zone[b//3]
    seam = [e[a[cuts]]]
    for z in (3, 4, 5, 6, 7):
        border = e[a[cuts & ((zone[a//3] == z) | (zone[b//3] == z))]]
        inside = np.unique(np.sort(edges(f[zone == z])), axis=0)
        def penalize(points):
            width, y, depth = np.abs(points[:, 0]), points[:, 1], points[:, 2]
            if z == 7:
                return width + .5*(depth+.05)
            if z <= 4:
                center = np.interp(y, [.06, .22, .34, .52], [-.025, -.034, -.013, .009])
                return width + .8*np.abs(depth-center)
            return width + .7*np.abs(depth+.005)
        boundary = np.unique(border)
        ys = v[boundary, 1]
        costs = penalize(v[boundary])
        start = boundary[(costs+np.abs(ys-ys.min())*3).argmin()]
        end = boundary[(costs+np.abs(ys-ys.max())*3).argmin()]
        weight = length(v[inside[:, 0]]-v[inside[:, 1]])
        penalty = penalize(v[inside].mean(1))
        weight *= 1+((penalty-penalty.min())/.018)**2
        graph = coo_matrix((weight, inside.T), shape=(len(v), len(v)))
        _, prev = dijkstra(graph, directed=False, indices=start, return_predecessors=True)
        run = [end]
        while run[-1] != start:
            assert prev[run[-1]] >= 0
            run.append(prev[run[-1]])
        seam.append(np.column_stack((run[:-1], run[1:])))
    print("Chart faces", np.bincount(zone))
    return zone, np.vstack(seam)


def prepare(inputs):
    v, f, _, _, _ = source(inputs / "bikini_low.glb")
    high, _, _, _, textures = source(inputs / "bikini_high.glb")
    assert v.shape == (35414, 3) and f.shape == (50200, 3) and len(textures) == 3
    for name, data in zip(("Base", "MR", "N"), textures):
        (OUT / (name + ".jpg")).write_bytes(data)
    offset = (high.max(0)+high.min(0)-v.max(0)-v.min(0))*.5
    offset[1] = 0
    v = (v+offset).astype(np.float64)
    mat, groups = classify(v, f)
    _, ix, idx = np.unique(np.column_stack((v, mat)), axis=0, return_index=True, return_inverse=True)
    material, part = mat[f[:, 0]], groups[f[:, 0]]
    v, f = v[ix], idx[f].astype(np.int32)
    distinct = np.unique(np.sort(f, axis=1), axis=0, return_index=True)[1]
    keep = np.zeros(len(f), bool)
    keep[distinct] = True
    keep &= length(face_vectors(v, f)) > 1.e-11
    # Two backward flaps on the inner edge of the missing strips only share
    # one edge each. Include these corners in the surrounding bridge instead.
    x, h, depth = v[f].mean(1).T
    flaps = ((material == 0) & (np.bincount(part)[part] == 1) & (np.abs(x) < .021)
             & (h > .832) & (h < .843) & (depth > .078) & (face_vectors(v, f)[:, 2] < 0))
    assert flaps.sum() == 2
    keep &= ~flaps
    f, material, part = f[keep], material[keep], part[keep]
    used, remap = np.unique(f.ravel(), return_inverse=True)
    v, f = v[used], remap.reshape(f.shape).astype(np.int32)
    v = separate_fold(v, f, part)
    orient(f, material)
    f, material, part = close_skin(v, f, material, part)
    print("Geometry", v.shape, f.shape, np.bincount(material))
    boundary_report(v, f, material)
    zone, seams = anatomical_seams(v, f, material)
    np.savez(OUT / "Geometry.npz", vertices=v, faces=f, material=material, part=part, zone=zone, seams=seams)


def signed_area(uv):
    a, b, c = uv.transpose(1, 0, 2).astype(np.float64)
    return .5*((b-a)[:, 0]*(c-a)[:, 1]-(b-a)[:, 1]*(c-a)[:, 0])


def charts(f, uv):
    e, i, j, lone = incidence(f)
    s = uv.reshape(-1, 2)
    t = np.roll(uv, -1, axis=1).reshape(-1, 2)
    shared = (s[i] == t[j]).all(1) & (t[i] == s[j]).all(1)
    groups = components(len(f), np.column_stack((i[shared]//3, j[shared]//3)))
    return groups, np.vstack((e[i[~shared]], e[lone]))


def accessories(v, f):
    import xatlas
    atlas = xatlas.Atlas()
    used, inv = np.unique(f.ravel(), return_inverse=True)
    # The tiny hair and garment trims are below the library's default
    # geometric epsilon in source units. Parameterize in millimetres.
    atlas.add_mesh((v[used]*1000).astype("f"), inv.reshape(-1, 3).astype("uint32"))
    opt = xatlas.ChartOptions()
    opt.max_cost = 3.
    opt.max_iterations = 2
    opt.fix_winding = True
    pack = xatlas.PackOptions()
    pack.resolution = 2048
    pack.padding = 1
    atlas.generate(opt, pack)
    mapping, indices, uv = atlas[0]
    assert np.array_equal(used[mapping[indices]], f)
    return uv[indices]


def pack_uv(uv, f, labels, area, density):
    import xatlas
    uv = uv.copy().astype(np.float64)
    a = signed_area(uv)
    scale = np.sqrt(np.bincount(labels, area*density**2) / np.bincount(labels, np.abs(a)))
    lower = np.full((len(scale), 2), np.inf)
    np.minimum.at(lower, labels, uv.min(1))
    uv = (uv - lower[labels, None])*scale[labels, None, None] * 1000
    corner, inv = np.unique(np.column_stack((labels.repeat(3), f.ravel(), uv.reshape(-1, 2))),
                            axis=0, return_inverse=True)
    atlas = xatlas.Atlas()
    atlas.add_uv_mesh(corner[:, 2:].astype("f"), inv.reshape(-1, 3).astype("uint32"),
                      labels[:, None].astype("uint32"))
    pack = xatlas.PackOptions()
    pack.padding = 9
    pack.resolution = SIZE
    atlas.generate(pack_options=pack)
    mapping, indices, result = atlas[0]
    assert np.array_equal(corner[mapping[indices], 1], f)
    print("Atlas", atlas.width, atlas.height, atlas.chart_count, flush=True)
    # Keep edge texels away from the opposite side under wrap sampling.
    return result[indices] * (1.-24./SIZE) + 12./SIZE


def overlap_pairs(uv):
    """Grid broad phase followed by separating axes, allowing shared borders."""
    uv = uv.astype(np.float64)
    lower, upper = uv.min(1), uv.max(1)
    grid = 256
    lo, hi = np.floor(lower*grid).astype(int), np.floor(upper*grid).astype(int)
    width, height = (hi-lo+1).T
    counts = width*height
    indices = np.repeat(np.arange(len(uv)), counts)
    offset = np.arange(len(indices))-np.repeat(counts.cumsum()-counts, counts)
    cells = ((lo[indices, 1]+offset//width[indices])*grid + lo[indices, 0]+offset%width[indices])
    order = np.argsort(cells)
    i = indices[order]
    sorted_cells = cells[order]
    markers = np.flatnonzero(np.r_[True, sorted_cells[1:] != sorted_cells[:-1]])
    j = np.arange(len(i))-np.repeat(markers, np.diff(np.r_[markers, len(i)]))
    a = np.repeat(np.arange(len(i)), j)
    b = a - np.arange(len(a)) + np.repeat(j.cumsum()-j, j)-1
    a, b = i[a], i[b]
    ok = (np.minimum(upper[a], upper[b]) > np.maximum(lower[a], lower[b])).all(1)
    pair = np.unique(np.minimum(a[ok], b[ok])*len(uv)+np.maximum(a[ok], b[ok]))
    a, b = pair//len(uv), pair%len(uv)
    for src, dst in ((0, 1), (1, 0)):
        for k in range(3):
            tri = uv[(a, b)[src]]
            d = tri[:, (k+1) % 3]-tri[:, k]
            n = np.column_stack((-d[:, 1], d[:, 0]))
            m = np.einsum("ijk,ik->ij", tri-tri[:, k:k+1], n)
            q = np.einsum("ijk,ik->ij", uv[(a, b)[dst]]-tri[:, k:k+1], n)
            ok = (np.minimum(m.max(1), q.max(1))-np.maximum(m.min(1), q.min(1))) > 1e-16
            a, b = a[ok], b[ok]
    return np.column_stack((a, b))


def bridge_band(v, f, mat, packed):
    # A four-corner gap between the right cup and band is visible through
    # both layers. Complete the same two-triangle strip found on the left.
    targets = np.array([[.015022, .839379, .090983], [.009180, .838211, .086603],
                        [.009764, .836458, .083390], [.015898, .838211, .087479]])
    distances = length(v[None, :, :]-targets[:, None, :])
    assert distances.min(axis=1).max() < .00001
    ring = distances.argmin(axis=1)
    tri = np.array([[0, 1, 2], [3, 0, 2]])
    patch = ring[tri]
    # Preserve the existing atlas and its margins. Fit this small patch in
    # an unused region, oriented along the direction of the surrounding hem.
    axis = unit(v[ring[1]]-v[ring[0]])
    n = unit(face_vectors(v, patch).sum(0))
    local = (v[ring]-v[ring].mean(0)) @ np.stack([axis, np.cross(n, axis)]).T
    empty = np.ones((SIZE, SIZE), np.uint8)
    for triangle in np.rint(packed*SIZE).astype(np.int32):
        cv2.fillConvexPoly(empty, triangle, 0)
    empty[[0, -1]] = empty[:, [0, -1]] = 0
    clearance = cv2.distanceTransform(empty, cv2.DIST_L2, 5)
    center = np.unravel_index(np.argmax(clearance), clearance.shape)
    assert clearance[center] > length(local).max()*SIZE + 16
    extra = (local[tri]*.8 + np.array(center[::-1])/SIZE).astype(np.float32)
    return np.vstack((f, patch)).astype(np.int32), np.r_[mat, np.int32([1, 1])], np.vstack((packed, extra))


def save_atlas(v, f, mat, packed):
    f, mat, packed = bridge_band(v, f, mat, packed)
    assert len(overlap_pairs(packed)) == 0
    sizes = signed_area(packed)
    labels, seams = charts(f, packed)
    print("Output", labels.max()+1, "islands", float(np.abs(sizes).sum()), "coverage",
          int((sizes < 0).sum()), "negative", int((sizes == 0).sum()), "zero")
    assert packed.min() > 0 and packed.max() < 1 and (sizes != 0).all()
    negative = np.bincount(labels, sizes < 0)
    assert ((negative == 0) | (negative == np.bincount(labels))).all()
    np.savez(OUT / "Atlas.npz", vertices=v, faces=f, material=mat, seams=seams, uv=packed)


def atlas_stage():
    g = np.load(OUT / "Geometry.npz")
    f, mat, zone = (g[k] for k in ("faces", "material", "zone"))
    unwrapped = np.load(OUT / "Unwrap.npz")
    uv, v = unwrapped["uv"], unwrapped["vertices"]
    uv[zone == 0] = accessories(v, f[zone == 0])
    area = .5*length(face_vectors(v, f))
    density = np.choose(mat, [1., .98, .89, 1.45, .5])
    density[zone == 7] = 1.55
    density[(zone == 0) & (mat == 0)] = .91
    a = signed_area(uv)
    uv[a < 0, :, 0] *= -1
    assert (a != 0).all()
    labels, _ = charts(f, uv)
    print("Input islands", labels.max()+1, flush=True)
    for _ in range(4):
        packed = pack_uv(uv, f, labels, area, density)
        pairs = overlap_pairs(packed)
        print("Intersecting UV faces", len(pairs), flush=True)
        if not len(pairs):
            break
        # Isolate only conflicting small accessory faces, leaving the broad
        # anatomical islands intact, then repack and test the whole layout.
        bad = np.unique(pairs.ravel())
        labels[bad] = labels.max() + 1 + np.arange(len(bad))
        _, labels = np.unique(labels, return_inverse=True)
    assert not len(pairs)
    save_atlas(v, f, mat, packed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path.home() / "Downloads")
    parser.add_argument("--blender", type=Path,
                        default=Path("C:/Program Files/Blender Foundation/Blender 5.2/blender.exe"))
    parser.add_argument("stage", choices=("prepare", "pack", "project", "all"), default="all", nargs="?")
    args = parser.parse_args()

    def blender(stage):
        # Fix accumulation order for Mikk tangents near 8-bit rounding boundaries.
        threads = ["--threads", "1"] if stage == "save" else []
        subprocess.run([str(args.blender), "-b", "--factory-startup", *threads, "--python-exit-code", "1",
                        "--python", str(Path(__file__).with_name("BikiniBakeBlender.py")), "--", stage],
                       check=True)
    if args.stage in ("prepare", "all"):
        prepare(args.input)
        blender("unwrap")
    if args.stage in ("pack", "all"):
        atlas_stage()
        blender("save")
    if args.stage in ("project", "all"):
        subprocess.run([sys.executable, str(Path(__file__).with_name("BikiniBakeProject.py")),
                        "--input", str(args.input)], check=True)
