import { describe, expect, it } from "vitest";

import { type Attack, readLines } from "./api";
import { nudge, wasLetIn } from "./director";
import { type Answers, toStudy } from "./QuestionForm";
import { Simulation, unitsPerDot } from "./simulation";

const run = (simulation: Simulation, seconds: number) => {
  for (let time = 0; time < seconds; time += 0.03) simulation.move(0.03);
};
const form: Answers = { condition: "", drug: "", lab: "", limit: "above", value: "", when: "any_time", sex: "" };

describe("the picture tells the truth", () => {
  it("uses one dot per item until there are too many to draw", () => {
    expect(unitsPerDot(3539)).toBe(1);
    expect(unitsPerDot(1_891_032)).toBe(500);
  });

  it("lights exactly as many people as were counted", () => {
    const simulation = new Simulation();
    simulation.crowd(3539);
    simulation.keep(215);
    simulation.keep(66);
    expect(simulation.people).toHaveLength(3539);
    expect(simulation.people.filter((person) => person.lit)).toHaveLength(66);
  });

  it("pours, cleans and removes rows in proportion", () => {
    const simulation = new Simulation();
    simulation.expect(1000);
    simulation.pour(0, 1000, 0.5);
    simulation.cleanGoal = 1;
    run(simulation, 8);
    expect(simulation.rows.every((row) => row.clean === 1)).toBe(true);
    simulation.remove(20);
    run(simulation, 4);
    expect(simulation.rows).toHaveLength(980);
    expect(simulation.drops.filter((drop) => drop.state === "resting")).toHaveLength(20);
  });

  it("bounces bad drops and lets safe ones in", () => {
    const simulation = new Simulation();
    simulation.attack(false);
    simulation.attack(true);
    run(simulation, 6);
    expect(simulation.drops.map((drop) => drop.safe)).toEqual([false]);
  });
});

describe("the tube", () => {
  const places = (_: string, dots: number) => Array.from({ length: dots }, () => ({ x: 0, y: 0, size: 0.1 }));

  it("takes back everyone who does not match", () => {
    const simulation = new Simulation();
    simulation.crowd(500);
    run(simulation, 3);
    simulation.keep(66);
    run(simulation, 3);
    expect(simulation.people.filter((person) => person.size > 0)).toHaveLength(66);
  });

  it("shows a refusal the same way however many people are in the data", () => {
    const marks = [300, 3000].map((patients) => {
      const simulation = new Simulation();
      simulation.crowd(patients);
      simulation.refuse(places);
      simulation.slam();
      run(simulation, 4);
      expect([Math.round(simulation.cap), Math.round(simulation.lock)]).toEqual([0, 1]);
      return simulation.people.filter((person) => person.size > 0).length;
    });
    expect(marks).toEqual([60, 60]);
  });

  it("leans while it is held and stands up again after", () => {
    const simulation = new Simulation();
    simulation.hold(0.5, 20);
    run(simulation, 3);
    expect(simulation.lean).toBeCloseTo(0.5, 1);
    simulation.hold(null);
    run(simulation, 6);
    expect(Math.abs(simulation.lean)).toBeLessThan(0.1);
  });
});

describe("messages and questions", () => {
  it("reads messages that arrive in pieces", async () => {
    const pieces = ['{"step":"do', 'ne"}\n{"step":"error","mess', 'age":"é"}\n'];
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        for (const piece of pieces) controller.enqueue(new TextEncoder().encode(piece));
        controller.close();
      },
    });
    const messages = [];
    for await (const message of readLines(body)) messages.push(message);
    expect(messages).toEqual([{ step: "done" }, { step: "error", message: "é" }]);
  });

  it("knows which attacks got in", () => {
    const actual = (text: string) => wasLetIn({ actual: text } as Attack);
    expect(actual("changed: unit_converted, counted")).toBe(true);
    expect(actual("not counted")).toBe(false);
    expect(actual("duplicate_removed: exact_duplicate")).toBe(false);
  });

  it("nudges the limit without touching the original", () => {
    const study = { title: "t", all_of: [{ lab: { code: "4548-4", above: 5.7 } }] };
    expect(nudge(study).all_of[0]?.lab).toEqual({ code: "4548-4", at_least: 5.7 });
    expect(study.all_of[0]?.lab.above).toBe(5.7);
  });

  it("builds a study from the form, or says what is missing", () => {
    expect(toStudy(form, "t")).toBe("Choose at least one thing to look for.");
    expect(toStudy({ ...form, lab: "x", when: "after" }, "t")).toContain("Choose a drug");
    expect(toStudy({ ...form, drug: "metformin", lab: "x", value: "0", when: "after" }, "t")).toEqual({
      title: "t",
      start_event: { drug: { ingredient: "metformin" } },
      all_of: [{ lab: { code: "x", above: 0 }, when: "after" }],
    });
  });
});
