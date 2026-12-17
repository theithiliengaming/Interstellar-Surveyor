# Surveyor: notes for Claude

* Windows-only C# (.NET 10) plus Python analysis tools. The cloud workspace has no .NET SDK and no NuGet access:
  **the `build` workflow on GitHub Actions is the compiler**. Push to a `feature/**` branch and read the run.
* `external/co-driver` is Co-Driver (formerly Uplink; repo `theithiliengaming/uplink`, code names `Uplink.*`).
  Reuse its code by project reference or linked source (see `Surveyor.Recorder.csproj`); never copy it in.
  Don't edit files under `external/`; changes to Co-Driver go to its own repo.
* Say "Co-Driver" in anything people read; `Uplink.*` only where it is a code name.
* Camera model: `Surveyor.Core.PingGeometry` must stay the exact inverse of Co-Driver's
  `Uplink.Navigation.ScreenProjection` (tests check it). The Python copy is `tools/analysis/surveyor/geometry.py`;
  change both together.
* Clip format: `docs/CLIP-FORMAT.md`. Add columns, never rename them.
* Branches: `feature/**`, merged to `main` by squash PR. Update `RELEASE-NOTES.md` before tagging a release.
* Python tests: `cd tools/analysis && python -m pytest` (they run here; numpy and OpenCV are enough).
