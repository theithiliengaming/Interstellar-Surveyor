# Surveyor design

The full design draft lives in the Interstellar eSports project notes (`surveyor-design.md`); this is the part
the code depends on.

## Pipeline (target)

1. **Capture** the game window with Windows.Graphics.Capture (Co-Driver's session code). Frames arrive as Direct3D 11
   textures already on the GPU.
2. **Pose** from r_DisplayInfo with Co-Driver's HUD finder and decoder, matched to each frame's presentation time.
3. **Ping timing:** the ping key press, plus a measured delay and expansion speed.
4. **GPU pass 1 - pulse mask:** a compute shader keeps pixels in the ping's colour range, skipping the HUD.
5. **GPU pass 2 - rays to points:** each pulse pixel's ray meets the ping's shell (`PingGeometry`).
6. **GPU pass 3 - accumulate:** points add into a height grid (sum, sum of squares, count per cell; nearer counts more).
7. **Store** per-body tiles (cube-sphere quadtree, 256 x 256 cells, about 10 m cells to start).
8. **Raw log** of each ping's pose and pulse pixels, so surveys can be rebuilt when calibration improves.

## Milestones

| | | Status |
|---|---|---|
| M0 | Recorder (burst capture, STILL indicator) + offline ping measurement ([M0-RECORDING.md](M0-RECORDING.md)) | built, not yet run in the game |
| M1 | Growth curve from markers (`surveyor.calibrate`), per-pixel arrival rebuild (`surveyor.reconstruct`) | built; tested on synthetic stations |
| M2 | Live GPU pipeline (D3D11 compute through Vortice.Windows) | |
| M3 | Tiles on disk, viewer, accuracy against driven trails | |
| M4 | Into Co-Driver: Route Map / Nav Map underlay, terrain heights for map-placed points, 3D view | |
| M5 | Upload to the Core, merge surveys from many racers | |

## Survey routine

Station by station: fly to a point above the ground, hold still, ping at each heading (turning 60-90° between
pings, never during one), move on with overlap. Stations will come from a planner over a chosen area, exported
as a Co-Driver route so the Nav Map guides the flying.

## Measuring depth

* **Growth curve R(t)** is fitted from ground markers (a Co-Driver route) rather than assumed: each marker is put
  on screen with the recorded pose, and the moment the crest crosses it gives one (time, distance) pair. A
  quadratic covers the delay before the ping leaves and any speeding up or slowing down. It is only trusted over
  the time range the markers covered.
* **Per-pixel arrival time:** while the camera holds still, each pixel sees one ground spot; its brightness peak
  (refined between frames with a parabola) is when the crest passed, and R(t) at that moment is the distance.
  On a synthetic station (250 m up, hills of about 40 m, 480x270 frames) this rebuilds the ground to 0.4 m
  median error, and the calibration recovers a 0.1 s launch delay, 350 m/s and 30 m/s^2 from nine markers.
* Marker timing uses a 3x3 patch mean at the marker: a larger patch max catches the crest on nearby ground and
  smeared the timing by up to 18 m in tests.

## Things learned so far

* **A wrong ping speed shows up as a height error, not as bumps.** Fired from the camera, every distance scales by
  the same factor, so the ground stays smooth but sits too high or too low. Parked on flat ground, the camera's
  height above the rebuilt points must match the vehicle's eye height; that is the calibration check.
  (Found with the synthetic clip test in `tools/analysis/tests`.)
* **Edge-on ground needs care.** From a car's eye height (about 2 m), one pixel up or down near the horizon moves a
  ground point tens of metres along the ground. Nearer points and higher viewpoints are far more precise; the
  accumulator should weight by the angle the ray meets the ground, not only by range.
