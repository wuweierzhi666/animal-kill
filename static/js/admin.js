/* 动物杀 · 管理后台逻辑 */

const $ = (id) => document.getElementById(id);

const CHARACTER_SKILL_LABELS = {
  bear_paw: "熊掌",
  greedy: "贪吃",
  bloodthirst: "嗜血",
  wear_hat: "戴帽",
  last_word: "亡语",
  spread: "扩散",
  hypnosis: "催眠",
  drag_class: "拖堂",
  firey_chili: "火爆辣椒",
  gold_sword: "金剑不倒",
};
const CARD_EFFECT_LABELS = {
  counter_bite: "反咬",
  peach: "桃子",
  draw_sword: "拔剑",
  purify: "净化",
};

let editingCharId = null;
let editingCardId = null;

/* ---------------- 请求封装 ---------------- */
async function api(method, url, body) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body !== undefined) opts.body = JSON.stringify(body);
  const res = await fetch(url, opts);
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch (_) {}
    throw new Error(detail);
  }
  return res.json();
}

function toast(text, isError) {
  const t = document.createElement("div");
  t.className = "toast" + (isError ? " error" : "");
  t.textContent = text;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 3000);
}

/* ---------------- 角色 CRUD ---------------- */
async function loadCharacters() {
  const chars = await api("GET", "/api/characters");
  const tbody = document.querySelector("#charTable tbody");
  tbody.innerHTML = "";
  chars.forEach((c) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><b>${esc(c.id)}</b></td>
      <td>${esc(c.name)}</td>
      <td>${c.max_hp}</td>
      <td>${c.base_attack}</td>
      <td>${esc(c.skill_name)}<br><small>${esc(c.skill_id)}</small></td>
      <td class="desc">${esc(c.skill_description)}</td>
      <td>
        <button class="btn btn-sm" data-edit-char="${esc(c.id)}">编辑</button>
        <button class="btn btn-sm btn-danger" data-del-char="${esc(c.id)}">删除</button>
      </td>`;
    tbody.appendChild(tr);
  });
  // 编辑按钮
  tbody.querySelectorAll("[data-edit-char]").forEach((btn) => {
    btn.addEventListener("click", () => fillCharForm(chars.find((c) => c.id === btn.dataset.editChar)));
  });
  tbody.querySelectorAll("[data-del-char]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm(`确认删除角色「${btn.dataset.delChar}」？`)) return;
      try {
        await api("DELETE", `/api/characters/${encodeURIComponent(btn.dataset.delChar)}`);
        toast("已删除");
        loadCharacters();
      } catch (e) { toast(e.message, true); }
    });
  });
}

function fillCharForm(c) {
  editingCharId = c.id;
  const f = $("charForm");
  f.id.value = c.id;
  f.name.value = c.name;
  f.max_hp.value = c.max_hp;
  f.base_attack.value = c.base_attack;
  f.skill_id.value = c.skill_id;
  f.skill_name.value = c.skill_name;
  f.skill_description.value = c.skill_description;
  f.querySelector('button[type="submit"]').textContent = "保存修改";
}

$("charForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  const payload = {
    id: f.id.value.trim(),
    name: f.name.value.trim(),
    max_hp: parseInt(f.max_hp.value, 10),
    base_attack: parseInt(f.base_attack.value, 10),
    skill_id: f.skill_id.value,
    skill_name: f.skill_name.value.trim(),
    skill_description: f.skill_description.value.trim(),
  };
  try {
    if (editingCharId) {
      await api("PUT", `/api/characters/${encodeURIComponent(editingCharId)}`, payload);
      toast("已保存修改");
    } else {
      await api("POST", "/api/characters", payload);
      toast("已新增角色");
    }
    editingCharId = null;
    f.reset();
    f.querySelector('button[type="submit"]').textContent = "新增角色";
    loadCharacters();
  } catch (err) {
    toast("保存失败：" + err.message, true);
  }
});

$("charFormReset").addEventListener("click", () => {
  editingCharId = null;
  $("charForm").reset();
  $("charForm").querySelector('button[type="submit"]').textContent = "新增角色";
});

/* ---------------- 技能手牌 CRUD ---------------- */
async function loadCards() {
  const cards = await api("GET", "/api/skill-cards");
  const tbody = document.querySelector("#cardTable tbody");
  tbody.innerHTML = "";
  cards.forEach((c) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><b>${esc(c.id)}</b></td>
      <td>${esc(c.name)}</td>
      <td>${esc(c.effect_id)}</td>
      <td class="desc">${esc(c.description)}</td>
      <td>
        <button class="btn btn-sm" data-edit-card="${esc(c.id)}">编辑</button>
        <button class="btn btn-sm btn-danger" data-del-card="${esc(c.id)}">删除</button>
      </td>`;
    tbody.appendChild(tr);
  });
  tbody.querySelectorAll("[data-edit-card]").forEach((btn) => {
    btn.addEventListener("click", () => fillCardForm(cards.find((c) => c.id === btn.dataset.editCard)));
  });
  tbody.querySelectorAll("[data-del-card]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm(`确认删除手牌「${btn.dataset.delCard}」？`)) return;
      try {
        await api("DELETE", `/api/skill-cards/${encodeURIComponent(btn.dataset.delCard)}`);
        toast("已删除");
        loadCards();
      } catch (e) { toast(e.message, true); }
    });
  });
}

function fillCardForm(c) {
  editingCardId = c.id;
  const f = $("cardForm");
  f.id.value = c.id;
  f.name.value = c.name;
  f.effect_id.value = c.effect_id;
  f.description.value = c.description;
  f.querySelector('button[type="submit"]').textContent = "保存修改";
}

$("cardForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  const payload = {
    id: f.id.value.trim(),
    name: f.name.value.trim(),
    effect_id: f.effect_id.value,
    description: f.description.value.trim(),
  };
  try {
    if (editingCardId) {
      await api("PUT", `/api/skill-cards/${encodeURIComponent(editingCardId)}`, payload);
      toast("已保存修改");
    } else {
      await api("POST", "/api/skill-cards", payload);
      toast("已新增手牌");
    }
    editingCardId = null;
    f.reset();
    f.querySelector('button[type="submit"]').textContent = "新增手牌";
    loadCards();
  } catch (err) {
    toast("保存失败：" + err.message, true);
  }
});

$("cardFormReset").addEventListener("click", () => {
  editingCardId = null;
  $("cardForm").reset();
  $("cardForm").querySelector('button[type="submit"]').textContent = "新增手牌";
});

/* ---------------- 工具 ---------------- */
function esc(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function fillSelect(sel, labels) {
  sel.innerHTML = Object.entries(labels)
    .map(([v, l]) => `<option value="${v}">${v}（${l}）</option>`)
    .join("");
}

/* ---------------- 初始化 ---------------- */
document.addEventListener("DOMContentLoaded", () => {
  fillSelect($("charSkillSelect"), CHARACTER_SKILL_LABELS);
  fillSelect($("cardEffectSelect"), CARD_EFFECT_LABELS);
  loadCharacters().catch((e) => toast("加载角色失败：" + e.message, true));
  loadCards().catch((e) => toast("加载手牌失败：" + e.message, true));
});
