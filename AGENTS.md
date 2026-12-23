# Auto Thuyết Minh contributor guide

## Product decisions

Build a local, offline Python app with FastAPI and a React/TypeScript UI. Process one movie and one translated SRT at a time. Target WSL2, support CPU development and test CUDA on an RTX 3070 with 8 GB VRAM.

The first release uses one narrator per movie. Let users preview and choose from a library of Vietnamese voices. Show available accents and male/female labels from the voice catalog. Save the selected voice by stable ID. VieNeu-TTS is a candidate pending listening and hardware tests.

Save Voice Expression per project. Standard preserves existing pacing. Natural and Cinematic adjust tempo after synthesis within timing limits.

Keep previews audio-first. Play 30 seconds or five minutes of mixed audio from the selected cue without decoding video. Export that range as an optional standalone MKV for external playback. Only preview clips may transcode video for accurate cuts. Do not embed a video player.

Produce a full-length M4A mix by default. Lower the original soundtrack smoothly during narration and restore it during gaps. Optionally package the same mix in a new MKV with the original video, original audio and subtitles. Never overwrite source files or re-encode video for this export.

## Where changes belong

Use these responsibilities as a map when adding code. Create modules as needed.

| Location | Responsibility |
| --- | --- |
| `frontend/` | File selection, voice previews, settings, job progress and playback |
| `backend/api/` | Validate requests, start jobs and expose status and results |
| `backend/jobs/` | Coordinate stages, cancellation, progress, caching and resume |
| `backend/core/` | Typed data, subtitle cleanup, grouping, voice assignment and timing rules |
| `backend/adapters/` | TTS providers, FFmpeg, storage and hardware detection |
| `tests/` | Small fixtures, unit tests and end-to-end checks |

Keep dependencies pointing toward the core. Core logic must run without FastAPI, a database, FFmpeg, model downloads or a GPU. Pass provider implementations into jobs explicitly. Keep long-running work outside HTTP handlers. Share the same pipeline for previews and full renders.

## Keep full dubbing possible

Follow the data through these stages.

1. Parse cues with stable IDs, original text and absolute start/end times in integer milliseconds. Preserve source IDs when grouping cues into speech segments. Keep normalized speech text separate from display text.
2. Assign a voice to each segment. Today every segment uses the selected narrator. Keep optional speaker identity separate from voice ID so future character assignments can reuse this step. Never assume an SRT identifies speakers.
3. Synthesize speech from text, voice ID and settings. Return a clip and its measured duration. Keep provider-specific types and device selection inside the adapter.
4. Schedule clips against the original timeline. Use actual clip durations, flag unresolved overlaps or rushed lines and avoid shifting all later cues. Auto timing can move a line by up to 250 ms into measured silence while respecting the speed cap. Collect unresolved lines for review before mixing. Keep timing decisions independent of the TTS provider.
5. Render the scheduled speech separately from the background. Drive ducking from scheduled speech intervals. Future dialogue replacement can supply a music-and-effects track and a different mixing policy without changing synthesis or export.
6. Export from the finished mix. Changing the output container must reuse the mix. Changing ducking must reuse synthesized clips. Include provider, model version, voice, text and synthesis settings in clip cache keys.

Defer speaker identification, dialogue separation and multi-character controls until requested. Avoid speculative plugin frameworks.

## Keep changes easy to review

- Read the relevant code and tests first. Keep each change focused on one behavior. Follow existing conventions and avoid unrelated rewrites.
- Use descriptive names with units, typed Python boundaries and explicit TypeScript types. Keep one source of truth for defaults. Explain non-obvious timing and audio decisions in comments.
- Report errors with the stage and affected cue or segment ID when available. Never silently drop dialogue. Keep private media, generated audio, model weights and caches out of version control.
- Test timing and voice assignment with a fake synthesizer on CPU. Cover Vietnamese diacritics, gaps, overlaps, overlong speech and cache invalidation when relevant. Use a short synthetic media fixture to verify track selection, duration and sync.
- Run relevant checks and report what passed, failed or remains untested. Distinguish simulated results from measurements on the target GPU. Update this guide when boundaries or product decisions change.

## Windows desktop

Preserve both the Windows desktop host and WSL browser mode. Keep desktop-only routes behind the launch session. Accept file IDs from native dialogs, never arbitrary client paths. Store writable data outside the installation. Keep model preparation explicit. Check the Windows build instructions in docs/windows.md when changing dependencies.
