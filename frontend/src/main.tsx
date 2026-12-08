import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./index.css";

// Apply persisted theme before first paint to prevent light/dark flash.
try {
  const raw = localStorage.getItem("citevault-settings");
  const parsed = raw ? (JSON.parse(raw) as { theme?: string }) : null;
  const prefersDark =
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-color-scheme: dark)").matches;
  const resolved = parsed?.theme ?? (prefersDark ? "dark" : "light");
  document.documentElement.classList.toggle("dark", resolved === "dark");
} catch {
  // ignore storage access errors
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
