// The parcel report as a PDF (FR-19), built in the browser from the report on screen. The texts
// come from the same functions the web report uses (so every value matches), the map is a
// picture of the map as it is shown, and the NDVI chart is drawn again at a fixed width, so the
// PDF looks the same from a phone. This module (and the PDF library) loads only on export.

import { jsPDF } from "jspdf";
import { autoTable } from "jspdf-autotable";
import { createElement } from "react";
import { createRoot } from "react-dom/client";

import { CAMPAIGN_COLUMNS, campaignCells } from "../components/CampaignTable";
import { CROP_HINT, campaignFlags, campaignLabel, cropText } from "../components/CropTimeline";
import { flagFacts, NO_FLAGS } from "../components/FlagsPanel";
import {
  APPROXIMATE_NOTE,
  aquiferRows,
  GROUNDWATER_HINT,
  groundwaterSummary,
  resolutionsText,
} from "../components/GroundwaterPanel";
import NdviChart, { CHART_HEIGHT, LEGEND_HEIGHT, SERIES } from "../components/NdviChart";
import { bandLabel, bandText, NEIGHBORS_HINT } from "../components/NeighborsPanel";
import { AQUIFER_COLOR } from "../components/ParcelMap";
import { parcelLine, parcelName, summaryFacts, summaryNotes } from "../components/SummaryCard";
import { dash, shortDate } from "../format";
import { ATTRIBUTION, CHART_HINT, DISCLAIMER, MAP_ATTRIBUTION, SECTIONS } from "./text";

// A4 portrait, in millimeters.
const PAGE = { width: 210, height: 297 };
const MARGIN = 14;
const WIDTH = PAGE.width - 2 * MARGIN;
const FOOTER = 16; // room for the notice and the page number
const FOOTER_SIDE = 30; // mm on the footer's right, for the parcel name and the page number
const BOTTOM = PAGE.height - FOOTER;
const MAP_MAX_HEIGHT = 112;
const CHART_WIDTH = 1000; // px: the chart is drawn this wide, whatever the screen
const CHART_SCALE = 2.5; // pixels per px, for a sharp print
const MAP_WAIT_MS = 4000; // the longest the export waits for map tiles still loading
const CHART_WAIT_MS = 3000;
const EARTH_RADIUS_M = 6378137;
const SCALE_STEPS_M = [10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000];

const INK = "#1f1f1c";
const MUTED = "#6b6a64";
const RULE = "#d8d7d0";
const HEAD = "#f0efec";
const MAP_OUTLINE = "#ffd23f";

const TABLE = {
  theme: "grid",
  margin: { left: MARGIN, right: MARGIN, bottom: FOOTER + 2 },
  styles: {
    font: "helvetica",
    fontSize: 8,
    cellPadding: 1.4,
    textColor: INK,
    lineColor: RULE,
    lineWidth: 0.2,
    valign: "middle",
  },
  headStyles: { fillColor: HEAD, textColor: INK, fontStyle: "bold" },
};

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// The file name: Fundoscope_<parcel>_<YYYY-MM-DD>.pdf
export function pdfFileName(result, today = new Date()) {
  const name = parcelName(result.parcel).replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return `Fundoscope_${name || "parcel"}_${today.toISOString().slice(0, 10)}.pdf`;
}

// Build the PDF and download it.
export async function downloadReportPdf({ result, map }) {
  const doc = await buildReportPdf({ result, map });
  doc.save(pdfFileName(result));
}

export async function buildReportPdf({ result, map, today = new Date() }) {
  const [mapPicture, chart] = await Promise.all([pictureOfMap(map), pictureOfChart(result)]);
  const doc = new jsPDF({ unit: "mm", format: "a4", compress: true });
  doc.setProperties({
    title: `Fundoscope parcel report: ${parcelName(result.parcel)}`,
    creator: "Fundoscope",
  });
  let y = header(doc, result, today);
  y = summary(doc, result, y);
  y = mapSection(doc, mapPicture, y);
  y = cropsSection(doc, result, y);
  y = chartSection(doc, result, chart, y);
  y = campaignsSection(doc, result, y);
  y = flagsSection(doc, result, y);
  y = neighborsSection(doc, result, y);
  y = groundwaterSection(doc, result, y);
  sourcesSection(doc, y);
  footers(doc, result);
  return doc;
}

// --- Pictures ------------------------------------------------------------------------------

// The map as shown, with what the scale bar needs: how many meters its width covers.
async function pictureOfMap(map) {
  if (!map) return null;
  if (!map.loaded() || !map.areTilesLoaded()) {
    await Promise.race([new Promise((resolve) => map.once("idle", resolve)), wait(MAP_WAIT_MS)]);
  }
  const canvas = map.getCanvas();
  if (!canvas.width || !canvas.height) return null;
  const latitude = (map.getCenter().lat * Math.PI) / 180;
  const metersPerPixel =
    (2 * Math.PI * EARTH_RADIUS_M * Math.cos(latitude)) / (512 * 2 ** map.getZoom());
  const shown = (layer) =>
    map.getLayer(layer) ? map.getLayoutProperty(layer, "visibility") === "visible" : false;
  return {
    data: canvas.toDataURL("image/jpeg", 0.9),
    ratio: canvas.height / canvas.width,
    metersAcross: metersPerPixel * map.getContainer().clientWidth,
    ring: shown("ring-line"),
    aquifers: shown("aquifer-line"),
  };
}

// The NDVI chart drawn off screen at CHART_WIDTH, as a PNG (without its HTML legend).
async function pictureOfChart(result) {
  if (!result.series.length) return null;
  const holder = document.createElement("div");
  holder.setAttribute("aria-hidden", "true");
  holder.style.cssText = `position:fixed;top:0;left:-${CHART_WIDTH + 200}px;width:${CHART_WIDTH}px;`;
  document.body.append(holder);
  const root = createRoot(holder);
  try {
    root.render(
      createElement(NdviChart, {
        series: result.series,
        observations: result.observations,
        campaigns: result.campaigns,
        fixedWidth: CHART_WIDTH,
      }),
    );
    const start = performance.now();
    let svg = null;
    while (!svg && performance.now() - start < CHART_WAIT_MS) {
      await wait(30);
      // the plot's svg: the legend's icons are svgs of the same class
      svg = [...holder.querySelectorAll("svg.recharts-surface")].find((found) =>
        found.querySelector(".recharts-line-curve"),
      );
    }
    if (!svg) return null;
    await wait(30); // one more pass, so the band labels (sized to the width) are in place
    const height = CHART_HEIGHT - LEGEND_HEIGHT;
    return { data: await svgToPng(svg, CHART_WIDTH, height), ratio: height / CHART_WIDTH };
  } finally {
    root.unmount();
    holder.remove();
  }
}

async function svgToPng(svg, width, height) {
  const copy = svg.cloneNode(true);
  copy.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  copy.setAttribute("width", CHART_WIDTH);
  copy.setAttribute("height", CHART_HEIGHT);
  copy.setAttribute("font-family", "Helvetica, Arial, sans-serif");
  const text = new XMLSerializer().serializeToString(copy);
  const url = URL.createObjectURL(new Blob([text], { type: "image/svg+xml;charset=utf-8" }));
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(width * CHART_SCALE);
    canvas.height = Math.round(height * CHART_SCALE);
    const context = canvas.getContext("2d");
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    // the top `height` px of the chart: the legend's room at the bottom is left out
    context.drawImage(image, 0, 0, width, height, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/png");
  } finally {
    URL.revokeObjectURL(url);
  }
}

// --- Sections -------------------------------------------------------------------------------

function header(doc, result, today) {
  let y = MARGIN + 2;
  doc.setFont("helvetica", "normal").setFontSize(8).setTextColor(MUTED);
  doc.text("FUNDOSCOPE · PARCEL REPORT", MARGIN, y);
  doc.text(`Exported ${shortDate(today.toISOString().slice(0, 10))}`, PAGE.width - MARGIN, y, {
    align: "right",
  });
  y += 8;
  doc.setFont("helvetica", "bold").setFontSize(17).setTextColor(INK);
  const name = doc.splitTextToSize(parcelName(result.parcel), WIDTH); // a long name wraps
  doc.text(name, MARGIN, y);
  y += 6 + (name.length - 1) * 17 * 0.42;
  doc.setFont("helvetica", "normal").setFontSize(10).setTextColor(MUTED);
  doc.text(parcelLine(result.parcel), MARGIN, y);
  return y + 4;
}

function summary(doc, result, y) {
  autoTable(doc, {
    ...TABLE,
    theme: "plain",
    startY: y,
    body: summaryFacts(result),
    styles: { ...TABLE.styles, fontSize: 9, cellPadding: { top: 0.8, bottom: 0.8, left: 0, right: 2 } },
    columnStyles: { 0: { cellWidth: 32, textColor: MUTED } },
  });
  y = doc.lastAutoTable.finalY + 2;
  for (const note of summaryNotes(result)) y = paragraph(doc, note, y, { color: INK, size: 8.5 });
  return y + 1;
}

function mapSection(doc, picture, y) {
  if (!picture) return paragraph(doc, "The map could not be drawn.", y);
  let width = WIDTH;
  let height = width * picture.ratio;
  if (height > MAP_MAX_HEIGHT) {
    height = MAP_MAX_HEIGHT;
    width = height / picture.ratio;
  }
  y = room(doc, y, height + 8);
  const x = MARGIN + (WIDTH - width) / 2;
  doc.addImage(picture.data, "JPEG", x, y, width, height);
  doc.setDrawColor(RULE).setLineWidth(0.2).rect(x, y, width, height);
  scaleBar(doc, picture.metersAcross / width, x + 3, y + height - 4);
  y += height + 3.5;
  const legend = picture.ring
    ? "Yellow: the parcel. Dashed: the neighbor ring, 50 m to 2 km around it."
    : "Yellow: the parcel.";
  doc.setFont("helvetica", "normal").setFontSize(7.5).setTextColor(MUTED);
  doc.setFillColor(MAP_OUTLINE).rect(x, y - 2.2, 3, 2.2, "F");
  doc.text(legend, x + 4.5, y);
  doc.text(MAP_ATTRIBUTION, x + width, y, { align: "right" });
  if (picture.aquifers) {
    y += 3.8;
    doc.setFillColor(AQUIFER_COLOR).rect(x, y - 2.2, 3, 2.2, "F");
    doc.text("Blue: aquifers where ANA bans new wells (approximate boundaries).", x + 4.5, y);
  }
  return y + 5;
}

// A scale bar with its length on a white label, at (x, y) = its bottom-left corner.
function scaleBar(doc, metersPerMm, x, y) {
  const meters = SCALE_STEPS_M.filter((m) => m / metersPerMm <= WIDTH * 0.22).at(-1);
  if (!meters) return;
  const length = meters / metersPerMm;
  const label = meters >= 1000 ? `${meters / 1000} km` : `${meters} m`;
  doc.setFont("helvetica", "bold").setFontSize(7.5);
  const labelWidth = doc.getTextWidth(label);
  doc.setFillColor("#ffffff").roundedRect(x - 1.5, y - 3.6, length + labelWidth + 5, 5, 0.8, 0.8, "F");
  doc.setFillColor(INK).rect(x, y - 1.6, length, 1.2, "F");
  doc.setTextColor(INK).text(label, x + length + 1.5, y);
}

function cropsSection(doc, result, y) {
  y = heading(doc, SECTIONS.crops, y, 30);
  y = paragraph(doc, CROP_HINT, y);
  const campaigns = result.campaigns;
  autoTable(doc, {
    ...TABLE,
    startY: y,
    head: [["Campaign", "Crop", "Confidence", "Flags"]],
    body: campaigns.map((campaign) => {
      const text = cropText(campaign);
      const flags = campaignFlags(result.flags ?? [], campaign.campaign);
      return [
        campaignLabel(campaign),
        text.crop,
        text.confidence ? text.confidence.replace(/^confidence /, "") : dash,
        flags.length ? flags.join(", ") : dash,
      ];
    }),
    columnStyles: {
      0: { cellWidth: 34 },
      1: { cellWidth: 62, cellPadding: { top: 1.4, bottom: 1.4, left: 6, right: 1.4 } },
      2: { cellWidth: 32 },
    },
    didDrawCell: ({ cell, column, row, section }) => {
      const campaign = campaigns[row.index];
      if (section !== "body" || column.index !== 1 || !campaign?.crop || !campaign.crop_color) return;
      doc.setFillColor(campaign.crop_color);
      doc.rect(cell.x + 1.8, cell.y + cell.height / 2 - 1.3, 2.6, 2.6, "F");
    },
  });
  return doc.lastAutoTable.finalY + 6;
}

function chartSection(doc, result, chart, y) {
  const height = chart ? WIDTH * chart.ratio : 0;
  y = heading(doc, SECTIONS.chart, y, height + 18);
  y = paragraph(doc, CHART_HINT, y);
  if (!result.series.length) return paragraph(doc, "No clear satellite images to plot.", y) + 4;
  if (!chart) return paragraph(doc, "The chart could not be drawn.", y) + 4;
  doc.addImage(chart.data, "PNG", MARGIN, y, WIDTH, height);
  y += height + 3;
  let x = MARGIN + 8;
  doc.setFont("helvetica", "normal").setFontSize(8).setTextColor(INK);
  for (const [key, entry] of Object.entries(SERIES)) {
    if (key === "dots") {
      doc.setFillColor(entry.color).circle(x + 1.5, y - 1, 0.8, "F");
    } else {
      doc.setDrawColor(entry.color).setLineWidth(0.6).line(x, y - 1, x + 4, y - 1);
    }
    doc.text(entry.name, x + 5.5, y);
    x += 7 + doc.getTextWidth(entry.name) + 6;
  }
  return y + 7;
}

function campaignsSection(doc, result, y) {
  y = heading(doc, SECTIONS.campaigns, y, 30);
  autoTable(doc, {
    ...TABLE,
    startY: y,
    head: [CAMPAIGN_COLUMNS.map((column) => column.label)],
    body: result.campaigns.map(campaignCells),
    styles: { ...TABLE.styles, halign: "right" },
    columnStyles: { 0: { halign: "left" }, 8: { halign: "left" } },
    headStyles: { ...TABLE.headStyles, halign: "right" },
    didParseCell: ({ cell, column, section }) => {
      if (section === "head" && [0, 8].includes(column.index)) cell.styles.halign = "left";
    },
  });
  y = doc.lastAutoTable.finalY + 2;
  return paragraph(doc, `${CAMPAIGN_COLUMNS[4].label}: ${CAMPAIGN_COLUMNS[4].title}. ` +
    `${CAMPAIGN_COLUMNS[5].label}: ${CAMPAIGN_COLUMNS[5].title}.`, y) + 4;
}

function flagsSection(doc, result, y) {
  const flags = result.flags ?? [];
  y = heading(doc, SECTIONS.flags, y, 24);
  if (!flags.length) return paragraph(doc, NO_FLAGS, y) + 4;
  autoTable(doc, {
    ...TABLE,
    startY: y,
    head: [["Campaign", "What was found", "Why: the values behind it"]],
    body: flags.map((flag) => [
      flag.campaign,
      flag.message,
      flagFacts(flag, result.campaigns, result.observations)
        .map(([name, text]) => `${name}: ${text}`)
        .join("\n"),
    ]),
    styles: { ...TABLE.styles, valign: "top" },
    columnStyles: { 0: { cellWidth: 20 }, 1: { cellWidth: 72 } },
  });
  return doc.lastAutoTable.finalY + 6;
}

function neighborsSection(doc, result, y) {
  const neighbors = result.neighbors ?? null;
  y = heading(doc, SECTIONS.neighbors, y, 24);
  if (!neighbors) return paragraph(doc, "Not compared.", y) + 4;
  if (!neighbors.bands.length) return paragraph(doc, neighbors.note, y) + 4;
  y = paragraph(doc, NEIGHBORS_HINT, y);
  autoTable(doc, {
    ...TABLE,
    startY: y,
    head: [["Campaign", "The parcel", "Parcel NDVI", "Neighbors p10 · median · p90", "Neighbor pixels"]],
    body: neighbors.bands.map((band) => [
      bandLabel(band),
      band.underperforming ? `${bandText(band)} · Underperforming` : bandText(band),
      band.parcel_ndvi.toFixed(2),
      `${band.p10.toFixed(2)} · ${band.p50.toFixed(2)} · ${band.p90.toFixed(2)}`,
      band.neighbor_pixels.toLocaleString("en-US"),
    ]),
    columnStyles: { 0: { cellWidth: 38 }, 2: { halign: "right" }, 4: { halign: "right" } },
  });
  return doc.lastAutoTable.finalY + 6;
}

function groundwaterSection(doc, result, y) {
  const groundwater = result.groundwater ?? null;
  const rows = aquiferRows(groundwater);
  // Keep the section on one page: summary, table, resolutions, and note.
  y = heading(doc, SECTIONS.groundwater, y, rows.length ? 30 + 7 * rows.length : 8);
  if (!rows.length) return paragraph(doc, groundwaterSummary(groundwater), y, { color: INK, size: 8.5 }) + 4;
  y = paragraph(doc, groundwaterSummary(groundwater), y, { color: INK, size: 8.5 });
  autoTable(doc, {
    ...TABLE,
    startY: y,
    head: [["Aquifer", "Share of the parcel", "Boundary"]],
    body: rows.map(([name, share, boundary]) => [name, share.replace(" of the parcel", ""), boundary]),
    columnStyles: { 1: { halign: "right", cellWidth: 34 }, 2: { cellWidth: 40 } },
  });
  y = doc.lastAutoTable.finalY + 2;
  y = paragraph(doc, resolutionsText(groundwater), y, { color: INK, size: 8.5 });
  const approximate = groundwater.aquifers.some((a) => a.approximate);
  y = paragraph(doc, `${GROUNDWATER_HINT}${approximate ? ` ${APPROXIMATE_NOTE}` : ""}`, y);
  return y + 4;
}

function sourcesSection(doc, y) {
  y = heading(doc, "Sources and disclaimer", y, 20);
  y = paragraph(doc, ATTRIBUTION, y, { color: INK, size: 8.5 });
  paragraph(doc, DISCLAIMER, y, { color: INK, size: 8.5 });
}

// Every page: the notice and "Page n of N".
function footers(doc, result) {
  const pages = doc.getNumberOfPages();
  const notice = doc
    .setFont("helvetica", "normal")
    .setFontSize(7)
    .splitTextToSize(`${ATTRIBUTION} ${DISCLAIMER}`, WIDTH - FOOTER_SIDE);
  const name = fitText(doc, parcelName(result.parcel), FOOTER_SIDE - 3);
  for (let page = 1; page <= pages; page += 1) {
    doc.setPage(page);
    const top = PAGE.height - FOOTER + 5;
    doc.setDrawColor(RULE).setLineWidth(0.2).line(MARGIN, top - 3.5, PAGE.width - MARGIN, top - 3.5);
    doc.setFont("helvetica", "normal").setFontSize(7).setTextColor(MUTED);
    doc.text(notice, MARGIN, top);
    doc.text(name, PAGE.width - MARGIN, top, { align: "right" });
    doc.text(`Page ${page} of ${pages}`, PAGE.width - MARGIN, top + 3.2, { align: "right" });
  }
}

// --- Text helpers ---------------------------------------------------------------------------

// A section heading; starts a new page if the heading and `keep` mm after it don't fit.
function heading(doc, text, y, keep) {
  y = room(doc, y, 8 + keep);
  doc.setFont("helvetica", "bold").setFontSize(11.5).setTextColor(INK);
  doc.text(text, MARGIN, y + 4);
  return y + 7.5;
}

function paragraph(doc, text, y, { color = MUTED, size = 8 } = {}) {
  doc.setFont("helvetica", "normal").setFontSize(size).setTextColor(color);
  const lines = doc.splitTextToSize(text, WIDTH);
  const height = lines.length * size * 0.42;
  y = room(doc, y, height + 1);
  doc.text(lines, MARGIN, y + size * 0.32);
  return y + height + 1.5;
}

// `text` in the current font, cut short with "..." if it is wider than `width` mm.
function fitText(doc, text, width) {
  if (doc.getTextWidth(text) <= width) return text;
  let cut = text;
  while (cut.length > 1 && doc.getTextWidth(`${cut}...`) > width) cut = cut.slice(0, -1);
  return `${cut.trimEnd()}...`;
}

function room(doc, y, needed) {
  if (y + needed <= BOTTOM) return y;
  doc.addPage();
  return MARGIN;
}
