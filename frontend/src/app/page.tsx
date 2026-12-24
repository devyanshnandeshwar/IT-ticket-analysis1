"use client";

import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import {
  Activity,
  ArrowRight,
  BookOpen,
  Check,
  ChevronRight,
  CircleHelp,
  ClipboardList,
  Download,
  FileText,
  Layers3,
  LoaderCircle,
  Plus,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { ClassificationReview } from "@/components/classification-review";
import {
  api,
  ApiError,
  type Analysis,
  type Hit,
  type Metrics,
  type Ticket,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import applications from "@/lib/catalog.json";
import taxonomy from "../../../backend/data/taxonomy.json";

const supportTopics = taxonomy.labels.reduce<Record<string, string[]>>(
  (topics, { category, subcategory }) => {
    (topics[category] ??= []).push(subcategory);
    return topics;
  },
  {},
);

type View = "queue" | "new" | "knowledge" | "metrics";
const views = [
  { id: "queue" as View, label: "Ticket workspace", icon: ClipboardList },
  { id: "knowledge" as View, label: "Knowledge search", icon: BookOpen },
  { id: "metrics" as View, label: "Resolution metrics", icon: Activity },
];
const filterFields = [
  "application",
  "category",
  "environment",
  "status",
  "assignment_group",
  "date_from",
  "date_to",
];
const labels: Record<string, string> = {
  application: "Application",
  category: "Category",
  environment: "Environment",
  status: "Status",
  assignment_group: "Support group",
  date_from: "From date",
  date_to: "To date",
};
function date(value: string) {
  return new Date(value).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
function duration(value: number | null) {
  return value === null ? "—" : `${(value / 60).toFixed(1)} min`;
}
function Field({
  label,
  id,
  children,
}: {
  label: string;
  id: string;
  children: ReactNode;
}) {
  return (
    <div>
      <label htmlFor={id}>{label}</label>
      {children}
    </div>
  );
}

export default function Home() {
  const [view, setView] = useState<View>("queue");
  const [token, setToken] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [selected, setSelected] = useState<Ticket | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const needsIntakeDetails =
    analysis?.scope === "invalid_request" ||
    analysis?.scope === "needs_information";
  const [runs, setRuns] = useState<Analysis[]>([]);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [simulated, setSimulated] = useState(true);
  const [health, setHealth] = useState<{
    storage: string;
    ai_configured: boolean;
  } | null>(null);
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [diagnosticAnswers, setDiagnosticAnswers] = useState<
    Record<string, string>
  >({});
  const [filters, setFilters] = useState<Record<string, string>>({});

  async function refresh(currentToken: string, selectedId?: string) {
    const result = await api<{ items: Ticket[] }>(
      "/api/v1/tickets",
      currentToken,
    );
    setTickets(result.items);
    if (selectedId)
      setSelected(result.items.find((t) => t.id === selectedId) || null);
  }
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await action();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        localStorage.removeItem("relay-session");
        setToken(null);
        setTickets([]);
        setSelected(null);
        setAnalysis(null);
        setRuns([]);
        setHits(null);
        setMetrics(null);
      }
      setError(
        e instanceof Error
          ? e.message
          : "The request could not be completed. Try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    const saved = localStorage.getItem("relay-session");
    setToken(saved);
    setReady(true);
    void api<{ storage: string; ai_configured: boolean }>("/health", null)
      .then(setHealth)
      .catch(() => {});
    if (saved) void run(() => refresh(saved));
    // Restore once; subsequent reads follow explicit analyst actions.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  async function start() {
    const result = await api<{ token: string }>("/api/v1/sessions", null, {});
    localStorage.setItem("relay-session", result.token);
    setToken(result.token);
    await refresh(result.token);
    setMessage(
      "Your private demo workspace is ready. Sessions expire after 24 hours.",
    );
  }
  async function open(ticket: Ticket) {
    const result = await api<{ items: Analysis[] }>(
      `/api/v1/tickets/${ticket.id}/analyses`,
      token,
    );
    setSelected(ticket);
    setDiagnosticAnswers({});
    setRuns(result.items);
    setAnalysis(result.items[0] || null);
  }
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await run(async () => {
      const payload = Object.fromEntries(data.entries());
      const result = await api<Ticket>("/api/v1/tickets", token, payload);
      await refresh(token!, result.id);
      setAnalysis(null);
      setRuns([]);
      setDiagnosticAnswers({});
      setView("queue");
      setMessage(
        "Ticket created. Review the details, then run analysis or record a manual outcome.",
      );
    });
  }
  async function analyze() {
    if (!selected) return;
    const result = await api<Analysis>(
      `/api/v1/tickets/${selected.id}/analyses`,
      token,
      { filters: activeFilters(), diagnostic_answers: diagnosticAnswers },
    );
    setAnalysis(result);
    setRuns((previous) => [result, ...previous]);
    await refresh(token!, selected.id);
    setMessage(
      "Analysis saved with its source evidence. Review the suggestions before recording an outcome.",
    );
  }
  function activeFilters() {
    return Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
  }
  async function feedback(type: string, id: string, verdict: string) {
    if (!analysis) return;
    await api(`/api/v1/analyses/${analysis.id}/feedback`, token, {
      target_type: type,
      target_id: id,
      verdict,
    });
    setMessage("Feedback saved. Ticket resolution status is unchanged.");
  }
  async function recordOutcome(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await run(async () => {
      await api(`/api/v1/tickets/${selected!.id}/outcomes`, token, {
        event: selected!.resolved_at ? "reopened" : "resolved",
        verification_note: data.get("verification_note"),
        simulated: data.get("simulated") === "on",
      });
      await refresh(token!, selected!.id);
      setMessage("Outcome recorded with a server timestamp.");
    });
  }
  async function exportAudit() {
    const data = await api(`/api/v1/analyses/${analysis!.id}/audit`, token);
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = `audit-${analysis!.id}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }
  const feedbackControls = (type: string, id: string) => (
    <div
      className="mt-3 flex flex-wrap gap-2"
      aria-label={`Feedback for ${id}`}
    >
      {["useful", "incorrect", "unresolved"].map((verdict) => (
        <Button
          key={verdict}
          size="sm"
          variant="outline"
          disabled={busy}
          onClick={() => run(() => feedback(type, id, verdict))}
        >
          {verdict[0].toUpperCase() + verdict.slice(1)}
        </Button>
      ))}
    </div>
  );
  function sourceCard(hit: Hit, withFeedback = false) {
    return (
      <article key={hit.id} className="rounded-lg border p-4">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="font-mono text-xs text-primary">
            {hit.id} · v{hit.version}
          </span>
          <span className="badge">
            {hit.source_type === "kb"
              ? "Knowledge article"
              : "Historical ticket"}
          </span>
          <span className="text-xs text-muted-foreground">
            Synthetic · {hit.reviewed ? "Curated" : "Unreviewed"}
          </span>
        </div>
        <h4 className="font-semibold">{hit.title}</h4>
        <p className="mt-2 text-sm text-muted-foreground">{hit.text}</p>
        <p className="mt-2 text-xs text-muted-foreground">
          {hit.application} / {hit.environment} · {hit.assignment_group} ·{" "}
          {hit.status}
        </p>
        <p className="mt-2 text-xs">{hit.relevance_reason}</p>
        <p className="mt-1 text-xs text-muted-foreground">
          {hit.relation === "possible_duplicate"
            ? "Possible duplicate (unconfirmed)"
            : "Related candidate"}{" "}
          · ranking score {hit.score.toFixed(3)} (not probability)
        </p>
        {hit.approval_status && (
          <p className="mt-2 text-xs text-muted-foreground">
            Article: {hit.approval_status} · compatible versions:{" "}
            {hit.applicable_versions?.join(", ")}
          </p>
        )}
        {hit.duplicate_basis && (
          <p className="mt-2 text-xs text-muted-foreground">
            {hit.duplicate_basis}
          </p>
        )}
        {hit.resolution_notes && (
          <details className="mt-3 text-xs">
            <summary className="cursor-pointer font-medium">
              Historical outcome · {hit.resolution_category || "Unclassified"} ·{" "}
              {hit.resolution_success
                ? "Reported successful"
                : "Reported unsuccessful"}
            </summary>
            <p className="mt-2 leading-5 text-muted-foreground">
              {hit.resolution_notes}
            </p>
            <p className="mt-2 text-muted-foreground">
              Simulated evidence; outcome status does not by itself authorize
              repeating the action.
            </p>
          </details>
        )}
        {withFeedback && feedbackControls("match", hit.id)}
      </article>
    );
  }
  function filterControls() {
    return (
      <details className="rounded-lg border bg-white p-3">
        <summary className="cursor-pointer text-sm font-medium">
          Evidence filters{" "}
          <span className="ml-2 text-xs text-muted-foreground">
            {Object.keys(activeFilters()).length} active
          </span>
        </summary>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {filterFields.map((field) => (
            <Field key={field} id={`filter-${field}`} label={labels[field]}>
              <Input
                id={`filter-${field}`}
                type={field.startsWith("date") ? "date" : "text"}
                value={filters[field] || ""}
                onChange={(e) =>
                  setFilters({ ...filters, [field]: e.target.value })
                }
              />
            </Field>
          ))}
        </div>
        <p className="mt-3 text-xs text-muted-foreground">
          Analysis preserves the ticket’s application and environment. Filters
          apply to both knowledge and historical tickets.
        </p>
      </details>
    );
  }

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[232px_1fr]">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:bg-white focus:p-3"
      >
        Skip to workspace
      </a>
      <aside className="flex flex-col bg-[#122a31] text-white lg:sticky lg:top-0 lg:h-screen">
        <div className="flex items-center gap-3 px-6 py-7">
          <div className="flex size-9 items-center justify-center rounded-xl bg-[#c4e9d9] text-[#173c34]">
            <Layers3 size={22} />
          </div>
          <div>
            <p className="text-xl font-semibold tracking-tight">
              relay<span className="text-[#9ebbb8]">.</span>
            </p>
            <p className="text-[10px] tracking-[.15em] text-[#b2c9c8]">
              IT SERVICE INTELLIGENCE
            </p>
          </div>
        </div>
        <nav
          className="flex gap-1 overflow-auto px-3 pb-4 lg:flex-col lg:pt-6"
          aria-label="Workspace navigation"
        >
          {views.map((item) => (
            <button
              key={item.id}
              onClick={() => {
                setView(item.id);
                if (item.id === "metrics" && token)
                  void run(async () =>
                    setMetrics(
                      await api<Metrics>(
                        `/api/v1/metrics?simulated=${simulated}`,
                        token,
                      ),
                    ),
                  );
              }}
              aria-current={view === item.id ? "page" : undefined}
              className={cn(
                "flex shrink-0 items-center gap-3 rounded-lg px-3 py-3 text-left text-sm text-[#bbced0] transition-colors hover:bg-white/10",
                view === item.id && "bg-white/10 text-white",
              )}
            >
              <item.icon size={17} />
              {item.label}
            </button>
          ))}
        </nav>
        <div className="mt-auto hidden p-5 lg:block">
          <div className="rounded-lg border border-white/15 p-4">
            <ShieldCheck className="mb-3 text-[#a8dac5]" size={22} />
            <p className="text-sm font-medium">You make the final call.</p>
            <p className="mt-2 text-xs leading-5 text-[#b2c9c8]">
              Every suggestion is linked to evidence. Resolution always requires
              your review.
            </p>
          </div>
          <div className="mt-5 flex items-center gap-3">
            <div className="flex size-8 items-center justify-center rounded-full bg-white/10 text-xs">
              DA
            </div>
            <div>
              <p className="text-xs font-medium">Demo analyst</p>
              <p className="mt-1 text-[10px] text-[#b2c9c8]">
                Private 24-hour session
              </p>
            </div>
          </div>
        </div>
      </aside>
      <div className="min-w-0">
        <header className="flex h-16 items-center justify-between border-b bg-white px-5 lg:px-9">
          <p className="flex items-center gap-2 text-xs text-muted-foreground">
            Workspace <ChevronRight size={12} />
            <span className="text-foreground">
              {view === "new"
                ? "New ticket"
                : views.find((v) => v.id === view)?.label}
            </span>
          </p>
          <span className="badge">
            <span className="mr-2 size-1.5 rounded-full bg-primary" />
            Synthetic demo
          </span>
        </header>
        <main id="main" className="mx-auto max-w-[1500px] p-5 lg:p-9">
          <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="eyebrow mb-2">IT TICKET ANALYSIS & RESOLUTION</p>
              <h1 className="text-3xl font-semibold tracking-tight">
                {view === "new"
                  ? "Start with the symptom."
                  : view === "knowledge"
                    ? "Find the evidence."
                    : view === "metrics"
                      ? "Measure the outcome."
                      : "Your ticket workspace."}
              </h1>
              <p className="mt-2 text-sm text-muted-foreground">
                {view === "queue"
                  ? "Triage with context. Resolve with confidence. Keep the human in control."
                  : view === "new"
                    ? "Capture the context your support team needs to investigate."
                    : view === "knowledge"
                      ? "Search curated knowledge and resolved history with the same filters."
                      : "Compare manual and assisted resolution time in this session."}
              </p>
            </div>
            {token && view !== "new" && (
              <Button disabled={busy} onClick={() => setView("new")}>
                <Plus />
                New ticket
              </Button>
            )}
          </div>
          <div aria-live="polite" aria-atomic="true">
            {busy && (
              <p className="mb-4 flex items-center gap-2 text-primary">
                <LoaderCircle className="animate-spin" size={16} />
                Working…
              </p>
            )}
            {message && (
              <p className="mb-4 rounded-lg border border-[#c7dfd2] bg-[#edf7f1] p-3 text-sm">
                {message}
              </p>
            )}
          </div>
          {error && (
            <div
              role="alert"
              className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"
            >
              {error}
            </div>
          )}
          {health?.storage === "memory-demo" && (
            <p className="mb-5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              Local demo storage: records disappear when the backend restarts.
            </p>
          )}
          {!token ? (
            <section className="panel max-w-3xl p-8 sm:p-12">
              <div className="mb-5 flex size-12 items-center justify-center rounded-xl bg-[#e7f1ed]">
                <Sparkles className="text-primary" />
              </div>
              <p className="eyebrow">Evidence before action</p>
              <h2 className="mt-3 text-2xl font-semibold">
                A clearer path from ticket to resolution.
              </h2>
              <p className="mt-4 max-w-xl leading-7 text-muted-foreground">
                Analyze an issue, inspect the supporting knowledge, and record
                what actually worked. Start a private demo session using
                synthetic or deidentified information.
              </p>
              <Button
                className="mt-6"
                disabled={!ready || busy}
                onClick={() => run(start)}
              >
                Start demo session
                <ArrowRight />
              </Button>
              <div className="mt-9 grid gap-5 border-t pt-6 sm:grid-cols-3">
                {[
                  ["01", "Describe the issue"],
                  ["02", "Review cited steps"],
                  ["03", "Verify the outcome"],
                ].map(([n, label]) => (
                  <div key={n}>
                    <span className="font-mono text-xs text-primary">{n}</span>
                    <p className="mt-2 font-medium">{label}</p>
                  </div>
                ))}
              </div>
            </section>
          ) : (
            <>
              {view === "new" && (
                <form onSubmit={create} className="panel max-w-4xl p-6">
                  <h2 className="mb-1 text-lg font-semibold">Ticket details</h2>
                  <p className="mb-6 text-sm text-muted-foreground">
                    Use synthetic or deidentified data. Do not include
                    credentials.
                  </p>
                  <div className="space-y-5">
                    <div>
                      <h3 className="font-semibold">Required details</h3>
                      <p className="mt-1 text-sm text-muted-foreground">
                        Only the title and description are required.
                      </p>
                    </div>
                    <section
                      aria-labelledby="supported-categories"
                      className="rounded-lg border bg-muted/30 p-4"
                    >
                      <h3 id="supported-categories" className="font-semibold">
                        Supported IT categories
                      </h3>
                      <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
                        {Object.entries(supportTopics).map(
                          ([category, topics]) => (
                            <div key={category}>
                              <dt className="font-medium">{category}</dt>
                              <dd className="text-muted-foreground">
                                {topics.join(", ")}
                              </dd>
                            </div>
                          ),
                        )}
                      </dl>
                      <p className="mt-3 text-xs text-muted-foreground">
                        Recommendations require applicable, approved guidance.
                        Payroll evidence is restricted in this demo.
                      </p>
                    </section>
                    <Field id="title" label="Ticket title">
                      <Input
                        id="title"
                        name="title"
                        placeholder="VPN connects but private sites are unreachable"
                        minLength={3}
                        maxLength={200}
                        required
                      />
                    </Field>
                    <Field id="description" label="Description and symptoms">
                      <Textarea
                        id="description"
                        name="description"
                        placeholder="What happened? Include the exact error, who is affected, and steps already attempted."
                        minLength={3}
                        maxLength={8000}
                        required
                      />
                    </Field>
                    <details className="rounded-lg border p-4">
                      <summary className="cursor-pointer font-medium">
                        Additional details (optional)
                      </summary>
                      <div className="mt-4 space-y-5">
                        <Field id="business_context" label="Business context">
                          <Textarea
                            id="business_context"
                            name="business_context"
                            placeholder="Who and how many people are affected? Is work blocked? Include any workaround or business deadline."
                            maxLength={2000}
                          />
                        </Field>
                        <div className="grid gap-4 sm:grid-cols-3">
                          <Field id="application" label="Application">
                            <Input
                              id="application"
                              name="application"
                              list="applications"
                              placeholder="e.g. Corporate Workspace"
                              maxLength={100}
                            />
                            <datalist id="applications">
                              {applications.map((v) => (
                                <option key={v}>{v}</option>
                              ))}
                            </datalist>
                          </Field>
                          <Field
                            id="application_version"
                            label="Application version"
                          >
                            <Input
                              id="application_version"
                              name="application_version"
                              placeholder="e.g. 5.2"
                              maxLength={50}
                            />
                          </Field>
                          <Field id="environment" label="Environment">
                            <select
                              id="environment"
                              name="environment"
                              defaultValue=""
                            >
                              <option value="">Unknown</option>
                              {["prod", "uat", "dev"].map((v) => (
                                <option key={v}>{v}</option>
                              ))}
                            </select>
                          </Field>
                          <Field id="assignment_group" label="Support group">
                            <Input
                              id="assignment_group"
                              name="assignment_group"
                              placeholder="e.g. Network"
                              maxLength={100}
                            />
                          </Field>
                        </div>
                        <div className="grid gap-4 sm:grid-cols-3">
                          <Field id="handling_mode" label="Handling cohort">
                            <select
                              id="handling_mode"
                              name="handling_mode"
                              defaultValue="assisted"
                            >
                              <option value="assisted">AI assisted</option>
                              <option value="manual">Manual baseline</option>
                            </select>
                          </Field>
                        </div>
                      </div>
                    </details>
                    <p className="text-xs leading-5 text-muted-foreground">
                      AI analysis suggests priority from the incident details
                      and asks follow-up questions when more context is needed.
                      You do not need to choose a priority. Manual tickets use
                      knowledge search without AI analysis.
                    </p>
                  </div>
                  <div className="mt-7 flex justify-end gap-3 border-t pt-5">
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => setView("queue")}
                      disabled={busy}
                    >
                      Cancel
                    </Button>
                    <Button type="submit" disabled={busy}>
                      Create ticket
                      <ArrowRight />
                    </Button>
                  </div>
                </form>
              )}
              {view === "queue" && (
                <div className="grid items-start gap-6 xl:grid-cols-[310px_1fr]">
                  <section className="panel overflow-hidden">
                    <div className="flex items-center justify-between border-b p-4">
                      <h2 className="font-semibold">
                        Session tickets{" "}
                        <span className="ml-1 text-muted-foreground">
                          {tickets.length}
                        </span>
                      </h2>
                      <Button
                        variant="ghost"
                        size="sm"
                        disabled={busy}
                        onClick={() => run(() => refresh(token, selected?.id))}
                      >
                        Refresh
                      </Button>
                    </div>
                    {tickets.length === 0 ? (
                      <div className="p-7 text-center">
                        <ClipboardList className="mx-auto mb-3 text-muted-foreground" />
                        <h3 className="font-medium">A fresh workspace</h3>
                        <p className="my-3 text-sm leading-6 text-muted-foreground">
                          Create your first ticket to begin. Try a Corporate
                          Workspace VPN issue with component version 5.2 and a
                          previous gateway profile.
                        </p>
                        <Button
                          variant="outline"
                          onClick={() => setView("new")}
                        >
                          Create first ticket
                        </Button>
                      </div>
                    ) : (
                      tickets.map((t) => (
                        <button
                          key={t.id}
                          disabled={busy}
                          onClick={() => run(() => open(t))}
                          aria-pressed={selected?.id === t.id}
                          className={cn(
                            "w-full border-b p-4 text-left transition-colors hover:bg-muted last:border-0",
                            selected?.id === t.id &&
                              "bg-[#eef5f1] border-l-2 border-l-primary",
                          )}
                        >
                          <div className="mb-2 flex items-center justify-between">
                            <span className="font-mono text-[10px] text-muted-foreground">
                              {t.id.slice(0, 8).toUpperCase()}
                            </span>
                            <span className="badge">{t.status}</span>
                          </div>
                          <p className="font-medium leading-6">{t.title}</p>
                          <p className="mt-2 text-xs text-muted-foreground">
                            {t.application || "Application unknown"} ·{" "}
                            {t.handling_mode}
                          </p>
                          <p className="mt-2 text-[10px] text-muted-foreground">
                            {date(t.created_at)}
                          </p>
                        </button>
                      ))
                    )}
                  </section>
                  {!selected ? (
                    <section className="panel flex min-h-80 flex-col items-center justify-center p-8 text-center">
                      <div className="mb-5 rounded-full bg-muted p-5">
                        <FileText size={26} className="text-muted-foreground" />
                      </div>
                      <h2 className="text-lg font-semibold">
                        The full picture, in one place.
                      </h2>
                      <p className="mt-2 max-w-sm leading-6 text-muted-foreground">
                        Select a ticket to review its details, related cases,
                        and evidence-backed next steps.
                      </p>
                    </section>
                  ) : (
                    <div className="space-y-5">
                      <section className="panel p-6">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <div className="mb-2 flex gap-2">
                              <span className="badge">{selected.status}</span>
                              <span className="badge">
                                {selected.handling_mode}
                              </span>
                            </div>
                            <h2 className="text-xl font-semibold">
                              {selected.title}
                            </h2>
                          </div>
                          {selected.handling_mode === "assisted" && (
                            <Button
                              disabled={busy || !!selected.resolved_at}
                              onClick={() => run(analyze)}
                            >
                              <Sparkles />
                              {analysis ? "Reanalyze" : "Analyze ticket"}
                            </Button>
                          )}
                        </div>
                        <p className="mt-4 whitespace-pre-wrap leading-6 text-muted-foreground">
                          {selected.description}
                        </p>
                        {selected.business_context && (
                          <div className="mt-4">
                            <p className="eyebrow">Business context</p>
                            <p className="mt-2 whitespace-pre-wrap text-sm text-muted-foreground">
                              {selected.business_context}
                            </p>
                          </div>
                        )}
                        <div className="mt-5 grid gap-3 border-t pt-4 text-xs sm:grid-cols-3">
                          <div>
                            <span className="text-muted-foreground">
                              Application / environment
                            </span>
                            <p className="mt-1 font-medium">
                              {selected.application || "Unknown"} /{" "}
                              {selected.environment || "Unknown"}
                            </p>
                          </div>
                          <div>
                            <span className="text-muted-foreground">
                              Created
                            </span>
                            <p className="mt-1 font-medium">
                              {date(selected.created_at)}
                            </p>
                          </div>
                          <div>
                            <span className="text-muted-foreground">
                              First recommendation
                            </span>
                            <p className="mt-1 font-medium">
                              {selected.recommended_at
                                ? date(selected.recommended_at)
                                : "Not yet available"}
                            </p>
                          </div>
                        </div>
                      </section>
                      <details className="panel p-5">
                        <summary className="cursor-pointer font-medium">
                          Update incident context
                        </summary>
                        <form
                          className="mt-4 space-y-4"
                          key={
                            selected.id +
                            selected.application_version +
                            selected.application
                          }
                          onSubmit={(e) => {
                            e.preventDefault();
                            const data = new FormData(e.currentTarget);
                            void run(async () => {
                              await api(
                                `/api/v1/tickets/${selected.id}/context`,
                                token,
                                {
                                  application: data.get("application"),
                                  application_version: data.get(
                                    "application_version",
                                  ),
                                  environment: data.get("environment"),
                                  business_context:
                                    data.get("business_context"),
                                  impact: data.get("impact") || null,
                                  urgency: data.get("urgency") || null,
                                },
                              );
                              await refresh(token!, selected.id);
                              setAnalysis(null);
                              setDiagnosticAnswers({});
                              setMessage(
                                "Context updated. Run analysis again to check the new version and environment.",
                              );
                            });
                          }}
                        >
                          <Field
                            id="context-business"
                            label="Business context for triage"
                          >
                            <Textarea
                              id="context-business"
                              name="business_context"
                              defaultValue={selected.business_context || ""}
                              placeholder="Who is affected, what is blocked, and is there a workaround or deadline?"
                              maxLength={2000}
                            />
                          </Field>
                          <div className="grid gap-3 sm:grid-cols-2">
                            <Field
                              id="context-app"
                              label="Confirmed application"
                            >
                              <Input
                                id="context-app"
                                name="application"
                                defaultValue={selected.application}
                                maxLength={100}
                              />
                            </Field>
                            <Field
                              id="context-version"
                              label="Confirmed version"
                            >
                              <Input
                                id="context-version"
                                name="application_version"
                                defaultValue={selected.application_version}
                                maxLength={50}
                              />
                            </Field>
                            <Field
                              id="context-env"
                              label="Confirmed environment"
                            >
                              <select
                                id="context-env"
                                name="environment"
                                defaultValue={selected.environment}
                              >
                                <option value="">Unknown</option>
                                {["prod", "uat", "dev"].map((v) => (
                                  <option key={v}>{v}</option>
                                ))}
                              </select>
                            </Field>
                            {["impact", "urgency"].map((field) => (
                              <Field
                                key={field}
                                id={"context-" + field}
                                label={"Confirmed " + field}
                              >
                                <select
                                  id={"context-" + field}
                                  name={field}
                                  defaultValue={
                                    field === "impact"
                                      ? selected.impact || ""
                                      : selected.urgency || ""
                                  }
                                >
                                  <option value="">Unknown</option>
                                  {["high", "medium", "low"].map((v) => (
                                    <option key={v}>{v}</option>
                                  ))}
                                </select>
                              </Field>
                            ))}
                          </div>
                          <Button
                            type="submit"
                            disabled={busy || !!selected.resolved_at}
                          >
                            Save context
                          </Button>
                        </form>
                      </details>
                      {selected.handling_mode === "assisted" ? (
                        filterControls()
                      ) : (
                        <div className="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm">
                          Manual baseline: use{" "}
                          <button
                            className="font-semibold underline"
                            onClick={() => setView("knowledge")}
                          >
                            knowledge search
                          </button>{" "}
                          and record the verified outcome below.
                        </div>
                      )}
                      {analysis && (
                        <>
                          <section className="panel p-6">
                            <div className="flex flex-wrap items-center justify-between gap-3">
                              <h3 className="flex items-center gap-2 font-semibold">
                                <Sparkles size={17} className="text-primary" />
                                Analysis & triage
                              </h3>
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={busy}
                                onClick={() => run(exportAudit)}
                              >
                                <Download />
                                Export audit
                              </Button>
                            </div>
                            {runs.length > 1 && (
                              <div className="mt-4">
                                <label htmlFor="analysis-version">
                                  Analysis history
                                </label>
                                <select
                                  id="analysis-version"
                                  value={analysis.id}
                                  onChange={(e) =>
                                    setAnalysis(
                                      runs.find(
                                        (r) => r.id === e.target.value,
                                      ) || null,
                                    )
                                  }
                                >
                                  {runs.map((r) => (
                                    <option key={r.id} value={r.id}>
                                      {date(r.created_at)} · {r.id.slice(0, 8)}
                                    </option>
                                  ))}
                                </select>
                              </div>
                            )}
                            {analysis.scope_message && (
                              <div
                                role="status"
                                className="mt-4 rounded-md border border-amber-200 bg-amber-50 p-4 text-sm"
                              >
                                <p className="font-semibold">
                                  {analysis.disposition === "unsupported"
                                    ? "Unsupported request"
                                    : "More details needed"}
                                </p>
                                <p className="mt-1">{analysis.scope_message}</p>
                              </div>
                            )}
                            <div
                              className={cn(
                                "mt-5 gap-4 sm:grid-cols-3",
                                needsIntakeDetails ? "hidden" : "grid",
                              )}
                            >
                              <div>
                                <p className="eyebrow">Category</p>
                                <p className="mt-2 font-semibold">
                                  {analysis.classification.category}
                                </p>
                                <p className="mt-1 text-xs text-muted-foreground">
                                  {analysis.classification.subcategory}
                                </p>
                              </div>
                              <div>
                                <p className="eyebrow">Suggested priority</p>
                                <p className="mt-2 font-semibold">
                                  {analysis.classification.priority ||
                                    "Needs more information"}
                                </p>
                                <p className="mt-1 text-xs text-muted-foreground">
                                  {analysis.classification.priority_assessment
                                    ?.basis || "Impact × urgency policy"}
                                </p>
                                {analysis.classification
                                  .priority_assessment && (
                                  <div className="mt-2 space-y-1 text-xs text-muted-foreground">
                                    {(["impact", "urgency"] as const).map(
                                      (field) => {
                                        const assessment =
                                          analysis.classification
                                            .priority_assessment!;
                                        return (
                                          <p key={field}>
                                            {field === "impact"
                                              ? "Impact"
                                              : "Urgency"}
                                            : {assessment[field] || "unknown"}
                                            {assessment.excerpts[field] && (
                                              <>
                                                {" "}
                                                — “{assessment.excerpts[field]}”
                                              </>
                                            )}
                                          </p>
                                        );
                                      },
                                    )}
                                  </div>
                                )}
                              </div>
                              <div>
                                <p className="eyebrow">Confidence</p>
                                <p className="mt-2 font-semibold">
                                  {analysis.classification.confidence === null
                                    ? "Not calibrated"
                                    : analysis.classification.confidence.toFixed(
                                        2,
                                      )}
                                </p>
                                <p className="mt-1 text-xs text-muted-foreground">
                                  {analysis.classification.confidence_kind}
                                </p>
                              </div>
                            </div>
                            <div
                              hidden={needsIntakeDetails}
                              className="mt-4 rounded-md bg-muted p-3 text-sm"
                            >
                              <p className="font-medium">
                                {analysis.classification.requires_review ===
                                false
                                  ? "Supported local prediction — analyst confirmation available"
                                  : "Classification needs analyst review"}
                              </p>
                              <p className="mt-1 text-xs text-muted-foreground">
                                {analysis.classification.route === "openai"
                                  ? "Model-assisted classification"
                                  : analysis.classification.route === "local"
                                    ? "Local text classifier"
                                    : "Retrieved evidence"}
                                {" · "}
                                {analysis.classification.basis}
                              </p>
                              {analysis.classification.evidence_ids?.length ? (
                                <p className="mt-1 text-xs">
                                  Supporting sources:{" "}
                                  {analysis.classification.evidence_ids.join(
                                    ", ",
                                  )}
                                </p>
                              ) : null}
                              {analysis.classification.ticket_excerpt && (
                                <p className="mt-1 text-xs">
                                  Ticket evidence: “
                                  {analysis.classification.ticket_excerpt}”
                                </p>
                              )}
                              {analysis.classification.routing_reason ===
                                "budget_exhausted" && (
                                <p className="mt-1 text-xs">
                                  AI review budget reached. Please review the
                                  local suggestion.
                                </p>
                              )}
                              {analysis.classification.routing_reason?.startsWith(
                                "provider_",
                              ) && (
                                <p className="mt-1 text-xs">
                                  AI classification could not be validated.
                                  Please review the local suggestion.
                                </p>
                              )}
                            </div>
                            {token && !needsIntakeDetails && (
                              <ClassificationReview
                                key={analysis.id}
                                analysis={analysis}
                                token={token}
                              />
                            )}
                            {!needsIntakeDetails &&
                              feedbackControls(
                                "classification",
                                "classification",
                              )}
                            <p
                              hidden={needsIntakeDetails}
                              className="mt-4 border-t pt-3 text-xs text-muted-foreground"
                            >
                              {analysis.provider} · {analysis.retrieval_mode} ·
                              human review required
                            </p>
                            {analysis.degraded && !needsIntakeDetails && (
                              <p className="mt-2 text-xs text-amber-800">
                                Extractive mode: showing source steps without a
                                successful model response.
                              </p>
                            )}
                          </section>
                          {analysis.questions.length > 0 && (
                            <section className="rounded-lg border border-amber-200 bg-amber-50 p-5">
                              <h3 className="flex items-center gap-2 font-semibold">
                                <CircleHelp size={17} />
                                Clarification needed
                              </h3>
                              <ul className="mt-3 list-disc space-y-2 pl-5 text-sm">
                                {analysis.questions.map((q) => (
                                  <li key={q}>{q}</li>
                                ))}
                              </ul>
                            </section>
                          )}
                          {analysis.diagnostics?.length > 0 && (
                            <section className="panel p-5">
                              <h3 className="mb-4 font-semibold">
                                Confirm the diagnostic clues
                              </h3>
                              <div className="space-y-4">
                                {analysis.diagnostics.map((d) => (
                                  <Field
                                    key={d.source_id}
                                    id={"diagnostic-" + d.source_id}
                                    label={d.source_id + ": " + d.question}
                                  >
                                    <select
                                      id={"diagnostic-" + d.source_id}
                                      value={
                                        diagnosticAnswers[d.source_id] ||
                                        "unknown"
                                      }
                                      onChange={(e) =>
                                        setDiagnosticAnswers({
                                          ...diagnosticAnswers,
                                          [d.source_id]: e.target.value,
                                        })
                                      }
                                    >
                                      <option value="unknown">
                                        Not yet confirmed
                                      </option>
                                      <option value="yes">
                                        Yes, confirmed
                                      </option>
                                      <option value="no">
                                        No, this does not apply
                                      </option>
                                    </select>
                                  </Field>
                                ))}
                              </div>
                              <Button
                                className="mt-4"
                                disabled={busy || !!selected.resolved_at}
                                onClick={() => run(analyze)}
                              >
                                Analyze with answers
                              </Button>
                            </section>
                          )}
                          {analysis.warnings?.length > 0 && (
                            <section className="rounded-lg border border-amber-200 bg-amber-50 p-5">
                              <h3 className="font-semibold">
                                Review prior outcomes and permissions
                              </h3>
                              <ul className="mt-3 list-disc space-y-2 pl-5 text-sm">
                                {analysis.warnings.map((w) => (
                                  <li key={w}>{w}</li>
                                ))}
                              </ul>
                            </section>
                          )}
                          <section
                            hidden={!!analysis.scope_message}
                            className="panel p-6"
                          >
                            <h3 className="font-semibold">
                              Suggested resolution paths
                            </h3>
                            <p className="mt-1 text-xs text-muted-foreground">
                              Review each cited step for applicability. Nothing
                              is executed automatically.
                            </p>
                            {analysis.resolution_paths.length === 0 ? (
                              <p className="mt-5 rounded-lg bg-muted p-4 text-sm">
                                No supported path is available. Clarify the
                                issue or escalate to the support owner.
                              </p>
                            ) : (
                              analysis.resolution_paths.map((path, index) => (
                                <article
                                  key={path.id}
                                  className="mt-5 rounded-lg border p-5"
                                >
                                  <p className="eyebrow">Path {index + 1}</p>
                                  <h4 className="mt-2 font-semibold">
                                    {path.title}
                                  </h4>
                                  <ol className="mt-4 space-y-4">
                                    {path.steps.map((step, i) => (
                                      <li key={i} className="flex gap-3">
                                        <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-muted text-xs">
                                          {i + 1}
                                        </span>
                                        <div>
                                          <p className="leading-6">
                                            {step.text}
                                          </p>
                                          {step.evidence.map((e) => (
                                            <details
                                              key={e.source_id}
                                              className="mt-2 text-xs"
                                            >
                                              <summary className="cursor-pointer text-primary">
                                                Source {e.source_id} · v
                                                {e.source_version}
                                              </summary>
                                              <blockquote className="mt-2 border-l-2 pl-3 text-muted-foreground">
                                                {e.excerpt}
                                              </blockquote>
                                            </details>
                                          ))}
                                        </div>
                                      </li>
                                    ))}
                                  </ol>
                                  <p className="mt-5 rounded-lg bg-[#eef5f1] p-3 text-xs leading-5">
                                    <strong>Verify:</strong> {path.verification}
                                  </p>
                                  {feedbackControls("path", path.id)}
                                </article>
                              ))
                            )}
                          </section>
                          <section
                            hidden={!!analysis.scope_message}
                            className="panel p-6"
                          >
                            <h3 className="mb-4 font-semibold">
                              Retrieved evidence
                            </h3>
                            <div className="space-y-3">
                              {[
                                ...analysis.kb_matches,
                                ...analysis.ticket_matches,
                              ].map((h) => sourceCard(h, true))}
                            </div>
                            {!analysis.kb_matches.length &&
                              !analysis.ticket_matches.length && (
                                <p className="text-muted-foreground">
                                  No accessible sources matched the filters.
                                </p>
                              )}
                          </section>
                        </>
                      )}
                      <form
                        className="panel p-6"
                        onSubmit={recordOutcome}
                        key={selected.status + selected.id}
                      >
                        <h3 className="flex items-center gap-2 font-semibold">
                          <Check size={17} />
                          Record the outcome
                        </h3>
                        <p className="mb-4 mt-2 text-xs leading-5 text-muted-foreground">
                          Feedback rates a suggestion. This action separately
                          records resolution or reopening for MTTR.
                        </p>
                        <Field
                          id="verification_note"
                          label={
                            selected.resolved_at
                              ? "Reason for reopening"
                              : "Verification notes"
                          }
                        >
                          <Textarea
                            id="verification_note"
                            name="verification_note"
                            required
                            minLength={10}
                            maxLength={2000}
                            placeholder="Describe the checks and their observed result."
                          />
                        </Field>
                        <label className="mt-4 flex items-center gap-2 font-normal">
                          <input
                            type="checkbox"
                            name="simulated"
                            defaultChecked
                          />
                          This is a simulated outcome
                        </label>
                        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                          <span className="text-xs text-muted-foreground">
                            {selected.resolved_at
                              ? `Resolved ${date(selected.resolved_at)}`
                              : "Ticket remains open until you verify resolution."}
                          </span>
                          <Button
                            type="submit"
                            disabled={busy}
                            variant={
                              selected.resolved_at ? "outline" : "default"
                            }
                          >
                            {selected.resolved_at
                              ? "Reopen ticket"
                              : "Mark verified resolution"}
                          </Button>
                        </div>
                      </form>
                    </div>
                  )}
                </div>
              )}
              {view === "knowledge" && (
                <section className="max-w-5xl space-y-5">
                  <form
                    className="panel flex gap-3 p-4"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const q = new FormData(e.currentTarget).get(
                        "q",
                      ) as string;
                      void run(async () => {
                        const params = new URLSearchParams({
                          q,
                          ...activeFilters(),
                        });
                        setHits(
                          (
                            await api<{ items: Hit[] }>(
                              `/api/v1/search?${params}`,
                              token,
                            )
                          ).items,
                        );
                      });
                    }}
                  >
                    <label className="sr-only" htmlFor="search-query">
                      Search symptoms or error code
                    </label>
                    <Input
                      id="search-query"
                      name="q"
                      minLength={2}
                      maxLength={1000}
                      required
                      placeholder="Search symptoms, error codes, or applications…"
                    />
                    <Button type="submit" disabled={busy}>
                      <Search />
                      Search
                    </Button>
                  </form>
                  {filterControls()}
                  <p className="text-xs text-muted-foreground">
                    Lexical search · scores rank relevance, not duplicate
                    certainty. All demo records are synthetic.
                  </p>
                  {hits === null ? (
                    <div className="panel p-9 text-center text-muted-foreground">
                      Search for a symptom such as “private sites unreachable”
                      to inspect related evidence.
                    </div>
                  ) : hits.length === 0 ? (
                    <div className="panel p-9 text-center text-muted-foreground">
                      No results. Review your query and filters; do not infer a
                      fix without evidence.
                    </div>
                  ) : (
                    <div className="grid gap-4 sm:grid-cols-2">
                      {hits.map((h) => sourceCard(h))}
                    </div>
                  )}
                </section>
              )}
              {view === "metrics" && (
                <section>
                  <div className="mb-5 flex flex-wrap items-center gap-4">
                    <label className="mb-0 flex items-center gap-2 font-normal">
                      <input
                        type="checkbox"
                        checked={simulated}
                        onChange={(e) => {
                          setSimulated(e.target.checked);
                          setMetrics(null);
                        }}
                      />
                      Show simulated outcomes
                    </label>
                    <Button
                      variant="outline"
                      disabled={busy}
                      onClick={() =>
                        run(async () =>
                          setMetrics(
                            await api<Metrics>(
                              `/api/v1/metrics?simulated=${simulated}`,
                              token,
                            ),
                          ),
                        )
                      }
                    >
                      Refresh metrics
                    </Button>
                  </div>
                  {metrics ? (
                    <>
                      <div className="grid gap-5 md:grid-cols-3">
                        {(["manual", "assisted"] as const).map((mode) => (
                          <article key={mode} className="panel p-6">
                            <p className="eyebrow">{mode} MTTR</p>
                            <p className="mt-4 text-4xl font-semibold tracking-tight">
                              {duration(metrics.cohorts[mode].mttr_seconds)}
                            </p>
                            <p className="mt-3 text-xs text-muted-foreground">
                              {metrics.cohorts[mode].resolved} resolved in
                              selected cohort · {metrics.cohorts[mode].total}{" "}
                              tickets total
                            </p>
                          </article>
                        ))}
                        <article className="panel p-6">
                          <p className="eyebrow">Observed difference</p>
                          <p className="mt-4 text-4xl font-semibold tracking-tight">
                            {metrics.improvement_percent === null
                              ? "—"
                              : `${metrics.improvement_percent.toFixed(1)}%`}
                          </p>
                          <p className="mt-3 text-xs text-muted-foreground">
                            Positive means lower assisted MTTR.
                          </p>
                        </article>
                      </div>
                      <div className="panel mt-5 p-6">
                        <h2 className="font-semibold">
                          Read these numbers in context.
                        </h2>
                        <p className="mt-3 leading-6 text-muted-foreground">
                          {metrics.notice}
                        </p>
                        <p className="mt-3 text-sm text-muted-foreground">
                          {metrics.simulated
                            ? "Simulated outcomes are selected. These are demonstration timings, not real-world performance results."
                            : "Only outcomes marked as observed are selected. Classification and model latency are not resolution time."}
                        </p>
                        <p className="mt-3 text-sm text-muted-foreground">
                          MTTR runs from original ticket creation to its latest
                          verified resolution. Reanalysis preserves creation
                          time; reopening removes the ticket from the resolved
                          cohort.
                        </p>
                      </div>
                    </>
                  ) : (
                    <div className="panel p-8 text-muted-foreground">
                      Refresh to load metrics for the selected outcome cohort.
                    </div>
                  )}
                </section>
              )}
            </>
          )}
          <footer className="mt-10 flex flex-wrap justify-between gap-2 border-t pt-4 text-[11px] text-muted-foreground">
            <span>Relay · HCLTech use case prototype</span>
            <span>
              Evidence first. Human reviewed. No automatic remediation.
            </span>
          </footer>
        </main>
      </div>
    </div>
  );
}
