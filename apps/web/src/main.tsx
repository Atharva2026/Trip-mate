import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "./index.css";
import { Shell } from "./components/Shell";
import { Home } from "./pages/Home";
import { PlanPage } from "./pages/PlanPage";
import { Theater } from "./pages/Theater";
import { Squad } from "./pages/Squad";
import { SharedTheater } from "./pages/SharedTheater";
import { Live } from "./pages/Live";
import { Compare } from "./pages/Compare";
import { Trips } from "./pages/Trips";
import { Account } from "./pages/Account";
import { How } from "./pages/How";
import { NotFound, RouteError } from "./pages/NotFound";
import { ApiError } from "./lib/api";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Retry network blips and server errors once; a 4xx (not found, expired link) won't change.
      retry: (count, err) =>
        count < 1 && !(err instanceof ApiError && err.status >= 400 && err.status < 500),
      refetchOnWindowFocus: false,
    },
  },
});

const router = createBrowserRouter([
  {
    element: <Shell />,
    errorElement: <RouteError />,
    children: [
      {
        errorElement: <RouteError />,
        children: [
          { path: "/", element: <Home /> },
          { path: "/p/:id", element: <PlanPage /> },
          { path: "/p/:id/live", element: <Live /> },
          { path: "/s/:token", element: <Squad /> },
          { path: "/trips", element: <Trips /> },
          { path: "/compare", element: <Compare /> },
          { path: "/account", element: <Account /> },
          { path: "/how", element: <How /> },
          { path: "*", element: <NotFound /> },
        ],
      },
    ],
  },
  { path: "/p/:id/rehearsal", element: <Theater />, errorElement: <RouteError /> },
  { path: "/s/:token/rehearsal", element: <SharedTheater />, errorElement: <RouteError /> },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);

// After a deploy, a page opened earlier may ask for a chunk that no longer exists.
// Reload once to pick up the new build instead of showing a broken page.
window.addEventListener("vite:preloadError", (e) => {
  const key = "tripmate-chunk-reload";
  if (sessionStorage.getItem(key) === location.pathname) return;
  sessionStorage.setItem(key, location.pathname);
  e.preventDefault();
  location.reload();
});

if ("serviceWorker" in navigator && import.meta.env.PROD) {
  window.addEventListener("load", () =>
    navigator.serviceWorker.register("/sw.js").catch(() => undefined),
  );
}
