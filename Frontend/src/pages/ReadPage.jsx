import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { getAllDocs, getPageImage } from "../apis/axios";
import "./ReadPage.css";

const parsePage = (value, total) => {
  const page = /^\d+$/.test(value ?? "") ? Number(value) : 1;
  return Math.max(1, total ? Math.min(page, total) : page);
};

export default function ReadPage() {
  const { docId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const [library, setLibrary] = useState({ status: "loading" });
  const [image, setImage] = useState({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [enlarged, setEnlarged] = useState(false);

  const doc = library.docs?.find((item) => String(item.id) === docId);
  const total = doc?.page_count || 0;
  const page = parsePage(searchParams.get("page"), total);
  const hasPrevious = page > 1;
  const hasNext = !total || page < total;

  useEffect(() => {
    let active = true;
    setLibrary({ status: "loading" });
    getAllDocs()
      .then((res) => active && setLibrary({ status: "ready", docs: res.data }))
      .catch(() => active && setLibrary({ status: "failed" }));
    return () => { active = false; };
  }, [attempt]);

  useEffect(() => {
    if (!doc) return undefined;
    let active = true;
    let objectUrl;
    setImage({ status: "loading" });
    getPageImage(doc.id, page)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setImage({ status: "ready", src: objectUrl });
      })
      .catch((error) => active && setImage({ status: error.response?.status === 404 ? "missing" : "failed" }));
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [doc, page]);

  const goTo = useCallback(
    (next) => setSearchParams({ page: String(next) }, { replace: true }),
    [setSearchParams]
  );

  useEffect(() => {
    if (!doc) return undefined;
    const onKeyDown = (event) => {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      if (event.target.closest?.("input, textarea, select, [contenteditable], .rp-sheet-large")) return;
      if (event.key === "ArrowLeft" && hasPrevious) goTo(page - 1);
      if (event.key === "ArrowRight" && hasNext) goTo(page + 1);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [doc, page, hasPrevious, hasNext, goTo]);

  const backLink = <Link className="rp-back" to="/library">Back to library</Link>;
  const retry = (
    <button type="button" className="rp-button" onClick={() => setAttempt((n) => n + 1)}>Try again</button>
  );

  if (!doc) {
    return (
      <section className="panel rp-page">
        {backLink}
        {library.status === "loading" && <p role="status">Opening the document…</p>}
        {library.status === "failed" && (
          <div role="alert">
            <h1 className="rp-title">The document could not be opened</h1>
            <p>Check your connection and try again.</p>
            {retry}
          </div>
        )}
        {library.status === "ready" && (
          <div role="alert">
            <h1 className="rp-title">Document not found</h1>
            <p>It may have been deleted, or it is not in your library.</p>
          </div>
        )}
      </section>
    );
  }

  return (
    <section className="panel rp-page">
      {backLink}
      <h1 className="rp-title">{doc.filename}</h1>
      <nav className="rp-controls" aria-label="Pages">
        <button type="button" className="rp-button" disabled={!hasPrevious} onClick={() => goTo(page - 1)}>
          Previous
        </button>
        <p className="rp-count" aria-live="polite">Page {page}{total ? ` of ${total}` : ""}</p>
        <button type="button" className="rp-button" disabled={!hasNext} onClick={() => goTo(page + 1)}>
          Next
        </button>
        <button
          type="button"
          className="rp-button rp-zoom"
          aria-pressed={enlarged}
          onClick={() => setEnlarged((value) => !value)}
        >
          Enlarge
        </button>
      </nav>
      <div
        className={`rp-sheet${enlarged ? " rp-sheet-large" : ""}`}
        {...(enlarged && { tabIndex: 0, role: "region", "aria-label": "Enlarged page, scroll to read" })}
      >
        {image.status === "loading" && <p className="rp-message" role="status">Loading page {page}…</p>}
        {image.status === "missing" && (
          <p className="rp-message" role="alert">Page {page} could not be found in this document.</p>
        )}
        {image.status === "failed" && (
          <div className="rp-message" role="alert">
            <p>Page {page} could not be loaded.</p>
            {retry}
          </div>
        )}
        {image.status === "ready" && (
          <img
            className="rp-image"
            src={image.src}
            alt={`Page ${page} of ${doc.filename}`}
            onError={() => setImage({ status: "failed" })}
          />
        )}
      </div>
    </section>
  );
}
