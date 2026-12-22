# Auto Thuyết Minh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate Vietnamese narration from a movie and translated SRT with audio previews and optional MKV exports.

**Architecture:** One CPU-testable pipeline serves previews and full jobs. A local worker owns synthesis and SQLite checkpoints while FastAPI serves React and job events.

**Tech Stack:** Python 3.11, pytest, FFmpeg, ffprobe, FastAPI, SQLite, React, TypeScript, Vitest.

**Spec:** [Approved design](../specs/2026-12-22-auto-thuyet-minh-design.md) · [Mockup](../mockups/studio.html) · [Contributor guide](../../../AGENTS.md)

## Global Constraints

- One user, one local job, one narrator. Offline after setup. Store scratch and models inside WSL2.
- Integer milliseconds relative to first picture. Never overwrite inputs or exports.
- Audio first. No embedded video. Preview 30 seconds or five minutes. Only clip exports may transcode video.
- Start with 20% background amplitude, 200 ms down, 500 ms recovery and 1.25× maximum speech speed.
- Full M4A by default, optional dual-audio MKV. Keep CPU tests independent of actual GPU measurements.

---

## Delivery map

Tasks 1–3 define pure timeline rules. Tasks 4–7 build media and export adapters. Tasks 8–9 expose local jobs. Task 10 validates the provider. Task 11 connects React. Task 12 verifies delivery.

Run from the repository root in a Python virtual environment with pytest. Check FFmpeg with libx264, ffprobe, Node and npm before integration. Record dependencies in pyproject.toml as introduced. Commit only task files when Git metadata is available.

| HTTP route | Contract |
| --- | --- |
| GET /files and /voices | Root-scoped entries, Windows path hints and installed voice catalog |
| POST /projects | Movie and SRT IDs return project ID, streams, cues, duration and warnings |
| PATCH /projects/{id} | Track, offset, voice, spoken edits, gain, speed cap and output directory ID |
| POST /jobs | Snapshot project_id and mode (audition, audio, clip, full). Preview takes start_ms and seconds. Full takes include_mkv. Return 202 with job ID |
| GET /jobs/{id} and /jobs/{id}/events | Status and SSE for stage, progress, warnings, result paths, errors and sequence |
| POST /jobs/{id}/{command} | Pause, resume or cancel |
| GET /audio/{id} | Seekable audio |
| DELETE /projects/{id}/cache | Clear inactive scratch data only |

### Task 1 — Parse source cues

**Files** backend/core/cues.py pyproject.toml .gitignore tests/test_cues.py

**Interface** `parse_srt(raw: bytes, offset_ms: int, movie_ms: int) -> list[Cue]`

- [ ] Add this regression in `tests/test_cues.py`.

```python
def test_contract():
    from backend.core.cues import parse_srt
    c, = parse_srt("1\n00:00:01,000 --> 00:00:02,000\n<i>Chào</i>".encode(), 50, 3000)
    assert (c.start_ms,c.end_ms,c.spoken)==(1050,2050)
```

- [ ] Run `python -m pytest -q tests/test_cues.py`. Expect a missing module or contract.
- [ ] Use Python 3.11 and pytest. Decode UTF-8 with BOM support. Parse each blank-line block independently, preserve raw display text and assign stable ordinal IDs. Raise ValueError listing bad ordinals for invalid intervals, duplicate numbering conflicts or out-of-range times. Reject empty input and report encoding errors. Exclude media, model weights, caches and virtual environments from Git.
- [ ] Use this implementation fragment.

```python
@dataclass(frozen=True)
class Cue:
    id: int
    start_ms: int
    end_ms: int
    display: str
    spoken: str
```

- [ ] Run `python -m pytest -q tests/test_cues.py` again. Require passing assertions and the listed boundary checks.
- [ ] Review the diff and commit as `feat: parse source cues`.

### Task 2 — Group dialogue and assign a narrator

**Files** backend/core/segments.py tests/test_segments.py

**Interface** `group(cues: list[Cue], voice: str, edits: dict[int,str]) -> list[Segment]`

- [ ] Add this regression in `tests/test_segments.py`.

```python
def test_contract():
    from backend.core.cues import Cue
    from backend.core.segments import group
    a,b=group([Cue(1,0,500,"Đi?","Đi?"),Cue(2,510,900,"Ừ.","Ừ.")],"lan",{2:"Vâng."})
    assert (a.voice,b.text,b.ids)==("lan","Vâng.",(2,))
```

- [ ] Run `python -m pytest -q tests/test_segments.py`. Expect a missing module or contract.
- [ ] Keep start_ms, end_ms, ids tuple, text, voice and optional speaker on frozen Segment. Apply spoken edits by first cue ID, retaining original display and provenance. Preserve ambiguous bracketed directions and flag for review. Merge only adjacent unfinished fragments within 150 ms. Test Vietnamese punctuation and dialogue dashes.
- [ ] Use this implementation fragment.

```python
gap = right.start_ms - left.end_ms
merge = (0 <= gap <= 150 and not left.spoken.endswith((".", "!", "?", "…"))
         and not right.spoken.startswith(("-", "—", "[")))
```

- [ ] Run `python -m pytest -q tests/test_segments.py` again. Require passing assertions and the listed boundary checks.
- [ ] Review the diff and commit as `feat: group dialogue and assign a narrator`.

### Task 3 — Schedule and report conflicts

**Files** backend/core/timing.py tests/test_timing.py

**Interface** `fit(start_ms: int, stop_ms: int, clip_ms: int, cap: float) -> tuple[float,bool]`

- [ ] Add this regression in `tests/test_timing.py`.

```python
def test_contract():
    from backend.core.timing import fit
    assert fit(100,1100,1200,1.25)==(1.2,False)
    assert fit(100,1100,1300,1.25)==(1.25,True)
```

- [ ] Run `python -m pytest -q tests/test_timing.py`. Expect a missing module or contract.
- [ ] Schedule on absolute cue starts. Borrow silence through the next start or movie end. Record source overlap separately. Reject invalid caps and empty clips. Block finalization on unresolved conflicts with IDs and required speed. Test coincident cues, end overflow and unchanged later starts.
- [ ] Use this implementation fragment.

```python
available = stop_ms - start_ms
if available <= 0: return cap, True
required = max(1.0, clip_ms / available)
return min(required, cap), required > cap
```

- [ ] Run `python -m pytest -q tests/test_timing.py` again. Require passing assertions and the listed boundary checks.
- [ ] Review the diff and commit as `feat: schedule and report conflicts`.

### Task 4 — Probe and safely publish local media

**Files** backend/adapters/media.py tests/conftest.py tests/test_media.py

**Interface** `probe(path: Path) -> dict`

- [ ] Add this regression in `tests/test_media.py`.

```python
def test_contract(movie):
    from backend.adapters.media import probe
    assert len([s for s in probe(movie)["streams"] if s["codec_type"]=="audio"])==2
```

- [ ] Run `python -m pytest -q tests/test_media.py`. Expect a missing module or contract.
- [ ] Define a pytest movie fixture in tests/conftest.py using the command below in tmp_path. Read ffprobe JSON via subprocess.run with check=True and no shell. Preserve stream index, start PTS, time base and duration. Test nonzero offsets, low space and duplicate destination. Preflight scratch and output with disk_usage. Validate unique sibling temporary files before exclusive publication via os.link or fail safely on unsupported filesystems.
- [ ] Use this fixture command.

```bash
ffmpeg -v error -f lavfi -i testsrc2=size=320x180:rate=25 -f lavfi -i sine=frequency=440 -f lavfi -i sine=frequency=880 -map 0:v -map 1:a -map 2:a -t 31 -c:v libx264 -g 100 -c:a aac fixture.mkv
```

- [ ] Run `python -m pytest -q tests/test_media.py` again. Require passing assertions and the listed boundary checks.
- [ ] Review the diff and commit as `feat: probe and safely publish local media`.

### Task 5 — Cache voice clips and isolate the model

**Files** backend/adapters/speech.py backend/jobs/clips.py tests/test_speech.py

**Interface** `clip_key(settings: dict) -> str`

- [ ] Add this regression in `tests/test_speech.py`.

```python
def test_contract():
    from backend.jobs.clips import clip_key
    assert clip_key({"text":"Đi","voice":"a"})!=clip_key({"text":"Đi","voice":"b"})
```

- [ ] Run `python -m pytest -q tests/test_speech.py`. Expect a missing module or contract.
- [ ] Define Speech.voices() returning catalog rows with stable ID, label, accent and gender. Speech.speak(text: str, voice: str, destination: Path) writes PCM WAV. Start with a deterministic test tone using wave. Require provider, model revision, voice, normalized text, seed and synthesis settings at the call site. Validate frame count and sample rate before reuse. Reject missing voices. Audition calls the same adapter.
- [ ] Use this implementation fragment.

```python
payload = json.dumps(settings,sort_keys=True,ensure_ascii=False,allow_nan=False)
return hashlib.sha256(payload.encode()).hexdigest()
```

- [ ] Run `python -m pytest -q tests/test_speech.py` again. Require passing assertions and the listed boundary checks.
- [ ] Review the diff and commit as `feat: cache voice clips and isolate the model`.

### Task 6 — Mix on the absolute audio timeline

**Files** backend/adapters/mix.py tests/test_mix.py

**Interface** `gain(ms: int, spans: list[tuple[int,int]], floor: float) -> float`

- [ ] Add this regression in `tests/test_mix.py`.

```python
def test_contract():
    from backend.adapters.mix import gain
    assert [round(gain(t,[(200,500)],.2),2) for t in (0,100,200,750,1000)]==[1,.6,.2,.6,1]
```

- [ ] Run `python -m pytest -q tests/test_mix.py`. Expect a missing module or contract.
- [ ] Decode selected track to 48 kHz stereo PCM, align to first picture PTS with padding or trim. Apply atempo to measured speech, remeasure and schedule on integer samples. Normalize speech to a consistent RMS with a silence guard. Process chunks using active spans, sum speech with ducked background and limit peaks. Verify amplitude recovery and absence of clipping by decoding a synthetic mix.
- [ ] Use this implementation fragment.

```python
weight=max((min(1,(ms-a+200)/200,(b+500-ms)/500) for a,b in spans),default=0)
return 1-(1-floor)*max(0,weight)
```

- [ ] Run `python -m pytest -q tests/test_mix.py` again. Require passing assertions and the listed boundary checks.
- [ ] Review the diff and commit as `feat: mix on the absolute audio timeline`.

### Task 7 — Render audio windows and export MKV

**Files** backend/jobs/render.py backend/adapters/export.py tests/test_render.py

**Interface** `window(start_ms: int, seconds: int, movie_ms: int) -> tuple[int,int]`

- [ ] Add this regression in `tests/test_render.py`.

```python
def test_contract():
    from backend.jobs.render import window
    assert window(1250,30,31000)==(1250,31000)
    assert window(1250,300,400000)==(1250,301250)
```

- [ ] Run `python -m pytest -q tests/test_render.py`. Expect a missing module or contract.
- [ ] Render intersecting segments with neighbor context for timing and fades, crop once. Store AAC M4A independently. Include bounds, source fingerprint, stream, schedule and gain in the mix key. Full MKV maps source streams, supplied SRT and mixed AAC, copies video and sets only Vietnamese audio default. Preflight incompatible tracks. Clip MKV maps only video and cropped audio, resetting both to a common origin. Copy only verified clean cuts, otherwise accurately seek and encode the excerpt with libx264 at up to 720p. Verify duration within 100 ms, start within one frame, no video decode for audio and no resynthesis on export.
- [ ] Use this implementation fragment.

```python
if seconds not in (30,300) or not 0 <= start_ms < movie_ms: raise ValueError(start_ms)
return start_ms,min(movie_ms,start_ms+seconds*1000)
```

- [ ] Run `python -m pytest -q tests/test_render.py` again. Require passing assertions and the listed boundary checks.
- [ ] Review the diff and commit as `feat: render audio windows and export mkv`.

### Task 8 — Resume one local job

**Files** backend/jobs/store.py backend/jobs/worker.py tests/test_store.py

**Interface** `Store(path: Path).claim() -> str | None`

- [ ] Add this regression in `tests/test_store.py`.

```python
def test_contract(tmp_path):
    from backend.jobs.store import Store
    db=Store(tmp_path/"jobs.db")
    job=db.submit({"mode":"audio"})
    assert db.claim()==job and db.claim() is None
```

- [ ] Run `python -m pytest -q tests/test_store.py`. Expect a missing module or contract.
- [ ] Persist settings snapshots, progress, artifacts and event sequence in SQLite. Reject concurrent starts with active ID. On exclusive worker startup recover stale claims as interrupted. Pause between segments, cancel unfinished outputs only, resume validated artifacts. Test restart, corrupt cache and changed gain.
- [ ] Use this claim transaction.

```sql
BEGIN IMMEDIATE;
UPDATE jobs SET state='running' WHERE id=(SELECT id FROM jobs WHERE state='queued' ORDER BY rowid LIMIT 1) AND NOT EXISTS (SELECT 1 FROM jobs WHERE state='running') RETURNING id;
COMMIT;
```

- [ ] Run `python -m pytest -q tests/test_store.py` again. Require passing assertions and the listed boundary checks.
- [ ] Review the diff and commit as `feat: resume one local job`.

### Task 9 — Serve local projects and jobs

**Files** backend/api/app.py backend/api/files.py tests/test_app.py

**Interface** `resolve_file(root: Path, name: str) -> Path`

- [ ] Add this regression in `tests/test_app.py`.

```python
def test_contract(tmp_path):
    from backend.api.files import resolve_file
    import pytest
    with pytest.raises(ValueError): resolve_file(tmp_path,"../secret")
```

- [ ] Run `python -m pytest -q tests/test_app.py`. Expect a missing module or contract.
- [ ] Bind loopback only. Check host, origin and resolved opaque IDs against allowed roots. Test symlink escapes, audio Range 206 and concurrent 409 with FastAPI TestClient. Implement the HTTP table and replay events after Last-Event-ID.
- [ ] Use this implementation fragment.

```python
path=(root/name).resolve()
if not path.is_relative_to(root.resolve()): raise ValueError(name)
return path
```

- [ ] Run `python -m pytest -q tests/test_app.py` again. Require passing assertions and the listed boundary checks.
- [ ] Review the diff and commit as `feat: serve local projects and jobs`.

### Task 10 — Validate a real offline voice

**Files** backend/adapters/vieneu.py tests/voice_check.py tests/test_vieneu.py

**Interface** `choose_device(cuda: bool, free_mb: int, required_mb: int) -> str`

- [ ] Add this regression in `tests/test_vieneu.py`.

```python
def test_contract():
    from backend.adapters.vieneu import choose_device
    assert choose_device(False,0,4000)=="cpu"
    assert choose_device(True,7000,4000)=="cuda"
```

- [ ] Run `python -m pytest -q tests/test_vieneu.py`. Expect a missing module or contract.
- [ ] Check VieNeu-TTS licensing, presets, CPU support and local loading before pinning a tested revision. Implement Speech using that revision. Run python tests/voice_check.py offline with “Chuyến phà cuối cùng sắp rời bến.” Verify frames, duration and pronunciation. Simulate OOM twice, halve batch once then offer supported CPU fallback. Never silently substitute test speech.
- [ ] Use this implementation fragment.

```python
return 'cuda' if cuda and free_mb>=required_mb else 'cpu'
```

- [ ] Run `python -m pytest -q tests/test_vieneu.py` again. Require passing assertions and the listed boundary checks.
- [ ] Review the diff and commit as `feat: validate a real offline voice`.

### Task 11 — Connect the audio-first studio

**Files** frontend/package.json, frontend/package-lock.json, frontend/index.html, frontend/src/{main.tsx,Studio.tsx,Studio.test.tsx,api.ts,studio.css}, backend/api/app.py

**Interface** Studio() renders project controls. submit(payload) posts the job contract above and returns the job ID.

- [ ] Set up Vite React TypeScript, Vitest, jsdom and Testing Library. Add this regression to Studio.test.tsx.

```tsx
import {render,screen} from "@testing-library/react"
import {it,expect} from "vitest"
import {Studio} from "./Studio"
it("offers external clips without an embedded movie",()=>{
  const page=render(<Studio/>)
  expect(page.container.querySelector("video")).toBeNull()
  expect(screen.getByRole("button",{name:/export mkv clip/i})).toBeTruthy()
})
```

- [ ] Run `cd frontend && npx vitest run`. Expect missing Studio.
- [ ] Build the file browser, stream selector, cue review, offset and spoken edits. Load installed voices and support audition. Disable export until inputs validate.
- [ ] Connect audio controls, gain, speed, duration and the two preview actions using the selected adjusted timestamp.

```tsx
const [seconds,setSeconds] = useState<30 | 300>(30)
const preview = (mode: "audio" | "clip") => submit({project_id,mode,start_ms,seconds})
```

- [ ] Add optional full MKV, pause, resume, cancel and saved paths. Restore active job after refresh and show stage and cue IDs on failure. Serve built assets from FastAPI after API routes.
- [ ] Mock HTTP to verify both durations, independent clip and full settings and recovery after disconnect. Run `cd frontend && npx vitest run && npm run build`. Require green tests and build. Commit as `feat: connect audio studio`.

### Task 12 — Verify the release

**Files** README.md, tests/test_acceptance.py, docs/validation.md

- [ ] Document setup, model download, allowed directories and startup. Use the task 4 fixture and this SRT with test speech through the API.

```srt
1
00:00:01,250 --> 00:00:04,000
Chào buổi sáng.

2
00:00:28,000 --> 00:00:30,000
Mình đi thôi.
```

- [ ] Select the second track. Preview from 1250 ms, interrupt, resume and export both formats. Repeat with a 310-second fixture for a complete five-minute clip. Capture input hashes before and after.
- [ ] Inspect outputs using ffprobe JSON. Assert duration, start, language, default tracks and preserved subtitles. Compare video packet hashes for the full MKV. Confirm packaging does not call synthesis again.
- [ ] Run the complete suite and launch the local app.

```bash
python -m pytest -q
(cd frontend && npm ci && npx vitest run && npm run build)
python -m uvicorn backend.api.app:app --host 127.0.0.1
```

- [ ] At home run `nvidia-smi` in WSL2. Disconnect networking after model setup. Compare presets on a five-minute scene and check the exported clip externally for speech timing and ducking.
- [ ] Run a full movie on the RTX 3070 8 GB. Record model revision, settings, wall time, peak memory, available temperature readings, retries and warnings. Verify beginning, middle and end in the target player.
- [ ] Save anonymized results in docs/validation.md. Mark unavailable telemetry explicitly. Leave hardware checks open until measured. Commit as `test: document local narration acceptance`.
