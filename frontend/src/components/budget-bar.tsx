"use client";

import { useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";

type Budget = {
  provider: string;
  model: string | null;
  limit: number;
  used: number;
  resets_at: string;
};

export function BudgetBar({ token }: { token: string }) {
  const [budget, setBudget] = useState<Budget | null>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let retry: number;
    async function connect() {
      try {
        // EventSource cannot send the session's Authorization header.
        const response = await fetch(API_BASE + "/api/v1/budget?stream=true", {
          headers: { Authorization: "Bearer " + token },
          signal: controller.signal,
          cache: "no-store",
        });
        if (!response.ok || !response.body)
          throw new Error("Stream unavailable");
        const reader = response.body
          .pipeThrough(new TextDecoderStream())
          .getReader();
        let buffer = "";
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          const events = (buffer + value).split("\n\n");
          buffer = events.pop() || "";
          for (const event of events) {
            if (event.startsWith("data: ")) {
              setBudget(JSON.parse(event.slice(6)));
              setOffline(false);
            }
          }
        }
      } catch {
        // A sleeping service or a network interruption can end a stream.
      }
      if (!controller.signal.aborted) {
        setOffline(true);
        retry = window.setTimeout(connect, 5000);
      }
    }
    void connect();
    return () => {
      controller.abort();
      window.clearTimeout(retry);
    };
  }, [token]);

  const percent = budget?.limit ? (100 * budget.used) / budget.limit : 0;
  const reset =
    budget &&
    new Date(budget.resets_at).toLocaleTimeString(undefined, {
      hour: "numeric",
      minute: "2-digit",
      timeZoneName: "short",
    });
  return (
    <section
      aria-label="Relay daily AI budget"
      className="flex flex-wrap items-center gap-x-5 gap-y-2 border-b bg-white px-5 py-3 text-xs text-muted-foreground sm:px-6 xl:px-8"
    >
      {offline ? (
        "Budget unavailable · Reconnecting…"
      ) : !budget ? (
        "Connecting to AI budget…"
      ) : !budget.model ? (
        "AI review offline · Analyst review available"
      ) : (
        <>
          <span className="min-w-0 break-all font-medium text-foreground">
            {budget.provider} · {budget.model}
          </span>
          <div className="flex min-w-0 flex-auto items-center gap-3">
            <span>Relay daily budget</span>
            <progress
              aria-label="Daily token budget used"
              className="h-2 w-24 flex-1 accent-primary"
              value={Math.min(100, percent)}
              max={100}
            />
            <strong className="tabular-nums text-foreground">
              {Number(percent.toFixed(2))}% used
            </strong>
          </div>
          <span>
            {budget.used.toLocaleString()} / {budget.limit.toLocaleString()}{" "}
            tokens incl. reservations · Resets {reset}
          </span>
        </>
      )}
    </section>
  );
}
