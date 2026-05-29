// shared/director.js — window.Director. Reads window.TIMELINE. Implements CONTRACT B & C.
(function () {
  const TL = () => window.TIMELINE || [];
  const CH = "creative-roulette";
  const LS_KEY = "cr-clock";
  const id = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random())); // per-tab origin

  let durationSec = 90, simTime = 0, playing = false, speed = 1, lastFrame = null;
  let isLeader = false;
  const listeners = [];
  let bc = null;
  try { bc = new BroadcastChannel(CH); } catch (e) { bc = null; }

  function currentDay() {
    const days = TL().filter(e => e.action === "sim_advanced" && e.ts <= simTime);
    return days.length ? days[days.length - 1].result.day : 0;
  }
  function visibleEvents() { return TL().filter(e => e.ts <= simTime + 1e-6); }
  function state() { return { simTime, events: visibleEvents(), playing, speed, day: currentDay() }; }
  function emit() { const s = state(); listeners.forEach(fn => fn(s)); renderBar(); }

  function broadcast() {
    const msg = { type: "clock", simTime, playing, speed, day: currentDay(), originId: id };
    if (bc) bc.postMessage(msg);
    try { localStorage.setItem(LS_KEY, JSON.stringify(msg)); } catch (e) {}
  }
  function applyRemote(msg) {
    if (!msg || msg.originId === id) return;
    isLeader = false; simTime = msg.simTime; playing = msg.playing; speed = msg.speed; emit();
  }
  if (bc) bc.onmessage = (ev) => applyRemote(ev.data);
  window.addEventListener("storage", (ev) => { if (ev.key === LS_KEY && ev.newValue) applyRemote(JSON.parse(ev.newValue)); });

  function frame(now) {
    if (lastFrame == null) lastFrame = now;
    const dt = (now - lastFrame) / 1000; lastFrame = now;
    if (playing && isLeader) {
      simTime = Math.min(durationSec, simTime + dt * speed);
      if (simTime >= durationSec) { playing = false; }
      broadcast(); emit();
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  function becomeLeader() { isLeader = true; }

  const Director = {
    init(opts = {}) {
      durationSec = opts.durationSec || (window.SIM && window.SIM.durationSec) || 90;
      injectBar();
      // late-join catch-up:
      try { const m = JSON.parse(localStorage.getItem(LS_KEY) || "null"); if (m) { simTime = m.simTime; speed = m.speed; } } catch (e) {}
      emit();
      return Director;
    },
    onTick(fn) { listeners.push(fn); fn(state()); return Director; },
    play()  { becomeLeader(); playing = true;  lastFrame = null; broadcast(); emit(); },
    pause() { becomeLeader(); playing = false; broadcast(); emit(); },
    togglePlay() { playing ? Director.pause() : Director.play(); },
    setSpeed(x) { becomeLeader(); speed = x; broadcast(); emit(); },
    step(dir) {
      becomeLeader();
      const ts = TL().map(e => e.ts);
      let target = simTime;
      if (dir > 0) { const nxt = ts.find(t => t > simTime + 1e-6); target = nxt == null ? durationSec : nxt; }
      else { const prev = [...ts].reverse().find(t => t < simTime - 1e-6); target = prev == null ? 0 : prev; }
      simTime = target; playing = false; broadcast(); emit();
    },
    seek(t) { becomeLeader(); simTime = Math.max(0, Math.min(durationSec, t)); broadcast(); emit(); },
    reset() { becomeLeader(); simTime = 0; playing = false; broadcast(); emit(); },
    getState: state,
  };

  // ── control bar ──
  let barEl = null;
  function injectBar() {
    if (barEl) return;
    barEl = document.createElement("div");
    barEl.className = "cr-bar";
    barEl.innerHTML = `
      <button data-act="toggle">▶︎ / ⏸</button>
      <button data-act="back">⏮ step</button>
      <button data-act="fwd">step ⏭</button>
      <span class="cr-day">Day <span data-day>0</span></span>
      <input class="cr-scrub" type="range" min="0" max="${durationSec}" step="0.1" value="0" />
      <span class="cr-time"><span data-now>0.0</span>s / ${durationSec}s</span>
      <span class="cr-spacer"></span>
      ${[0.5,1,2,4].map(x=>`<button class="cr-speed" data-speed="${x}">${x}×</button>`).join("")}
      <button data-act="reset">⟲</button>`;
    document.body.appendChild(barEl);
    barEl.addEventListener("click", (e) => {
      const a = e.target.closest("[data-act]"); const sp = e.target.closest("[data-speed]");
      if (a) ({ toggle:()=>Director.togglePlay(), back:()=>Director.step(-1), fwd:()=>Director.step(1), reset:()=>Director.reset() }[a.dataset.act]());
      if (sp) Director.setSpeed(parseFloat(sp.dataset.speed));
    });
    barEl.querySelector(".cr-scrub").addEventListener("input", (e) => Director.seek(parseFloat(e.target.value)));
    // keyboard: space=play/pause, ←/→ = step
    window.addEventListener("keydown", (e) => {
      if (e.target.tagName === "INPUT") return;
      if (e.code === "Space") { e.preventDefault(); Director.togglePlay(); }
      if (e.code === "ArrowRight") Director.step(1);
      if (e.code === "ArrowLeft") Director.step(-1);
    });
  }
  function renderBar() {
    if (!barEl) return;
    barEl.querySelector("[data-now]").textContent = simTime.toFixed(1);
    barEl.querySelector("[data-day]").textContent = currentDay();
    const scrub = barEl.querySelector(".cr-scrub"); if (document.activeElement !== scrub) scrub.value = simTime;
    barEl.querySelectorAll(".cr-speed").forEach(b => b.dataset.active = (parseFloat(b.dataset.speed) === speed) ? "1" : "0");
  }

  window.Director = Director;
})();
