import { type FormEvent, useState } from "react";

import type { Criterion, Facts, Item, Study } from "./api";

export interface Answers {
  condition: string;
  drug: string;
  lab: string;
  limit: "above" | "at_least" | "below" | "at_most";
  value: string;
  when: "any_time" | "after" | "before";
  sex: "" | "F" | "M";
}
const NOTHING: Answers = {
  condition: "", drug: "", lab: "", limit: "above", value: "", when: "any_time", sex: "",
};

/** Turn the form into a study, or explain what is missing. */
export function toStudy(form: Answers, title: string): Study | string {
  const all_of: Criterion[] = [];
  const timed = form.lab !== "" && form.when !== "any_time";
  if (timed && !form.drug) return "Choose a drug to measure the timing from.";
  if (form.drug && !timed) all_of.push({ drug: { ingredient: form.drug } });
  if (form.condition) all_of.push({ condition: { codes: [form.condition] } });
  if (form.sex) all_of.push({ person: { sex: form.sex } });
  if (form.lab) {
    const lab = { code: form.lab, ...(form.value !== "" && { [form.limit]: Number(form.value) }) };
    all_of.push(timed ? { lab, when: form.when } : { lab });
  }
  if (!all_of.length) return "Choose at least one thing to look for.";
  return { title, all_of, ...(timed && { start_event: { drug: { ingredient: form.drug } } }) };
}

interface Props {
  catalog: Facts["catalog"];
  onAsk: (study: Study) => void;
  onClose: () => void;
}

export function QuestionForm({ catalog, onAsk, onClose }: Props) {
  const [form, setForm] = useState(NOTHING);
  const [problem, setProblem] = useState("");
  const field = (name: keyof Answers) => ({
    value: form[name],
    onChange: (event: { target: { value: string } }) => setForm({ ...form, [name]: event.target.value }),
  });
  const nameOf = (items: Item[], code: string) => items.find((item) => item.code === code)?.name;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const parts = [
      { F: "Women", M: "Men", "": "Patients" }[form.sex],
      form.condition && `with ${nameOf(catalog.conditions, form.condition)?.toLowerCase()}`,
      form.drug && `on ${form.drug}`,
      form.lab && `with ${nameOf(catalog.labs, form.lab)}`,
      form.lab && form.value && `${form.limit.replace("_", " ")} ${form.value}`,
    ];
    const study = toStudy(form, parts.filter(Boolean).join(" ").slice(0, 120));
    if (typeof study === "string") setProblem(study);
    else onAsk(study);
  };

  return (
    <form className="story ask" onSubmit={submit}>
      <h1>Who are you looking for?</h1>
      <label>
        Diagnosis
        <select autoFocus {...field("condition")}>
          <option value="">Any</option>
          {catalog.conditions.map((item) => <option key={item.code} value={item.code}>{item.name}</option>)}
        </select>
      </label>
      <label>
        Drug
        <select {...field("drug")}>
          <option value="">Any</option>
          {catalog.drugs.map((item) => <option key={item.code} value={item.code}>{item.name}</option>)}
        </select>
      </label>
      <label>
        Lab test
        <select {...field("lab")}>
          <option value="">Any</option>
          {catalog.labs.filter((item) => item.unit).map((item) => (
            <option key={item.code} value={item.code}>{item.name} ({item.unit})</option>
          ))}
        </select>
      </label>
      <div className="pair">
        <label>
          Result is
          <select {...field("limit")}>
            <option value="above">above</option>
            <option value="at_least">at least</option>
            <option value="below">below</option>
            <option value="at_most">at most</option>
          </select>
        </label>
        <label>Value <input type="number" step="any" {...field("value")} /></label>
      </div>
      <div className="pair">
        <label>
          Lab taken
          <select {...field("when")}>
            <option value="any_time">at any time</option>
            <option value="after">after the first dose</option>
            <option value="before">before the first dose</option>
          </select>
        </label>
        <label>
          Sex
          <select {...field("sex")}>
            <option value="">Any</option>
            <option value="F">Female</option>
            <option value="M">Male</option>
          </select>
        </label>
      </div>
      <p className="problem" role="alert">{problem}</p>
      <div className="controls">
        <button className="main">Count patients</button>
        <button type="button" onClick={onClose}>Close</button>
      </div>
    </form>
  );
}
