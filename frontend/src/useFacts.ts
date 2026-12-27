import { useEffect, useState } from "react";

import { type Facts, getFacts } from "./api";

export function useFacts(): { facts: Facts | null; problem: string } {
  const [facts, setFacts] = useState<Facts | null>(null);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    getFacts().then(setFacts, () => setProblem("The server is not answering. Check that `clinical serve` is running, then reload."));
  }, []);
  return { facts, problem };
}
