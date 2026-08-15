/* 动物杀 · 对局统计页逻辑 */

const $ = (id) => document.getElementById(id);

/* 角色视觉映射（与 game.js 保持一致，未知 id 回退） */
const CHAR_VIS = {
  stinky_bear:    { emoji: "🐻", color: "#e8a33d", bg: "linear-gradient(135deg,#6b4a1f,#a3752f)" },
  big_pig:        { emoji: "🐷", color: "#ff8fab", bg: "linear-gradient(135deg,#6d2b45,#a33a5c)" },
  old_dog:        { emoji: "🐕", color: "#f4b942", bg: "linear-gradient(135deg,#5a4318,#8a6626)" },
  weige:          { emoji: "🧢", color: "#4dabf7", bg: "linear-gradient(135deg,#1d3f66,#2f639c)" },
  emperor_shrimp: { emoji: "🦐", color: "#ff6b6b", bg: "linear-gradient(135deg,#66222a,#99333f)" },
  king_xiang:     { emoji: "💨", color: "#69db7c", bg: "linear-gradient(135deg,#245a36,#3a8a53)" },
  chen_daosheng:  { emoji: "🥷", color: "#a78bfa", bg: "linear-gradient(135deg,#3b2a63,#5a3f9e)" },
  zhao_shijun:    { emoji: "👨‍🏫", color: "#4cc9f0", bg: "linear-gradient(135deg,#174c63,#2a7d9e)" },
};

let charNames = {};   // id -> name（来自 /api/characters）

async function api(path, opts) {
  const res = await fetch(path, opts);
  if (!res.ok) throw new Error(res.statusText);
  return res.json();
}

function meta(id) {
  const vis = CHAR_VIS[id] || { emoji: "🎭", color: "#9aa4bd", bg: "linear-gradient(135deg,#2a3350,#1a2036)" };
  return { name: charNames[id] || id || "未出战", ...vis };
}

function fmtTime(ts) {
  const d = new Date(ts * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function renderTotals(s) {
  $("totalMatches").textContent = s.total_matches;
  $("totalTies").textContent = s.ties;
  $("totalPicks").textContent = s.total_picks;
}

function renderCharStats(s) {
  const box = $("charStats");
  box.innerHTML = "";
  if (!s.characters || !s.characters.length) {
    box.innerHTML = `<p class="empty-tip">暂无对局数据，先去打一局吧！</p>`;
    return;
  }
  s.characters.forEach((c) => {
    const m = meta(c.id);
    const row = document.createElement("div");
    row.className = "char-row";
    row.style.setProperty("--char-color", m.color);
    row.style.setProperty("--char-bg", m.bg);
    row.innerHTML = `
      <div class="char-row-top">
        <div class="char-avatar">${m.emoji}</div>
        <div class="char-name">${escapeHtml(m.name)}</div>
        <div class="char-nums">
          出场 <b>${c.picked}</b> 次 · 胜 <b>${c.wins}</b> 场
        </div>
      </div>
      <div class="bar-wrap">
        <div class="bar-item">
          <span><em>使用率</em><em>${c.usage_rate}%</em></span>
          <div class="bar"><i style="width:${Math.min(100, c.usage_rate)}%"></i></div>
        </div>
        <div class="bar-item">
          <span><em>胜率</em><em>${c.win_rate}%</em></span>
          <div class="bar win"><i style="width:${Math.min(100, c.win_rate)}%"></i></div>
        </div>
      </div>`;
    box.appendChild(row);
  });
}

function renderRecent(s) {
  const box = $("recentList");
  box.innerHTML = "";
  if (!s.recent || !s.recent.length) {
    box.innerHTML = `<p class="empty-tip">还没有已完成的对局。</p>`;
    return;
  }
  s.recent.forEach((r) => {
    const m0 = meta(r.p0);
    const m1 = meta(r.p1);
    const item = document.createElement("div");
    item.className = "recent-item";
    let tag = "";
    if (r.winner === null) {
      tag = `<span class="tag tie">平局</span>`;
    } else {
      const wn = meta(r.winner === 0 ? r.p0 : r.p1).name;
      tag = `<span class="tag win">${escapeHtml(wn)} 胜</span>`;
    }
    item.innerHTML = `
      <span>${m0.emoji} ${escapeHtml(m0.name)}</span>
      <span class="vs">vs</span>
      <span>${m1.emoji} ${escapeHtml(m1.name)}</span>
      ${tag}
      <span class="t">${fmtTime(r.t)}</span>`;
    box.appendChild(item);
  });
}

async function load() {
  try {
    const [chars, stats] = await Promise.all([api("/api/characters"), api("/api/stats")]);
    charNames = {};
    chars.forEach((c) => { charNames[c.id] = c.name; });
    renderTotals(stats);
    renderCharStats(stats);
    renderRecent(stats);
  } catch (e) {
    $("charStats").innerHTML = `<p class="empty-tip">加载统计失败：${escapeHtml(e.message)}</p>`;
  }
}

function escapeHtml(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

document.addEventListener("DOMContentLoaded", () => {
  load();
  $("btnRefresh").addEventListener("click", load);
  $("btnReset").addEventListener("click", async () => {
    if (!confirm("确定清空全部对局统计数据吗？此操作不可恢复。")) return;
    try {
      await api("/api/stats", { method: "DELETE" });
      load();
    } catch (e) {
      alert("清空失败：" + e.message);
    }
  });
});
