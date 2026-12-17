# Milestone 0: recording and measuring the ping

Milestone 0 answers these questions before any GPU code is written:

1. Is the ping an expanding shell around the ship that lights the ground where it meets it?
2. How does it grow: when does it leave the ship after the key press, how fast, does it speed up or slow down,
   and does that change with the ship or radar?
3. How far does it reach, and does its glow show on the ground from altitude?
4. Can its glow be told apart from the scene?

If the answer to 1 is no, the plan in `DESIGN.md` needs rethinking before going further.

## Get the recorder

Download **Surveyor-Recorder-win-x64** from the latest successful run of the `build` workflow (Actions tab) and
unzip it anywhere. It is one `Surveyor.Recorder.exe` plus an `Assets` folder (Co-Driver's OCR glyphs).

## The routine at each spot

1. Start Star Citizen, open the console and type `r_DisplayInfo 3`, just as for Co-Driver.
2. Stay in **first person**, in a ship or vehicle with a clear canopy. The ping fires from the ship, and in third
   person the camera is somewhere else.
3. Start the recorder in a terminal in its folder:

   ```
   Surveyor.Recorder.exe --note "Daymar, hovering 250 m, Prospector"
   ```

   It finds the r_DisplayInfo text the same way Co-Driver does, then starts recording. The status line shows
   **STILL** or **MOVING**.
4. At each heading: **hold still → ping (Tab) → wait for the ring to pass → turn about 60-90° → repeat**. Look
   partly down, not at the horizon. Pings fired while moving or turning are logged but skipped by the per-pixel
   method. F8 marks a moment; F10 or Ctrl+C stops.

Between pings the recorder saves 5 frames a second. For 6 seconds after each ping key press it saves 30 frames
a second (the "burst"). Clips go to `recordings\<date-time>\`. A full-size burst is about 100-200 MB; add
`--scale 0.5` if the disk can't keep up (the status line counts dropped frames).

## Markers

Markers are points with known positions, used as a stopwatch for the ping. Make them as a **Co-Driver route**:
drive to each spot and log it with Co-Driver's mark key, so its position is exact. Good markers:

* sit on open ground, visible from where you will hover or park;
* are spread from near (a few hundred metres) to as far as the ping reaches. Near ones fix when the ping leaves
  the ship, far ones its speed, and the ones in between show whether it speeds up or slows down.

Co-Driver saves the route as `routes\<id>.route.json`; the calibration tool reads that file directly.

### Clips worth recording

| Clip | What it answers |
|---|---|
| Parked on flat ground near your markers, several still pings toward them | The growth curve (calibration) |
| The same with another ship or vehicle | Does the curve change with the radar? |
| Hovering over flat ground at 100 m, 250 m, 500 m, 1 km, 2 km, pinging straight down-ish at each | Range, and whether the glow shows from height: this sets the survey height |
| Hovering over hills, a full turn in steps | The first real terrain |

## Measure it

On any PC with Python 3.11+:

```
cd tools/analysis
pip install -r requirements.txt
```

**1. Look at it.** Check `analysis\ping-0-sheet.jpg` in the clip; lit pixels are painted red:

```
python -m surveyor.timeline path\to\clip
```

If too much or too little is red, copy `mask.example.json` and adjust the HSV range (OpenCV: H 0-179, S and V
0-255) and the `ignore` boxes (HUD, r_DisplayInfo text), then pass `--mask`.

**2. Calibrate from the markers:**

```
python -m surveyor.calibrate path\to\clip [more clips] --markers path\to\markers.route.json
```

It lists each crossing (marker, distance, time), drops markers that lit at the wrong moment (hidden behind a
rock, for example), and prints the fitted curve, e.g.
`R(t) = -36 m +346 m/s*t +30 m/s^2*t^2 (leaves the ship about 0.11 s after the key press); fit error 0.5 m RMS`.
It saves `analysis\calibration.json`. **The curve is only trusted over the range of times the markers covered**,
so place markers as far out as you want to map.

**3. Rebuild:**

```
python -m surveyor.reconstruct path\to\clip --calib path\to\calibration.json --mask mask.json
```

By default it uses the **per-pixel arrival time**: while the camera holds still, each pixel watches one spot on
the ground. The moment it is brightest is when the ping crossed it, and the curve turns that moment into a
distance. Open `analysis\points.ply` in CloudCompare or MeshLab.

Per ping it prints the number of points, their height spread, and how far the camera sits above them. Parked on
flat ground, that height must match the vehicle's eye height. **A wrong curve doesn't make the ground bumpy; it
moves it up or down.**

Before there is a calibration, `--speed 400` (and optionally `--delay 0.1`) gives a first look.
`--method frames` reads the lit band off each frame instead, and also works on pings fired on the move, though
less precisely.

## Report back

Per clip: the fitted curve and its fit error, whether it changed between ships, how far the ping reached and
from what height its glow still showed, the camera height above the rebuilt points on flat ground, and a
contact sheet. Those numbers set the survey height and station spacing.
