// Moves every dot. Plain numbers only: Scene.tsx draws them, director.ts decides what happens.
// One unit is the radius of the tube.

export const TUBE = { top: 2.25, bottom: -2.55, inner: 0.9 };
export const LID = 2.95;
const MAX_DOTS = 3800;
const MAX_THROWN = 160;
/** Dots in the "?" of a refused answer, and in the cloud before it. Fixed, so they say nothing. */
const MARK_DOTS = 60;
const CLOUD_DOTS = 420;
/** How far the tube tips over to pour. */
const POUR = -0.62;
const TAU = 2 * Math.PI;

export interface Point {
  x: number;
  y: number;
}
interface Row {
  shade: number;
  clean: number;
  spread: number;
  angle: number;
  level: number;
  y: number;
  speed: number;
  wait: number;
  flash: number;
}
interface Person extends Point {
  from: Point & { size: number };
  to: Point & { size: number };
  size: number;
  progress: number;
  wait: number;
  seconds: number;
  lift: number;
  lit: boolean;
  /** Back inside the tube, out of sight. */
  home: boolean;
  refused: boolean;
}
interface Drop extends Point {
  vx: number;
  vy: number;
  size: number;
  state: "falling" | "thrown" | "resting" | "sinking" | "gone";
  safe: boolean;
  slot: number;
}
export interface LabelLine {
  text: string;
  coded: boolean;
}

const between = (low: number, high: number) => low + Math.random() * (high - low);
const ease = (t: number) => 1 - (1 - t) ** 3;

/** How many real things one dot stands for: a round number that keeps the picture readable. */
export function unitsPerDot(total: number): number {
  let unit = 1;
  for (const next of [2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 100000]) {
    if (total / unit <= MAX_DOTS) break;
    unit = next;
  }
  return unit;
}

/** Radius of the inside of the tube at a height, following its round bottom. */
export function insideRadius(y: number): number {
  const curve = TUBE.bottom + 1 - y;
  return curve > 0 ? Math.sqrt(Math.max(0, 1 - curve ** 2)) * TUBE.inner : TUBE.inner;
}

export class Simulation {
  rows: Row[] = [];
  people: Person[] = [];
  drops: Drop[] = [];
  hits: { x: number; age: number }[] = [];
  label: { lines: LabelLine[]; version: number; shown: number; goal: number } = {
    lines: [],
    version: 0,
    shown: 0,
    goal: 0,
  };

  unit = 1;
  speed = 0.25;
  speedGoal = 0.25;
  /** 1 is out of sight, 0 is closed. */
  cap = 1;
  capGoal = 1;
  tubeX = 0;
  tubeGoal = 0;
  tilt = 0;
  /** How far the tube leans, in radians, and how far the liquid inside has followed it. */
  lean = 0;
  leanGoal = 0;
  slosh = 0;
  /** Set while a visitor holds the tube. */
  held: number | null = null;
  /** 1 is a red cap: it stays red after a refused answer, and flashes when a bad input hits it. */
  lock = 0;
  lockGoal = 0;
  /** 1 is full light, 0 is dark. */
  light = 1;
  lightGoal = 1;
  beam: number | null = null;
  time = 0;

  private leanSpeed = 0;
  private sloshSpeed = 0;
  private slamming = false;
  private total = 1;
  private poured = 0;
  private perPerson = 1;
  private cleaned = 0;
  cleanGoal = 0;
  private view = { width: 12.9, height: 7.25 };

  constructor(private readonly calm = false) {}

  resize(width: number, height: number): void {
    this.view = { width, height };
  }

  reset(): void {
    this.rows = [];
    this.people = [];
    this.drops = [];
    this.poured = 0;
    this.cleaned = this.cleanGoal = 0;
    this.speedGoal = 0.25;
    this.beam = null;
    this.capGoal = 1;
    this.tubeGoal = 0;
    this.lightGoal = 1;
    this.leanGoal = this.lockGoal = 0;
    this.slamming = false;
  }

  // ---- the tube

  /** Tip over to pour, or stand up straight again. */
  tip(over: boolean): void {
    this.leanGoal = over ? POUR : 0;
  }

  /** Shut the cap hard and lock it. */
  slam(): void {
    this.capGoal = 0;
    this.lockGoal = 1;
    this.slamming = true;
    this.tip(false);
  }

  /** Knock the tube, so that it rocks and the liquid sloshes. */
  jolt(force: number): void {
    if (!this.calm) this.leanSpeed += force;
  }

  /** Swing the tube by hand. Moving faster also stirs it. */
  hold(lean: number | null, moved = 0): void {
    this.held = lean === null ? null : Math.max(-0.6, Math.min(0.6, lean));
    if (!this.calm) this.speed = Math.min(14, this.speed + Math.abs(moved) * 0.06);
  }

  private get narrow(): boolean {
    return this.view.width < 9;
  }

  /** Where the tube is heading. On a phone it moves further aside, to leave room for the people. */
  private get tubePlace(): number {
    return this.tubeGoal * this.view.width * (this.narrow ? 3 : 1);
  }

  private get mouth(): Point {
    return { x: this.tubePlace - Math.sin(this.leanGoal) * TUBE.top, y: Math.cos(this.leanGoal) * TUBE.top };
  }

  expect(total: number): void {
    this.total = Math.max(1, total);
    this.unit = unitsPerDot(total);
  }

  pour(shade: number, rows: number, seconds: number): void {
    const count = rows > 0 ? Math.max(1, Math.round(rows / this.unit)) : 0;
    for (let i = 0; i < count; i++) {
      this.poured++;
      this.rows.push({
        shade,
        clean: 0,
        spread: Math.sqrt(Math.random()),
        angle: between(0, TAU),
        level: Math.min(1, ((this.poured - Math.random()) * this.unit) / this.total),
        y: this.calm ? TUBE.bottom : 5 + Math.random(),
        speed: 0,
        wait: this.calm ? 0 : (seconds * i) / count,
        flash: 0,
      });
    }
  }

  /** Show everything already inside, clean and sealed: the result of an earlier run. */
  fill(files: number[]): void {
    this.reset();
    this.expect(files.reduce((sum, rows) => sum + rows, 0));
    files.forEach((rows, shade) => this.pour(shade, rows, 0));
    for (const row of this.rows) {
      row.y = this.restingHeight(row);
      row.clean = 1;
    }
    this.cleaned = this.cleanGoal = 1;
    this.cap = this.capGoal = 0;
  }

  /** Throw rows out of the tube, into the dish beside it. */
  remove(rows: number): void {
    const count = Math.min(this.rows.length, Math.ceil(rows / this.unit), this.room());
    for (let i = 0; i < count; i++) {
      const [row] = this.rows.splice(Math.floor(Math.random() * this.rows.length), 1);
      if (!row) return;
      const drop = this.addDrop({ x: this.tubeX, y: row.y }, 0.06, false);
      Object.assign(drop, { state: "thrown", vx: between(2.4, 3.6), vy: between(4, 6.5) });
    }
  }

  highlight(rows: number): void {
    for (let i = Math.ceil(rows / this.unit); i > 0; i--) {
      const row = this.rows[Math.floor(Math.random() * this.rows.length)];
      if (row) row.flash = 2.5;
    }
  }

  /** A bad input falls on the closed cap. It bounces off, or goes in if it could be made safe. */
  attack(safe: boolean): void {
    if (this.room() > 0) {
      this.addDrop({ x: this.tubeX + between(-0.5, 0.5), y: 5 }, 0.13, safe).vy = -4;
    }
  }

  private room(): number {
    return MAX_THROWN - this.drops.length;
  }

  private addDrop(at: Point, size: number, safe: boolean): Drop {
    const slot = this.drops.filter((drop) => !drop.safe).length;
    const drop: Drop = { ...at, vx: 0, vy: 0, size, state: "falling", safe, slot };
    this.drops.push(drop);
    return drop;
  }

  setLabel(lines: LabelLine[]): void {
    this.label.lines = lines;
    this.label.version++;
  }

  restingHeight(row: { level: number }): number {
    return TUBE.bottom + 0.1 + row.level * (TUBE.top - TUBE.bottom) * 0.84;
  }

  get dish(): Point {
    return { x: this.tubeX + 2.35, y: TUBE.bottom + 0.05 };
  }

  // ---- the crowd: one dot per patient

  /** Everyone pours out of the tube. Anyone already out walks back into line. */
  crowd(count: number): void {
    this.perPerson = unitsPerDot(count);
    const dots = Math.max(1, Math.round(count / this.perPerson));
    const places = lineUp(dots, this.crowdBox());
    if (this.people.length !== dots) {
      this.people = places.map(() => {
        const still = { ...this.mouth, size: 0 };
        return {
          ...still, from: still, to: still, progress: 1, wait: 0, seconds: 1, lift: 0,
          lit: false, home: true, refused: false,
        };
      });
    }
    this.people.forEach((person, i) => {
      person.lit = person.refused = false;
      const place = places[i];
      if (place) this.pourOut(person, place, 1.3);
    });
  }

  /** Light up this many people. The rest go back into the tube. */
  keep(count: number): void {
    const lit = Math.round(count / this.perPerson);
    this.people.forEach((person, i) => {
      person.lit = i < lit;
      if (i >= lit) this.goHome(person);
    });
  }

  /** The people who are left walk together to form their own number. */
  spell(count: number, shape: Shape, side: Side = "all"): void {
    const lit = Math.min(this.people.length, Math.max(1, Math.round(count / this.perPerson)));
    const places = shape(count.toLocaleString("en"), lit, this.crowdBox(side));
    this.people.forEach((person, i) => {
      const place = places[i];
      if (i < lit && place) this.send(person, place, between(0, 0.4), 1.4);
      else this.goHome(person);
    });
  }

  /** A second answer starts to come out. Always the same number of dots, whatever the answer is. */
  gather(): void {
    const box = this.crowdBox("right");
    for (const person of this.people.filter((one) => !one.lit).slice(0, CLOUD_DOTS)) {
      const [angle, reach] = [between(0, TAU), Math.sqrt(Math.random()) * box.width * 0.48];
      const at = {
        x: box.x + box.width / 2 + Math.cos(angle) * reach,
        y: box.y - box.height / 2 + Math.sin(angle) * reach,
      };
      this.pourOut(person, { ...at, size: 0.03 }, 1);
    }
  }

  /** Pull the answer back, leaving only a question mark. */
  refuse(shape: Shape, side: Side = "all"): void {
    const out = this.people.filter((person) => !person.lit && !person.home);
    const places = shape("?", Math.min(MARK_DOTS, out.length), this.crowdBox(side));
    out.forEach((person, i) => {
      const place = places[i];
      if (!place) return this.goHome(person, 0.45);
      person.refused = true;
      this.send(person, place, between(0.3, 0.6), 0.9);
    });
  }

  private pourOut(person: Person, place: Place, over: number): void {
    if (person.home) {
      const { x, y } = this.mouth;
      Object.assign(person, { x: x + between(-0.3, 0.3), y: y + between(-0.3, 0.3), size: 0, home: false });
    }
    this.send(person, place, between(0, over), 0.9);
  }

  private goHome(person: Person, within = 0.8): void {
    if (person.home) return;
    person.home = true;
    const { x, y } = this.mouth;
    this.send(person, { x: x + between(-0.6, 0.6), y: y - 0.35, size: 0 }, between(0, within * 0.5), within);
    person.lift = between(0.5, 1.6);
  }

  private send(person: Person, to: Place, wait: number, seconds: number): void {
    person.from = { x: person.x, y: person.y, size: person.size };
    person.to = to;
    person.progress = this.calm ? 1 : 0;
    person.wait = wait;
    person.seconds = seconds;
    person.lift = between(0.1, 0.9);
  }

  private crowdBox(side: Side = "all"): Box {
    const left = this.view.width * (this.narrow ? -0.05 : 0.07);
    const width = this.view.width * (this.narrow ? 0.5 : 0.385);
    if (side === "all") return { x: left, y: 2.5, width, height: 4.6 };
    return { x: left + (side === "right" ? width * 0.54 : 0), y: 2.1, width: width * 0.46, height: 3 };
  }

  // ---- motion

  move(seconds: number): void {
    const near = (now: number, goal: number, pace: number) =>
      this.calm ? goal : now + (goal - now) * Math.min(1, pace * seconds);
    this.time += seconds;
    this.speed = near(this.speed, this.calm ? 0.25 : this.speedGoal, 1.6);
    this.cap = near(this.cap, this.capGoal, this.slamming ? 15 : 5);
    this.lock = near(this.lock, this.lockGoal, 3);
    this.swing(seconds);
    this.tubeX = near(this.tubeX, this.tubePlace, 3);
    this.cleaned = near(this.cleaned, this.cleanGoal, 2);
    this.light = near(this.light, this.lightGoal, 6);
    this.label.shown = near(this.label.shown, this.label.goal, 6);
    this.tilt = near(this.tilt, this.speed > 6 ? 0.3 : 0, 1.4);
    if (this.beam !== null) this.beam += seconds;

    for (const row of this.rows) this.moveRow(row, seconds, near);
    for (const person of this.people) this.movePerson(person, seconds);
    for (const drop of this.drops) this.moveDrop(drop, seconds, near);
    this.drops = this.drops.filter((drop) => drop.state !== "gone");
    for (const hit of this.hits) hit.age += seconds;
    this.hits = this.hits.filter((hit) => hit.age < 0.9);
  }

  /** The tube and the liquid are two springs, the second one pulled along by the first. */
  private swing(seconds: number): void {
    if (this.slamming && this.cap < 0.05) {
      this.slamming = false;
      this.jolt(2.6);
      this.hits.push({ x: 0, age: 0 });
    }
    const goal = this.held ?? this.leanGoal;
    if (this.calm) {
      this.lean = this.slosh = goal;
      return;
    }
    const sway = this.held === null ? Math.sin(this.time * 0.7) * 0.025 : 0;
    this.leanSpeed += ((goal + sway - this.lean) * 55 - this.leanSpeed * 7) * seconds;
    this.lean += this.leanSpeed * seconds;
    this.sloshSpeed += ((this.lean - this.slosh) * 70 - this.sloshSpeed * 2.6) * seconds;
    this.slosh = Math.max(-0.75, Math.min(0.75, this.slosh + this.sloshSpeed * seconds));
  }

  private moveRow(row: Row, seconds: number, near: Near): void {
    if ((row.wait -= seconds) > 0) return;
    row.angle += this.speed * seconds * (1.15 - row.spread * 0.3);
    // As the tube spins, the liquid climbs the glass and dips in the middle.
    const climb = Math.max(0, this.speed - 2) / 14;
    const goal = this.restingHeight(row) + climb * (row.spread - 0.6) * 1.5 * row.level;
    if (row.y > goal + 0.25) {
      row.speed += 22 * seconds;
      row.y = Math.max(goal, row.y - row.speed * seconds);
    } else {
      row.speed = 0;
      row.y = near(row.y, goal, 6);
    }
    if (row.clean < 1 && this.cleaned > row.level * 0.9 + 0.06) {
      row.clean = Math.min(1, row.clean + seconds * 1.6);
    }
    row.flash = Math.max(0, row.flash - seconds);
  }

  private movePerson(person: Person, seconds: number): void {
    if (person.progress >= 1) {
      Object.assign(person, person.to);
      return;
    }
    if ((person.wait -= seconds) > 0) return;
    person.progress = Math.min(1, person.progress + seconds / person.seconds);
    const share = ease(person.progress);
    const { from, to } = person;
    person.x = from.x + (to.x - from.x) * share;
    person.y = from.y + (to.y - from.y) * share + person.lift * Math.sin(Math.PI * share);
    person.size = from.size + (to.size - from.size) * share;
  }

  private moveDrop(drop: Drop, seconds: number, near: Near): void {
    const place = this.dishPlace(drop.slot);
    if (drop.state === "resting") {
      drop.x = near(drop.x, place.x, 8);
      drop.y = near(drop.y, place.y, 8);
      return;
    }
    if (drop.state === "sinking") {
      drop.y -= 1.6 * seconds;
      drop.size -= 0.07 * seconds;
      if (drop.size <= 0.01) drop.state = "gone";
      return;
    }
    drop.vy -= 13 * seconds;
    drop.x += drop.vx * seconds;
    drop.y += drop.vy * seconds;
    if (drop.state === "falling" && drop.y <= LID) {
      this.hits.push({ x: drop.x - this.tubeX, age: 0 });
      this.jolt(drop.x < this.tubeX ? 1.7 : -1.7);
      if (!drop.safe) this.lock = 1;
      if (drop.safe) drop.state = "sinking";
      else Object.assign(drop, { state: "thrown", y: LID, vx: between(2, 2.9), vy: between(3, 5) });
    }
    if (drop.state === "thrown" && drop.vy < 0 && drop.y <= place.y) drop.state = "resting";
  }

  private dishPlace(slot: number): Point {
    const inRow = 7;
    return {
      x: this.dish.x + ((slot % inRow) - 3) * 0.19,
      y: this.dish.y + 0.12 + Math.floor(slot / inRow) * 0.19,
    };
  }
}

type Near = (now: number, goal: number, pace: number) => number;
/** `x` is the left edge and `y` the top edge. */
export interface Box extends Point {
  width: number;
  height: number;
}
export interface Place extends Point {
  size: number;
}
/** The whole crowd area, or half of it when two answers stand side by side. */
type Side = "all" | "left" | "right";
type Shape = (text: string, dots: number, box: Box) => Place[];

/** A plain grid, in random order so that no one's place says anything about them. */
function lineUp(count: number, box: Box): Place[] {
  const columns = Math.ceil(Math.sqrt((count * box.width) / box.height));
  const gap = Math.min(box.width / columns, 0.5);
  const places = Array.from({ length: count }, (_, i) => ({
    x: box.x + ((i % columns) + 0.5) * gap,
    y: box.y - (Math.floor(i / columns) + 0.5) * gap,
    size: gap * 0.34,
  }));
  for (let i = places.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [places[i], places[j]] = [places[j]!, places[i]!];
  }
  return places;
}
