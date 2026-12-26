import { useState } from "react";

// Research branch only. Keep the boundary static. No recording input, graph or patient fields.
const studies = {
  transition: {
    label: "Loss versus return of response",
    model: "Spectrogram CNN",
    usable: 128,
    total: 178,
    errors: 28,
    negative: 58,
    issue: "return-of-response markers",
    auc: "0.629",
    interval: "0.522–0.737",
    incumbent: "0.596",
    screen: "17 of 128",
    note: "16 of 24 people with a usable return had at least one discordant window.",
  },
  moaas: {
    label: "MOAA/S extremes",
    model: "Waveform CNN",
    usable: 662,
    total: 1026,
    errors: 22,
    negative: 67,
    issue: "high-response markers",
    auc: "0.853",
    interval: "0.752–0.932",
    incumbent: "0.706",
    screen: "555 of 662",
    note: "595 of 662 usable assessments were in the lower-response bin. Intermediate scores were excluded.",
  },
} as const;

export function ResponseStudy() {
  const [end, setEnd] = useState<keyof typeof studies>("transition");
  const s = studies[end];
  return (
    <section className="space-y-3 rounded-xl border p-4" aria-label="Retrospective response study">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold">Response study · nmb-01</h3>
        <span className="rounded border px-2 py-1 text-xs font-medium">
          Clinical output withheld
        </span>
      </div>
      <p className="rounded-md bg-muted p-3">
        <strong>Awake paralysis remains untested for these models.</strong> No eligible independent
        waveform records with time-aligned confirmed responses during blockade. The error rate is
        unknown. The six published volunteers below concern a different analysis.
      </p>
      <label className="flex flex-wrap items-center gap-2 font-medium">
        Study endpoint
        <select
          className="max-w-full rounded border bg-background p-2"
          value={end}
          onChange={(e) => setEnd(e.target.value === "moaas" ? "moaas" : "transition")}
        >
          {Object.entries(studies).map(([key, v]) => (
            <option key={key} value={key}>
              {v.label}
            </option>
          ))}
        </select>
      </label>
      <div aria-live="polite" className="space-y-2">
        <p>
          <strong>
            {s.errors} of {s.negative} {s.issue}
          </strong>{" "}
          fell on the lower-response side at 0.5. {s.note}
        </p>
        <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {[
            [s.model + " AUROC", s.auc + " (95% CI " + s.interval + ")"],
            ["COEBIS-2 rank AUROC", s.incumbent],
            ["Usable study windows", s.usable + " of " + s.total],
            ["Kept by offline uncertainty screen", s.screen],
          ].map(([term, value]) => (
            <div key={term} className="rounded-md border p-2">
              <dt className="text-xs text-muted-foreground">{term}</dt>
              <dd className="font-medium tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      <p className="text-xs text-muted-foreground">
        Garbe et al., DOSE-I v2 · Internal propofol test, 28 contributing study IDs. Paired
        short-crop comparisons do not establish superiority. The blockade status is unverified.
        Neither endpoint can establish unconsciousness or exclude awareness. No prescribing or
        monitoring use.
      </p>
      <details>
        <summary className="cursor-pointer font-medium">Local signal review</summary>
        <p className="mt-2">
          Use the authorised offline MindGuard-Research.html on the research Mac for traces, timing,
          exclusions and individual errors. Keep recordings and fitted weights on that machine. This
          panel displays aggregate results only.
        </p>
      </details>
    </section>
  );
}
