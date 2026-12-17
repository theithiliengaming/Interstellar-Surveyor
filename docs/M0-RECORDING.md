# Milestone 0: recording and measuring the ping

The goal of milestone 0 is to answer three questions before any GPU code is written:

1. Is the ping an expanding shell around the ship, lighting the ground where the shell meets it?
2. How fast does it grow, and is there a delay between pressing the key and the ping leaving the ship?
3. Can its lit pixels be picked out by colour from the rest of the scene?

If the answer to 1 is no, the plan in `DESIGN.md` needs rethinking before going further.

## Get the recorder

Download **Surveyor-Recorder-win-x64** from the latest successful run of the `build` workflow (Actions tab), unzip
it anywhere. It is one `Surveyor.Recorder.exe` plus an `Assets` folder (Co-Driver's OCR glyphs).

## Record a clip

1. Start Star Citizen, open the console and type `r_DisplayInfo 3`, just as for Co-Driver.
2. Use **first person** (the ping is fired from the ship; in third person the camera is somewhere else).
3. Open a terminal in the recorder's folder and run, for example:

   ```
   Surveyor.Recorder.exe --note "flat ice, New Babbage, Mustang, parked" --seconds 60
   ```

   It finds the r_DisplayInfo text (the same way Co-Driver does), then records.
4. In the game: ping with **Tab** (or set `--ping-key`), a few seconds apart. Press **F8** to mark a moment you want
   to find later. **F10** or Ctrl+C stops.

Clips go to `recordings\<date-time>\`. At the default 15 frames a second and full size, expect roughly
5-10 MB a second; use `--scale 0.5` to save half-size frames for long clips.

### Clips worth recording

| Clip | Why |
|---|---|
| Parked on flat ground (New Babbage ice), 5-6 pings, not moving | The cleanest test: everything should rebuild flat, and the camera's height above it should match the eye height |
| Parked facing something at a known distance (a gate or a marker you drove to: Co-Driver's trip meter gives the distance) | Times the ping: the moment it reaches the object gives the speed |
| Same, with a different ship or vehicle | Does the speed change with the radar? |
| Driving slowly while pinging | Is the shell centred on where it was fired, or does it move with the ship? |
| Hilly ground, parked | The first real terrain |

## Measure it

On any PC with Python 3.11+:

```
cd tools/analysis
pip install -r requirements.txt
```

**1. Find the colour.** Run the timeline with the default mask and look at `analysis/ping-0-sheet.jpg` in the clip:

```
python -m surveyor.timeline path\to\clip
```

Lit pixels are painted red. If too much or too little is red, copy `mask.example.json`, adjust the HSV range
(OpenCV: H 0-179, S and V 0-255) and the `ignore` rectangles (HUD, r_DisplayInfo text), and pass `--mask`.
`min_brighter` keeps only pixels that got brighter than the frame before the ping, which helps a lot when the
ground already has the ping's colour.

**2. Time it.** For the known-distance clip, give the object's rectangle on screen (full-size game pixels) and the
distance:

```
python -m surveyor.timeline path\to\clip --mask mask.json --roi 1250,690,40,30 --distance-m 300
```

It prints when the rectangle first lit and the speed that implies (plus or minus one frame: 1/15 s).

**3. Rebuild.** With the speed:

```
python -m surveyor.reconstruct path\to\clip --mask mask.json --speed 400
```

It prints, for each ping, how many points it rebuilt, how much their height varies, and how far the camera sits
above them. Open `analysis/points.ply` in CloudCompare or MeshLab to look at them.

On flat ground, a good result is a spread of a few metres and a camera height close to the vehicle's real eye
height. **A wrong speed does not make the ground bumpy; it moves it up or down** (all distances scale together),
so a camera height that is, say, 20% too large means the speed is 20% too fast. Use `--delay` if the ping
leaves the ship a moment after the key press.

## Report back

For each clip: the speed you got, whether it changed between ships, the camera height above the rebuilt
points, the spread, and a screenshot of a contact sheet. Those numbers decide milestone 1.
