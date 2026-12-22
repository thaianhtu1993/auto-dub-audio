# Validation record · 2026-12-22

## Measured in the WSL2 sandbox

- Python 3.14.4, FFmpeg N-47683 and ffprobe N-66595 from a local tool cache. With DUB_LONG_TEST=1, unittest discovered 50 tests. 49 passed and one HTTP integration test was skipped.
- Synthetic 31-second and 310-second movies with two original audio tracks and a subtitle. A deterministic test tone stood in for speech. Checks included a near-end excerpt, a 300-second preview, interruption, clip reuse, 880 Hz track selection, MKV defaults, preserved source hashes and identical original packet hashes after packaging.
- The 30-second audio fixture checked source timing, ducking, recovery and peak values. The test suite also covered conflicting speech, shifted subtitles and auditioning distinct segments sharing one start.
- Node 26.10.0, Vite 7.3.6 and Vitest 3.2.7. Three mocked UI tests passed and the production build passed. A separate clean Linux x64 build and test passed after npm install --offline --ignore-scripts from cached tarballs. The original lockfile lacked Windows binaries. After restoring the optional platform entries, an npm ci dry run for Windows x64 selected Rollup MSVC and esbuild. A clean Linux install with lifecycle scripts disabled passed all four UI tests and the production build.

## Still open

- No pip, FastAPI or HTTPX in this sandbox. PyPI resolution and local ports were unavailable. Run the HTTP test after installing test dependencies. Verify browser audio seeking, progress reconnect and actual playback. SSE reconnect returns the latest status snapshot.
- The [VieNeu adapter](voices.md) has only been exercised with mocks. Check the real model cache, offline speech, device selection and audio quality. The simulated memory retry changes a batch limit for a single input. It may not reduce peak VRAM.
- A simultaneous start with no speech window requires retiming or combining lines in the source SRT. The app preserves the original and refuses to silently omit that speech.
- Test on the home RTX 3070 with networking disconnected. Compare presets on a five-minute dialogue and action scene, then a full film. Record software and model revisions, settings, elapsed time, memory, available temperature readings, retries and warnings. Check sync near the beginning, middle and end. Verify the M4A in an external player and switch MKV tracks.

## Desktop follow-up

The Windows host, native file selection, shortcut installer and manual Windows workflow were added after the initial report. Linux tests cover the file selection boundary and mocked desktop controls. Windows installation, WebView2 startup, HTTP integration, voice download and real audio generation still need [Windows acceptance testing](windows.md).
