import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App.tsx";
import { RouteProvider } from "./context/RouteProvider.tsx";
import { API } from "./utils/api.ts";

void API.ping().catch(() => {
  // Backend warm-up is best-effort and must not block the application.
});

createRoot(document.getElementById("root")!).render(
  <RouteProvider>
    <App />
  </RouteProvider>
);