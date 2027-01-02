// The picture of the page of a fragment, painted with PDF.js at a low resolution, for the
// citations and the sources of an answer. PDF.js is loaded the first time one is shown.
import { useEffect, useState } from "react";
import { t } from "../texts";

export function Thumb({ pdf, page, width = 72 }: { pdf: string; page: number; width?: number }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let live = true;
    import("./pdf")
      .then(({ thumbnail }) => thumbnail(pdf, page, width * 2))
      .then((data) => live && setSrc(data))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [pdf, page, width]);
  return (
    <span className="block overflow-hidden rounded border border-border-light bg-white" style={{ width, height: Math.round(width * 1.414) }}>
      {src ? <img src={src} alt={t("Page {0}", page)} width={width} className="block" /> : null}
    </span>
  );
}
