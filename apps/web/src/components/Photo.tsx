import { useEffect, useState } from "react";
import clsx from "clsx";
import { ExternalLink, X } from "lucide-react";

export interface PhotoInfo {
  image: string;
  thumb?: string | null;
  image_page: string;
  title: string;
  description?: string | null;
  wikipedia?: string | null;
}

/** A small photo that opens large, with its credit. */
export function PhotoThumb({
  photo,
  className,
}: {
  photo: PhotoInfo;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const [broken, setBroken] = useState(false);
  if (broken) return null;
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={clsx(
          "shrink-0 overflow-hidden rounded-xl bg-paper-2 ring-1 ring-line transition-transform hover:scale-[1.03] focus-visible:scale-[1.03]",
          className,
        )}
        aria-label={`Photo of ${photo.title}`}
      >
        <img
          src={photo.thumb ?? photo.image}
          alt=""
          loading="lazy"
          decoding="async"
          onError={() => setBroken(true)}
          className="size-full object-cover"
        />
      </button>
      {open && <PhotoDialog photo={photo} onClose={() => setOpen(false)} />}
    </>
  );
}

export function PhotoDialog({
  photo,
  onClose,
}: {
  photo: PhotoInfo;
  onClose: () => void;
}) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={photo.title}
      onClick={onClose}
    >
      <figure
        className="relative flex max-h-full w-full max-w-3xl flex-col overflow-hidden rounded-2xl bg-card shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="absolute right-3 top-3 z-10 rounded-full bg-ink/60 p-1.5 text-white hover:bg-ink/80"
        >
          <X className="size-5" />
        </button>
        <img
          src={photo.image}
          alt={photo.title}
          className="max-h-[70dvh] w-full bg-paper-2 object-contain"
        />
        <figcaption className="p-4">
          <p className="display text-xl font-medium">{photo.title}</p>
          {photo.description && (
            <p className="mt-0.5 text-sm text-ink-2 first-letter:uppercase">
              {photo.description}
            </p>
          )}
          <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-3">
            <a
              href={photo.image_page}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 underline underline-offset-2 hover:text-ink"
            >
              Photo and licence on Wikimedia Commons{" "}
              <ExternalLink className="size-3" />
            </a>
            {photo.wikipedia && (
              <a
                href={photo.wikipedia}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 underline underline-offset-2 hover:text-ink"
              >
                Wikipedia <ExternalLink className="size-3" />
              </a>
            )}
          </p>
        </figcaption>
      </figure>
    </div>
  );
}
