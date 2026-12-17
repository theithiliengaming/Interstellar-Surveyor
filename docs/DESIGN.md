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
| M0 | Recorder + offline ping measurement ([M0-RECORDING.md](M0-RECORDING.md)) | built, not yet run in the game |
| M1 | One ping rebuilt offline on flat ground (`surveyor.reconstruct`) | tools built and tested on synthetic clips |
| M2 | Live GPU pipeline (D3D11 compute through Vortice.Windows) | |
| M3 | Tiles on disk, viewer, accuracy against driven trails | |
| M4 | Into Co-Driver: Route Map / Nav Map underlay, terrain heights for map-placed points, 3D view | |
| M5 | Upload to the Core, merge surveys from many racers | |

## Things learned so far

* **A wrong ping speed shows up as a height error, not as bumps.** Fired from the camera, every distance scales by
  the same factor, so the ground stays smooth but sits too high or too low. Parked on flat ground, the camera's
  height above the rebuilt points must match the vehicle's eye height; that is the calibration check.
  (Found with the synthetic clip test in `tools/analysis/tests`.)
* **Edge-on ground needs care.** From a car's eye height (about 2 m), one pixel up or down near the horizon moves a
  ground point tens of metres along the ground. Nearer points and higher viewpoints are far more precise; the
  accumulator should weight by the angle the ray meets the ground, not only by range.
