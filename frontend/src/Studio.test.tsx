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
