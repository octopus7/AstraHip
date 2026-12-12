"""Project high-poly GLB colour, material and tangent normals onto the seamed atlas.

The source is a single scanned outer shell. Correspondence uses nearest points
on source triangles, with separate fabric candidates to prevent bleed through
the very narrow space between the garment and skin. All distances refer to
the supplied GLB coordinates, prior to garment clearance and skeletal scaling.
"""
import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

from BikiniBake import OUT, SIZE, SLOTS, length, source, unit


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def interpolate(a, weights):
    return np.einsum("ijk,ij->ik", a, weights)


def rasterize(uv):
    """Rasterize triangle centres. Preserve subpixel islands via one centroid sample."""
    tex = (uv.astype(np.float64)*[SIZE, -SIZE]+[0, SIZE])-.5
    lower = np.ceil(tex.min(1)).astype(int)
    upper = np.floor(tex.max(1)).astype(int)
    widths, heights = np.maximum(upper-lower+1, 0).T
    counts = widths*heights
    owner = np.full(SIZE*SIZE, -1, np.int32)
    weights = np.zeros((len(owner), 3), np.float32)
    for start in range(0, len(uv), 1000):
        numbers = np.arange(start, min(start+1000, len(uv)))
        sizes = counts[numbers]
        face = np.repeat(numbers, sizes)
        offset = np.arange(len(face))-np.repeat(sizes.cumsum()-sizes, sizes)
        x = lower[face, 0]+offset % widths[face]
        y = lower[face, 1]+offset // widths[face]
        p, q, r = tex[face].transpose(1, 0, 2)
        dx, dy = x-p[:, 0], y-p[:, 1]
        ax, ay = (q-p).T
        bx, by = (r-p).T
        det = ax*by-bx*ay
        v, w = (dx*by-dy*bx)/det, (dy*ax-dx*ay)/det
        valid = (v >= 0) & (w >= 0) & (v+w <= 1)
        pixel = (y[valid]*SIZE+x[valid]).astype(np.int32)
        owner[pixel] = face[valid]
        weights[pixel] = np.column_stack((1.-v[valid]-w[valid], v[valid], w[valid]))
    # A few narrow hair/trim strips have no pixel centre. Seed a spare pixel
    # only if no already-sampled face occupies it.
    empty = np.ones(len(uv), bool)
    empty[owner[owner >= 0]] = False
    ix = np.flatnonzero(empty)
    x, y = np.rint(tex[ix].mean(1)).astype(int).T
    pix = y*SIZE+x
    ok = owner[pix] == -1
    owner[pix[ok]] = ix[ok]
    weights[pix[ok]] = 1/3
    return owner, weights


def sample(image, uv):
    # Input glTF UVs and decoded image rows both start at the top.
    h, w = image.shape[:2]
    coords = np.clip(uv*[w, h]-.5, [0, 0], [w-1.001, h-1.001]).astype(np.float32)
    # OpenCV's remap has a 32767 row/column limit.
    n = len(coords)
    field = np.pad(coords, ((0, -n % 512), (0, 0))).reshape(-1, 512, 2)
    return cv2.remap(image, field, None, cv2.INTER_LINEAR).reshape(-1, 3)[:n]


def closest_triangle(p, a, b, c):
    """Closest point barycentrics on a triangle including edge/vertex regions."""
    ab, ac = b-a, c-a
    ap, bp, cp = p-a, p-b, p-c
    d1, d2 = dot(ab, ap), dot(ac, ap)
    d3, d4 = dot(ab, bp), dot(ac, bp)
    d5, d6 = dot(ab, cp), dot(ac, cp)
    va, vb, vc = d3*d6-d5*d4, d5*d2-d1*d6, d1*d4-d3*d2
    denom = np.maximum(va+vb+vc, 1.e-32)
    v, w = vb/denom, vc/denom
    mask = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
    v[mask] = d1[mask]/np.maximum(1.e-20, d1[mask]-d3[mask])
    w[mask] = 0.
    mask = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
    w[mask] = d2[mask]/np.maximum(1.e-20, d2[mask]-d6[mask])
    v[mask] = 0.
    mask = (va <= 0) & (d4 >= d3) & (d5 >= d6)
    w[mask] = (d4[mask]-d3[mask])/np.maximum(1.e-20, d4[mask]-d3[mask]+d5[mask]-d6[mask])
    v[mask] = 1.-w[mask]
    for mask, values in (
            ((d1 <= 0) & (d2 <= 0), (0., 0.)),
            ((d3 >= 0) & (d4 <= d3), (1., 0.)),
            ((d6 >= 0) & (d5 <= d6), (0., 1.))):
        v[mask], w[mask] = values
    return np.stack((1.-v-w, v, w), axis=-1)


class HighSurface:
    def __init__(self, path):
        self.v, self.f, self.n, self.uv, textures = source(path)
        self.base, self.mr, self.normal = (
            cv2.cvtColor(cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
            for data in textures)
        centroids = self.v[self.f].mean(1)
        color = sample(self.base, self.uv[self.f].mean(1)).astype(np.int16)
        r, g, b = color.T
        h = centroids[:, 1]
        fabric = (h > .50) & (h < .99) & (b > 128) & (r-b < 35) & (g-b < 18)
        hair = (h > 1.024) & (r < 116) & (g < 77)
        self.groups = []
        for mask in (~fabric, fabric, hair, h > 1.025):
            lookup = np.flatnonzero(mask).astype(np.int32)
            self.groups.append((lookup, cKDTree(centroids[lookup])))
        print("Source triangle candidates", [len(a) for a, _ in self.groups], flush=True)

    def project(self, positions, low_n, low_t, signs, material):
        lookup, tree = self.groups[min(material, 3)]
        _, ids = tree.query(positions, 7, workers=8)
        tri = self.f[lookup[ids]]
        a, b, c = self.v[tri].transpose(2, 0, 1, 3)
        bary = closest_triangle(positions[:, None, :], a, b, c)
        projected = a*bary[:, :, :1]+b*bary[:, :, 1:2]+c*bary[:, :, 2:]
        delta = projected-positions[:, None, :]
        dist2 = dot(delta, delta)
        align = dot(unit(np.cross(b-a, c-a)), low_n[:, None, :])
        # Prefer the same side of closely spaced layers and minimize lateral
        # drift; at an edge the nearest clamped point is still a valid sample.
        cost = dist2 - .35*dot(delta, low_n[:, None, :])**2 + 2.e-7*(1.-align)**2
        selection = (np.arange(len(positions)), np.argmin(cost, axis=1))
        faces = tri[selection]
        weights = bary[selection]
        source_uv = self.uv[faces]
        uv = interpolate(source_uv, weights)
        color = sample(self.base, uv)
        orm = sample(self.mr, uv)
        orm[:, 0] = 255  # glTF does not specify an occlusion texture here.

        # Decode the source normal in its own tangent basis and transform via
        # model space into the actual low-poly MikkTSpace at each texel.
        high_n = unit(interpolate(self.n[faces], weights))
        p, q, r = self.v[faces].transpose(1, 0, 2)
        du = (source_uv[:, 1]-source_uv[:, 0])*np.float32([1., -1.])
        dv = (source_uv[:, 2]-source_uv[:, 0])*np.float32([1., -1.])
        handed = np.sign(du[:, 0]*dv[:, 1]-du[:, 1]*dv[:, 0])[:, None]
        direction = ((q-p)*dv[:, 1:]-(r-p)*du[:, 1:])*handed
        high_t = unit(direction-dot(direction, high_n)[:, None]*high_n)
        high_b = np.cross(high_n, high_t)*handed
        normal = sample(self.normal, uv).astype(np.float32)/127.5-1.
        world = unit(high_t*normal[:, :1]+high_b*normal[:, 1:2]+high_n*normal[:, 2:])
        low_b = np.cross(low_n, low_t)*signs[:, None]
        ts = np.column_stack((dot(world, low_t), dot(world, low_b), dot(world, low_n)))
        # No matching outward surface exists for the inside of garment,
        # hair and mouth shells. Use their geometric normal there.
        ts[(ts[:, 2] < .20) | (dist2[selection] > .007**2)] = (0., 0., 1.)
        encoded = np.clip(np.rint((unit(ts)+1.)*127.5), 0., 255.).astype(np.uint8)
        return color, orm, encoded, np.sqrt(dist2[selection])


def write(name, pixels):
    array = pixels.reshape(SIZE, SIZE, -1)
    if array.shape[2] == 3:
        array = cv2.cvtColor(array, cv2.COLOR_RGB2BGR)
    assert cv2.imwrite(str(OUT / (name+".png")), array, [cv2.IMWRITE_PNG_COMPRESSION, 3])


def clean_swim(base, normal, slots):
    """Limit the cleanup to the actual fabric, leaving skin and face detail untouched."""
    fabric = slots == 2
    pix = np.flatnonzero(fabric)
    color = base[pix].astype(np.float32)
    r, g, b = color.T
    # Blended boundary pixels in the source JPEG can carry the skin colour
    # into a narrow white strap. Sample clean fabric adjacent to that border.
    contamination = np.maximum.reduce(((r-b-6.)/11., (179.-b)/20., (g-b-4.)/9.))
    blend = np.clip(contamination, 0., 1.)
    donors = pix[blend == 0]
    mask = np.ones(len(base), np.uint8)
    mask[donors] = 0
    _, lut = cv2.distanceTransformWithLabels(mask.reshape(SIZE, SIZE), cv2.DIST_L2, 5,
                                             labelType=cv2.DIST_LABEL_PIXEL)
    adjacent = base[donors[lut.ravel()[pix]-1]].astype(np.float32)
    repaired = color+(adjacent-color)*blend[:, None]
    base[pix] = np.rint(repaired).astype(np.uint8)

    # The low and high trim have different thicknesses. Suppress grazing
    # normals on the rolled hems and filter only within this material.
    n = normal[pix].astype(np.float32)/127.5-1.
    weight = np.clip((n[:, 2]-.35)/.55, 0., 1.)*(1.-.6*blend)
    slopes = np.zeros((len(base), 2), np.float32)
    slopes[pix] = n[:, :2]*weight[:, None]
    smooth = cv2.GaussianBlur(slopes.reshape(SIZE, SIZE, 2), (5, 5), .85).reshape(-1, 2)
    n[:, :2] = .22*slopes[pix]+.48*smooth[pix]
    n[:, 2] = np.sqrt(np.maximum(0., 1.-dot(n[:, :2], n[:, :2])))
    normal[pix] = np.rint((n+1.)*127.5).astype(np.uint8)
    print("Cleaned boundary samples", int((blend > 0).sum()), flush=True)


def clean_contacts(base, normal, slots, owner, bary, reference, zones):
    """Fill skin obscured by the source suit and fingers from nearby clean skin.

    The high surface merges the hands, ties and thighs at contact. Those
    occluded regions become visible once the skeleton moves the arms away.
    Work in 3D so donors and falloff remain continuous across UV seams.
    """
    def at(ids):
        return interpolate(reference[owner[ids]], bary[ids])

    height = reference[:, :, 1].mean(1)
    hands = (zones == 0) & (height > .425) & (height < .568)
    body = (zones >= 1) & (zones <= 6) & (height > .388)
    ids = np.flatnonzero((slots == 1) & body[owner])
    points = at(ids)
    cloth = cKDTree(at(np.flatnonzero(slots == 2)[::5]))
    fingers = cKDTree(at(np.flatnonzero((slots == 1) & hands[owner])[::4]))
    d1, _ = cloth.query(points, workers=8, distance_upper_bound=.020)
    d2, _ = fingers.query(points, workers=8, distance_upper_bound=.030)
    # Hands at the thigh and the forearm near the waist occlude an entire
    # strip of the source, including the region between the two hanging ties.
    forearm = ((zones == 5) | (zones == 6)) & (height < .72)
    wrists = cKDTree(at(np.flatnonzero((slots == 1) & forearm[owner])[::5]))
    wrist_dist, _ = wrists.query(points, workers=8, distance_upper_bound=.035)
    d2 = np.minimum(d2, wrist_dist)
    d2[zones[owner[ids]] >= 5] = np.inf
    # Keep a feathered transition beyond the widths of the merged surfaces.
    a = np.clip(np.maximum((.010-d1)/.005, (.029-d2)/.014), 0., 1.)
    a = (a*a*(3.-2.*a)).astype(np.float32)
    r, g, b = base[ids].astype(np.int16).T
    valid = (a == 0.) & (r > 151) & (g > 94) & (r-b > 53) & (r-g > 32) & (b < 152)
    donors = np.flatnonzero(valid)
    repair = np.flatnonzero(a > 0.)
    # Smoothly extend colour over the merged regions using a normalized
    # spatial convolution. A nearest-neighbour fill would leave a ridge
    # where samples from the opposite sides of a finger meet.
    coords = (points-points.min(0))/.0025
    shape = tuple(np.ceil(coords.max(0)).astype(int)+1)
    donor_bins = np.ravel_multi_index(np.rint(coords[donors]).astype(int).T, shape)
    def field(values=None):
        samples = np.bincount(donor_bins, weights=values, minlength=np.prod(shape))
        smooth = gaussian_filter(samples.reshape(shape).astype(np.float32), sigma=5., mode="constant")
        return map_coordinates(smooth, coords[repair].T, order=1)

    support = field()
    donor_color = np.column_stack([field(c) for c in base[ids[donors]].T])
    donor_color /= np.maximum(1.e-6, support[:, None])
    donor_color[support <= 1.e-6] = np.median(base[ids[donors]], axis=0)
    alpha = a[repair, None]
    pixels = ids[repair]
    base[pixels] = np.rint(base[pixels]*(1.-alpha)+donor_color*alpha).astype(np.uint8)
    slope = normal[pixels].astype(np.float32)/127.5-1.
    slope[:, :2] *= 1.-alpha
    slope[:, 2] = np.sqrt(np.maximum(0., 1.-dot(slope[:, :2], slope[:, :2])))
    normal[pixels] = np.rint((slope+1.)*127.5).astype(np.uint8)
    print("Reprojected skin contacts", len(repair), flush=True)


def channel_stats(base, orm, indices):
    color = base[indices].astype(np.float32)/255.
    linear = np.where(color <= .04045, color/12.92, ((color+.055)/1.055)**2.4)
    return {
        "pixels": len(indices),
        "srgb8_median": np.median(base[indices], axis=0).tolist(),
        "srgb8_mean": base[indices].mean(axis=0).round(3).tolist(),
        "linear_mean": linear.mean(axis=0, dtype=np.float64).round(5).tolist(),
        "roughness_mean": round(float(orm[indices, 1].mean()/255.), 5),
    }


def finish(base, orm, normal, slots, report, owner, bary, reference, zones):
    write("BaseColorRaw", base)
    write("NormalRaw", normal)
    clean_swim(base, normal, slots)
    clean_contacts(base, normal, slots, owner, bary, reference, zones)
    report["Skin"].update(channel_stats(base, orm, np.flatnonzero(slots == 1)))
    report["Swim"].update(channel_stats(base, orm, np.flatnonzero(slots == 2)))
    covered = slots != 0
    # Extend the closest real surface sample into each UV gutter. Keep the
    # coverage and slot masks unpadded for later edits and projection.
    d, labels = cv2.distanceTransformWithLabels((~covered).reshape(SIZE, SIZE).astype(np.uint8),
                                                cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    fill = np.flatnonzero((d.ravel() <= 20.) & ~covered)
    neighbour = np.flatnonzero(covered)[labels.ravel()[fill]-1]
    for name, pixels in (("BaseColor", base), ("ORM", orm), ("Normal", normal)):
        pixels[fill] = pixels[neighbour]
        write(name, pixels)
    (OUT / "BakeReport.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def project(path):
    start = time.monotonic()
    data, raw = np.load(OUT / "Atlas.npz"), np.load(OUT / "Geometry.npz")
    frames = np.load(OUT / "Frames.npz")
    f, mat, uv = data["faces"], data["material"], data["uv"]
    reference = raw["vertices"][f].astype(np.float32)
    normals = frames["normals"].reshape(-1, 3, 3).astype(np.float32)
    tangents = frames["tangents"].reshape(-1, 3, 3).astype(np.float32)
    signs = frames["signs"].reshape(-1, 3)[:, 0]
    owner, bary = rasterize(uv)
    covered = owner >= 0
    slots = np.where(covered, mat[owner]+1, 0).astype(np.uint8)
    write("Coverage", covered.astype(np.uint8)*255)
    write("MaterialID", slots)
    print("Rasterized", covered.sum(), "samples", round(time.monotonic()-start, 2), flush=True)
    high = HighSurface(path)
    base = np.zeros((len(owner), 3), np.uint8)
    orm = np.full_like(base, (255, 188, 0))
    normal = np.full_like(base, (128, 128, 255))
    distance = np.zeros(len(owner), np.float32)
    report = {}
    for material, slot in enumerate(SLOTS):
        indices = np.flatnonzero(slots == material+1)
        for i in range(0, len(indices), 100000):
            pix = indices[i:i+100000]
            face, weights = owner[pix], bary[pix]
            p = interpolate(reference[face], weights)
            n = unit(interpolate(normals[face], weights))
            t = interpolate(tangents[face], weights)
            t = unit(t-n*dot(t, n)[:, None])
            base[pix], orm[pix], normal[pix], distance[pix] = high.project(p, n, t, signs[face], material)
            if i % 1000000 == 0:
                print(slot, i, len(indices), round(time.monotonic()-start, 1), flush=True)
        report[slot] = channel_stats(base, orm, indices)
        report[slot]["distance_p50_95_99"] = np.percentile(distance[indices], [50, 95, 99]).round(6).tolist()
        print(slot, report[slot], flush=True)
    zones = np.pad(raw["zone"], (0, len(f)-len(raw["zone"])))
    finish(base, orm, normal, slots, report, owner, bary, reference, zones)
    print("Projection complete", round(time.monotonic()-start, 2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path.home() / "Downloads")
    project(parser.parse_args().input / "bikini_high.glb")
