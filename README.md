# Interstellar Surveyor

Builds terrain maps for Star Citizen from the radar ping, using the GPU. A local tool for
[Co-Driver](https://github.com/theithiliengaming/uplink), Interstellar eSports' race telemetry app.

**Idea:** the ping is a shell that grows from the ship at a known speed and lights the ground where it meets it.
Each lit pixel is a ray from the camera (position, angles and FOV from `r_DisplayInfo`, read the way Co-Driver
reads them), and the shell's radius at that moment says how far along the ray the ground is. Many pings from many
places build up a height map. Plain screenshots can't do this: a picture doesn't say how far away anything is.

**Status: milestone 0.** The recorder and the analysis tools exist; the ping itself has not been measured yet.
See [docs/DESIGN.md](docs/DESIGN.md) for the whole plan.

| | |
|---|---|
| `src/Surveyor.Core` | Camera model (the inverse of Co-Driver's overlay projection), ray-shell maths, clip format |
| `src/Surveyor.Recorder` | Milestone 0: records game frames, camera pose and ping key presses ([how](docs/M0-RECORDING.md)) |
| `tests/Surveyor.Core.Tests` | Checks the maths against Co-Driver's own projection code |
| `tools/analysis` | Python: look at a ping (`surveyor.timeline`), fit its growth curve from ground markers (`surveyor.calibrate`), rebuild ground points from per-pixel arrival times (`surveyor.reconstruct`) |
| `external/co-driver` | Co-Driver (submodule): its window capture, HUD finder and r_DisplayInfo decoder are reused, not copied |

## Building

Windows, .NET 10 SDK:

```
git clone --recurse-submodules https://github.com/theithiliengaming/Interstellar-Surveyor
dotnet build Surveyor.slnx
dotnet test tests/Surveyor.Core.Tests
```

Already cloned without the submodule: `git submodule update --init`.

The `build` workflow builds, tests and publishes the recorder on every push to `main` and `feature/**`;
the recorder is attached to each run as **Surveyor-Recorder-win-x64**.

Analysis tools (any OS, Python 3.11+): `cd tools/analysis && pip install -r requirements.txt && python -m pytest`.

## Co-Driver's name

Co-Driver was called Uplink until v0.4. Its GitHub repo and code names (`Uplink.*` projects) keep the old name,
so the submodule points at `theithiliengaming/uplink`.
