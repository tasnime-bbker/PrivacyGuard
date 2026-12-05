"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Button } from "@fluentui/react-components";
import Link from "next/link";
import { api } from "../src/api";
import type { WorkflowProgress as WorkflowProgressState } from "../src/api/types";

const labels: Record<string, string> = {
  IDCrawl: "Profile discovery",
  Serper: "Public search",
  Apify: "LinkedIn",
  Instagram: "Instagram",
  "Facebook scraper": "Facebook",
  "Facebook Google search": "Facebook mentions",
};
const terminalStates: Record<string, string> = {
  complete: "Done",
  partial: "Partial results",
  failed: "Failed",
  missing_config: "Unavailable",
  rejected: "Rejected",
  unsupported: "Unavailable",
  stopped: "Stopped",
  platform_blocked: "Blocked",
};
const failureStates = new Set(["partial", "failed", "missing_config", "rejected", "platform_blocked"]);
const isRunning = (state: string) => !terminalStates[state] && state !== "waiting";
const formatNames = new Intl.ListFormat("en", { type: "conjunction" });
const STALL_MS = 20_000;
const REFRESH_MS = 1000;

type Snapshot = { progress: WorkflowProgressState; fingerprint: string; milestone: string; updatedAt: number };

type Props = {
  enabled: boolean;
  working?: boolean;
  title?: string;
  startingMessage?: string;
  scrollIntoView?: boolean;
  onStopRequested?: () => void;
  onStopped?: () => void;
  showResultsLink?: boolean;
  showFailureDetails?: boolean;
};

export function WorkflowProgress({
  enabled,
  working = false,
  title = "Self-check progress",
  startingMessage = "Getting the self-check ready.",
  scrollIntoView = false,
  onStopRequested,
  onStopped,
  showResultsLink = true,
  showFailureDetails = true,
}: Props) {
  const headingId = useId();
  const panel = useRef<HTMLElement>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [clock, setClock] = useState({ now: 0, startedAt: 0 });
  const [connectionInterrupted, setConnectionInterrupted] = useState(false);
  const [stopRequest, setStopRequest] = useState<"idle" | "stopping" | "stopped" | "failed">("idle");

  async function stop() {
    setStopRequest("stopping");
    onStopRequested?.();
    try {
      const stopped = await api.stopSelfCheck();
      setStopRequest(stopped ? "stopped" : "failed");
      if (stopped) onStopped?.();
    } catch {
      setStopRequest("failed");
    }
  }

  useEffect(() => {
    if (!enabled) return;
    let mounted = true;
    let timer: number | undefined;
    let keepPolling = working;
    const refresh = async () => {
      try {
        const progress = await api.getWorkflowProgress();
        if (!mounted) return;
        const fingerprint = JSON.stringify(progress);
        const milestone = JSON.stringify(progress.agents.map(({ name, state, percentage }) => [name, state, percentage]));
        const updatedAt = Date.now();
        setSnapshot((previous) => previous?.fingerprint === fingerprint ? previous : {
          progress, fingerprint, milestone, updatedAt: previous?.milestone === milestone ? previous.updatedAt : updatedAt,
        });
        setConnectionInterrupted(false);
        keepPolling = (working && !progress.phase.startsWith("stop")) || progress.active || progress.phase === "stopping";
      } catch {
        if (mounted) setConnectionInterrupted(true);
      }
      if (mounted && keepPolling) timer = window.setTimeout(refresh, REFRESH_MS);
    };
    void refresh();
    return () => {
      mounted = false;
      window.clearTimeout(timer);
    };
  }, [enabled, working, stopRequest]);

  const progress = snapshot?.progress;
  const agents = progress?.agents ?? [];
  const active = agents.filter(({ state }) => isRunning(state));
  const phase = progress?.phase;
  const stopped = stopRequest === "stopped" || phase === "stopped";
  const stopping = stopRequest === "stopping" || phase === "stopping";
  const stopFailed = !stopped && !stopping && (stopRequest === "failed" || phase === "stop_incomplete");
  const running = enabled && !stopped && !stopping && !stopFailed && (working || progress?.active === true);

  useEffect(() => {
    if (!running) return;
    const startedAt = Date.now();
    setClock({ now: startedAt, startedAt });
    const timer = window.setInterval(() => setClock({ now: Date.now(), startedAt }), REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [running]);

  useEffect(() => {
    if (enabled && scrollIntoView) panel.current?.scrollIntoView({ block: "nearest" });
  }, [enabled, scrollIntoView]);

  if (!enabled || (!running && !progress && !stopping && !stopFailed && !stopped)) return null;

  const activeNames = formatNames.format(active.map(({ name }) => labels[name] ?? "Account review"));
  const allDone = agents.length > 0 && agents.every(({ state }) => state === "complete");
  const currentMessage = stopped ? "Self-check stopped."
    : stopping ? "Stopping your self-check."
    : stopFailed ? "We couldn’t confirm that every check stopped. Try again."
    : running && active.length ? `In progress — ${activeNames}.`
    : running ? startingMessage
    : phase === "discovery_complete" ? "Profile discovery is complete."
    : phase === "ready" ? "Ready to check your details."
    : allDone ? "Your checks are complete." : "";
  const elapsed = Math.max(0, Math.floor((clock.now - clock.startedAt) / 1000));
  const timeText = Math.floor(elapsed / 60) + ":" + String(elapsed % 60).padStart(2, "0");
  const lastUpdate = Math.max(snapshot?.updatedAt ?? 0, clock.startedAt);
  const longWait = running && clock.now - lastUpdate >= STALL_MS;

  return (
    <section className="workflow-progress" ref={panel} aria-labelledby={headingId}>
      <div className="workflow-progress-heading">
        <h2 id={headingId}>{title}</h2>
        <span className="workflow-progress-time">{running ? timeText + " elapsed" : allDone && !stopped ? "Complete" : ""}</span>
      </div>
      {(running || stopping || (allDone && !stopped)) && <progress value={running || stopping ? undefined : 100} max="100" aria-label={title} />}
      {currentMessage && <p className="workflow-progress-message" role="status">{currentMessage}</p>}
      {longWait && <p className="workflow-progress-wait" role="status">
        {connectionInterrupted ? "Waiting for the next progress update." : "Still working. Some profiles take a little longer to read."}
      </p>}
      {agents.length > 0 && (
        <ul>
          {agents.map((agent) => {
            const name = labels[agent.name] ?? "Account review";
            const activeAgent = isRunning(agent.state);
            return (
              <li key={agent.name}>
                <div className="workflow-agent-heading">
                  <strong>{name}</strong>
                  <span className="workflow-agent-state">{terminalStates[agent.state] ?? (activeAgent ? "In progress" : "Waiting")}</span>
                </div>
                {activeAgent && <progress value={agent.percentage > 0 && agent.percentage < 100 ? agent.percentage : undefined}
                  max="100" aria-label={name + " progress"} />}
                {showFailureDetails && failureStates.has(agent.state) && agent.message && <p className="workflow-agent-message">{agent.message}</p>}
              </li>
            );
          })}
        </ul>
      )}
      {(running || stopping || stopFailed) && (
        <Button type="button" style={{ marginTop: 12 }} disabled={stopping} onClick={() => void stop()}>
          {stopping ? "Stopping…" : stopFailed ? "Try stopping again" : "Stop self-check"}
        </Button>
      )}
      {stopped && showResultsLink && <p className="workflow-progress-message"><Link href="/results">View results so far</Link></p>}
    </section>
  );
}
