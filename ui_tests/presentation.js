// Installed only on Playwright's recorded page. No external assets or CSP overrides.
(() => {
  if (window !== top || location.pathname !== "/ui/") return;
  document.addEventListener("DOMContentLoaded", () => {
    const marker = document.createElement("canvas");
    marker.width = marker.height = 96;
    marker.setAttribute("aria-hidden", "true");
    Object.assign(marker.style, {
      pointerEvents: "none", position: "fixed", zIndex: "2147483647",
      width: "96px", height: "96px", left: "0", top: "0"
    });
    // A modal dialog lives in the browser's top layer, above any body overlay.
    const modal = document.querySelector("#approval");
    const mount = () => (modal.open ? modal : document.body).append(marker);
    mount();
    new MutationObserver(mount).observe(modal, {attributes: true, attributeFilter: ["open"]});

    const ctx = marker.getContext("2d");
    const arrow = new Path2D("M0 0 L1 28 L8 21 L14 33 L20 30 L14 18 L25 18 Z");
    let pulse = 0;
    function paint(now) {
      const t = Math.min(1, (now - pulse) / 510);
      ctx.clearRect(0, 0, 96, 96);
      ctx.save();
      ctx.translate(48, 48);
      if (pulse && t < 1) {
        ctx.globalAlpha = (1 - t) * .9;
        ctx.beginPath();
        ctx.arc(0, 0, 9 + 28 * (1 - (1 - t) ** 2), 0, 2 * Math.PI);
        ctx.lineWidth = 3;
        ctx.strokeStyle = "#db962d";
        ctx.stroke();
        ctx.fillStyle = "#ffd17455";
        ctx.fill();
        ctx.globalAlpha = 1;
        requestAnimationFrame(paint);
      }
      ctx.lineJoin = "round";
      ctx.shadowColor = "#142c23aa";
      ctx.shadowBlur = 5;
      ctx.shadowOffsetY = 2;
      ctx.strokeStyle = "#fffdf4";
      ctx.lineWidth = 4;
      ctx.stroke(arrow);
      ctx.shadowBlur = ctx.shadowOffsetY = 0;
      ctx.fillStyle = "#123b32";
      ctx.fill(arrow);
      ctx.restore();
    }
    function move(x, y) {
      marker.style.transform = "translate(" + (x - 48) + "px," + (y - 48) + "px)";
    }
    move(120, 110);
    paint(0);
    addEventListener("pointermove", e => move(e.clientX, e.clientY), true);
    function indicate() {
      pulse = performance.now();
      requestAnimationFrame(paint);
    }
    addEventListener("click", indicate, true);
    addEventListener("change", e => { if (e.target.id === "mode") indicate(); }, true);

    // Measure submission to terminal UI insertion, excluding typing and reading pauses.
    let started;
    document.querySelector("#composer").addEventListener("submit", () => {
      started = performance.now();
      window.demoResponseMs = null;
    }, true);
    new MutationObserver(records => {
      if (started === undefined) return;
      for (const record of records) {
        if ([...record.addedNodes].some(n => n.matches?.(".message:not(.user)"))) {
          window.demoResponseMs = Math.round(performance.now() - started);
          started = undefined;
          break;
        }
      }
    }).observe(document.querySelector("#messages"), {childList: true});
  }, {once: true});
})();
