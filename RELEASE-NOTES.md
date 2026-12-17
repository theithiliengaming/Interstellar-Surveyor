# Release notes

## Unreleased (milestone 0)

**New**
* `Surveyor.Recorder.exe`: records radar-ping test clips: whole game frames, the camera pose read from
  r_DisplayInfo by Co-Driver's own HUD finder and decoder, ping key presses (Tab by default) and marked moments
  (F8). See `docs/M0-RECORDING.md`.
* Recorder: 5 frames a second normally and 30 for 6 seconds after each ping (`--burst-fps`, `--burst-seconds`);
  a STILL / MOVING indicator, also logged with every ping.
* `surveyor.calibrate`: fits the ping's growth curve from ground markers in a Co-Driver route file.
* `surveyor.reconstruct`: per-pixel arrival time (default) for pings fired while holding still; `--calib` or
  `--speed`.
* Analysis tools (`tools/analysis`): `surveyor.timeline` shows what the ping lights frame by frame and times it
  against an object at a known distance; `surveyor.reconstruct` rebuilds ground points from a clip and a speed.
