import { useState } from "react";

// FR-19: one click downloads the report as a PDF. The PDF code loads only on the first click.
export default function PdfButton({ result, mapRef }) {
  const [state, setState] = useState("idle"); // idle | working | error
  const [error, setError] = useState("");

  async function exportPdf() {
    setState("working");
    setError("");
    try {
      const { downloadReportPdf } = await import("./pdf");
      await downloadReportPdf({ result, map: mapRef.current });
      setState("idle");
    } catch (err) {
      setError(`The PDF could not be made: ${err.message}`);
      setState("error");
    }
  }

  return (
    <div className="pdf-export">
      <button type="button" className="pdf-button" onClick={exportPdf} disabled={state === "working"}>
        {state === "working" ? "Preparing the PDF…" : "Download PDF"}
      </button>
      {state === "error" && (
        <div className="status error" role="alert">
          {error}
        </div>
      )}
    </div>
  );
}
