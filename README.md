# auto-dub-audio · Auto Thuyết Minh

A local, single-user Vietnamese narration studio for WSL2. Select a movie and an already translated UTF-8 SRT. Listen to a narrator, edit spoken lines, preview the mix and export an M4A or MKV. Original dialogue stays audible under the narrator. See [validation status](docs/validation.md) before relying on the voice adapter.

## Clone the project

```bash
git clone https://github.com/thaianhtu1993/auto-dub-audio.git
cd auto-dub-audio
```

## First run

Use a WSL2 Linux shell in the repository root. Start with Python 3.11 with venv and pip, Node 22.12+ with npm, and FFmpeg with ffprobe, AAC, libx264 and the amultiply filter on PATH. Use a Linux project directory for scratch I/O. Package installation and initial model preparation need internet access.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test,voice]'
(cd frontend && npm install && npm run build)
DUB_DEVICE=cpu python -m backend.adapters.vieneu
DUB_DEVICE=cpu python tests/voice_check.py
```

Play the WAV printed by the last command. Repeat that check offline before rendering. If it fails, see [voice setup and GPU options](docs/voices.md). The UI can be built and started without the voice extra or model, but narration requires a prepared voice.

Set these paths to existing local media and a writable destination. Use trusted standalone movies and subtitles. The file browser stays under DUB_INPUT. Windows drives are available as paths such as /mnt/d/Movies.

```bash
export DUB_INPUT=/mnt/d/Movies
export DUB_OUTPUT=/mnt/d/Movies/Dubbed
export DUB_HOME="$HOME/.cache/auto-dub"
python -m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000
```

Open [the studio](http://127.0.0.1:8000) from Windows. Use one server process. To force the CPU adapter set DUB_DEVICE=cpu before launch. DUB_HOME stores SQLite and project audio caches. The voice catalog and model cache have separate paths documented in the voice guide. Keep the same settings across restarts.

## Make a mix

1. Choose **Browse files**, pick the movie and subtitle, then open the project. If the SRT is out of sync, adjust its offset in milliseconds. Positive values delay speech. Invalid cues must be corrected before processing.
2. Select the original audio track, a narrator and a line. Audition it. Consecutive subtitle fragments may share one spoken segment. A spoken edit changes the narration only.
3. Preview 30 seconds or five minutes. Audio previews skip video decoding. Export an MKV clip for a sync check in an external player. The clip ends at the movie boundary if less time remains.
4. If speech overruns its slot, shorten the indicated spoken text or raise the speed limit. Resolve conflicts before the full render. Change the original volume to adjust how much background is audible during speech.
5. Generate the full mix. The M4A contains narration and background. Load it as an external audio track or enable the MKV option for a selectable mix alongside the original tracks. Full MKV requires compatible streams. Its video is copied. A preview clip may encode only its selected range.
6. Keep the server running during processing. Pause and cancellation take effect at stage boundaries. Resume reuses completed clips. Reopen the same browser origin after a restart. Clearing a project's cache removes previews and reusable clips while retaining published files.

Exports use exclusive hard links from temporary files in the destination directory. If the mounted drive rejects hard links, choose a Linux output folder. Existing names receive a numeric suffix. Keep enough room for the original movie size plus audio when making a complete MKV.

## Development

```bash
python -m unittest discover -v
DUB_LONG_TEST=1 python -m unittest -v tests.test_acceptance
(cd frontend && npm test && npm run build)
```

Tests use generated media and a test-only tone. No movie or trained model is committed. HTTP tests require the test dependencies. See [agent guidance](AGENTS.md), [design](docs/superpowers/specs/2026-12-22-auto-thuyet-minh-design.md) and [implementation plan](docs/superpowers/plans/2026-12-22-auto-thuyet-minh.md).
