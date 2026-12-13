import React from "react";
import ReactDOM from "react-dom/client";
import Portal from "./Portal";
import "./style.css";

ReactDOM.createRoot(document.getElementById("root")!).render(<React.StrictMode><Portal /></React.StrictMode>);

// Installable PWA: register the shell-only service worker in production builds.
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js").catch(() => undefined); });
}
