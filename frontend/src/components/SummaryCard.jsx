import { Fragment } from "react";

import { shortDate } from "../format";

export function parcelName(parcel) {
  return parcel.name || "Unnamed parcel";
}

export function parcelLine(parcel) {
  return `${parcel.area_ha.toFixed(2)} ha · ${parcel.zone}`;
}

// The report's summary as [name, value] texts (also in the PDF).
export function summaryFacts({ summary, campaigns }) {
  const complete = campaigns.filter((c) => c.complete).length;
  return [
    [
      "Satellite dates",
      `${summary.satellite_dates} (${shortDate(summary.first_date)} – ${shortDate(summary.last_date)})`,
    ],
    ["Removed", `${summary.dropped_cloudy} cloudy · ${summary.dropped_dips} cloud dips`],
    ["Campaigns", `${campaigns.length} (${complete} complete)`],
    [
      "Cost",
      `${summary.processing_units.toFixed(1)} processing units · ${summary.credits.toFixed(0)} ` +
        "credits so far",
    ],
  ];
}

// The notes under the summary, when they apply (also in the PDF).
export function summaryNotes({ parcel, summary }) {
  const notes = [];
  if (parcel.repaired) {
    notes.push("The outline was invalid and was repaired automatically. Check the drawing.");
  }
  if (summary.active_area_failures > 0) {
    notes.push(
      `Active area is missing for ${summary.active_area_failures} campaign(s): the satellite ` +
        "service failed. Try again later.",
    );
  }
  return notes;
}

// `run` is the analysis job that just updated the report (null when it was reopened).
export default function SummaryCard({ result, run, children }) {
  const { parcel, summary } = result;
  const downloaded = run && (run.processing_units > 0 || run.credits > 0);
  const firstRun =
    downloaded && run.processing_units === summary.processing_units && run.credits === summary.credits;
  const facts = summaryFacts(result);
  const [cost] = facts.splice(3, 1);
  return (
    <div className="card">
      <div className="parcel-name">{parcelName(parcel)}</div>
      <div className="parcel-sub">{parcelLine(parcel)}</div>
      <dl className="facts">
        {facts.map(([name, text]) => (
          <Fragment key={name}>
            <dt>{name}</dt>
            <dd>{text}</dd>
          </Fragment>
        ))}
        <dt>{cost[0]}</dt>
        <dd>
          {cost[1]}{" "}
          {!downloaded && <span className="badge cached">stored: nothing new downloaded</span>}
          {downloaded && !firstRun && (
            <span className="cost-update">
              (this update: {run.processing_units.toFixed(1)} units · {run.credits.toFixed(0)} credits)
            </span>
          )}
        </dd>
      </dl>
      {summaryNotes(result).map((note) => (
        <div key={note} className="note">
          {note}
        </div>
      ))}
      {children}
    </div>
  );
}
