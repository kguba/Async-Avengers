// "Start demo" plays the pitch on its own: each step outlines and zooms in on one part of the page,
// types and clicks what a presenter would, and waits for the real Apify and Claude calls. A timed,
// scripted tour is beyond HTMX, hence this one script. Its place survives the move to the
// scorecard page through sessionStorage.
(() => {
  const KEY = "vorab-demo";
  const ACCENT = "#b4532a";
  const STEPS = [
    { page: "/check", label: "Lena's six answers", run: () => show("#answers", 4500) },
    { page: "/check", label: "Claude starts reading the official rules", run: startResearch },
    { page: "/check", label: "Live search of the official database", run: liveSearch },
    { page: "/check", label: "Women TechEU: ask first", run: () => show("#card-women-techeu", 5000) },
    { page: "/check", label: "Start?Zuschuss!: €10,000 now, €36,000 with salaries", run: () => show("#card-start-zuschuss", 5000) },
    { page: "/check", label: "KfW: fix first, apply before signing", run: () => show("#card-kfw-startgeld", 5000) },
    { page: "/check", label: "KfW: both fixes done, it turns to Apply", run: kfwFixes },
    { page: "/check", label: "Twist: traded as a GbR since 2024", run: gbrTwist },
    { page: "/check", label: "What Claude read during the demo", run: researchResult },
    { page: "/scorecard", label: "Proof: our agent against a plain chatbot", run: scorecard },
  ];
  let paused = false;
  let stopped = false;
  let pill;

  const sleep = async (ms) => {
    for (let t = 0; t < ms; ) {
      await new Promise((r) => setTimeout(r, 100));
      if (stopped) throw new Error("stopped");
      if (!paused) t += 100;
    }
  };
  const visible = (selector) =>
    [...document.querySelectorAll(selector)].find((e) => e.offsetParent !== null) || document.querySelector(selector);
  const until = async (test, ms) => {
    for (let t = 0; t < ms && !test(); t += 250) await sleep(250);
    return test();
  };

  // Zooms the page body toward an element and slides it to the middle of the screen.
  function zoomIn(el) {
    const r = el.getBoundingClientRect();
    const scale = Math.min(1.4, (innerWidth * 0.9) / r.width, (innerHeight * 0.75) / r.height);
    if (scale < 1.05) return;
    const cx = r.left + r.width / 2;
    const cy = r.top + r.height / 2;
    const body = document.body;
    document.documentElement.style.overflowX = "hidden";
    body.style.transition = "transform 700ms ease";
    body.style.transformOrigin = `${cx + scrollX}px ${cy + scrollY}px`;
    body.style.transform = `translate(${innerWidth / 2 - cx}px, ${innerHeight / 2 - cy}px) scale(${scale})`;
  }
  async function zoomOut() {
    document.body.style.transform = "";
    await new Promise((r) => setTimeout(r, 750));
    document.documentElement.style.overflowX = "";
  }

  async function show(target, ms, zoom = true) {
    const el = typeof target === "string" ? visible(target) : target;
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "center" });
    el.style.outline = `3px solid ${ACCENT}`;
    el.style.outlineOffset = "4px";
    try {
      await sleep(700);
      if (zoom) zoomIn(el);
      await sleep(Math.max(ms - 1400, 800));
    } finally {
      await zoomOut();
      el.style.outline = "";
    }
  }

  async function type(input, text) {
    input.focus();
    input.value = "";
    for (const ch of text) {
      input.value += ch;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      await sleep(140);
    }
  }

  async function startResearch() {
    const card = document.getElementById("agent-research")?.closest("article");
    if (!card) return;
    card.scrollIntoView({ behavior: "smooth", block: "center" });
    card.style.outline = `3px solid ${ACCENT}`;
    await sleep(800);
    await type(document.getElementById("agent-top"), "1");
    await sleep(300);
    card.querySelector('button[hx-post="/agents/research"]').click();
    await sleep(2500);
    card.style.outline = "";
  }

  async function liveSearch() {
    const card = document.getElementById("agent-find")?.closest("article");
    if (!card) return;
    card.scrollIntoView({ behavior: "smooth", block: "center" });
    card.style.outline = `3px solid ${ACCENT}`;
    await sleep(800);
    await type(document.getElementById("agent-words"), "Gründung");
    await sleep(300);
    card.querySelector('button[hx-post="/agents/find"]').click();
    setStatus("Searching 2,500 official programmes, then Claude ranks them by fit…");
    const found = await until(() => document.querySelector("#agent-find p.font-medium"), 60000);
    setStatus("");
    card.style.outline = "";
    if (!found) return;
    await show("#agent-find p.font-medium", 2500);
    await show("#agent-find ol > li", 4000);
  }

  async function kfwFixes() {
    await show("#card-kfw-startgeld", 2000, false);
    document.querySelector('#next-steps input[value="kfw-bank"]')?.click();
    await until(() => document.getElementById("progress-kfw-startgeld")?.style.width === "50%", 8000);
    await show("#card-kfw-startgeld", 2500, false);
    document.querySelector('#next-steps input[value="kfw-liable"]')?.click();
    await until(() => document.getElementById("card-kfw-startgeld")?.dataset.verdict === "apply", 8000);
    await sleep(600);
    await show("#card-kfw-startgeld", 5000);
  }

  async function gbrTwist() {
    scrollTo({ top: 0, behavior: "smooth" });
    await sleep(900);
    document.querySelector('input[name="traded_as_gbr"]')?.click();
    await until(() => document.getElementById("card-start-zuschuss")?.dataset.verdict === "skip", 8000);
    await show('a[href="#card-start-zuschuss"]', 5000);
  }

  async function researchResult() {
    setStatus("Waiting for Claude…");
    const done = "#agent-research ol > li, #agent-research .alert";
    await until(() => document.querySelector(done), 10000);
    setStatus("");
    await show(document.querySelector(done) || document.getElementById("agent-research"), 7000);
  }

  async function scorecard() {
    await sleep(1500);
    await show("[data-scorecard-headline]", 4500);
    await show("table", 3500);
  }

  // The step counter: a small card at the bottom, outside the zoomed body.
  function drawPill(i) {
    if (!pill) {
      pill = document.createElement("div");
      pill.className = "card";
      pill.setAttribute("role", "status");
      Object.assign(pill.style, {
        position: "fixed", left: "50%", bottom: "1rem", transform: "translateX(-50%)", zIndex: 60,
        width: "min(34rem, 92vw)", padding: "0.75rem 1rem", gap: "0.5rem",
      });
      pill.innerHTML = `
        <div class="flex items-center justify-between gap-3 text-sm">
          <span><strong data-demo-count></strong> <span class="text-muted-foreground" data-demo-label></span></span>
          <span class="flex shrink-0 gap-1">
            <button type="button" class="btn" data-variant="outline" data-size="sm" data-demo-pause>Pause</button>
            <button type="button" class="btn" data-variant="ghost" data-size="sm" data-demo-stop>Stop</button>
          </span>
        </div>
        <div class="progress h-2"><span data-demo-bar style="background:${ACCENT}"></span></div>
        <p class="text-xs text-muted-foreground" data-demo-status hidden></p>`;
      document.documentElement.append(pill);
      pill.querySelector("[data-demo-pause]").onclick = (e) => {
        paused = !paused;
        e.target.textContent = paused ? "Resume" : "Pause";
      };
      pill.querySelector("[data-demo-stop]").onclick = stop;
    }
    pill.querySelector("[data-demo-count]").textContent = `Demo · Step ${i + 1} of ${STEPS.length}`;
    pill.querySelector("[data-demo-label]").textContent = STEPS[i].label;
    pill.querySelector("[data-demo-bar]").style.width = `${((i + 1) / STEPS.length) * 100}%`;
  }
  function setStatus(text) {
    const status = pill?.querySelector("[data-demo-status]");
    if (!status) return;
    status.textContent = text;
    status.hidden = !text;
  }

  function stop() {
    stopped = true;
    sessionStorage.removeItem(KEY);
    pill?.remove();
    document.body.style.transform = "";
    document.documentElement.style.overflowX = "";
  }

  async function play(from) {
    for (let i = from; i < STEPS.length; i++) {
      if (STEPS[i].page !== location.pathname) {
        sessionStorage.setItem(KEY, String(i));
        location.href = STEPS[i].page;
        return;
      }
      sessionStorage.setItem(KEY, String(i));
      drawPill(i);
      try {
        await STEPS[i].run();
      } catch (error) {
        if (stopped) return;
        console.warn("Demo step skipped:", STEPS[i].label, error);
      }
    }
    pill.querySelector("[data-demo-count]").textContent = "Demo finished";
    pill.querySelector("[data-demo-label]").textContent = "";
    pill.querySelector("[data-demo-pause]").parentElement.remove();
    sessionStorage.removeItem(KEY);
    setTimeout(() => pill?.remove(), 4000);
  }

  window.addEventListener("load", () => {
    const params = new URLSearchParams(location.search);
    if (params.get("demo") === "1") {
      params.delete("demo");
      history.replaceState(null, "", `${location.pathname}?${params}`);
      setTimeout(() => play(0), 800);
      return;
    }
    const saved = sessionStorage.getItem(KEY);
    if (saved !== null && STEPS[Number(saved)]?.page === location.pathname) setTimeout(() => play(Number(saved)), 800);
  });
})();
