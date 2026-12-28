import type { Attack, Quality } from "./api";
import { orFew, sentence } from "./director";
import { useFacts } from "./useFacts";

const number = (value: number) => value.toLocaleString("en");

export default function Results() {
  const { facts, problem } = useFacts();
  if (!facts) return <p className="problem">{problem}</p>;
  const { answer, quality, attacks } = facts;
  return (
    <div className="results">
      <header>
        <strong>Mini Clinical Data Platform</strong>
        <nav>
          <a href="/">Live screen</a>
          <a href="/docs">API</a>
        </nav>
      </header>
      <main>
        <section>
          <h1>{answer.title}</h1>
          <p className="total">
            {answer.patients === null ? answer.message : <><b>{number(answer.patients)}</b> patients</>}
          </p>
          <ol className="funnel">
            {answer.funnel.map((step) => (
              <li key={step.label}>
                <b>{step.patients === null ? "Hidden" : number(step.patients)}</b>
                {step.label}
              </li>
            ))}
          </ol>
        </section>
        <QualitySection quality={quality} />
        <AttackSection attacks={attacks} />
      </main>
      <footer>
        {facts.invented
          ? "These patients were invented for this demo, so the numbers differ from the supplied data."
          : "Synthetic patients only. Data: Coherent Data Set, MITRE, CC BY 4.0."}
      </footer>
    </div>
  );
}

function QualitySection({ quality }: { quality: Quality }) {
  return (
    <section>
      <h2>Every row is accounted for</h2>
      <p className="quiet">Rows are kept, or removed with a recorded reason. The run stops if even one row goes missing without one.</p>
      <div className="scroll">
        <table>
          <thead>
            <tr><th>File</th>{["Read", "Kept", "Rejected", "Exact repeats", "Withheld", "Unexplained"].map((name) => <th key={name} className="number">{name}</th>)}</tr>
          </thead>
          <tbody>
            {quality.files.map((file) => (
              <tr key={file.file}>
                <td>{file.file}.csv</td>
                {([file.read, file.kept, file.rejected, file.duplicate_removed, file.withheld, file.unexplained]).map((rows, i) => (
                  <td key={i} className="number">{number(rows)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="scroll">
        <table>
          <thead><tr><th>Rule</th><th>What happens</th><th className="number">Rows</th><th>Why</th></tr></thead>
          <tbody>
            {quality.rules.filter((rule) => rule.rows !== 0).map((rule) => (
              <tr key={rule.name}>
                <td>{sentence(rule.name)}</td><td>{sentence(rule.action)}</td>
                <td className="number">{orFew(rule.rows)}</td><td>{rule.why}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details>
        <summary>Rules that found nothing in this data</summary>
        <ul>{quality.rules.filter((rule) => rule.rows === 0).map((rule) => <li key={rule.name}>{sentence(rule.name)}: {rule.why}</li>)}</ul>
      </details>
    </section>
  );
}

function AttackSection({ attacks }: { attacks: Attack[] | null }) {
  return (
    <section>
      <h2>We tried to break it</h2>
      {attacks ? (
        <>
          <p className="quiet">{attacks.filter((attack) => attack.passed).length} of {attacks.length} attacks handled as expected, using invented patients.</p>
          <div className="scroll">
            <table>
              <thead><tr><th>Attack</th><th>Response</th><th>Result</th></tr></thead>
              <tbody>
                {attacks.map((attack) => (
                  <tr key={attack.attack}>
                    <td>{attack.attack}</td><td>{sentence(attack.actual)}</td>
                    <td className={attack.passed ? "good" : "bad"}>{attack.passed ? "Handled" : "Not handled"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <p>No attacks since the last run. Open the <a href="/">live screen</a> and choose “Attack it”.</p>
      )}
    </section>
  );
}
