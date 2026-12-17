"""What the ping looks like over time, and how fast it grows.

    python -m surveyor.timeline CLIP [--mask mask.json] [--window 6] [--roi x,y,w,h --distance-m D]

For each ping in the clip it writes, under CLIP/analysis/:
  ping-N-sheet.jpg   the frames after the ping, side by side, with the mask drawn in red
  ping-N.csv         seconds after the ping, lit pixel count, and lit pixels inside the ROI
and prints a short summary.

Timing the speed: park facing something at a known distance (a gate, an outpost, a marker you drove to and
measured), note the distance, ping, and give its rectangle on screen as --roi with --distance-m. The first frame
where the ROI lights up gives the time the shell took to get there.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from .clip import Clip
from .pulse import MaskSettings, mask


def run(clip_dir, mask_file=None, window=6.0, roi=None, distance_m=None, sheet_cols=6, thumb_w=320) -> list[dict]:
    clip = Clip.load(clip_dir)
    settings = MaskSettings.load(mask_file)
    out = Path(clip_dir) / "analysis"
    out.mkdir(exist_ok=True)
    scale = float(clip.manifest.get("frameScale", 1.0))
    results = []
    for n, tp in enumerate(clip.pings):
        before = [f for f in clip.frames if f["t"] < tp]
        after = [f for f in clip.frames if tp <= f["t"] <= tp + window]
        ref = cv2.imread(str(clip.frame_path(before[-1]))) if before else None
        rows, thumbs, first_roi = [], [], None
        for f in after:
            img = cv2.imread(str(clip.frame_path(f)))
            if img is None:
                continue
            m = mask(img, settings, ref, scale)
            lit = int(np.count_nonzero(m))
            lit_roi = None
            if roi:
                x, y, w, h = (int(v * scale) for v in roi)
                lit_roi = int(np.count_nonzero(m[y:y + h, x:x + w]))
                if first_roi is None and lit_roi > 0:
                    first_roi = f["t"] - tp
            rows.append({"dt": f["t"] - tp, "lit": lit, "lit_roi": lit_roi})
            shown = img.copy()
            shown[m > 0] = (0, 0, 255)
            if roi:
                x, y, w, h = (int(v * scale) for v in roi)
                cv2.rectangle(shown, (x, y), (x + w, y + h), (0, 255, 255), 2)
            th = cv2.resize(shown, (thumb_w, int(shown.shape[0] * thumb_w / shown.shape[1])), interpolation=cv2.INTER_AREA)
            cv2.putText(th, f"+{f['t'] - tp:0.2f}s  {lit}px", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            thumbs.append(th)
        with (out / f"ping-{n}.csv").open("w", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=["dt", "lit", "lit_roi"])
            wr.writeheader()
            wr.writerows(rows)
        if thumbs:
            h, w = thumbs[0].shape[:2]
            grid_rows = (len(thumbs) + sheet_cols - 1) // sheet_cols
            sheet = np.zeros((grid_rows * h, sheet_cols * w, 3), np.uint8)
            for i, th in enumerate(thumbs):
                r, c = divmod(i, sheet_cols)
                sheet[r * h:r * h + th.shape[0], c * w:c * w + th.shape[1]] = th
            cv2.imwrite(str(out / f"ping-{n}-sheet.jpg"), sheet)
        res = {"ping": n, "t": tp, "frames": len(rows), "peak_lit": max((r["lit"] for r in rows), default=0),
               "roi_first_lit_s": first_roi}
        if first_roi and distance_m:
            res["speed_m_s"] = distance_m / first_roi
        results.append(res)
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip")
    ap.add_argument("--mask", help="mask settings JSON (see surveyor/pulse.py)")
    ap.add_argument("--window", type=float, default=6.0, help="seconds after each ping to look at")
    ap.add_argument("--roi", help="x,y,w,h in full-size game pixels")
    ap.add_argument("--distance-m", type=float, help="distance to the ROI's object, metres")
    a = ap.parse_args(argv)
    roi = [int(v) for v in a.roi.split(",")] if a.roi else None
    for r in run(a.clip, a.mask, a.window, roi, a.distance_m):
        line = f"ping {r['ping']} at {r['t']:.3f}s: {r['frames']} frames, peak {r['peak_lit']} lit px"
        if r["roi_first_lit_s"] is not None:
            line += f", ROI lit after {r['roi_first_lit_s']:.3f}s"
        if "speed_m_s" in r:
            line += f" -> about {r['speed_m_s']:.0f} m/s (+/- one frame)"
        print(line)


if __name__ == "__main__":
    main()
