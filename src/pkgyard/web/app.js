"use strict";
(function () {
  const $ = (s) => document.querySelector(s);
  const state = { catalog: null, kind: "all", q: "" };

  // The site can live at any path (GitHub Pages project sites), so derive URLs from the page.
  const siteBase = () =>
    (state.catalog && state.catalog.base_url) || new URL(".", location.href).href.replace(/\/$/, "");

  function commandFor(pkg) {
    const base = siteBase();
    if (pkg.kind === "python") return `pip install --index-url ${base}/simple/ ${pkg.name}`;
    if (pkg.kind === "npm") {
      const v = pkg.versions.find((x) => x.version === pkg.latest) || pkg.versions[pkg.versions.length - 1];
      return `npm install ${base}/files/npm/${v.filename}`;
    }
    return `docker pull ${pkg.image}`;
  }

  function el(tag, props, ...kids) {
    const node = document.createElement(tag);
    Object.assign(node, props || {});
    for (const k of kids) node.append(k);
    return node;
  }

  function card(pkg) {
    const cmd = commandFor(pkg);
    const copy = el("button", { type: "button", title: "Copy command", textContent: "Copy" });
    copy.setAttribute("aria-label", "Copy install command for " + pkg.name);
    copy.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(cmd); copy.textContent = "Copied"; }
      catch (_) { copy.textContent = "Select"; }
      setTimeout(() => (copy.textContent = "Copy"), 1500);
    });
    const versions = el("ul", {}, ...pkg.versions.map((v) => el("li", { textContent: v.version + (v.filename ? " – " + v.filename : "") })));
    return el("li", { className: "card" },
      el("h2", {}, pkg.name, el("span", { className: "badge", textContent: pkg.kind })),
      el("div", { className: "meta", textContent: "latest " + pkg.latest }),
      el("p", { textContent: pkg.summary || "No description." }),
      el("div", { className: "cmd" }, el("code", { textContent: cmd }), copy),
      el("details", {}, el("summary", { textContent: pkg.versions.length + " version(s)" }), versions));
  }

  function render() {
    const list = $("#list");
    const q = state.q.trim().toLowerCase();
    const shown = state.catalog.packages.filter((p) =>
      (state.kind === "all" || p.kind === state.kind) &&
      (!q || (p.name + " " + (p.summary || "")).toLowerCase().includes(q)));
    list.replaceChildren(...shown.map(card));
    $("#status").textContent = shown.length
      ? shown.length + " package(s)"
      : state.catalog.packages.length ? "No packages match." : "The registry is empty. Run: pkgyard add <file>";
  }

  async function load() {
    try {
      const res = await fetch("catalog.json", { cache: "no-cache" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      state.catalog = await res.json();
    } catch (err) {
      $("#status").textContent = "Could not load catalog.json (" + err.message + ").";
      return;
    }
    render();
  }

  $("#q").addEventListener("input", (e) => { state.q = e.target.value; if (state.catalog) render(); });
  $("#kinds").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    state.kind = chip.dataset.kind;
    document.querySelectorAll(".chip").forEach((c) => c.setAttribute("aria-pressed", String(c === chip)));
    if (state.catalog) render();
  });

  const syncOnline = () => { $("#offline").hidden = navigator.onLine; };
  addEventListener("online", syncOnline); addEventListener("offline", syncOnline); syncOnline();

  let deferred = null;
  addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault(); deferred = e; $("#install").hidden = false;
  });
  $("#install").addEventListener("click", async () => {
    if (!deferred) return;
    deferred.prompt(); await deferred.userChoice; deferred = null; $("#install").hidden = true;
  });

  if ("serviceWorker" in navigator) {
    addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
  }
  load();
})();
