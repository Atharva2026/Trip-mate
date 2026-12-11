import { useEffect, useState } from "react";
import { Download, Loader2, Share2, X } from "lucide-react";
import type { Rehearsal } from "../lib/types";
import { drawPostcard } from "../lib/postcard";
import { downloadBlob, slugify } from "../lib/ics";

export function PostcardDialog({
  r,
  title,
  onClose,
}: {
  r: Rehearsal;
  title: string;
  onClose: () => void;
}) {
  const [blob, setBlob] = useState<Blob | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    let made: string | null = null;
    drawPostcard(r, title)
      .then(
        (c) => new Promise<Blob | null>((res) => c.toBlob(res, "image/png")),
      )
      .then((b) => {
        if (!live || !b) return;
        made = URL.createObjectURL(b);
        setBlob(b);
        setUrl(made);
      })
      .catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [r, title]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);
  const name = `${slugify(title)}-rehearsal.png`;
  const file = blob ? new File([blob], name, { type: "image/png" }) : null;
  const canShare = Boolean(file && navigator.canShare?.({ files: [file] }));
  return (
    <div
      className="fixed inset-0 z-40 flex items-center justify-center bg-ink/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="postcard-title"
      onClick={onClose}
    >
      <div
        className="flex max-h-[94dvh] w-full max-w-md flex-col rounded-2xl bg-card p-5 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 id="postcard-title" className="display text-xl font-medium">
            Postcard
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-full p-1 hover:bg-paper-2"
          >
            <X className="size-5" />
          </button>
        </div>
        <p className="mt-1 text-sm text-ink-2">
          For the group chat: the score, the worst day on its own sky, and what
          breaks. No budgets on it.
        </p>
        <div className="mt-4 flex min-h-0 flex-1 items-center justify-center overflow-hidden rounded-xl bg-paper-2">
          {url ? (
            <img
              src={url}
              alt={`Postcard for ${title}: Reality Score ${r.score}`}
              className="max-h-[60dvh] w-auto rounded-lg shadow-md"
            />
          ) : error ? (
            <p className="p-8 text-sm text-red">{error}</p>
          ) : (
            <Loader2
              aria-label="Drawing"
              className="my-24 size-6 animate-spin text-ink-3"
            />
          )}
        </div>
        <div className="mt-4 flex gap-2">
          {canShare && (
            <button
              type="button"
              onClick={() =>
                navigator
                  .share({ files: [file!], title })
                  .catch(() => undefined)
              }
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-full bg-ink py-2.5 text-sm font-medium text-white hover:bg-ink-2"
            >
              <Share2 className="size-4" /> Share
            </button>
          )}
          <button
            type="button"
            disabled={!blob}
            onClick={() => blob && downloadBlob(blob, name)}
            className={
              canShare
                ? "inline-flex flex-1 items-center justify-center gap-2 rounded-lg py-2.5 text-sm font-medium text-ink-2 ring-1 ring-line hover:bg-paper-2"
                : "inline-flex flex-1 items-center justify-center gap-2 rounded-full bg-ink py-2.5 text-sm font-medium text-white hover:bg-ink-2 disabled:opacity-50"
            }
          >
            <Download className="size-4" /> Save image
          </button>
        </div>
      </div>
    </div>
  );
}
