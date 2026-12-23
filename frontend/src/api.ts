export type Voice = {
  id: string;
  label: string;
  accent?: string;
  gender?: string;
};
export type Entry = {
  id: string;
  name: string;
  kind: "movie" | "srt" | "folder";
};
export type Folder = { entries: Entry[]; hint: string };
export type Settings = {
  voice: string;
  track: number;
  offset_ms: number;
  edits: Record<string, string>;
  floor: number;
  cap: number;
  expression: "standard" | "natural" | "cinematic";
};
export type Project = Settings & {
  id: string;
  title: string;
  duration_ms: number;
  tracks: { index: number; label: string }[];
  segments: {
    ids: number[];
    start_ms: number;
    end_ms: number;
    text: string;
    display: string;
    warnings: string[];
  }[];
};
export type Job = {
  id: string;
  state: string;
  stage: string;
  done: number;
  total: number;
  error: string | null;
  result: {
    paths: string[];
    audio: boolean;
    project_id?: string;
    issues?: { ids: number[]; start_ms: number; excess_ms: number }[];
  } | null;
  seq: number;
};
export type Mode = "audition" | "audio" | "clip" | "full";

export async function request<T>(
  path: string,
  method = "GET",
  body?: object,
): Promise<T> {
  const response = await fetch(path, {
    method,
    ...(body && {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
  if (response.status === 204) return undefined as T;
  const data = await response.json();
  if (!response.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : JSON.stringify(data.detail),
    );
  return data;
}
export async function submit(payload: {
  project_id: string;
  mode: Mode;
  start_ms: number;
  segment_id?: number;
  seconds: 30 | 300;
  include_mkv: boolean;
}) {
  return (await request<{ id: string }>("/jobs", "POST", payload)).id;
}
