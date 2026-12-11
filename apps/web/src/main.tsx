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

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

const router = createBrowserRouter([
  {
    element: <Shell />,
    children: [
      { path: "/", element: <Home /> },
      { path: "/p/:id", element: <PlanPage /> },
      { path: "/p/:id/live", element: <Live /> },
      { path: "/s/:token", element: <Squad /> },
      { path: "/trips", element: <Trips /> },
      { path: "/compare", element: <Compare /> },
      { path: "/account", element: <Account /> },
      { path: "/how", element: <How /> },
    ],
  },
  { path: "/p/:id/rehearsal", element: <Theater /> },
  { path: "/s/:token/rehearsal", element: <SharedTheater /> },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);

if ("serviceWorker" in navigator && import.meta.env.PROD) {
  window.addEventListener("load", () =>
    navigator.serviceWorker.register("/sw.js").catch(() => undefined),
  );
}
