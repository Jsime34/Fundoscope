import { fixed, percent } from "../format";

function ActiveArea({ value }) {
  if (value == null) return "—";
  return (
    <span className="meter">
      <span className="track">
        <span className="fill" style={{ width: `${Math.round(value * 100)}%` }} />
      </span>
      {percent(value)}
    </span>
  );
}

export const CAMPAIGN_COLUMNS = [
  { label: "Campaign" },
  { label: "Peak NDVI" },
  { label: "Mean NDVI" },
  { label: "Mean NDWI" },
  { label: "Integrated", title: "Area under the NDVI curve above 0.1, in NDVI x days" },
  { label: "Active area", title: "Share of the parcel whose peak NDVI passed 0.4" },
  { label: "Clear dates" },
  { label: "Coverage" },
  { label: "Status" },
];

// A campaign's row as texts, one per column (also in the PDF).
export function campaignCells(c) {
  return [
    c.campaign,
    fixed(c.peak_ndvi),
    fixed(c.mean_ndvi),
    fixed(c.mean_ndwi),
    fixed(c.integrated_ndvi, 0),
    percent(c.active_area),
    String(c.n_obs),
    percent(c.coverage),
    c.complete ? "Complete" : "In progress",
  ];
}

const ACTIVE_AREA = 5;
const STATUS = 8;

// One row per agricultural campaign (August-July). The crops are in CropTimeline.
export default function CampaignTable({ campaigns }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {CAMPAIGN_COLUMNS.map((column) => (
              <th key={column.label} title={column.title}>
                {column.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {campaigns.map((c) => (
            <tr key={c.campaign}>
              {campaignCells(c).map((text, i) => (
                <td key={CAMPAIGN_COLUMNS[i].label}>
                  {i === ACTIVE_AREA && <ActiveArea value={c.active_area} />}
                  {i === STATUS && !c.complete && <span className="badge partial">{text}</span>}
                  {i !== ACTIVE_AREA && (i !== STATUS || c.complete) && text}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
