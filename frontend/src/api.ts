// Everything the browser may ask the server. Replies are counts and names, never records.

export interface Step {
  label: string;
  patients: number | null;
}
export interface Reply {
  title: string;
  released: boolean;
  patients: number | null;
  message: string;
  funnel: Step[];
}
export interface FileCount {
  file: string;
  read: number;
  kept: number;
  rejected: number;
  duplicate_removed: number;
  withheld: number;
  unexplained: number;
}
export interface Rule {
  name: string;
  action: string;
  why: string;
  /** Null when it is 1 to 9, which could single people out. */
  rows: number | null;
}
export interface Quality {
  files: FileCount[];
  rules: Rule[];
}
export interface Attack {
  group: string;
  attack: string;
  expected: string;
  actual: string;
  passed: boolean;
}
export interface Item {
  code: string;
  name: string;
  unit: string | null;
}
export interface Lab {
  code: string;
  unit?: string;
  above?: number;
  at_least?: number;
  below?: number;
  at_most?: number;
}
export interface Criterion {
  label?: string;
  when?: string;
  condition?: { codes: string[] };
  drug?: { ingredient: string };
  person?: { sex: string };
  lab?: Lab;
}
export interface Study {
  title: string;
  start_event?: { drug: { ingredient: string } };
  age_at_start?: { min?: number; max?: number };
  all_of: Criterion[];
}
export interface Facts {
  can_run: boolean;
  /** True when the server runs on made-up patients instead of the supplied data. */
  invented: boolean;
  official: Study;
  answer: Reply;
  quality: Quality;
  attacks: Attack[] | null;
  catalog: { conditions: Item[]; drugs: Item[]; labs: Item[] };
}

type Counts = Record<string, number>;
export type Message =
  | { step: "start"; counts: Counts }
  | { step: "read" | "private" | "scan"; seconds: number; counts: Counts }
  | { step: "clean"; seconds: number; counts: Record<string, number | null> }
  | { step: "answer"; reply: Reply }
  | ({ step: "attack" } & Attack)
  | { step: "done" }
  | { step: "error"; message: string };

export async function getFacts(): Promise<Facts> {
  const response = await fetch("/live/facts");
  if (!response.ok) throw new Error("The server did not answer.");
  return (await response.json()) as Facts;
}

export async function ask(study: Study): Promise<Reply> {
  const response = await fetch("/v1/count", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(study),
  });
  const body = (await response.json()) as Reply & { problems?: { problem: string }[] };
  if (!response.ok) throw new Error(body.problems?.map((p) => p.problem).join(" "));
  return body;
}

/** Start live work and yield each message the moment the server sends it. */
export async function* listen(path: "/live/run" | "/live/attacks"): AsyncGenerator<Message> {
  const response = await fetch(path, { method: "POST", headers: { "X-Sender": "live-screen" } });
  if (!response.ok || !response.body) {
    const { detail } = (await response.json()) as { detail?: string };
    yield { step: "error", message: detail ?? "The server refused." };
    return;
  }
  yield* readLines(response.body);
}

export async function* readLines(body: ReadableStream<Uint8Array>): AsyncGenerator<Message> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let rest = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    const lines = (rest + decoder.decode(value, { stream: true })).split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) yield JSON.parse(line) as Message;
  }
}
