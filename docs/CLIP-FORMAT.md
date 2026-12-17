# Clip format (version 1)

A clip is one folder written by `Surveyor.Recorder`. The C# side is `src/Surveyor.Core/Clip.cs`; the Python side
is `tools/analysis/surveyor/clip.py`. Columns may be added; existing ones are never renamed.

```
recordings/20261217-153000/
  clip.json       manifest
  frames/         000000.jpg, 000001.jpg, ...
  frames.csv      index, t, file, width, height
  poses.csv       t, gx, gy, gz, lx, ly, lz, container, pitch, yaw, roll, fov, flags
  pings.csv       t, key, still, speed_m_s, turn_deg_s
  notes.csv       t, text
  co-driver-runs/ (scratch folder Co-Driver's session code may use; ignore)
```

## Time

`t` is seconds since the clip started, all from one monotonic clock (Stopwatch / QPC).

* **Frames:** the time Windows says the game presented the frame (`SystemRelativeTime`), not when it was saved.
* **Poses:** Co-Driver's stamp for the frame the r_DisplayInfo text was read from (also presentation time).
* **Pings and notes:** when the key went down (checked about 250 times a second). `still` is 1 or 0 as the
  recorder judged it at that moment (blank when not known yet), with the speed and turn rate over the last second.
  The analysis checks stillness again from the poses.

Frames are saved at `frameRateHz` between pings and at `burstRateHz` for `burstSeconds` after each ping key press,
so `t` steps are not even: always use the times, not the frame numbers.

The manifest's `startedUtc` is the wall-clock time of `t = 0`, for reference only.

## clip.json

| Field | Meaning |
|---|---|
| `format` | 1 |
| `startedUtc` | wall clock at t = 0 |
| `surveyorVersion`, `coDriverCommit` | what recorded it (Co-Driver commit = the OCR used) |
| `gameWidth`, `gameHeight` | the game's client area in pixels; the FOV covers this |
| `frameScale` | saved frames are this fraction of the game size (1 = full) |
| `frameRateHz`, `burstRateHz`, `burstSeconds`, `poseRateHz`, `jpegQuality` | settings used |
| `pingKey` | key logged as a ping |
| `fovAxis` | `vertical` (r_DisplayInfo's FOV, as Co-Driver's overlay uses it) |
| `hudNote`, `note` | Co-Driver's HUD-finder note; the person's note |
| `durationSeconds`, `framesWritten`, `framesDropped`, `posesWritten`, `pingsWritten` | written when the clip ends |

## poses.csv

Positions in km. `g*` is r_DisplayInfo's global position, `l*` the zone-local position (the moon or planet's own
frame, centred on the body); either may be empty. Angles in degrees, as r_DisplayInfo shows them; the camera model
is Co-Driver's `ScreenProjection` (X right, Y forward, Z up). `flags` is Co-Driver's `SampleFlags`.

## frames.csv

`width`, `height` are the saved image's size (after `frameScale`). The projection scales with the image, so the
analysis can use the saved size directly.
