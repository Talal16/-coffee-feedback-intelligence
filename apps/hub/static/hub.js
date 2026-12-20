// The page never sends anything. The form only opens WhatsApp with text the visitor can read, change or discard.
"use strict";

const form = document.getElementById("request-form");
if (form) {
  const result = form.elements.namedItem("result");
  document.querySelectorAll("[data-result]").forEach((link) => {
    link.addEventListener("click", () => { result.value = link.dataset.result; });
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const lines = [form.dataset.intro];
    for (const label of form.querySelectorAll("label")) {
      const field = document.getElementById(label.htmlFor);
      const value = field === result ? result.selectedOptions[0].text : field.value.trim();
      if (value) lines.push(`${label.textContent}: ${value}`);
    }
    window.open(`${form.dataset.whatsapp}?text=${encodeURIComponent(lines.join("\n"))}`, "_blank", "noopener");
  });
}

document.querySelectorAll("[data-copy]").forEach((button) => {
  button.addEventListener("click", async () => {
    const source = document.getElementById(button.dataset.copy);
    try {
      await navigator.clipboard.writeText(source.textContent);
      button.textContent = button.dataset.done;
    } catch {
      window.getSelection().selectAllChildren(source); // Copying is blocked here, so select the text instead.
    }
  });
});

// Install-route choices are counted only when the optional, disclosed Rafiq counter is on (window.RafiqGrowth).
document.querySelectorAll("[data-platform]").forEach((item) => {
  item.addEventListener("toggle", () => {
    if (item.open && window.RafiqGrowth) window.RafiqGrowth.track("product_viewed");
  });
});
document.querySelectorAll("[data-track]").forEach((link) => {
  link.addEventListener("click", () => { if (window.RafiqGrowth) window.RafiqGrowth.track(link.dataset.track); });
});
