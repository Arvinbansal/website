(function () {
  const listEl = document.getElementById("job-list");
  const summaryEl = document.getElementById("jobs-summary");
  const bannerEl = document.getElementById("jobs-status");
  const countEl = document.getElementById("stat-count");
  const updatedEl = document.getElementById("stat-updated");
  const statusEl = document.getElementById("stat-status");
  const queryEl = document.getElementById("filter-q");
  const roleEl = document.getElementById("filter-role");
  const locationEl = document.getElementById("filter-location");
  const formEl = document.getElementById("job-filters");

  let jobs = [];
  let payload = null;

  function formatDate(value) {
    if (!value) return "Date not listed";
    const date = new Date(value + (value.length === 10 ? "T00:00:00Z" : ""));
    if (Number.isNaN(date.getTime())) return value;
    return date.toLocaleDateString("en-US", {
      year: "numeric",
      month: "short",
      day: "numeric",
      timeZone: "UTC",
    });
  }

  function formatStamp(value) {
    if (!value) return "Unknown";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    return date.toLocaleString("en-US", {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZoneName: "short",
    });
  }

  function setBanner(message, kind) {
    if (!message) {
      bannerEl.hidden = true;
      bannerEl.textContent = "";
      bannerEl.className = "jobs-banner";
      return;
    }
    bannerEl.hidden = false;
    bannerEl.textContent = message;
    bannerEl.className = "jobs-banner " + (kind || "");
  }

  function matches(job) {
    const q = (queryEl.value || "").trim().toLowerCase();
    const role = roleEl.value;
    const location = locationEl.value;
    if (role && job.category !== role) return false;
    if (location === "remote" && job.workplace !== "remote") return false;
    if (location === "onsite" && job.workplace === "remote") return false;
    if (!q) return true;
    const haystack = [job.title, job.company, job.location, job.category, job.source]
      .join(" ")
      .toLowerCase();
    return haystack.includes(q);
  }

  let lastFilterKey = "";

  function filterKey() {
    return [queryEl.value, roleEl.value, locationEl.value].join("\0");
  }

  function render() {
    lastFilterKey = filterKey();
    const visible = jobs.filter(matches);
    countEl.textContent = String(jobs.length);
    if (!jobs.length) {
      summaryEl.textContent = "No USA executive cybersecurity roles are available right now.";
      listEl.innerHTML =
        '<article class="card job-empty"><h3>No listings to show</h3><p>The last refresh did not return matching USA executive roles. Check back after the next daily update.</p></article>';
      return;
    }
    summaryEl.textContent =
      visible.length === jobs.length
        ? visible.length + " roles match the current view."
        : visible.length + " of " + jobs.length + " roles match the current filters.";
    if (!visible.length) {
      listEl.innerHTML =
        '<article class="card job-empty"><h3>No roles match those filters</h3><p>Clear the search or choose another role tier to see the full USA list.</p></article>';
      return;
    }
    listEl.innerHTML = visible
      .map(function (job) {
        const posted = job.postedAt ? "Posted " + formatDate(job.postedAt) : "Posted date not listed";
        return (
          '<article class="card job-card">' +
          '<p class="label">' +
          escapeHtml(job.category) +
          " · " +
          escapeHtml(job.source) + (["Greenhouse","Lever","Ashby","Employer career site"].includes(job.source) ? " · Employer board" : " · Discovery source") +
          "</p>" +
          "<h3><a href=\"" +
          escapeAttr(job.url) +
          '" target="_blank" rel="noopener noreferrer">' +
          escapeHtml(job.title) +
          "</a></h3>" +
          "<p>" +
          escapeHtml(job.company) +
          " · " +
          escapeHtml(job.location) +
          "</p>" +
          '<p class="meta">' +
          posted +
          "</p>" +
          '<a href="' +
          escapeAttr(job.url) +
          '" target="_blank" rel="noopener noreferrer">View source posting</a>' +
          "</article>"
        );
      })
      .join("");
  }

  function escapeHtml(value) {
    return String(value || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function escapeAttr(value) {
    return escapeHtml(value).replace(/'/g, "&#39;");
  }

  function safeJobUrl(value) {
    try { const url = new URL(value); return url.protocol === "https:" && !url.username && !url.password; } catch { return false; }
  }

  function applyPayload(data) {
    payload = data || {};
    jobs = Array.isArray(payload.jobs) ? payload.jobs.filter(job => job && safeJobUrl(job.url)) : [];
    updatedEl.textContent = payload.lastUpdated
      ? formatDate(String(payload.lastUpdated).slice(0, 10))
      : "—";
    const status = payload.status || (jobs.length ? "ok" : "error");
    statusEl.textContent =
      status === "ok" ? "Current" : status === "partial" ? "Partial" : status === "stale" ? "Last good" : "Unavailable";
    if (payload.preservedLastGood || status === "stale") {
      setBanner(
        "Today’s refresh could not replace the listings, so the last good set is still shown. Last checked " +
          formatStamp(payload.lastChecked) +
          ".",
        "warn"
      );
    } else if (status === "partial") {
      setBanner(
        "Some sources were unavailable on the last refresh. The list still includes every role the other sources returned. Last updated " +
          formatStamp(payload.lastUpdated) +
          ".",
        "warn"
      );
    } else if (payload.lastUpdated && Date.now() - new Date(payload.lastUpdated).getTime() > 48 * 60 * 60 * 1000) {
      setBanner("This feed has not refreshed in more than 48 hours. Verify listing availability directly with employers.", "warn");
    } else if (!jobs.length) {
      setBanner("No matching USA executive roles were stored in the latest dataset.", "error");
    } else {
      setBanner("");
    }
    render();
  }

  function showLoadError() {
    countEl.textContent = "0";
    updatedEl.textContent = "—";
    statusEl.textContent = "Unavailable";
    summaryEl.textContent = "The listings file could not be loaded.";
    setBanner(
      "The public listings dataset could not be loaded. Refresh the page, or try again after the next daily update.",
      "error"
    );
    listEl.innerHTML =
      '<article class="card job-empty"><h3>Listings unavailable</h3><p>The page could not read the stored public listings file. The rest of the site is still available from the main navigation.</p></article>';
  }

  function renderIfFiltersChanged() {
    if (filterKey() === lastFilterKey) return;
    render();
  }

  formEl.addEventListener("input", renderIfFiltersChanged);
  formEl.addEventListener("change", renderIfFiltersChanged);
  formEl.addEventListener("submit", function (event) {
    event.preventDefault();
    render();
  });

  fetch("data/executive-jobs.json", { cache: "no-store" })
    .then(function (response) {
      if (!response.ok) throw new Error("HTTP " + response.status);
      return response.json();
    })
    .then(applyPayload)
    .catch(showLoadError);
})();
