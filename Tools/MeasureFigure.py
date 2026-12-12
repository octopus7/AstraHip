"""Measure projected slopes from a registered clay, depth and normal turnaround.

Run with Python, NumPy and Pillow. The mesh generator consumes the numerical
samples in Art/Figure. It does not depend on the location of the original PNGs.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image


def samples(clay, depth, normal, axis):
    # Horizontal samples from the model centerline to the outer thigh.
    # Axes fall between two pixels. Mirror the horizontal normal component.
    def side(a, sign):
        right = a[528:1176,axis:axis+160]
        left = a[528:1176,axis-160:axis][:,::-1]
        return (right+sign*left)*.5

    light = side(clay,1)
    distance = side(depth,1)
    h = side(normal[:,:,0],-1)
    v = side(normal[:,:,1],1)-127.5
    facing = side(normal[:,:,2],1)-127.5

    # A six-pixel baseline reduces banding in the depth signal. It is a
    # relative pass, so only gradients, never absolute coordinates, are used.
    def gradient(a):
        padded = np.pad(a,3,mode="reflect")
        return np.stack([padded[3:-3,6:]-padded[3:-3,:-6],
                         padded[:-6,3:-3]-padded[6:,3:-3]],axis=-1)/6.

    coarse = gradient(distance)*8.25/6.7
    norm_slope = -np.stack((h,v),axis=-1)/np.maximum(facing[:,:,None],52.)
    confidence = (np.clip((facing-45)/40,0,1) * np.clip((distance-115)/44,0,1)
                  * np.clip(2.-np.linalg.norm(gradient(light),axis=-1)/8.,0,1))
    confidence *= np.clip(3.-np.linalg.norm(coarse,axis=-1),0,1)
    # Downsample to two-pixel spacing after suppressing unreliable edges.
    def pool(a):
        return a.reshape(324,2,80,2,-1).mean(axis=(1,3))
    w = confidence[:,:,None]
    slopes = pool(w*(.84*norm_slope+.16*coarse))/np.maximum(pool(w),1.e-6)
    return np.round(1024*np.concatenate((slopes,pool(w)),axis=2)).astype(np.int16)


def compare(depth, studies):
    """Compare projected envelopes with SolidStudy's orthographic cameras."""
    with Image.open(studies/"Solid_Model.png") as src:
        clay = np.asarray(src.convert("L"))
    if clay.shape != (1092,2424):
        raise ValueError("Render SolidStudy.py at full resolution before comparison")

    def span(mask):
        ids = np.flatnonzero(mask)
        return int(ids[-1]-ids[0]+1)

    def width(row,center):
        # The reference arms are disjoint from the trunk in both of these
        # views. Only include runs reaching the inner 5 cm on either side.
        mask = depth[row,center-150:center+150]>70
        transitions = np.diff(np.r_[0,mask,0])
        runs = [(a,b) for a,b in zip(np.where(transitions==1)[0],np.where(transitions==-1)[0])
                if a<192 and b>108 and b-a>3]
        return (runs[-1][1]-runs[0][0])/8.25

    def measured(z,center):
        row = round(len(clay)/2+(76.25-z)*15)
        axis = round(clay.shape[1]/2+center*15)
        return span(clay[row,axis-297:axis+297]>70)/15.

    rows = []
    for z in range(41,113):
        row = round(1479.75-z*8.25)
        target = .5*(width(row,340)+width(row,2380))
        profile = span(depth[row,1580:1820]>70)/8.25
        rows.append([z,target,measured(z,-60),profile,measured(z,20)])
    data = np.asarray(rows)
    errors = np.mean(np.abs(data[:,[1,3]]-data[:,[2,4]]),axis=0)
    report = dict(height_assumption_cm=170,reference_px_per_cm=8.25,render_px_per_cm=15,
                  note="Projected envelopes only. The side reference includes the arm.",
                  mean_absolute_width_difference_cm=round(float(errors[0]),3),
                  mean_absolute_profile_difference_cm=round(float(errors[1]),3),
                  columns_cm=["z","reference_width","model_width","reference_profile","model_profile"],
                  sections=data.round(3).tolist())
    (studies/"Comparison.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print("Mean absolute difference, front and side (cm)",errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for role in ("solid","depth","normal"):
        parser.add_argument(role, type=Path)
    parser.add_argument("--compare",action="store_true",help="Measure the finished four-view clay render only")
    args = parser.parse_args()
    def read(path,mode):
        with Image.open(path) as src:
            if src.size != (2720,1530):
                raise ValueError(f"Unexpected reference size {src.size}")
            return np.asarray(src.convert(mode),dtype=np.float32)
    images = (read(args.solid,"L"),read(args.depth,"L"),read(args.normal,"RGB"))
    if args.compare:
        compare(images[1],Path(__file__).resolve().parents[1]/"Art"/"Studies")
        raise SystemExit(0)
    output = Path(__file__).resolve().parents[1]/"Art"/"Figure"/"ReferenceSlopes.npz"
    np.savez_compressed(output, front=samples(*images,340), back=samples(*images,2380))
    print(output,output.stat().st_size)
