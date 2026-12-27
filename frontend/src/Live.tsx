import { Component, type ReactNode, useEffect, useMemo, useRef, useState } from "react";

import type { Facts, Study } from "./api";
import { Director, EMPTY, type Part, type Story } from "./director";
import { QuestionForm } from "./QuestionForm";
import Scene from "./Scene";
import { Simulation } from "./simulation";
import { useFacts } from "./useFacts";

const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

export default function Live() {
  const { facts, problem } = useFacts();
  if (!facts) return <p className="problem">{problem}</p>;
  return <LiveScreen facts={facts} />;
}

function LiveScreen({ facts }: { facts: Facts }) {
  const [story, setStory] = useState<Story>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const simulation = useMemo(() => new Simulation(calm), []);
  const director = useMemo(() => new Director(simulation, facts, setStory, calm), [simulation, facts]);
  useEffect(() => director.open(), [director]);

  const perform = async (act: () => Promise<void>) => {
    setAsking(false);
    setBusy(true);
    try {
      await act();
    } catch (error) {
      const reason = error instanceof Error && error.message ? error.message : "Check that the server is still running, then try again.";
      setStory({ ...EMPTY, headline: "That did not work", detail: reason });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={story.dark ? "live dark" : "live"}>
      <WithoutGraphics><Scene simulation={simulation} /></WithoutGraphics>
      <header>
        <strong>Mini Clinical Data Platform</strong>
        <nav>
          <a href="/results">Results and data quality</a>
          <a href="/docs">API</a>
        </nav>
      </header>
      <main>
        {asking ? (
          <QuestionForm catalog={facts.catalog} onAsk={(study: Study) => perform(() => director.ask(study))} onClose={() => setAsking(false)} />
        ) : (
          <Words story={story} />
        )}
        {!asking && (
          <aside className={story.log ? "notes log" : "notes"}>
            {story.notes.map((note) => (
              <p key={note.id} className={note.tone}>
                <b>{note.big}</b>
                {note.words}
              </p>
            ))}
          </aside>
        )}
        {!asking && (
          <ul className="verdicts">
            {story.verdicts.map(({ words, refused }) => <li key={words} className={refused ? "refused" : ""}>{words}</li>)}
          </ul>
        )}
        <p className="caption">{story.caption}</p>
      </main>
      <footer>
        <div className="controls">
          <button className="main" disabled={busy || !facts.can_run} onClick={() => perform(() => director.run())}>
            Run the pipeline
          </button>
          <button disabled={busy} onClick={() => perform(() => director.attack())}>Attack it</button>
          <button disabled={busy} onClick={() => perform(() => director.cheat())}>Try to cheat</button>
          <button disabled={busy} onClick={() => setAsking(!asking)}>Ask a question</button>
        </div>
        <Timeline parts={story.timeline} />
      </footer>
    </div>
  );
}

/** If the browser cannot draw in 3D, the words and numbers still work on their own. */
class WithoutGraphics extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  override render() {
    return this.state.failed ? <div /> : this.props.children;
  }
}

function Words({ story }: { story: Story }) {
  return (
    <section className="story" aria-live="polite">
      <h1>{story.headline}</h1>
      {story.detail && <p className="quiet">{story.detail}</p>}
      {story.counter && (
        <p className={story.counter.clean ? "counter clean" : "counter"}>
          <RollingNumber value={story.counter.value} /> {story.counter.words}
        </p>
      )}
      <ol className="funnel">
        {story.funnel.map((step) => (
          <li key={step.label}>
            <b>{step.patients === null ? "Hidden" : step.patients.toLocaleString("en")}</b>
            {step.label}
          </li>
        ))}
      </ol>
    </section>
  );
}

function RollingNumber({ value }: { value: number }) {
  const [shown, setShown] = useState(calm ? value : 0);
  const now = useRef(shown);
  useEffect(() => {
    const from = now.current;
    const began = performance.now();
    let frame = 0;
    const tick = (time: number) => {
      const share = calm ? 1 : Math.min(1, Math.max(0, time - began) / 900);
      now.current = Math.round(from + (value - from) * share);
      setShown(now.current);
      if (share < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return <b>{shown.toLocaleString("en")}</b>;
}

function Timeline({ parts }: { parts: Part[] }) {
  return (
    <div className="timeline" aria-hidden="true">
      {parts.map((part) => (
        <div key={part.name} className={part.state} style={{ flexGrow: Math.max(0.01, part.seconds) }}>
          {part.name} {part.seconds > 0 && `${part.seconds.toFixed(1)} s`}
        </div>
      ))}
    </div>
  );
}
