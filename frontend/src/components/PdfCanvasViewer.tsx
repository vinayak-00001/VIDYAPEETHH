"use client";

import { useEffect, useRef, useState } from "react";
import { ExternalLink, RefreshCw, ZoomIn, ZoomOut } from "lucide-react";

interface PdfCanvasViewerProps {
  url: string;
  title: string;
}

export function PdfCanvasViewer({ url, title }: PdfCanvasViewerProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [errorText, setErrorText] = useState<string | null>(null);
  const [pageCount, setPageCount] = useState<number>(0);
  const [zoomScale, setZoomScale] = useState<number>(1.0);

  useEffect(() => {
    let cancelled = false;
    let destroyTask: (() => Promise<void>) | null = null;

    async function renderPdf() {
      setStatus("loading");
      setErrorText(null);
      setPageCount(0);

      try {
        const res = await fetch(url, {
          method: "GET",
          credentials: "same-origin",
        });
        if (!res.ok) {
          throw new Error(`Unable to load PDF (${res.status})`);
        }
        const buffer = await res.arrayBuffer();
        if (cancelled) return;

        const pdfjsLib = await import("pdfjs-dist/legacy/build/pdf.mjs");
        if (cancelled) return;

        pdfjsLib.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";

        const loadingTask = pdfjsLib.getDocument({
          data: new Uint8Array(buffer),
        });
        destroyTask = () => loadingTask.destroy();
        const pdfDoc = await loadingTask.promise;

        if (cancelled) {
          await loadingTask.destroy();
          return;
        }

        setPageCount(pdfDoc.numPages);
        const host = containerRef.current;
        if (!host) return;
        host.innerHTML = "";

        const hostWidth = Math.max(host.clientWidth - 24, 280);
        const dpr = Math.min(window.devicePixelRatio || 1, 2);

        for (let pageNum = 1; pageNum <= pdfDoc.numPages; pageNum++) {
          if (cancelled) break;
          const page = await pdfDoc.getPage(pageNum);
          if (cancelled) break;

          const baseViewport = page.getViewport({ scale: 1 });
          const fitScale = (hostWidth / baseViewport.width) * zoomScale;
          const viewport = page.getViewport({ scale: fitScale });

          const pageWrapper = document.createElement("div");
          pageWrapper.className =
            "bg-white shadow-sm border border-outline-variant rounded-lg overflow-hidden mx-auto";
          pageWrapper.style.width = `${Math.floor(viewport.width)}px`;

          const canvas = document.createElement("canvas");
          canvas.width = Math.floor(viewport.width * dpr);
          canvas.height = Math.floor(viewport.height * dpr);
          canvas.style.width = `${Math.floor(viewport.width)}px`;
          canvas.style.height = `${Math.floor(viewport.height)}px`;
          canvas.className = "block";
          canvas.setAttribute("aria-label", `${title} - Page ${pageNum}`);

          const ctx = canvas.getContext("2d");
          if (ctx) {
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            await page.render({
              canvas,
              canvasContext: ctx,
              viewport,
            }).promise;
          }

          pageWrapper.appendChild(canvas);
          host.appendChild(pageWrapper);
        }

        if (!cancelled) {
          setStatus("ready");
        }
      } catch (err) {
        if (!cancelled) {
          setStatus("error");
          setErrorText(
            err instanceof Error ? err.message : "Could not render PDF inline."
          );
        }
      }
    }

    void renderPdf();

    return () => {
      cancelled = true;
      if (destroyTask) {
        void destroyTask();
      }
    };
  }, [url, title, zoomScale]);

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-surface-container">
      <div className="px-3 py-2 border-b border-outline-variant bg-surface-container-lowest flex items-center justify-between gap-2 text-label-sm text-on-surface-variant">
        <span>
          {pageCount > 0
            ? `${pageCount} ${pageCount === 1 ? "page" : "pages"}`
            : "PDF Preview"}
        </span>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() =>
              setZoomScale((z) => Math.max(0.7, Number((z - 0.15).toFixed(2))))
            }
            aria-label="Zoom out PDF"
            className="p-1 rounded-md border border-outline-variant hover:text-primary"
          >
            <ZoomOut className="w-3.5 h-3.5" aria-hidden="true" />
          </button>
          <span className="min-w-[3rem] text-center tabular-nums">
            {Math.round(zoomScale * 100)}%
          </span>
          <button
            type="button"
            onClick={() =>
              setZoomScale((z) => Math.min(2.0, Number((z + 0.15).toFixed(2))))
            }
            aria-label="Zoom in PDF"
            className="p-1 rounded-md border border-outline-variant hover:text-primary"
          >
            <ZoomIn className="w-3.5 h-3.5" aria-hidden="true" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-auto p-3 space-y-3 relative">
        {status === "loading" && (
          <div className="flex items-center justify-center gap-2 py-12 text-body-sm text-on-surface-variant">
            <RefreshCw className="w-4 h-4 animate-spin text-primary" aria-hidden="true" />
            <span>Rendering PDF pages...</span>
          </div>
        )}

        {status === "error" && (
          <div className="flex flex-col items-center justify-center gap-3 py-12 px-4 text-center">
            <p className="text-body-sm text-on-surface-variant">
              {errorText || "Inline PDF preview is unavailable on this browser."}
            </p>
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-primary-container text-on-primary text-label-md hover:bg-primary"
            >
              <span>Open PDF in New Tab</span>
              <ExternalLink className="w-4 h-4" aria-hidden="true" />
            </a>
          </div>
        )}

        <div
          ref={containerRef}
          className={status === "error" ? "hidden" : "space-y-3"}
        />
      </div>
    </div>
  );
}
