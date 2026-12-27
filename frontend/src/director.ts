// Turns what the server says into scenes. Each scene has a minimum length so that quick steps can
// still be seen, but every number, and every time on the timeline, comes from the server.

import { type Attack, type Facts, type Message, type Reply, type Study, ask, getFacts, listen } from "./api";
import { numberShape } from "./numberShape";
import { type Simulation, unitsPerDot } from "./simulation";

export interface Note {
  id: number;
  big: string;
  words: string;
  tone: "bad" | "good";
}
export interface Part {
  name: string;
  seconds: number;
  state: "waiting" | "running" | "done";
}
export interface Story {
  headline: string;
  detail: string;
  counter: { value: number; words: string; clean: boolean } | null;
  funnel: { label: string; patients: number | null }[];
  notes: Note[];
  /** What happened to each answer, shown under its number. */
  verdicts: { words: string; refused: boolean }[];
  log: boolean;
  caption: string;
  dark: boolean;
  timeline: Part[];
}

export const EMPTY: Story = {
  headline: "", detail: "", counter: null, funnel: [], notes: [], verdicts: [], log: false, caption: "",
  dark: false, timeline: [],
};

const FILES = ["patients", "conditions", "medications", "observations"];
const CLEANING_STEPS = 5;
const REMOVED: Record<string, string> = {
  exact_duplicate: "exact repeats removed",
  waveform_withheld: "ECG recordings held back, because they act like fingerprints",
  malformed_row: "broken rows rejected",
  unknown_patient: "rows for unknown patients rejected",
  impossible_date: "rows with impossible dates rejected",
  value_implausible: "impossible results rejected",
};
const CORRECTED: Record<string, string> = {
  unit_label_corrected: "protein results had the wrong unit on the label",
  unit_spelling: "unit names tidied up",
  stop_before_start: "stop dates came before the start",
};
const INVENTED = [
  { real: "Maya Example", code: "NM-" },
  { real: "SSN 999-12-3456", code: "SS-" },
  { real: "Born 14 May 1962", code: "Date moved" },
];

const wait = (seconds: number) => new Promise<void>((done) => setTimeout(done, seconds * 1000));
const number = (value: number) => value.toLocaleString("en");
export const orFew = (rows: number | null) => (rows === null ? "Fewer than 10" : number(rows));
const sum = (counts: Record<string, number>) => Object.values(counts).reduce((a, b) => a + b, 0);
const oneDotIs = (unit: number, one: string, many: string) =>
  unit === 1 ? `One dot is one ${one}` : `One dot is ${number(unit)} ${many}`;

export const sentence = (text: string) => {
  const words = text.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
};

/** Did the input get in, either because it was fine or because it was made safe first? */
export const wasLetIn = ({ actual }: Attack) => /^(changed|answered|counted|kept)/.test(actual);

export class Director {
  private story: Story = EMPTY;
  private noteId = 0;

  constructor(
    private readonly simulation: Simulation,
    public facts: Facts,
    private readonly show: (story: Story) => void,
    private readonly calm: boolean,
  ) {}

  private set(change: Partial<Story>): void {
    this.story = { ...this.story, ...change };
    this.show(this.story);
  }

  private tell(headline: string, detail = ""): void {
    this.set({ headline, detail });
  }

  private note(big: string, words: string, tone: Note["tone"], keep = 8): void {
    const note = { id: this.noteId++, big, words, tone };
    this.set({ notes: [...this.story.notes, note].slice(-keep) });
  }

  private clear(): void {
    this.set({ ...EMPTY, timeline: this.story.timeline });
    this.simulation.lightGoal = 1;
    this.simulation.beam = null;
    this.simulation.label.goal = 0;
    this.simulation.lockGoal = 0;
    this.simulation.tip(false);
  }

  /** The opening picture: the last finished run, sealed. */
  open(): void {
    this.showSealedTube();
    this.set({
      headline: this.facts.official.title,
      detail: this.facts.can_run
        ? "Run the pipeline to pour in the raw records and watch the answer come out."
        : "Start the server with --data and your data folder to run the pipeline from here.",
      caption: `The last finished run. ${oneDotIs(this.simulation.unit, "row", "rows")}. Drag the tube to swing it.`,
    });
  }

  private showSealedTube(): void {
    if (!this.simulation.rows.length) {
      this.simulation.fill(this.facts.quality.files.map((file) => file.kept));
    }
    this.simulation.capGoal = 0;
    this.simulation.speedGoal = 0.25;
  }

  // ---- the pipeline

  async run(): Promise<void> {
    const { simulation } = this;
    this.clear();
    simulation.reset();
    const clock = new Clock((timeline) => this.set({ timeline }));
    let rowsRead = 0;
    let filesRead = 0;
    let cleaned = 0;

    const scene = async (message: Message): Promise<void> => {
      switch (message.step) {
        case "start":
          simulation.expect(sum(message.counts));
          this.tell("Raw records pour in", "Names, birth dates and ID numbers are still attached. That is why they are red.");
          this.set({ caption: oneDotIs(simulation.unit, "row", "rows") });
          simulation.setLabel(INVENTED.map(({ real }) => ({ text: real, coded: false })));
          simulation.label.goal = 1;
          return wait(0.8);

        case "read": {
          const [file, rows] = Object.entries(message.counts)[0]!;
          simulation.pour(FILES.indexOf(file), rows, Math.min(1.6, 0.4 + rows / 1e6));
          rowsRead += rows;
          this.set({ counter: { value: rowsRead, words: `rows read, now ${file}.csv`, clean: false } });
          await wait(rows > 1e5 ? 1.5 : 0.6);
          if (++filesRead < FILES.length) return;
          await wait(0.9);
          this.set({ counter: { value: rowsRead, words: "rows read", clean: false } });
          this.tell("Spinning out the bad rows", "Every date, unit, drug name and patient link is checked. Red turns violet as rows pass.");
          simulation.speedGoal = 17;
          return;
        }

        case "clean":
          simulation.cleanGoal = ++cleaned / CLEANING_STEPS;
          await wait(0.6);
          if (cleaned < CLEANING_STEPS) return;
          await this.showCorrections(message.counts);
          simulation.speedGoal = 0.5;
          this.tell("Swapping people for codes", "Names and ID numbers become made-up codes. Each patient's dates move by their own secret number of days.");
          await wait(1.2);
          return this.scrambleLabel();

        case "private":
          this.set({ counter: { value: sum(message.counts), words: "clean, private rows", clean: true } });
          await wait(1.2);
          this.tell("Searching every output for a slip", "If one real ID, name or address turns up, nothing is published.");
          simulation.beam = 0;
          return wait(2.6);

        case "scan":
          simulation.beam = null;
          simulation.capGoal = 0;
          this.tell("Nothing identifying found", "The tube is sealed. Researchers can ask for counts, never for records.");
          return wait(2.2);

        case "answer":
          this.facts = await getFacts();
          return this.present(message.reply);

        case "error":
          return this.stop(message.message);
      }
    };
    try {
      await this.play("/live/run", (message) => clock.arrived(message), scene);
    } finally {
      clock.stop();
    }
  }

  private async showCorrections(counts: Record<string, number | null>): Promise<void> {
    const found = (words: Record<string, string>) =>
      Object.entries(words).flatMap(([rule, text]) => (counts[rule] === undefined || counts[rule] === 0 ? [] : [{ rows: counts[rule], text }])).slice(0, 3);
    await wait(0.6);
    for (const { rows, text } of found(REMOVED)) {
      this.note(orFew(rows), text, "bad");
      this.simulation.remove(rows ?? 1);
      await wait(0.8);
    }
    for (const { rows, text } of found(CORRECTED)) {
      this.note(orFew(rows), text, "good");
      this.simulation.highlight(rows ?? 1);
      await wait(0.8);
    }
  }

  private async scrambleLabel(): Promise<void> {
    const random = (length: number) =>
      Array.from({ length }, () => Math.floor(Math.random() * 16).toString(16)).join("");
    const goals = INVENTED.map(({ code }) => (code.endsWith("-") ? code + random(9) : code));
    const lines = INVENTED.map(({ real }) => ({ text: real, coded: false }));
    const steps = this.calm ? 1 : 14;
    for (const [i, goal] of goals.entries()) {
      for (let step = 1; step <= steps; step++) {
        const fixed = Math.floor((goal.length * step) / steps);
        lines[i] = { text: goal.slice(0, fixed) + random(goal.length - fixed), coded: step === steps };
        this.simulation.setLabel([...lines]);
        await wait(0.05);
      }
    }
  }

  // ---- answers

  /** The tube pours out one dot per patient, and everyone who does not match goes back in. */
  async present(reply: Reply): Promise<void> {
    const { simulation, facts } = this;
    const patients = facts.quality.files.find((file) => file.file === "patients")?.kept ?? 0;
    this.clear();
    this.showSealedTube();
    simulation.drops = [];
    simulation.tubeGoal = -0.075;
    this.tell(reply.title);
    simulation.capGoal = 1;
    await wait(0.6);
    simulation.tip(true);
    await wait(0.4);
    simulation.crowd(patients);
    this.set({
      caption: `${oneDotIs(unitsPerDot(patients), "patient", "patients")}. Anyone who does not match goes back in.`,
      funnel: [{ label: "patients in the data", patients }],
    });
    await wait(2.2);
    simulation.tip(false);
    await wait(0.5);
    if (reply.patients === null) {
      this.set({ funnel: [] });
      simulation.refuse(numberShape);
      return this.lockUp("Answer refused", reply.message, []);
    }
    for (const step of reply.funnel) {
      this.set({ funnel: [...this.story.funnel, step] });
      if (step.patients !== null) simulation.keep(step.patients);
      await wait(1.1);
    }
    simulation.keep(reply.patients);
    simulation.spell(reply.patients, numberShape);
    await wait(0.8);
    simulation.capGoal = 0;
    await wait(1.2);
  }

  /** The cap slams shut and the lights drop, then come back so that everything can be read. */
  private async lockUp(headline: string, detail: string, verdicts: Story["verdicts"]): Promise<void> {
    this.simulation.slam();
    await wait(0.25);
    this.simulation.lightGoal = 0;
    this.set({ dark: true, caption: "", headline, detail, verdicts });
    await wait(4.5);
    this.simulation.lightGoal = 1;
    this.set({ dark: false });
  }

  async ask(study: Study): Promise<void> {
    await this.present(await ask(study));
  }

  /** Ask almost the same question again, to subtract one safe answer from the other. */
  async cheat(): Promise<void> {
    await this.present(this.facts.answer);
    if (!this.facts.answer.released) return;
    await wait(1);
    const { simulation, facts } = this;
    const first = { words: "First answer, released", refused: false };
    simulation.spell(this.facts.answer.patients ?? 0, numberShape, "left");
    this.set({ funnel: [], caption: "", verdicts: [first] });
    this.tell("Now ask almost the same question", "“Above 5.7%” becomes “5.7% or above”. Subtract the two answers and you learn how many people sit exactly on the line.");
    await wait(3);
    simulation.capGoal = 1;
    await wait(0.4);
    simulation.tip(true);
    await wait(0.4);
    simulation.gather();
    const reply = await ask(nudge(facts.official));
    await wait(1.8);
    if (reply.released) {
      simulation.tip(false);
      simulation.capGoal = 0;
      return this.tell("Released", "The two groups differ by enough people that nobody stands out.");
    }
    simulation.refuse(numberShape, "right");
    await this.lockUp(
      "Second answer refused",
      "Each answer is safe alone. Together they would point at a handful of patients, so the tube locks.",
      [first, { words: "Second answer, refused", refused: true }],
    );
  }

  // ---- attacks

  async attack(): Promise<void> {
    const { simulation } = this;
    this.clear();
    this.showSealedTube();
    simulation.people = [];
    simulation.drops = [];
    simulation.tubeGoal = 0;
    this.set({ log: true, caption: "Red drops bounce off. Violet ones were safe, or were made safe first." });
    this.tell("Making bad data to throw at it", "Invented patients go through the real pipeline, with something wrong in every way we could think of.");
    let handled = 0;
    let total = 0;
    await this.play("/live/attacks", () => {}, async (message) => {
      if (message.step === "error") return this.stop(message.message);
      if (message.step === "done") {
        await wait(1);
        const all = handled === total;
        return this.tell(all ? "Every attack was handled" : "Something was not handled", "The full list is under Results and data quality.");
      }
      if (message.step !== "attack") return;
      total++;
      handled += Number(message.passed);
      const response = sentence(message.actual);
      simulation.attack(wasLetIn(message));
      this.tell(message.attack, response);
      this.set({ counter: { value: handled, words: `of ${total} attacks handled`, clean: true } });
      this.note(message.attack, response, wasLetIn(message) ? "good" : "bad", 6);
      await wait(total <= 5 ? 1.3 : 0.7);
    });
  }

  // ---- shared

  /** Note messages as they arrive, so times stay right, but play the scenes one after another. */
  private async play(
    path: "/live/run" | "/live/attacks",
    arrived: (message: Message) => void,
    scene: (message: Message) => Promise<void> | void,
  ): Promise<void> {
    let scenes: Promise<void> = Promise.resolve();
    for await (const message of listen(path)) {
      arrived(message);
      scenes = scenes.then(() => scene(message));
    }
    await scenes;
  }

  private stop(reason: string): void {
    this.simulation.speedGoal = 0.25;
    this.simulation.beam = null;
    this.tell("Stopped, and nothing was published", reason);
  }
}

/** Turn "above" into "at least" in the first lab limit that has one. */
export function nudge(study: Study): Study {
  const copy = structuredClone(study);
  const lab = copy.all_of.find((criterion) => criterion.lab?.above !== undefined)?.lab;
  if (lab) {
    lab.at_least = lab.above;
    delete lab.above;
  }
  return copy;
}

/** The timeline, in the pipeline's own seconds. */
class Clock {
  private readonly names = ["Read", "Clean", "Make private", "Leak scan"];
  private readonly steps = ["read", "clean", "private", "scan"];
  private readonly ends = [0, 0, 0, 0];
  private readonly began = performance.now();
  private current = 0;
  private readonly timer = setInterval(() => this.tick(), 100);

  constructor(private readonly show: (timeline: Part[]) => void) {
    this.tick();
  }

  arrived(message: Message): void {
    if (!("seconds" in message)) return;
    const at = this.steps.indexOf(message.step);
    this.ends[at] = message.seconds;
    // Reading and cleaning report several times, so they end only when the next step reports.
    this.current = Math.max(this.current, at >= 2 ? at + 1 : at);
    this.tick();
  }

  stop(): void {
    clearInterval(this.timer);
    this.tick();
  }

  private tick(): void {
    const now = (performance.now() - this.began) / 1000;
    this.show(this.names.map((name, i) => {
      const from = i ? this.ends[i - 1]! : 0;
      const state = i < this.current ? "done" : i === this.current ? "running" : "waiting";
      const until = state === "done" ? this.ends[i]! : state === "running" ? now : from;
      return { name, state, seconds: Math.max(0, until - from) };
    }));
  }
}
