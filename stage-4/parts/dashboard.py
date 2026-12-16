"""GET /dashboard — W7 (builder-a), stage-2 §Dashboard.

A page for the operations team. Served by the service itself; no token is needed to
open the page and nothing is loaded from any other host: the HTML/CSS/JS are inline.

The page exposes (raw, before any fleet is loaded — none of the summary-* or
exposure-* elements is present or visible):
  dashboard-token      text input for the ops token
  dashboard-open       button — reads the fleet with the token and shows it
  dashboard-refresh    button — re-reads keeping the token and the ecosystem filter
  dashboard-error      hidden; visible with a message when the token is not the ops token
  exposures-ecosystem  select with 5 options: the empty string + the four ecosystems
  exposures            container; its children are the exposure rows

After the fleet is loaded (open/refresh/ecosystem change), summary-day,
summary-open-exposures, summary-overdue, summary-exploited-open and summary-risk
appear (the five GET /summary fields, plain decimal integers), followed by one
exposure-<deployment_id>/<advisory_id> row per exposure, each with -package
("<ecosystem> <package>"), -version, -due (fix_by, plain decimal) and -state
(exploited | overdue | open).
"""
from app import route

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Exposure — dashboard</title>
<style>
  :root { color-scheme: light; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: Georgia, "Times New Roman", serif; background: #f7f5f0; color: #2b2b2b; }
  main { max-width: 960px; margin: 0 auto; padding: 28px 20px 80px; }
  h1 { font-size: 1.6rem; font-weight: 600; letter-spacing: .02em; border-bottom: 3px solid #2b2b2b; padding-bottom: 10px; }
  .controls { display: flex; gap: 10px; align-items: center; margin: 18px 0; flex-wrap: wrap; }
  label.token { display: flex; gap: 8px; align-items: center; font-size: .95rem; }
  input[type=text] { font: inherit; padding: 7px 9px; border: 1px solid #b9b3a6; border-radius: 6px; min-width: 220px; }
  button { font: inherit; padding: 8px 16px; border-radius: 6px; border: 1px solid #2b2b2b; background: #2b2b2b; color: #fdfcf8; cursor: pointer; }
  button:hover { background: #3d3d3d; }
  select { font: inherit; padding: 7px 9px; border: 1px solid #b9b3a6; border-radius: 6px; background: #fdfcf8; }
  [data-testid="dashboard-error"] { background: #fdecea; border: 1px solid #d9534f; color: #7a1f1f; padding: 10px 12px; border-radius: 6px; margin: 12px 0; }
  [data-testid="dashboard-error"][hidden] { display: none; }
  .summary-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 12px; margin: 16px 0; }
  .summary-card { background: #fff; border: 1px solid #e2ddd2; border-radius: 10px; padding: 12px 14px; }
  .summary-card .label { font-size: .78rem; text-transform: uppercase; letter-spacing: .08em; color: #6b6558; }
  .summary-card .value { font-size: 1.7rem; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }
  .exposures { display: grid; gap: 8px; }
  .exp-row { display: grid; grid-template-columns: 2fr 1.4fr 1.4fr .9fr .7fr; gap: 10px; align-items: center; background: #fff; border: 1px solid #e2ddd2; border-radius: 8px; padding: 10px 12px; }
  .exp-state.exploited { color: #b00020; font-weight: 700; }
  .exp-state.overdue { color: #a86400; font-weight: 700; }
  .exp-state.open { color: #2f6b2f; font-weight: 700; }
  .exp-id { color: #6b6558; font-size: .8rem; }
  .empty, .hidden { display: none !important; }
  .empty-note { color: #6b6558; font-style: italic; padding: 16px 4px; }
</style>
</head>
<body>
<main>
  <h1>Exposure dashboard</h1>
  <div class="controls">
    <label class="token">Ops token
      <input type="text" data-testid="dashboard-token" autocomplete="off" value="">
    </label>
    <button data-testid="dashboard-open">Open</button>
    <button data-testid="dashboard-refresh">Refresh</button>
    <label class="token">Ecosystem
      <select data-testid="exposures-ecosystem">
        <option value="">Every ecosystem</option>
        <option value="plain">plain</option>
        <option value="wren">wren</option>
        <option value="heron">heron</option>
        <option value="crane">crane</option>
      </select>
    </label>
  </div>
  <div data-testid="dashboard-error" hidden></div>
  <div id="summary-block" class="hidden"></div>
  <div data-testid="exposures" class="exposures"></div>
  <div id="empty-note" class="empty-note hidden">No open exposures.</div>
</main>
<script>
(function () {
  "use strict";

  var tokenInput = document.querySelector('[data-testid="dashboard-token"]');
  var openBtn = document.querySelector('[data-testid="dashboard-open"]');
  var refreshBtn = document.querySelector('[data-testid="dashboard-refresh"]');
  var ecosystemSelect = document.querySelector('[data-testid="exposures-ecosystem"]');
  var errorBox = document.querySelector('[data-testid="dashboard-error"]');
  var summaryBlock = document.getElementById("summary-block");
  var exposuresBox = document.querySelector('[data-testid="exposures"]');
  var emptyNote = document.getElementById("empty-note");

  function esc(text) {
    var el = document.createElement("span");
    el.textContent = text == null ? "" : String(text);
    return el.innerHTML;
  }

  function hideFleet() {
    summaryBlock.classList.add("hidden");
    summaryBlock.innerHTML = "";
    exposuresBox.innerHTML = "";
    emptyNote.classList.add("hidden");
  }

  function showError(message) {
    hideFleet();
    errorBox.textContent = message;
    errorBox.hidden = false;
  }

  function hideError() {
    errorBox.hidden = true;
    errorBox.textContent = "";
  }

  function tok() {
    return (tokenInput.value || "").trim();
  }

  function chosenEcosystem() {
    return ecosystemSelect.value || "";
  }

  function headerFor(token) {
    var h = { "Accept": "application/json" };
    if (token) h["Authorization"] = "Bearer " + token;
    return h;
  }

  function getJson(path, token) {
    return fetch(path, { headers: headerFor(token), cache: "no-store" }).then(function (resp) {
      return resp.text().then(function (raw) {
        var parsed = null;
        try { parsed = raw ? JSON.parse(raw) : null; } catch (e) { parsed = null; }
        return { status: resp.status, body: parsed, raw: raw };
      });
    });
  }

  function apiMessage(body, fallback) {
    if (body && typeof body === "object" && body.error && typeof body.error.message === "string") {
      return body.error.message;
    }
    return fallback;
  }

  function stateLabel(exposure) {
    if (exposure.exploited) return "exploited";
    if (exposure.overdue) return "overdue";
    return "open";
  }

  function renderSummary(summary) {
    summaryBlock.innerHTML = "";
    var cards = [
      ["day", "summary-day", summary.day],
      ["open exposures", "summary-open-exposures", summary.open_exposures],
      ["overdue", "summary-overdue", summary.overdue],
      ["exploited open", "summary-exploited-open", summary.exploited_open],
      ["risk", "summary-risk", summary.risk],
    ];
    var grid = document.createElement("div");
    grid.className = "summary-grid";
    for (var i = 0; i < cards.length; i++) {
      var card = document.createElement("div");
      card.className = "summary-card";
      var label = document.createElement("div");
      label.className = "label";
      label.textContent = cards[i][0];
      var value = document.createElement("div");
      value.className = "value";
      value.setAttribute("data-testid", cards[i][1]);
      value.textContent = String(cards[i][2]);
      card.appendChild(label);
      card.appendChild(value);
      grid.appendChild(card);
    }
    summaryBlock.appendChild(grid);
    summaryBlock.classList.remove("hidden");
  }

  function renderExposures(exposures) {
    exposuresBox.innerHTML = "";
    if (!exposures.length) {
      emptyNote.classList.remove("hidden");
      return;
    }
    emptyNote.classList.add("hidden");
    exposures.forEach(function (e) {
      var row = document.createElement("div");
      row.className = "exp-row";
      row.setAttribute("data-testid", "exposure-" + e.deployment_id + "/" + e.advisory_id);

      var pkg = document.createElement("span");
      pkg.setAttribute("data-testid", "exposure-" + e.deployment_id + "/" + e.advisory_id + "-package");
      pkg.textContent = (e.ecosystem || "plain") + " " + e.package;

      var version = document.createElement("span");
      version.setAttribute("data-testid", "exposure-" + e.deployment_id + "/" + e.advisory_id + "-version");
      version.textContent = e.version;

      var due = document.createElement("span");
      due.setAttribute("data-testid", "exposure-" + e.deployment_id + "/" + e.advisory_id + "-due");
      due.textContent = String(e.fix_by);

      var state = document.createElement("span");
      state.className = "exp-state " + stateLabel(e);
      state.setAttribute("data-testid", "exposure-" + e.deployment_id + "/" + e.advisory_id + "-state");
      state.textContent = stateLabel(e);

      row.appendChild(pkg);
      row.appendChild(version);
      row.appendChild(due);
      row.appendChild(state);
      exposuresBox.appendChild(row);
    });
  }

  function loadFleet() {
    hideError();
    var token = tok();
    if (!token) {
      showError("Enter the ops token and press Open.");
      return;
    }
    var eco = chosenEcosystem();
    var exposuresPath = "/exposures?limit=50" + (eco ? "&ecosystem=" + encodeURIComponent(eco) : "");
    Promise.all([
      getJson("/summary", token),
      getJson(exposuresPath, token),
    ]).then(function (results) {
      var summary = results[0].body;
      var exposures = results[1].body;
      var summaryFailed = results[0].status !== 200;
      var exposuresFailed = results[1].status !== 200;
      if (summaryFailed || exposuresFailed) {
        var failed = summaryFailed ? results[0] : results[1];
        var code = failed.body && failed.body.error && failed.body.error.code ? failed.body.error.code : "";
        var message = apiMessage(failed.body, "fleet request failed (HTTP " + failed.status + ")");
        showError("Cannot read the fleet: " + (code ? code + " — " : "") + message);
        return;
      }
      renderSummary(summary);
      renderExposures((exposures && exposures.exposures) || []);
    }).catch(function (err) {
      showError("Cannot read the fleet: " + (err && err.message ? err.message : "network error"));
    });
  }

  openBtn.addEventListener("click", loadFleet);
  refreshBtn.addEventListener("click", loadFleet);
  ecosystemSelect.addEventListener("change", function () {
    if (!tokenInput.value.trim()) {
      hideFleet();
      hideError();
      return;
    }
    loadFleet();
  });
})();
</script>
</body>
</html>
"""


@route("GET", "/dashboard")
def dashboard_get(self, query=None):
    body = PAGE.encode("utf-8")
    self.send_response(200)
    self.send_header("Content-Type", "text/html; charset=utf-8")
    self.send_header("Content-Length", str(len(body)))
    self.end_headers()
    self.wfile.write(body)
