import { useEffect, useState } from "react";
import { tr, type Lang } from "./i18n";

type Source = {
  name: string; scope: string; status: "confirmed" | "awaiting_permission" | "unavailable";
  checked_on: string | null; reference: string | null;
};
type Brief = {
  business_name: string; quality_goal: string; business_sources: Source[];
  competitor_sources: Source[]; findings: string[]; next_step: string;
};
type CollectionResult = {
  name?: string; host?: string; provider?: string; status: string; result?: string;
  reason?: string; records_collected?: number; stored?: number;
};
type Problem = {
  topic: string; label: Record<Lang, string>; complaints: number; mentions: number; feedback_ids: string[];
  competitor_evidence: { name: string; item_id: string; url: string | null }[];
  proposed_change: Record<Lang, string>;
  measurement: { window_days: number; baseline_sample: number; baseline_complaints: number; minimum_sample: number; baseline_rate: number | null };
};
type Run = {
  finished_at: string; business_sample: number; analysis_days: number; validated_this_run: number;
  business_collection: CollectionResult[]; competitor_collection: CollectionResult[];
  competitor_samples: { name: string; opinions: number }[]; problems: Problem[];
};
type ResearchResponse = { report: Brief | null; latest_run: Run | null };

export function ResearchHandoff({ api, lang, request, revision, openEvidence, navigate, onCompleted }: {
  api: string; lang: Lang; request: (url: string, init?: RequestInit) => Promise<Response>; revision?: string;
  openEvidence: (id: string) => void; navigate: (page: string) => void; onCompleted: () => void;
}) {
  const [brief, setBrief] = useState<Brief | null>();
  const [run, setRun] = useState<Run | null>(null);
  const [failed, setFailed] = useState(false);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await request(api + "/settings/discovery", { signal: controller.signal });
        if (!response.ok) throw new Error();
        const data: ResearchResponse = await response.json();
        if (!controller.signal.aborted) { setBrief(data.report); setRun(data.latest_run); setFailed(false); }
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }
    void load();
    return () => controller.abort();
  }, [api, revision]);

  async function startResearch() {
    setRunning(true);
    setRunError(false);
    try {
      const response = await request(api + "/settings/discovery/run", { method: "POST" });
      if (!response.ok) throw new Error();
      const data: ResearchResponse = await response.json();
      setRun(data.latest_run);
      setBrief(data.report);
      onCompleted();
    } catch {
      setRunError(true);
    } finally {
      setRunning(false);
    }
  }

  if (failed) return <p role="alert">{tr(lang, "Could not load the research handoff.")}</p>;
  if (brief === undefined) return <p role="status">{tr(lang, "Loading research…")}</p>;

  const statuses = { confirmed: "Checked by Rafiq", awaiting_permission: "Needs permission", unavailable: "Unavailable" };
  const sources = brief ? [
    ["Business sources", brief.business_sources],
    ["Competitor sources", brief.competitor_sources],
  ] as const : [];
  return <div className="quality-story">
    <section className="surface journey-chapter">
      <h2>{tr(lang, "Research approved sources")}</h2>
      <p>{tr(lang, "Rafiq checks eligible business connections and approved competitor pages, then updates this report.")}</p>
      <div className="research-controls">
        <button className="refresh" disabled={running} onClick={startResearch}>{tr(lang, "Run research")}</button>
        <button className="workspace-link" onClick={() => navigate("integrations")}>{tr(lang, "Business connections")}</button>
        <button className="workspace-link" onClick={() => navigate("competitors")}>{tr(lang, "Manage competitors")}</button>
      </div>
      {running && <p role="status">{tr(lang, "Checking approved sources…")}</p>}
      {runError && <p role="alert">{tr(lang, "Research could not finish. Try again.")}</p>}
    </section>
    {run && <ResearchResults run={run} lang={lang} openEvidence={openEvidence} />}
    {brief && <section className="surface journey-chapter">
      <h2 dir="auto">{brief.business_name}</h2>
      <h3>{tr(lang, "Quality goal")}</h3>
      <p dir="auto">{brief.quality_goal}</p>
      <h3>{tr(lang, "What Rafiq learned")}</h3>
      {brief.findings.length ? <ul className="research-findings">{brief.findings.map((item, index) => <li key={index} dir="auto">{item}</li>)}</ul> :
        <p>{tr(lang, "No findings have been saved yet.")}</p>}
      <div className="research-next"><h3>{tr(lang, "What happens next")}</h3><p dir="auto">{brief.next_step}</p></div>
    </section>}
    {sources.map(([label, rows]) => <section className="surface journey-chapter" key={label}>
      <h2>{tr(lang, label)}</h2>
      {rows.length ? <ul className="research-sources">{rows.map((source, index) => <li key={index}>
        <strong dir="auto">{source.name}</strong><span className="research-status">{tr(lang, statuses[source.status])}</span>
        <p dir="auto">{source.scope}</p>
        {source.reference && <small>{tr(lang, "Evidence")}: <bdi>{source.reference}</bdi></small>}
        {source.checked_on && <small>{tr(lang, "Checked on")}: <bdi>{source.checked_on}</bdi></small>}
      </li>)}</ul> : <p>{tr(lang, "No sources documented yet.")}</p>}
    </section>)}
  </div>;
}

function ResearchResults({ run, lang, openEvidence }: { run: Run; lang: Lang; openEvidence: (id: string) => void }) {
  const numbers = new Intl.NumberFormat(lang);
  const statusLabels: Record<string, string> = { ok: "Checked", checked: "Checked", already_checked: "Recently checked",
    deferred: "Deferred to a later run", skipped: "Skipped", failed: "Check failed", unavailable: "Unavailable" };
  const groups = [["Business sources", run.business_collection], ["Competitor sources", run.competitor_collection]] as const;
  return <section className="surface journey-chapter research-results">
    <h2>{tr(lang, "Research results")}</h2>
    <p>{new Intl.DateTimeFormat(lang, { dateStyle: "medium", timeStyle: "short" }).format(new Date(run.finished_at))}</p>
    <p>{numbers.format(run.business_sample)} {tr(lang, "validated business records in the analysis sample")} · {numbers.format(run.analysis_days)} {tr(lang, "days")}</p>
    {run.competitor_samples.length > 0 && <ul>{run.competitor_samples.map(row =>
      <li key={row.name}><bdi>{row.name}</bdi> · {numbers.format(row.opinions)} {tr(lang, "public opinions")}</li>)}</ul>}
    <details className="journey-more"><summary>{tr(lang, "Source check results")}</summary>
      {groups.map(([label, rows]) => <div key={label}><h3>{tr(lang, label)}</h3>
        {rows.length ? <ul>{rows.map((row, index) => <li key={index}>
          <bdi>{row.name ?? row.provider}</bdi>{row.host && <> · <bdi>{row.host}</bdi></>} · {tr(lang, statusLabels[row.status] ?? row.status)}
          {(row.records_collected ?? row.stored) != null && <> · {numbers.format((row.records_collected ?? row.stored)!)} {tr(lang, "new records")}</>}
          {(row.reason ?? row.result) && (row.reason ?? row.result) !== "ok" && <small> · <bdi>{row.reason ?? row.result}</bdi></small>}
        </li>)}</ul> : <p>{tr(lang, "No approved connections or pages to check.")}</p>}
      </div>)}
    </details>
    <h3>{tr(lang, "Problems backed by customer evidence")}</h3>
    {run.problems.length === 0 && <p>{tr(lang, "The available sample does not support a recurring problem yet.")}</p>}
    <div className="research-problems">{run.problems.map((problem, position) => <details key={problem.topic} open={position === 0 || undefined}>
      <summary>{problem.label[lang]}</summary>
      <p>{numbers.format(problem.complaints)} {tr(lang, "complaints")} / {numbers.format(problem.mentions)} {tr(lang, "classified mentions")}</p>
      <dl>
        <dt>{tr(lang, "Evidence")}</dt>
        <dd className="research-controls">{problem.feedback_ids.map((id, index) => <button className="workspace-link" key={id}
          onClick={() => openEvidence(id)}>{tr(lang, "Customer record")} {numbers.format(index + 1)}</button>)}</dd>
        {!!problem.competitor_evidence.length && <><dt>{tr(lang, "Competitor context")}</dt>
          <dd><details><summary>{numbers.format(problem.competitor_evidence.length)} {tr(lang, "supporting references")}</summary>
            <ul>{problem.competitor_evidence.map(item => <li key={item.item_id}>
              {item.url?.startsWith("https://") ? <a href={item.url} target="_blank" rel="noopener noreferrer">{item.name}</a> : <bdi>{item.name}</bdi>}
              {" · "}<small><bdi>{item.item_id}</bdi></small>
            </li>)}</ul>
          </details></dd></>}
        <dt>{tr(lang, "Proposed change")}</dt><dd>{problem.proposed_change[lang]}</dd>
        <dt>{tr(lang, "How to measure improvement")}</dt>
        <dd>{tr(lang, "Compare the share of validated feedback with this complaint in equal periods before and after the change.")}
          <p>{numbers.format(problem.measurement.window_days)} {tr(lang, "days per period")} · {numbers.format(problem.measurement.minimum_sample)} {tr(lang, "minimum records per period")}</p>
          <p>{problem.measurement.baseline_rate === null ? tr(lang, "Collect more baseline feedback before setting a target.") :
            <>{tr(lang, "Recent reference rate")}: {numbers.format(problem.measurement.baseline_rate)}% ({numbers.format(problem.measurement.baseline_complaints)}/{numbers.format(problem.measurement.baseline_sample)})</>}</p>
        </dd>
      </dl>
    </details>)}</div>
  </section>;
}
