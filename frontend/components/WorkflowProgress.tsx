"use client";

import { useEffect, useState } from "react";
import { api } from "../src/api";
import type { WorkflowProgress as WorkflowProgressState } from "../src/api/types";

export function WorkflowProgress({ enabled }: { enabled: boolean }) {
  const [progress, setProgress] = useState<WorkflowProgressState | null>(null);

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    const refresh = async () => {
      try {
        const next = await api.getWorkflowProgress();
        if (active) setProgress(next);
      } catch {
        if (active) setProgress(null);
      }
    };
    void refresh();
    const timer = window.setInterval(() => { void refresh(); }, 750);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [enabled]);

  if (!enabled || !progress) return null;

  return (
    <section className="workflow-progress" aria-label="Workflow progress" aria-live="polite">
      <div className="workflow-progress-heading">
        <strong>{progress.phase.replaceAll("_", " ")}</strong>
        <span>{progress.percentage}%</span>
      </div>
      <progress value={progress.percentage} max="100" aria-label={progress.message} />
      <p>{progress.message}</p>
      {progress.agents.length > 0 && <ul>
        {progress.agents.map((agent) => (
          <li key={agent.name}>
            <div className="workflow-agent-heading">
              <span>{agent.name}</span>
              <span>{agent.percentage}% · {agent.state.replaceAll("_", " ")}</span>
            </div>
            <progress value={agent.percentage} max="100" aria-label={`${agent.name}: ${agent.message}`} />
            <span className="workflow-agent-state">{agent.message}</span>
          </li>
        ))}
      </ul>}
    </section>
  );
}