import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";

import "./style.css";

const Live = lazy(() => import("./Live"));
const Results = lazy(() => import("./Results"));
const Page = location.pathname.startsWith("/results") ? Results : Live;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Suspense>
      <Page />
    </Suspense>
  </StrictMode>,
);
