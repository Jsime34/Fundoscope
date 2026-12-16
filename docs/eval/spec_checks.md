# Requirement checks

Measurements behind success measures of the requirements specification that are checked by hand
or against other software. The automated tests cover the rest.

## FR-01: parcel areas against QGIS

The measure: for three test parcels, the area agrees with the ellipsoidal area measured in QGIS
within 1 %.

Measured on 2026-11-28 with QGIS 3.44.14: the ellipsoidal area on WGS 84 (EPSG:7030), computed
by QGIS's own `QgsDistanceArea` (what the Identify tool and the `$area` expression show when the
project ellipsoid is WGS 84). Fundoscope measures the area in the parcel's UTM zone.

| Parcel | File | Fundoscope | QGIS, ellipsoidal | Difference |
|---|---|---:|---:|---:|
| ARE-0001, the demo parcel (Pampa de Majes) | KML | 3.1446 ha | 3.1405 ha | +0.13 % |
| Lote demo, the public test parcel near Ica (75.73° W, 14.07° S) | GeoJSON | 9.0000 ha | 9.0058 ha | −0.06 % |
| Cuadro de 500 ha, a public test square in the Pampa (72.20° W, 16.30° S) | GeoJSON | 500.0000 ha | 499.2934 ha | +0.14 % |

**Result: passed.** The largest difference is 0.14 %. It comes from the UTM projection, which
shrinks areas slightly near the zone's central meridian (75° W, Ica) and stretches them toward
the zone's edges (the Pampa de Majes is about 2.8° east of it). The geodesic area computed with
pyproj agrees with QGIS to 0.0001 % for all three.

To repeat it in QGIS: add the parcel file as a vector layer; in Project → Properties → General,
set the ellipsoid to WGS 84 and the area unit to hectares; then click the parcel with the
Identify tool and read "Area (Ellipsoidal — WGS 84)".

## FR-04: mean NDVI against Copernicus Browser

The measure: on three clear dates, the mean NDVI agrees with the Copernicus Browser statistics
for the same parcel within ±0.03.

Fundoscope's values come from ARE-0001's daily table (`observations.csv`, written by
`fundoscope history` on 2026-09-30). The three dates are fully clear (clear share 100 %, 355
pixels), one before and two after the January 2022 change in Sentinel-2 processing, with a low, a
middle, and a high NDVI.

| Date | Fundoscope mean NDVI | Copernicus Browser mean NDVI | Difference | Within ±0.03 |
|---|---:|---:|---:|---|
| 2019-08-03 | 0.744 | 0.711 | +0.033 | no |
| 2022-06-28 | 0.207 | 0.201 | +0.006 | yes |
| 2025-01-23 | 0.447 | 0.429 | +0.018 | yes |

**Result: not met.** Two of the three dates agree within ±0.03; 2019-08-03 is over the limit by
0.003. The three dates were chosen before Copernicus Browser was read, and they were not changed
afterwards.

The downloaded files also hold the other dates of those three months. On all 17 clear dates
Fundoscope is the higher of the two, by 0.004 to 0.035 (0.020 on average), and 13 of the 17 are
within ±0.03. The difference is larger when the parcel holds both very green and bare pixels
(July 2019) and almost disappears when the whole parcel is bare (June 2022).

The cause is the pixel grid, not the NDVI formula. Fundoscope asks for 10 m pixels in the parcel's
UTM zone; Copernicus Browser uses a grid of 10 units in Web Mercator, the projection of its map. On
2026-12-12 Fundoscope's own request, with its own NDVI script, was repeated for 2019-08-03 on that
Web Mercator grid. It returned the same numbers as Copernicus Browser's file: a mean of 0.71087, 720
pixels in the block, and 399 in the parcel (Fundoscope's grid has 355). On a different grid, the
pixels along the edge mix the crop and the bare ground around it differently.

To repeat it in Copernicus Browser (https://browser.dataspace.copernicus.eu, signed in): upload the
parcel's KML as the area of interest, choose Sentinel-2 L2A and the NDVI layer, and open the area's
statistical information (the chart over time, not the histogram or the Spectral explorer). Set the
maximum cloud cover to 100 % and a period that includes the date, download the CSV, and read
`C0/mean` on that date.

## FR-15: valley dashboard load time on Fast 4G

The measure: the page loads in 3 seconds or less with Chrome's "Fast 4G" network throttling.

Measured on 2026-11-28 in Chrome 158 with the production build (`npm run build`, then
`npm run preview`) and the API and database running on this computer. Each load used Chrome's
Fast 4G preset (9 Mbps × 0.9 download, 1.5 Mbps × 0.9 upload, 165 ms added to every request),
an empty cache, and a new browser. Five loads of `/valle/majes` per screen size; the phone is
375 × 812 px at 2× pixel density. "Numbers on screen" is when the hectares by crop appear; "map
complete" is when the last request has finished (the basemap tiles and both map overlays) and
the map has drawn it.

| Screen | Numbers on screen | Map complete | Downloaded |
|---|---:|---:|---:|
| Phone, 375 px | 0.93–0.95 s | 2.29–2.41 s | 0.85 MB in 20 requests |
| Desktop, 1280 px | 0.94–1.00 s | 2.53–2.67 s | 0.91 MB in 23 requests |

**Result: passed.** The slowest load drew the whole map in 2.67 s. Without throttling, the same
page completes in 1.0 s on a phone.

Repeated on 2026-12-02 with the demo's Docker stack (`docker compose up`: the API serves the
built page, compressed), the same way, three loads per screen size:

| Screen | Numbers on screen | Map complete | Downloaded |
|---|---:|---:|---:|
| Phone, 375 px | 0.96–0.97 s | 2.36–2.37 s | 0.68 MB in 20 requests |
| Desktop, 1280 px | 0.96–0.99 s | 2.58–2.84 s | 0.74 MB in 23 requests |

Also passed; the slowest map took 2.84 s. In the same stack, the stored report of the demo
parcel (with its neighbor comparison) answered in 0.5 to 0.9 s.

Where the time goes on a phone: the page and the app code (0.07 MB) arrive by 0.5 s; the
dashboard's own code and the counts (6 kB) put the numbers on screen at 0.95 s; the map library
(0.28 MB, plus its 0.14 MB worker) follows, then 6 basemap tiles (0.09 MB) and the two overlay
images, farmland and the selected crop (0.24 MB). The dashboard does not download the parcel
report's code or charts.

To repeat it by hand: open `/valle/majes` in Chrome, open DevTools → Network, tick "Disable
cache", choose "Fast 4G" in the throttling menu, reload, and read "Finish" at the bottom of the
Network panel once the map has drawn. On a deployed server, the distance to the server adds to
each request; the throttling already adds 165 ms to each.

## FR-19: the report as a PDF

The measure: one click downloads, in 10 seconds or less, a PDF with the map, the NDVI chart, the
campaign table, the crop of each campaign, the flags with their evidence, the disclaimer, and the
attribution, and every value in the PDF matches the web report.

Checked on 2026-12-07 with the production build served by the API, in headless Chrome 158 and
Edge 158 driven by a script: open the stored report of ARE-0001 (the demo parcel), wait for the
map to draw, click **Download PDF**, and time the click until the file is saved. The script then
reads every value the page shows (summary, crop of each campaign with its confidence and flags,
each campaign row, each flag's message and evidence, each neighbor row, and the footer) and looks
for it in the PDF's text.

| Run | Click to file | PDF | Values of the page found in the PDF |
|---|---:|---|---:|
| Chrome, desktop 1280 px | 0.99 s | 2 pages, 0.30 MB | 45 of 45 |
| Chrome, phone 375 px | 0.92 s | 2 pages, 0.33 MB | 45 of 45 |
| Chrome, desktop, Fast 4G throttling | 1.17 s | same | — |
| Chrome, phone, Fast 4G throttling | 1.23 s | same | — |
| Edge, desktop 1280 px | 0.97 s | 2 pages, 0.30 MB | 45 of 45 |
| Chrome, desktop, with five test flags | 0.91 s | 3 pages | 77 of 77 |

**Result: passed.** ARE-0001 has no flags, so the flags section was also checked with five test
flags (abandonment, perennial removed, unusual campaign, underperforming, low data) put into the
report the browser received; each came out with its message and every value behind it. The
first export also downloads the PDF code (0.14 MB compressed), which the Fast 4G runs include.

The PDF is built in the browser from the report on screen: its texts come from the same functions
as the page's, the map is a picture of the map as it is shown (the neighbor ring too, when it is
on), and the NDVI chart is drawn again at a fixed width, so a PDF made on a phone looks the same.
The badge "stored: nothing new downloaded" next to the cost is not in the PDF: it describes the
visit, not the parcel. The export was also checked by hand in Firefox 162 on 2026-12-16,
on desktop and at 375 px: one click saved the PDF, with every section and the picture of the map.

## FR-10: groundwater restrictions against QGIS

The measure: the report names the aquifer, the share of the parcel inside it, and the
resolutions that apply (R.J. N° 330-2011-ANA and R.J. N° 0076-2025-ANA); for three test parcels
(inside, partly inside, and outside), the share agrees with QGIS within 1 percentage point; and
boundaries that had to be digitized from official maps are labeled "approximate".

Checked on 2026-12-09. The three test parcels are 300 m squares near Ica, in public areas
(`docs/eval/fr10_test_parcels.geojson`): one in the valley's farmland east of Ica city, one
centered on the west edge of the Ica aquifer, and one in the desert 5 km west of it. QGIS 3.44
(`qgis_process`) intersected them with `aquifers.geojson` (`native:intersection`) and measured
the areas on the WGS 84 ellipsoid and in UTM 18S (`native:fieldcalculator`).

| Test parcel | Aquifer | Fundoscope | QGIS, ellipsoid | QGIS, UTM 18S | Difference |
|---|---|---:|---:|---:|---:|
| Inside | Ica | 100 % | 100.00 % | 100.00 % | 0.00 points |
| Partly inside | Ica | 33.2 % | 33.23 % | 33.23 % | 0.00 points |
| Outside | none | none | none | none | 0.00 points |

**Result: passed.** Both measure the same outlines with the same geometry engine (GEOS), so the
shares agree to the hundredth of a point; the test is that Fundoscope measures them correctly.
The report of ARE-0001 (Majes, 400 km away) says it is not over any of the aquifers. The report
of a parcel over the Ica and Villacurí outlines was checked in headless Chrome with a test result
put into the report the browser received: the page lists both aquifers with their shares, the
"Approximate" label, and the two resolutions, the map shows the outlines, and the PDF has the same
section and the outlines in its map (1.0 s from click to file).

The outlines are approximate, and the report says so. ANA publishes its map of the ban (the
AcuiferosVeda layer on geosnirh.ana.gob.pe), but every ANA server refused connections from this
computer, from a web-fetch service, and from the Internet Archive. R.J. N° 330-2011-ANA defines
the three aquifers by district, not by coordinates. The outlines therefore come from ANA's
aquifer map (2014): Ica and Villacurí unchanged, and Lanchas as its Pisco aquifer on the left bank
of the Pisco river (OpenStreetMap). That map is coarse: some edges are straight study-area cuts,
and Villacurí overlaps both neighbors, so a parcel can be over two aquifers (each share is shown,
and the share in the ban zone counts the overlap once). The Lanchas outline (782 km²) is probably
too large: a journal article (Universidad Ricardo Palma's *Pluriversidad*; seen only as a search
excerpt, since the article sits behind a bot check) puts the three aquifers at 1,765.92 km² in
all, while these outlines cover 1,979 km² with the overlaps counted once.

