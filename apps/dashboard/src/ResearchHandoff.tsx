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

export function ResearchHandoff({ api, lang, request, revision }: {
  api: string; lang: Lang; request: (url: string, init?: RequestInit) => Promise<Response>; revision?: string;
}) {
  const [brief, setBrief] = useState<Brief | null>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await request(api + "/settings/discovery", { signal: controller.signal });
        if (!response.ok) throw new Error();
        const data: { report: Brief | null } = await response.json();
        if (!controller.signal.aborted) { setBrief(data.report); setFailed(false); }
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }
    void load();
    return () => controller.abort();
  }, [api, revision]);

  if (failed) return <p role="alert">{tr(lang, "Could not load the research handoff.")}</p>;
  if (brief === undefined) return <p role="status">{tr(lang, "Loading research…")}</p>;
  if (brief === null) return <section className="surface journey-chapter">
    <h2>{tr(lang, "Rafiq is ready to research your business")}</h2>
    <p>{tr(lang, "Start with your branches, products, customer channels and the competitors you want to understand.")}</p>
    <p>{tr(lang, "When Rafiq saves the research, this page will show what it checked and what needs your help.")}</p>
  </section>;

  const statuses = { confirmed: "Checked by Rafiq", awaiting_permission: "Needs permission", unavailable: "Unavailable" };
  const sources = [
    ["Business sources", brief.business_sources],
    ["Competitor sources", brief.competitor_sources],
  ] as const;
  return <div className="quality-story">
    <section className="surface journey-chapter">
      <h2 dir="auto">{brief.business_name}</h2>
      <h3>{tr(lang, "Quality goal")}</h3>
      <p dir="auto">{brief.quality_goal}</p>
      <h3>{tr(lang, "What Rafiq learned")}</h3>
      {brief.findings.length ? <ul className="research-findings">{brief.findings.map((item, index) => <li key={index} dir="auto">{item}</li>)}</ul> :
        <p>{tr(lang, "No findings have been saved yet.")}</p>}
      <div className="research-next"><h3>{tr(lang, "What happens next")}</h3><p dir="auto">{brief.next_step}</p></div>
    </section>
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
