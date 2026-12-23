import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { beforeEach, afterEach, it, expect, vi } from "vitest";
import { Studio } from "./Studio";

beforeEach(() => {
  const data = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => data.set(key, value),
    removeItem: (key: string) => data.delete(key),
    clear: () => data.clear(),
  });
});
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});
function server() {
  const jobs: object[] = [];
  let disconnect = true;
  vi.stubGlobal("fetch", async (path: string, options: RequestInit) => {
    if (path === "/jobs") {
      jobs.push(JSON.parse(String(options.body)));
      return Response.json({ id: String(jobs.length) });
    }
    if (path.startsWith("/jobs/")) {
      if (disconnect) {
        disconnect = false;
        throw Error("offline");
      }
      return Response.json({
        id: path.slice(6),
        state: "completed",
        seq: 2,
        result: { paths: ["done"], audio: true },
      });
    }
    if (path === "/voices") return Response.json([{ id: "lan", label: "Lan" }]);
    return Response.json({
      id: "p",
      title: "Movie",
      duration_ms: 90000,
      voice: "lan",
      track: 1,
      tracks: [{ index: 1, label: "Main" }],
      floor: 0.2,
      cap: 1.25,
      edits: {},
      offset_ms: 0,
      segments: [
        {
          ids: [2],
          text: "Xin chào",
          display: "Xin chào",
          start_ms: 2000,
          end_ms: 3100,
          warnings: [],
        },
      ],
    });
  });
  return jobs;
}
it("offers external clips without an embedded movie", () => {
  server();
  const page = render(<Studio />);
  expect(page.container.querySelector("video")).toBeNull();
  expect(screen.getByRole("button", { name: /export mkv clip/i })).toBeTruthy();
});
it("reconnects and keeps preview and full export settings independent", async () => {
  localStorage.setItem("project", "p");
  const jobs = server();
  render(<Studio />);
  await screen.findByText("Lan");
  await screen.findByText("Movie");
  fireEvent.click(screen.getByLabelText(/dual-audio/i));
  fireEvent.click(screen.getByRole("button", { name: /preview mix/i }));
  await screen.findByText("done", {}, { timeout: 3000 });
  fireEvent.change(screen.getByLabelText(/Length/), {
    target: { value: "300" },
  });
  fireEvent.click(screen.getByRole("button", { name: /export mkv clip/i }));
  await waitFor(() => expect(localStorage.getItem("job")).toBe("2"));
  await screen.findByText("done");
  fireEvent.click(screen.getByRole("button", { name: /Generate full mix/i }));
  await waitFor(() =>
    expect(jobs).toMatchObject([
      { mode: "audio", start_ms: 2000, seconds: 30, include_mkv: false },
      { mode: "clip", start_ms: 2000, seconds: 300, include_mkv: false },
      { mode: "full", include_mkv: true },
    ]),
  );
});
it("restores an interrupted job and sends resume to the same worker job", async () => {
  localStorage.setItem("job", "saved");
  const fetch = vi.fn(async (_path: string, _opts: RequestInit) =>
    Response.json({
      id: "saved",
      state: "interrupted",
      stage: "Synthesizing",
      done: 1,
      total: 4,
      seq: 3,
    }),
  );
  vi.stubGlobal("fetch", (path: string, opts: RequestInit) =>
    path === "/voices" ? Promise.resolve(Response.json([])) : fetch(path, opts),
  );
  render(<Studio />);
  fireEvent.click(await screen.findByRole("button", { name: "Resume" }));
  expect(fetch).toHaveBeenCalledWith("/jobs/saved/resume", { method: "POST" });
});

it("opens the native movie picker and handles cancel", async () => {
  history.replaceState(null, "", "/?desktop=1");
  try {
    const fetch = vi.fn(async (path: string) =>
      Response.json(path === "/voices" ? [] : null));
    vi.stubGlobal("fetch", fetch);
    render(<Studio />);
    expect(screen.getByText("Download Vietnamese voices")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Select movie" }));
    await waitFor(() => expect(fetch).toHaveBeenCalledWith(
      "/desktop/pick/movie", expect.objectContaining({method: "POST"})));
    expect(screen.queryByRole("alert")).toBeNull();
  } finally {
    history.replaceState(null, "", "/");
  }
});

it("opens the flagged spoken text from a timing review", async () => {
  localStorage.setItem("project", "p");
  localStorage.setItem("job", "last");
  vi.stubGlobal("fetch", async (path: string) => {
    if (path === "/voices") return Response.json([{ id: "lan", label: "Lan" }]);
    if (path === "/jobs/last") return Response.json({
      state: "review", stage: "Timing review", done: 2, total: 2,
      result: { paths: [], audio: false, project_id: "p", issues: [
        { ids: [426], start_ms: 0, excess_ms: 80 },
        { ids: [427], start_ms: 2000, excess_ms: 120 },
      ] },
    });
    return Response.json({
      id: "p", title: "Movie", voice: "lan", tracks: [], floor: 0.2, cap: 1.25,
      edits: {}, duration_ms: 5000, offset_ms: 0,
      segments: ["Chào", "A-lô"].map((text, i) => ({
        ids: [426 + i], text, display: text, start_ms: i * 2000,
        end_ms: i * 2000 + 1000, warnings: [],
      })),
    });
  });
  render(<Studio />);
  const button = await screen.findByRole("button", { name: /Cue 427 .*120 ms over/ });
  fireEvent.click(button);
  const editor = screen.getByLabelText(/Spoken text · Cue 427/) as HTMLTextAreaElement;
  expect(editor.value).toBe("A-lô");
  await waitFor(() => expect(document.activeElement).toBe(editor));
  expect(screen.queryByRole("progressbar")).toBeNull();
  expect(editor.disabled).toBe(false);
});

it("shows the free app notice and creator contact from About", async () => {
  server();
  render(<Studio />);
  const dialog = screen.getByRole("dialog", { hidden: true }) as HTMLDialogElement;
  dialog.showModal = () => { dialog.open = true; };
  fireEvent.click(screen.getByRole("button", { name: "About" }));
  expect(screen.getByRole("dialog", { name: "Auto Thuyết Minh" })).toBe(dialog);
  expect(screen.getByText("This app is free.")).toBeTruthy();
  expect(screen.getByText(/ask the seller for a refund/)).toBeTruthy();
  expect(screen.getByRole("link").getAttribute("href")).toBe("mailto:thaianhtu1993@gmail.com");
  expect(screen.getByRole("button", { name: "Close" }).closest("form")?.method).toBe("dialog");
});

it("saves voice expression before auditioning a line", async () => {
  localStorage.setItem("project", "p");
  const jobs = server();
  const fetch = vi.spyOn(globalThis, "fetch");
  render(<Studio />);
  await screen.findByText("Movie");
  const control = screen.getByLabelText("Voice Expression") as HTMLSelectElement;
  expect(control.value).toBe("standard");
  fireEvent.change(control, { target: { value: "cinematic" } });
  fireEvent.click(screen.getByRole("button", { name: /preview voice/i }));
  await waitFor(() => expect(jobs).toMatchObject([{ mode: "audition" }]));
  expect(fetch).toHaveBeenCalledWith("/projects/p", expect.objectContaining({
    method: "PATCH", body: JSON.stringify({ expression: "cinematic" }),
  }));
});
