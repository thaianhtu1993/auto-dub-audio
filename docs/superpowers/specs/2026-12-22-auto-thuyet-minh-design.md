# Auto Thuyết Minh

Design for review · 22 December 2026 · [Interactive studio mockup](../mockups/studio.html) · [Contributor rules](../../../AGENTS.md)

## First release

One person uses a Windows browser and a local WSL2 service to narrate one movie from an already translated Vietnamese SRT. After installing dependencies and downloading a voice model, rendering works offline. Preserve the movie, subtitles and original audio. No translation, speaker detection, cloning, cloud APIs or batch queue in this release.

The standalone mockup shows a loaded project. Its names, settings and scene are illustrative. Validate available voices and sound quality before choosing a model. Start with VieNeu-TTS as a candidate. Verify model licensing, offline loading, preset availability, CPU support and CUDA memory use before adopting it.

## User flow

1. **Open** a movie and SRT through a server-side file browser. Configure allowed input and output directories, including Windows mounts such as `/mnt/d/Movies`. Show a Windows path hint. The browser sends file IDs so a movie need not be uploaded. Probe duration, streams and timestamps. Let the user select an original audio track if several exist.
2. **Check** the subtitle timeline and select a starting cue. Show cue times, count, encoding errors and out-of-range cues. Offer a global subtitle offset in milliseconds with a reset. Keep the SRT unchanged. Block empty or unreadable files. Require review of invalid cues before rendering.
3. **Listen** to the selected line in several installed voices. Show catalog labels only when available. Persist a stable provider and voice ID per project. If missing on resume, prompt for a replacement.
4. **Preview audio** for 30 seconds (default) or five minutes from the selected cue. Show the actual time range, shortened at movie end. Play the mixed audio in the browser with pause and seek. Offer a separate **Export MKV clip** action for the same range and mix. Show its saved path for playback in VLC or mpv. No embedded video player. Both actions work before a full render.
5. **Generate** the full mix. Display current stage, completed segments, warnings and pause, resume and cancel controls. Pause after the active segment or restartable stage. On cancellation keep valid cache entries and remove unfinished outputs. Reconnect to the job after browser refresh.
6. **Review** any unresolved speech timing issues by timestamp. Allow selecting the affected segment, changing settings and previewing again. Block a final success state for failed or omitted speech. Offer M4A by default and optional MKV from the same mix. Show exact saved paths.

## Preview boundaries and cost

Use the adjusted cue start on the movie timeline. Process only intersecting speech and neighboring context needed for timing and fades. Crop to the requested range after mixing. Cache the range with the mix settings and reuse audio between preview actions. Never decode or encode video during audio preview.

For an explicit clip export, mux only the picture and the mixed Vietnamese AAC track. Copy video when the requested boundaries permit clean independent playback. Otherwise transcode just the excerpt to H.264 at up to 720p for accurate cuts. [FFmpeg seeking](https://ffmpeg.org/ffmpeg.html#Main-options) can retain extra material during stream copy. Align both tracks to a common zero origin, preserving their relative offset. Name clips like `Last Ferry.preview.00-12-10.30s.mkv`. A failed clip leaves the audio preview usable. Full MKV export always copies original video.

## Architecture and ownership

Use the directory map in AGENTS.md. React owns display state. FastAPI validates requests, serves local media ranges and exposes projects, available voices, jobs and results. Bind to loopback. Validate host, origin, file IDs and resolved paths against configured roots, including symlinks. Pass FFmpeg arguments without a shell.

One local worker claims one job at a time using SQLite transactions. Keep model loading and FFmpeg out of HTTP handlers. Store immutable input and settings snapshots per job. Expose progress over server-sent events with a status endpoint for reconnection. Commands create previews or renders and pause, resume or cancel by job ID. Reject conflicting starts with the active job ID. After a crash mark abandoned jobs interrupted and offer resume.

Keep SQLite, models and intermediate clips on the Linux filesystem. Stream long audio in chunks. Check available space on both scratch and destination volumes. Write to unique temporary files on the destination volume, validate streams and duration, then publish without overwriting existing files. Allow clearing project caches independently of exports.

## Timing and sound

- Use integer milliseconds relative to the first presented movie frame. Align source audio offsets and preserve lead-in and trailing silence. Retain original cue IDs, display text and timings alongside normalized spoken text.
- Strip formatting, preserve Vietnamese diacritics and flag ambiguous stage directions. Group sentence fragments conservatively across short gaps only when punctuation and speaker markers permit. Preserve source mappings. Assign the single chosen voice per segment.
- Measure each synthesized clip. Start at the cue time, use free time before the next cue, then apply pitch-preserving acceleration up to the chosen cap (initially 1.25×). Never shift the remaining timeline to absorb an overrun. Flag unresolved overlaps or end-of-movie overflow for review. Allow explicit per-segment spoken-text corrections and retries before export. Never silently truncate or paraphrase speech.
- Render a separate narration track. Reduce original audio to an initial 20% linear amplitude during actual speech. Ramp down over 200 ms and recover over 500 ms. Merge envelopes for nearby lines to prevent pumping. Normalize narrator levels consistently, downmix the selected source to stereo for the mix and limit peaks. Tune these defaults by listening.
- Encode one full-duration stereo AAC mix in M4A. For MKV copy compatible original video, audio and subtitle streams, include the supplied Vietnamese SRT and make the Vietnamese mix the default audio track. Report incompatible streams before export. Keep the M4A usable if packaging fails.

## Reuse and future dubbing

Cache raw clips by normalized text, provider and model revision, voice, synthesis parameters and seed where applicable. Reuse unchanged clips across previews and renders. Key scheduling by clip identities, measured lengths, timestamps and speed cap. Key mixing by schedule, source fingerprint, selected track and mix settings. Container changes reuse finished audio. Validate cached artifacts before reuse.

Keep speaker identity optional and distinct from voice ID. Later, a speaker assignment stage can map characters to voices, and a dialogue separation stage can supply a background track. Multi-speaker overlap and dialogue leakage need separate quality tests. Keep these features outside the first release.

## Acceptance checks

| Environment | Check | Pass condition |
| --- | --- | --- |
| Development CPU | Fake speech with known lengths, Vietnamese SRT, gaps, overlaps and nonzero source offset | Cue IDs survive grouping, conflicts are visible and later starts do not drift |
| Development CPU | Synthetic 30-second fixture with two audio tracks | Correct source selected, gain recovers in gaps, no clipped samples, decoded mix duration within 100 ms of picture |
| Development CPU | Preview both lengths from a non-keyframe and near EOF | Audio mode skips video. MKV plays independently, starts within one frame of selection, ends at requested duration or EOF and stays in sync. No full render required |
| Development CPU | Stop, restart, change only ducking, then add MKV | Completed clips reused, no repeat synthesis, original inputs unchanged, video stream copied |
| Development CPU | Invalid SRT, missing voice, full disk and denied path | Actionable errors, no partial final file or access outside allowed roots |
| Home RTX 3070 | Five-minute dialogue and action sample with multiple presets | Compare pronunciation, pace, ducking and preview versus export before choosing defaults |
| Home RTX 3070 | Full movie in WSL2 with network disconnected | Record elapsed time, peak VRAM, temperature if exposed, warnings and sync near start, middle and end. Verify external playback and MKV track switching |

Detect CUDA at runtime. Start with one worker and small batches. On memory exhaustion reduce batch size and retry once, then offer CPU execution if supported. Show unavailable telemetry honestly. No GPU performance estimate is an acceptance criterion.
