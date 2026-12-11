import { Link, isRouteErrorResponse, useRouteError } from "react-router-dom";
import { Compass, RotateCcw } from "lucide-react";

function Message({
  title,
  body,
  retry,
}: {
  title: string;
  body: string;
  retry?: boolean;
}) {
  return (
    <main className="mx-auto flex min-h-[60dvh] w-full max-w-xl flex-col items-center justify-center px-6 py-16 text-center">
      <span className="grid size-14 place-items-center rounded-full bg-route-wash text-route">
        <Compass className="size-7" />
      </span>
      <h1 className="h-card mt-4">{title}</h1>
      <p className="mt-1 max-w-sm text-ink-2">{body}</p>
      <div className="mt-5 flex flex-wrap justify-center gap-2">
        {retry && (
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="btn btn-ghost"
          >
            <RotateCcw className="size-4" /> Reload the page
          </button>
        )}
        <Link to="/" className="btn btn-primary">
          Go to the home page
        </Link>
        <Link to="/trips" className="btn btn-ghost">
          My trips
        </Link>
      </div>
    </main>
  );
}

/** A page whose trip or link could not be loaded (bad id, expired share link, server down). */
export function LoadFailed({ error, what = "trip" }: { error: unknown; what?: string }) {
  const msg = error instanceof Error && error.message ? error.message : "";
  const missing = /no plan|doesn't exist|not found|expired|no rehearsal/i.test(msg);
  return (
    <Message
      title={missing ? `We couldn't find that ${what}` : `We couldn't open this ${what}`}
      body={
        missing
          ? `${msg.replace(/\.$/, "")}. Check the link, or start a new rehearsal.`
          : `${msg ? `${msg.replace(/\.$/, "")}. ` : ""}Check your connection and reload the page.`
      }
      retry={!missing}
    />
  );
}

/** Quiet full-width loading state for pages that fetch before they can draw. */
export function PageLoading({ label = "Loading the trip" }: { label?: string }) {
  return (
    <main
      className="mx-auto flex min-h-[50dvh] w-full max-w-xl items-center justify-center px-6 text-ink-3"
      role="status"
      aria-live="polite"
    >
      <span className="mr-2 size-4 animate-spin rounded-full border-2 border-route/30 border-t-route motion-reduce:animate-none" />
      {label}
    </main>
  );
}

/** Any URL that matches no route. */
export function NotFound() {
  return (
    <Message
      title="This page isn't on the map"
      body="The link may be mistyped, or the trip it pointed to was removed."
    />
  );
}

/** Shown instead of a blank screen when a page throws while rendering. */
export function RouteError() {
  const err = useRouteError();
  if (isRouteErrorResponse(err) && err.status === 404) return <NotFound />;
  console.error(err);
  return (
    <div className="flex min-h-dvh flex-col">
      <Message
        title="Something went wrong on this page"
        body="Reloading usually fixes it. Your trips are saved, so nothing is lost."
        retry
      />
    </div>
  );
}
