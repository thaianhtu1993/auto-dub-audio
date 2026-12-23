import { useEffect, useRef, useState } from "react";
import {
  request,
  submit,
  type Voice,
  type Entry,
  type Folder,
  type Job,
  type Project,
  type Settings,
  type Mode,
} from "./api";

function stamp(ms: number) {
  return new Date(ms).toISOString().slice(11, 23);
}
function finished(job: Job | null) {
  return !!job && ["completed", "failed", "cancelled", "review"].includes(job.state);
}

function useJob() {
  const [id, setId] = useState(localStorage.getItem("job"));
  const [job, setJob] = useState<Job | null>(null);
  const [audio, setAudio] = useState("");
  const [notice, setNotice] = useState("");
  function follow(next: string) {
    localStorage.setItem("job", next);
    setJob(null);
    setNotice("");
    setId(next);
  }
  function reset() {
    localStorage.removeItem("job");
    setJob(null);
    setId(null);
    setAudio("");
    setNotice("");
  }
  useEffect(() => {
    if (!id) return;
    const url = "/jobs/" + encodeURIComponent(id);
    let stopped = false,
      timer: number | undefined,
      events: EventSource | undefined;
    function stop() {
      stopped = true;
      window.clearTimeout(timer);
      events?.close();
    }
    function receive(row: Job) {
      if (stopped) return;
      setNotice("");
      setJob(row);
      if (row.result?.audio) setAudio(row.id);
      if (finished(row)) stop();
    }
    async function poll() {
      try {
        receive(await request<Job>(url));
      } catch (e) {
        if (stopped) return;
        if (String(e).includes("Unknown job")) {
          reset();
          setNotice(String(e));
          return;
        }
        setNotice("Connection lost. Reconnecting…");
      }
      if (!stopped) timer = window.setTimeout(poll, 700);
    }
    if (typeof EventSource === "undefined") void poll();
    else {
      events = new EventSource(url + "/events");
      events.onmessage = (e) => receive(JSON.parse(e.data));
      events.onerror = () => {
        events?.close();
        if (!stopped) void poll();
      };
    }
    return stop;
  }, [id]);
  return {
    id,
    job,
    follow,
    reset,
    audio,
    notice,
    active: !!id && !finished(job),
  };
}

export function Studio() {
  const desktop = new URLSearchParams(location.search).get("desktop") === "1";
  const [installing, setInstalling] = useState(false);
  const [project, setProject] = useState<Project>();
  const [draft, setDraft] = useState<Partial<Settings>>({});
  const [voices, setVoices] = useState<Voice[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [folder, setFolder] = useState<Folder>();
  const [stack, setStack] = useState<Entry[]>([]);
  const [movie, setMovie] = useState<Entry>();
  const [srt, setSrt] = useState<Entry>();
  const [opening, setOpening] = useState(!localStorage.getItem("project"));
  const [initialOffset, setInitialOffset] = useState(0);
  const [index, setIndex] = useState(0);
  const [seconds, setSeconds] = useState<30 | 300>(30);
  const [mkv, setMkv] = useState(false);
  const about = useRef<HTMLDialogElement>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  const timeline = useRef<HTMLDivElement>(null);
  const status = useJob();
  const { job, active } = status;
  const p = project && { ...project, ...draft };
  const issues = job?.result?.project_id === p?.id ? job?.result?.issues : undefined;
  function reviewCue(id: number) {
    const target = p?.segments.findIndex((row) => row.ids[0] === id);
    if (target === undefined || target < 0) return;
    setIndex(target);
    requestAnimationFrame(() => {
      timeline.current?.children[target]?.scrollIntoView?.({ block: "nearest" });
      editor.current?.focus();
    });
  }
  const cue = p?.segments[index];
  const start = cue?.start_ms ?? 0;
  const valid = !!cue && voices.some((v) => v.id === p?.voice);
  const dirty = Object.keys(draft).length > 0;
  function change(fields: Partial<Settings>) {
    setDraft({ ...draft, ...fields });
  }
  async function run(action: () => Promise<void>) {
    setError("");
    setBusy(true);
    try {
      await action();
    } catch (e) {
      const conflict = String(e).match(/Active job ([a-f0-9]+)/);
      if (conflict) status.follow(conflict[1]);
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    request<Voice[]>("/voices")
      .then(setVoices)
      .catch((e) => setError(String(e)));
    const id = localStorage.getItem("project");
    if (id)
      void run(async () => {
        try {
          setProject(
            await request<Project>("/projects/" + encodeURIComponent(id)),
          );
        } catch (e) {
          setOpening(true);
          throw e;
        }
      });
  }, []);
  function pick(kind: "movie" | "srt") {
    void run(async () => {
      const file = await request<Entry | null>("/desktop/pick/" + kind, "POST");
      if (file) select(file);
    });
  }
  function prepare() {
    void run(async () => {
      setInstalling(true);
      try {
        const rows = await request<Voice[]>("/desktop/prepare", "POST");
        setVoices(rows);
        if (project && rows.length) change({ voice: rows[0].id });
      } finally {
        setInstalling(false);
      }
    });
  }
  function browse(path: Entry[]) {
    void run(async () => {
      setFolder(
        await request<Folder>(
          "/files?path=" + encodeURIComponent(path.at(-1)?.id ?? ""),
        ),
      );
      setStack(path);
    });
  }
  function select(file: Entry) {
    if (file.kind === "folder") browse([...stack, file]);
    else if (file.kind === "movie") setMovie(file);
    else setSrt(file);
  }
  function open() {
    void run(async () => {
      const next = await request<Project>("/projects", "POST", {
        movie: movie?.id,
        srt: srt?.id,
        offset_ms: initialOffset,
      });
      setProject(next);
      setDraft({});
      setIndex(0);
      setOpening(false);
      setMkv(false);
      localStorage.setItem("project", next.id);
      status.reset();
    });
  }
  async function save() {
    if (!project || !dirty) return project;
    const updated = await request<Project>(
      "/projects/" + project.id,
      "PATCH",
      draft,
    );
    setProject(updated);
    setDraft({});
    return updated;
  }
  function startJob(mode: Mode) {
    void run(async () => {
      const saved = await save();
      if (!saved) return;
      status.follow(
        await submit({
          project_id: saved.id,
          mode,
          start_ms: mode === "full" ? 0 : saved.segments[index].start_ms,
          segment_id: mode === "audition" ? saved.segments[index].ids[0] : undefined,
          seconds,
          include_mkv: mode === "full" && mkv,
        }),
      );
    });
  }
  function command(action: string) {
    void run(async () => {
      await request("/jobs/" + job?.id + "/" + action, "POST");
    });
  }
  const resume = job && ["paused", "interrupted"].includes(job.state);
  return (
    <>
      <header>
        <div className="row">
          <strong>
            <img className="logo" src="/icon.svg" alt="" width="34" height="34" />
            Auto Thuyết Minh
          </strong>
          <div className="row">
            <small>●　Local studio</small>
            <button onClick={() => about.current?.showModal()}>About</button>
          </div>
        </div>
      </header>
      <dialog ref={about} aria-labelledby="about-title">
        <img src="/icon.svg" alt="" width="76" height="76" />
        <h2 id="about-title">Auto Thuyết Minh</h2>
        <p>Created by thaianhtu1993</p>
        <strong>This app is free.</strong>
        <p>
          If you paid for a copy, ask the seller for a refund.
          You can also email me to report where you bought it.
        </p>
        <a href="mailto:thaianhtu1993@gmail.com">thaianhtu1993@gmail.com</a>
        <form method="dialog">
          <button className="primary">Close</button>
        </form>
      </dialog>
      <main>
        <div className="row">
          <div>
            <small>PROJECT</small>
            <h1>{project?.title ?? "New narration"}</h1>
          </div>
          <button
            disabled={busy || active || dirty}
            onClick={() => {
              setOpening(true);
              setMovie(undefined);
              setSrt(undefined);
              setInitialOffset(0);
              if (!desktop) browse([]);
            }}
          >
            {desktop ? "New project" : "Browse files"}
          </button>
        </div>
        {error && <p role="alert">{error}</p>}
        {desktop && !voices.length && (
          <section>
            <h2>Set up Vietnamese narration</h2>
            <p>Connect to the internet for the first download. The app will save the
              voice model on this PC and test a sample offline. Keep this window open.</p>
            <button className="primary" disabled={busy || active} onClick={prepare}>
              {installing ? "Downloading and testing voices…" : "Download Vietnamese voices"}
            </button>
          </section>
        )}
        {opening && (
          <section>
            <div className="row">
              <b>
                {movie?.name ?? "Choose a movie"}　 +　{" "}
                {srt?.name ?? "Vietnamese SRT"}
              </b>
              <label>
                Offset (ms){" "}
                <input
                  type="number"
                  value={initialOffset}
                  onChange={(e) => setInitialOffset(Number(e.target.value))}
                />
              </label>
              <button
                className="primary"
                disabled={!movie || !srt || busy || active}
                onClick={open}
              >
                Open project
              </button>
              {project && (
                <button onClick={() => setOpening(false)}>Close</button>
              )}
            </div>
            {desktop ? (
              <div className="row">
                <button disabled={busy || active} onClick={() => pick("movie")}>Select movie</button>
                <button disabled={busy || active} onClick={() => pick("srt")}>Select Vietnamese SRT</button>
              </div>
            ) : !folder ? (
              <p>Browse your local input folder to select both files.</p>
            ) : (
              <>
                <p>{folder.hint}</p>
                <div className="list">
                  {!!stack.length && (
                    <button
                      disabled={busy}
                      onClick={() => browse(stack.slice(0, -1))}
                    >
                      ↑ Parent folder
                    </button>
                  )}
                  {folder.entries.map((file) => (
                    <button
                      disabled={busy}
                      key={file.id}
                      aria-pressed={
                        file.id === movie?.id || file.id === srt?.id
                      }
                      onClick={() => select(file)}
                    >
                      <small>{file.kind}</small> {file.name}
                    </button>
                  ))}
                  {!folder.entries.length && (
                    <p>No supported files in this folder.</p>
                  )}
                </div>
              </>
            )}
          </section>
        )}
        {desktop && (
          <button disabled={busy} onClick={() => void run(async () => {
            await request("/desktop/exports", "POST");
          })}>Open exports folder</button>
        )}
        {status.notice && <p role="status">{status.notice}</p>}
        {(job || status.audio) && (
          <section aria-live="polite">
            {job && (
              <>
                <div className="row">
                  <strong>
                    {job.state === "review"
                      ? "Timing needs review"
                      : `${job.stage} · ${job.state}`}
                  </strong>
                  {job.state !== "review" && !!job.total && (
                    <span>
                      <progress max={job.total} value={job.done} /> {job.done} /{" "}
                      {job.total}
                    </span>
                  )}
                  {active && (
                    <div>
                      <button
                        disabled={busy}
                        onClick={() => command(resume ? "resume" : "pause")}
                      >
                        {resume ? "Resume" : "Pause"}
                      </button>{" "}
                      <button disabled={busy} onClick={() => command("cancel")}>
                        Cancel
                      </button>
                    </div>
                  )}
                </div>
                {issues && (
                  <>
                    <p>
                      {issues.length} {issues.length === 1 ? "line needs" : "lines need"} more time.
                      Select a cue to shorten its spoken text, then retry.
                      Unchanged lines will reuse cached audio. No file was exported.
                    </p>
                    <div className="list" aria-label="Timing conflicts">
                      {issues.map((issue) => (
                        <button
                          key={issue.ids[0]}
                          disabled={busy || opening}
                          aria-pressed={cue?.ids[0] === issue.ids[0]}
                          onClick={() => reviewCue(issue.ids[0])}
                        >
                          Cue {issue.ids.join(", ")} · {stamp(issue.start_ms)} · {issue.excess_ms} ms over
                        </button>
                      ))}
                    </div>
                  </>
                )}
                {job.error && <p role="alert">{job.error}</p>}
                {job.result?.paths.map((path) => (
                  <p key={path}>{path}</p>
                ))}
              </>
            )}
            {status.audio && (
              <audio
                aria-label="Last rendered audio"
                controls
                src={"/audio/" + status.audio}
              />
            )}
          </section>
        )}
        <fieldset disabled={busy || active || opening || !project}>
          <div className="grid">
            <section>
              <div className="row">
                <h2>Subtitle timeline</h2>
                <small>
                  {p
                    ? p.segments.reduce(
                        (count, row) => count + row.ids.length,
                        0,
                      )
                    : 0}{" "}
                  cues
                </small>
              </div>
              <p>Choose a line to set the preview start.</p>
              <div className="list timeline" ref={timeline}>
                {p?.segments.map((row, i) => (
                  <button
                    key={row.ids[0]}
                    aria-pressed={i === index}
                    onClick={() => setIndex(i)}
                  >
                    <time>
                      {stamp(row.start_ms)} – {stamp(row.end_ms)}
                    </time>{" "}
                    <span lang="vi">{row.display}</span>
                    {row.warnings.map((w) => (
                      <em key={w}>{w}</em>
                    ))}
                  </button>
                )) ?? <p className="empty">Your subtitles will appear here</p>}
              </div>
              {p && cue && (
                <>
                  <label>
                    Spoken text · Cue {cue.ids.join(", ")}
                    <textarea
                      ref={editor}
                      lang="vi"
                      value={p.edits[cue.ids[0]] ?? cue.text}
                      onChange={(e) =>
                        change({
                          edits: { ...p.edits, [cue.ids[0]]: e.target.value },
                        })
                      }
                    />
                  </label>
                  <div className="row">
                    <label>
                      Offset (ms){" "}
                      <input
                        type="number"
                        value={p.offset_ms}
                        onChange={(e) =>
                          change({ offset_ms: Number(e.target.value) })
                        }
                      />
                    </label>
                    <button onClick={() => change({ offset_ms: 0 })}>
                      Reset offset
                    </button>
                    <button
                      disabled={!dirty}
                      onClick={() =>
                        void run(async () => {
                          await save();
                        })
                      }
                    >
                      Save changes
                    </button>
                    {dirty && (
                      <button onClick={() => setDraft({})}>Discard</button>
                    )}
                  </div>
                </>
              )}
              <div className="preview">
                <div className="row">
                  <h2>Audio preview</h2>
                  <label>
                    Length{" "}
                    <select
                      value={seconds}
                      onChange={(e) =>
                        setSeconds(Number(e.target.value) as 30 | 300)
                      }
                    >
                      <option value="30">30 seconds</option>
                      <option value="300">5 minutes</option>
                    </select>
                  </label>
                </div>
                <p>
                  {draft.offset_ms !== undefined
                    ? "Save to refresh timestamps"
                    : p
                      ? stamp(start) +
                        " – " +
                        stamp(Math.min(start + seconds * 1000, p.duration_ms))
                      : "No cue selected"}
                </p>
                <div className="row">
                  <button
                    className="primary"
                    disabled={!valid}
                    onClick={() => startJob("audio")}
                  >
                    ▷　Preview mix
                  </button>
                  <button disabled={!valid} onClick={() => startJob("clip")}>
                    Export MKV clip
                  </button>
                </div>
                <p>Listen here or check clip sync in VLC or mpv.</p>
              </div>
            </section>
            <aside>
              <h2>Voice library</h2>
              <label>
                Narrator
                <select
                  value={p?.voice ?? ""}
                  onChange={(e) => change({ voice: e.target.value })}
                >
                  {!valid && (
                    <option value="">Select an installed voice</option>
                  )}
                  {voices.map((v) => (
                    <option key={v.id} value={v.id}>
                      {[v.label, v.accent, v.gender]
                        .filter(Boolean)
                        .join(" · ")}
                    </option>
                  ))}
                </select>
              </label>
              {!voices.length && (
                <p>No voices available. Check the local model installation.</p>
              )}
              <label>
                Voice Expression
                <select
                  value={p?.expression ?? "standard"}
                  onChange={(e) => change({ expression: e.target.value as Settings["expression"] })}
                >
                  <option value="standard">Standard</option>
                  <option value="natural">Natural</option>
                  <option value="cinematic">Cinematic</option>
                </select>
              </label>
              <p>
                {p?.expression === "cinematic"
                  ? "Stronger pace changes follow punctuation and gaps between lines."
                  : p?.expression === "natural"
                    ? "Gently varies the pace for questions, exclamations and trailing pauses."
                    : "Uses the narrator’s original pace until a line needs to fit."}
              </p>
              <button disabled={!valid} onClick={() => startJob("audition")}>
                ▷　Preview voice
              </button>
              <hr />
              <h2>Sound mix</h2>
              <label>
                Original track
                <select
                  value={p?.track ?? ""}
                  onChange={(e) => change({ track: Number(e.target.value) })}
                >
                  {p?.tracks.map((t) => (
                    <option key={t.index} value={t.index}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Original audio during speech{" "}
                <output>{p && Math.round(p.floor * 100) + "%"}</output>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step=".01"
                  value={p?.floor ?? 0}
                  onChange={(e) => change({ floor: Number(e.target.value) })}
                />
              </label>
              <label>
                Maximum speech speed{" "}
                <output>{p && p.cap.toFixed(2) + "×"}</output>
                <input
                  type="range"
                  min="1"
                  max="1.5"
                  step=".05"
                  value={p?.cap ?? 1}
                  onChange={(e) => change({ cap: Number(e.target.value) })}
                />
              </label>
              <p>Auto timing uses nearby silence for long lines and respects your speed limit.</p>
              <hr />
              <h2>Output</h2>
              <p>✓　Vietnamese mix · M4A</p>
              <label>
                <input
                  type="checkbox"
                  checked={mkv}
                  onChange={(e) => setMkv(e.target.checked)}
                />{" "}
                Also save dual-audio MKV
              </label>
            </aside>
          </div>
          <footer className="row">
            <small>Full export {p && " · " + stamp(p.duration_ms)}</small>
            {p && (
              <button
                onClick={() =>
                  void run(async () => {
                    await request("/projects/" + p.id + "/cache", "DELETE");
                    status.reset();
                  })
                }
              >
                Clear cache
              </button>
            )}
            <button
              className="primary"
              disabled={!valid}
              onClick={() => startJob("full")}
            >
              Generate full mix　→
            </button>
          </footer>
        </fieldset>
      </main>
    </>
  );
}
