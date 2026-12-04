// Modules page: refresh live status from the runtime without a reload.
// Cosmetic only — the server-rendered HTML is always correct on its own, and a
// failed fetch leaves the last rendered state in place.
(function () {
  "use strict";

  var cards = document.querySelectorAll("[data-module]");
  if (!cards.length) {
    return;
  }

  var POLL_INTERVAL_MS = 5000;

  function setText(selector, id, value) {
    var element = document.querySelector(selector + '="' + id + '"');
    if (!element) {
      return;
    }
    element.textContent = value;
  }

  function setStatus(id, value) {
    var element = document.querySelector('[data-status="' + id + '"]');
    if (!element) {
      return;
    }
    element.textContent = value;
    element.className = "status status--" + value;
  }

  function shortTimestamp(value) {
    if (!value || typeof value !== "string") {
      return "—";
    }
    return value.slice(0, 19).replace("T", " ");
  }

  function applyModule(module) {
    setStatus(module.id, module.status_text);
    setText("[data-checked", module.id, shortTimestamp(module.last_checked));
    setText(
      "[data-response",
      module.id,
      module.response_time_ms === null || module.response_time_ms === undefined
        ? "—"
        : module.response_time_ms + " ms"
    );
    setText("[data-intent", module.id, module.intent);

    var error = document.querySelector('[data-error="' + module.id + '"]');
    if (module.last_error) {
      if (error) {
        error.textContent = module.last_error;
      }
    } else if (error) {
      error.textContent = "";
      error.hidden = true;
    }
  }

  // The summary chips come from the same payload: leaving them at their
  // first-render value while cards say "connected" is the page contradicting
  // itself, which reads as a status bug.
  function applyCounts(counts) {
    if (!counts) {
      return;
    }
    setText("[data-count", "total", counts.total + " modules");
    setText("[data-count", "enabled", counts.enabled + " enabled");
    setText("[data-count", "connected", counts.connected + " connected");
    setText("[data-count", "error", counts.error + " error");
  }

  function refresh() {
    fetch("/api/modules", { headers: { Accept: "application/json" } })
      .then(function (response) {
        return response.ok ? response.json() : null;
      })
      .then(function (payload) {
        if (!payload || !payload.modules) {
          return;
        }
        payload.modules.forEach(applyModule);
        applyCounts(payload.counts);
      })
      .catch(function () {
        // Runtime unavailable: keep showing the last rendered state.
      });
  }

  window.setInterval(refresh, POLL_INTERVAL_MS);
})();

// CEO Chat: pre-run cost estimate (Rung 1 E7). Cosmetic and fail-open: the
// server-rendered line stays if the fetch fails, and nothing is sent to a
// provider — /api/chat/estimate is a pure calculation.
(function () {
  "use strict";

  var line = document.getElementById("estimate-line");
  var input = document.querySelector('textarea[name="brief"]');
  if (!line || !input) {
    return;
  }

  var endpoint = line.getAttribute("data-endpoint") || "/api/chat/estimate";
  var timer = null;

  function render(data) {
    if (!data || !data.formatted) {
      return;
    }
    line.textContent =
      "ประมาณการ: " + data.formatted +
      " · เป็นการประมาณ (in ≈ ตัวอักษร/4, out ~800) ยังไม่เรียก provider";
  }

  function ask() {
    fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({ brief: input.value })
    })
      .then(function (response) {
        return response.ok ? response.json() : null;
      })
      .then(render)
      .catch(function () {
        /* fail-open: keep the last rendered estimate */
      });
  }

  input.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(ask, 350);
  });
})();

// Tools page: client-side filter over the server-rendered catalog. No fetch,
// no inline script — CSP is script-src 'self'.
(function () {
  "use strict";

  var search = document.getElementById("tools-search");
  if (!search) {
    return;
  }

  var modules = Array.prototype.slice.call(
    document.querySelectorAll("[data-tool-module]")
  );
  var note = document.getElementById("tools-filter-note");

  function apply() {
    var query = (search.value || "").trim().toLowerCase();
    var visible = 0;

    modules.forEach(function (module) {
      var cards = Array.prototype.slice.call(
        module.querySelectorAll("[data-tool-name]")
      );
      var shown = 0;
      cards.forEach(function (card) {
        var name = (card.getAttribute("data-tool-name") || "").toLowerCase();
        var desc = (card.getAttribute("data-tool-desc") || "").toLowerCase();
        var match = !query || name.indexOf(query) !== -1 || desc.indexOf(query) !== -1;
        card.hidden = !match;
        if (match) {
          shown += 1;
        }
      });
      module.hidden = Boolean(query) && shown === 0;
      visible += shown;
    });

    if (note) {
      note.hidden = !query;
      if (query) {
        note.textContent = "แสดง " + visible + ' tool ที่ตรงกับ "' + search.value.trim() + '"';
      }
    }
  }

  search.addEventListener("input", apply);
})();

// Settings: copy a provider preset's base URL into the input (F07).
// The presets themselves are rendered server-side; this only copies the
// data-base-url attribute so no endpoint list is duplicated here.
(function () {
  "use strict";

  var select = document.getElementById("preset-select");
  var input = document.getElementById("base_url_input");
  if (!select || !input) {
    return;
  }

  function valueOf(option) {
    return option ? option.getAttribute("data-base-url") || "" : "";
  }

  function apply() {
    var option = select.options[select.selectedIndex];
    var value = valueOf(option);
    if (select.value === "custom") {
      input.value = "";
      input.focus();
    } else if (value) {
      input.value = value;
    }
  }

  select.addEventListener("change", apply);

  // Reflect a stored base URL back into the select so the page opens in sync.
  var current = (input.value || "").trim();
  for (var i = 0; i < select.options.length; i += 1) {
    if (valueOf(select.options[i]) && valueOf(select.options[i]) === current) {
      select.selectedIndex = i;
      return;
    }
  }
  if (!select.value && current) {
    select.value = "custom";
  }
})();
