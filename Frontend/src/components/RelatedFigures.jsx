import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getImageBlob } from "../apis/axios";
import "./RelatedFigures.css";

function FigureImage({ url, alt }) {
  const [image, setImage] = useState({ status: "loading" });

  useEffect(() => {
    let active = true;
    let objectUrl;
    setImage({ status: "loading" });
    getImageBlob(url)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setImage({ status: "ready", src: objectUrl });
      })
      .catch(() => active && setImage({ status: "failed" }));
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url]);

  if (image.status === "ready") {
    return <img className="rf-image" src={image.src} alt={alt} onError={() => setImage({ status: "failed" })} />;
  }
  return (
    <span className="rf-placeholder">
      {image.status === "loading" ? "Loading figure…" : "This figure could not be loaded."}
    </span>
  );
}

export default function RelatedFigures({ figures, boxRef }) {
  if (!figures?.length) return null;

  return (
    <section className="rf-box" ref={boxRef} tabIndex={-1} aria-labelledby="rf-title">
      <h2 id="rf-title" className="rf-title">Related figures</h2>
      <ul className="rf-list">
        {figures.map((figure) => (
          <li key={figure.id}>
            <Link className="rf-card" to={`/read/${figure.doc_id}?page=${figure.page}`}>
              <span className="rf-frame">
                <FigureImage
                  url={figure.url}
                  alt={figure.caption || `Figure without a caption from ${figure.filename}`}
                />
              </span>
              {figure.caption && <span className="rf-caption">{figure.caption}</span>}
              <span className="rf-source">{figure.filename}, page {figure.page}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
