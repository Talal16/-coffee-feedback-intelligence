/* Rafiq Growth Intelligence page snippet (event schema v1).
 *
 * For Rafiq-owned pages only. Sends aggregate-only events: no cookies, no localStorage identifiers, no names,
 * no free text, no page content. UTM values are mapped to an allowed channel and campaign slug.
 * Publish the disclosure (docs/privacy/GROWTH_DATA_INVENTORY.md) before turning collection on server-side.
 *
 *   <script src="https://API/api/v1/growth-intelligence/client.js" data-endpoint="https://API/api/v1"
 *           data-product="finance" data-platform="website" defer></script>
 *   RafiqGrowth.track("install_clicked")
 *   RafiqGrowth.feedback(true).then(ok => ok ? showThanks() : showNotSaved())
 */
(function () {
  "use strict";
  var script = document.currentScript;
  var endpoint = (script && script.dataset.endpoint) || "/api/v1";
  var product = (script && script.dataset.product) || "feedback-intelligence";
  var platform = (script && script.dataset.platform) || "website";
  var language = (document.documentElement.lang || "ar").slice(0, 2) === "en" ? "en" : "ar";
  var CHANNELS = {instagram: "instagram", ig: "instagram", tiktok: "tiktok", facebook: "facebook", fb: "facebook",
    linkedin: "linkedin", github: "github", whatsapp: "whatsapp", wa: "whatsapp", partner: "partner",
    google: "search", bing: "search"};
  var params = new URLSearchParams(location.search);
  var source = (params.get("utm_source") || "").toLowerCase();
  var channel = source ? (CHANNELS[source] || "other") : "direct";
  var campaign = (params.get("utm_campaign") || "").toLowerCase().replace(/[^a-z0-9-]+/g, "-")
    .replace(/^-+|-+$/g, "").slice(0, 40) || "none";
  if (!/^[a-z0-9][a-z0-9-]{0,39}$/.test(campaign)) campaign = "none";

  function uuid() {
    if (crypto.randomUUID) return crypto.randomUUID();
    var b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
    var h = Array.prototype.map.call(b, function (x) { return (x + 256).toString(16).slice(1); }).join("");
    return h.slice(0, 8) + "-" + h.slice(8, 12) + "-" + h.slice(12, 16) + "-" + h.slice(16, 20) + "-" + h.slice(20);
  }

  /* Resolves true only when the server confirms the event was recorded. */
  function track(name, extra) {
    var event = Object.assign({event_name: name, occurred_at: new Date().toISOString(), event_id: uuid(),
      source_platform: platform, distribution_channel: channel, campaign_id: campaign, product_id: product,
      language: language}, extra || {});
    return fetch(endpoint + "/growth-intelligence/events", {method: "POST", credentials: "omit",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify({events: [event]}), keepalive: true})
      .then(function (r) { return r.ok ? r.json() : {recorded: 0}; })
      .then(function (d) { return d.recorded === 1; })
      .catch(function () { return false; });
  }

  /* One-tap usefulness feedback: true = مفيد, false = محتاج تحسين. */
  function feedback(useful, extra) {
    return track(useful ? "result_feedback_positive" : "result_feedback_negative", extra);
  }

  window.RafiqGrowth = {track: track, feedback: feedback};
  if (!(script && script.dataset.autoLanding === "false")) track("landing_opened");
})();
