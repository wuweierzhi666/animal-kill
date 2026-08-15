/* 战斗特效引擎：纯 CSS 动画 + DOM 动态元素，无外部资源。
 *
 * 事件类型由 game.js 解析战斗日志后触发：
 *   flash() 全屏闪光、shakeBoard() 画面抖动、slash() 攻击斜线、
 *   burst() 粒子爆发、pulse() 面板脉冲、shieldRing() 护盾光环。
 */

const FX = (() => {
  function flash(rgba) {
    const el = document.getElementById("fxLayer");
    if (!el) return;
    el.style.background = rgba;
    el.classList.remove("active");
    void el.offsetWidth; // 重启动画
    el.classList.add("active");
  }

  function shakeBoard() {
    const board = document.querySelector(".board");
    if (!board) return;
    board.classList.remove("fx-board-shake");
    void board.offsetWidth;
    board.classList.add("fx-board-shake");
    board.addEventListener("animationend", () => board.classList.remove("fx-board-shake"), { once: true });
  }

  function burst(panelIdx, emojis, count) {
    const panel = document.getElementById("panel" + panelIdx);
    if (!panel) return;
    for (let i = 0; i < count; i++) {
      const s = document.createElement("span");
      s.className = "fx-particle";
      s.textContent = emojis[Math.floor(Math.random() * emojis.length)];
      s.style.left = (25 + Math.random() * 50) + "%";
      s.style.top = (25 + Math.random() * 40) + "%";
      s.style.setProperty("--dx", (Math.random() * 180 - 90) + "px");
      s.style.setProperty("--dy", (-(50 + Math.random() * 110)) + "px");
      s.style.animationDelay = (Math.random() * 0.15) + "s";
      panel.appendChild(s);
      s.addEventListener("animationend", () => s.remove());
    }
  }

  function pulse(panelIdx, cls) {
    const panel = document.getElementById("panel" + panelIdx);
    if (!panel) return;
    panel.classList.remove(cls);
    void panel.offsetWidth;
    panel.classList.add(cls);
    panel.addEventListener("animationend", () => panel.classList.remove(cls), { once: true });
  }

  function slash(attackerIdx, targetIdx) {
    if (attackerIdx < 0 || targetIdx < 0) return;
    const a = document.getElementById("panel" + attackerIdx);
    const t = document.getElementById("panel" + targetIdx);
    const layer = document.getElementById("fxLayer");
    if (!a || !t || !layer) return;
    const ar = a.getBoundingClientRect();
    const tr = t.getBoundingClientRect();
    const sx = ar.left + ar.width / 2;
    const sy = ar.top + ar.height / 2;
    const ex = tr.left + tr.width / 2;
    const ey = tr.top + tr.height / 2;
    const dx = ex - sx, dy = ey - sy;
    const len = Math.hypot(dx, dy);
    const ang = Math.atan2(dy, dx) * 180 / Math.PI;

    const line = document.createElement("div");
    line.className = "fx-slash";
    line.style.left = sx + "px";
    line.style.top = sy + "px";
    line.style.setProperty("--ang", ang + "deg");
    line.style.setProperty("--len", len + "px");
    layer.appendChild(line);
    line.addEventListener("animationend", () => line.remove());
  }

  function shieldRing(panelIdx, on) {
    const panel = document.getElementById("panel" + panelIdx);
    if (!panel) return;
    panel.classList.toggle("has-shield", on);
  }

  return { flash, shakeBoard, burst, pulse, slash, shieldRing };
})();
