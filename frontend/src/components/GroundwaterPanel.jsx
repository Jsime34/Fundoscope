// FR-10: is the parcel over an aquifer where ANA bans new wells (Ica, Villacurí, Lanchas)?
// The texts are exported for the PDF (FR-19), so both say the same.

export const GROUNDWATER_HINT =
  "In the Ica, Villacurí, and Lanchas aquifers, ANA bans new wells, works to pump more " +
  "groundwater, and new groundwater rights.";

export const APPROXIMATE_NOTE =
  "Approximate boundaries: ANA's official map of the ban could not be obtained, so they come " +
  "from ANA's aquifer map (2014); Lanchas is its Pisco aquifer south of the Pisco river.";

export const RESOLUTION_ROLES = {
  "R.J. N° 330-2011-ANA": "the ban",
  "R.J. N° 0076-2025-ANA": "its rules for replacement wells",
};

export function shareText(share) {
  const value = Math.round(share * 1000) / 10;
  return `${Number.isInteger(value) ? value : value.toFixed(1)} %`;
}

export function groundwaterSummary(groundwater) {
  if (!groundwater) return "Not checked.";
  if (!groundwater.aquifers.length) {
    return "Not over an aquifer where ANA bans new wells (Ica, Villacurí, Lanchas).";
  }
  return `${shareText(groundwater.in_ban_zone)} of the parcel is over an aquifer where ANA bans new wells.`;
}

// One row per aquifer: [name, share of the parcel, boundary].
export function aquiferRows(groundwater) {
  return (groundwater?.aquifers ?? []).map((aquifer) => [
    aquifer.full_name,
    `${shareText(aquifer.share)} of the parcel`,
    aquifer.approximate ? "Approximate" : "ANA's map of the ban",
  ]);
}

export function resolutionsText(groundwater) {
  const resolutions = groundwater?.resolutions ?? [];
  if (!resolutions.length) return "";
  const named = resolutions.map((r) => (RESOLUTION_ROLES[r] ? `${r} (${RESOLUTION_ROLES[r]})` : r));
  return `Resolutions that apply: ${named.join(" and ")}.`;
}

export default function GroundwaterPanel({ groundwater }) {
  const rows = aquiferRows(groundwater);
  if (!rows.length) {
    return <p className="hint">{groundwaterSummary(groundwater)}</p>;
  }
  const approximate = groundwater.aquifers.some((a) => a.approximate);
  return (
    <>
      <p className="groundwater-summary">{groundwaterSummary(groundwater)}</p>
      <ul className="aquifer-rows">
        {rows.map(([name, share, boundary], i) => (
          <li key={name} className="aquifer-row">
            <span className="aquifer-name">{name}</span>
            <span className="aquifer-share">{share}</span>
            {groundwater.aquifers[i].approximate ? (
              <span className="badge partial" title={groundwater.aquifers[i].source}>
                {boundary}
              </span>
            ) : (
              <span className="muted">{boundary}</span>
            )}
          </li>
        ))}
      </ul>
      <p className="groundwater-resolutions">{resolutionsText(groundwater)}</p>
      <p className="hint">
        {GROUNDWATER_HINT} {approximate && APPROXIMATE_NOTE} The aquifers can be shown on the map.
      </p>
    </>
  );
}
