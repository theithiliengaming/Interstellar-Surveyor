# Release notes

## Unreleased (milestone 0)

**New**
* `Surveyor.Recorder.exe`: records radar-ping test clips: whole game frames, the camera pose read from
  r_DisplayInfo by Co-Driver's own HUD finder and decoder, ping key presses (Tab by default) and marked moments
  (F8). See `docs/M0-RECORDING.md`.
* Analysis tools (`tools/analysis`): `surveyor.timeline` shows what the ping lights frame by frame and times it
  against an object at a known distance; `surveyor.reconstruct` rebuilds ground points from a clip and a speed.
