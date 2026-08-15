/* 动物杀 · 对战前端逻辑 */

const $ = (id) => document.getElementById(id);

let ws = null;
let selfIndex = null;
let roomCode = null;
let countdownTimer = null;
let countdownDeadline = null;
let myChoice = null;
let deathDuel = false;
let roundNo = 0;
let inGame = false;

const RPS_NAMES = { rock: "石头", scissors: "剪刀", paper: "布" };
const PASSIVE_SKILLS = new Set(["last_word", "wear_hat", "firey_chili", "gold_sword"]);

/* 嘲讽预设台词（与后端 game/constants.py 白名单保持一致，需两端同步修改） */
const TAUNTS = ["菜就多练", "投了吧，别浪费我的时间", "你要醒醒哦"];

/* 角色 / 技能 / 手牌视觉映射（前端内置，后端未知 id 自动回退） */
const CHAR_META = {
  stinky_bear:    { emoji: "🐻", color: "#e8a33d", glow: "rgba(232,163,61,.42)",  bg: "linear-gradient(135deg,#6b4a1f,#a3752f)" },
  big_pig:        { emoji: "🐷", color: "#ff8fab", glow: "rgba(255,143,171,.42)", bg: "linear-gradient(135deg,#6d2b45,#a33a5c)" },
  old_dog:        { emoji: "🐕", color: "#f4b942", glow: "rgba(244,185,66,.4)",   bg: "linear-gradient(135deg,#5a4318,#8a6626)" },
  weige:          { emoji: "🧢", color: "#4dabf7", glow: "rgba(77,171,247,.4)",   bg: "linear-gradient(135deg,#1d3f66,#2f639c)" },
  emperor_shrimp: { emoji: "🦐", color: "#ff6b6b", glow: "rgba(255,107,107,.42)", bg: "linear-gradient(135deg,#66222a,#99333f)" },
  king_xiang:     { emoji: "💨", color: "#69db7c", glow: "rgba(105,219,124,.4)",  bg: "linear-gradient(135deg,#245a36,#3a8a53)" },
  chen_daosheng:  { emoji: "🥷", color: "#a78bfa", glow: "rgba(167,139,250,.42)", bg: "linear-gradient(135deg,#3b2a63,#5a3f9e)" },
  zhao_shijun:    { emoji: "👨‍🏫", color: "#4cc9f0", glow: "rgba(76,201,240,.4)",   bg: "linear-gradient(135deg,#174c63,#2a7d9e)" },
  da_jiao:        { emoji: "🌶️", color: "#ff5252", glow: "rgba(255,82,82,.42)",   bg: "linear-gradient(135deg,#5a1515,#8f2020)" },
  big_sword:      { emoji: "🗡️", color: "#ffe066", glow: "rgba(255,224,102,.42)", bg: "linear-gradient(135deg,#5a4a12,#8f7a20)" },
};
const SKILL_EMOJI = { bear_paw: "🐾", greedy: "🍽️", bloodthirst: "🩸", wear_hat: "🎩", last_word: "💀", spread: "💨", hypnosis: "💤", drag_class: "🔔", firey_chili: "🌶️", gold_sword: "🗡️" };
const CARD_EMOJI = { 反咬: "🦷", 桃子: "🍑", 拔剑: "⚔️", 净化: "🧼" };

/* 状态胶囊说明（点击查看） */
const STATUS_INFO = {
  hat: { icon: "🎩", name: "帽子", desc: "每层抵挡 5 点伤害；受到任意一次攻击后层数清空。" },
  dirty: { icon: "🤢", name: "脏东西", desc: "每层使攻击力 -1（最低 1）。净化可清除并回补攻击力。" },
  sleep: { icon: "😴", name: "嗜睡", desc: "每层使攻击力减半（向下取整，最低 1）。净化可清除并回补攻击力。" },
  mania: { icon: "😡", name: "狂躁", desc: "一次性效果：攻击力 +5、当前血量 -70%。净化可清除并撤销攻击 +5。" },
  revived: { icon: "♻️", name: "已复活过", desc: "帝皇虾本局已触发过亡语复活。" },
};

function charMeta(id) {
  return CHAR_META[id] || { emoji: "🎭", color: "#9aa4bd", glow: "rgba(154,164,189,.35)", bg: "linear-gradient(135deg,#2a3350,#1a2036)" };
}

/* 战斗日志关键字 → 音效（按优先级，每批日志只取第一个命中的音） */
const LOG_SFX = [
  [/成功复活/, "revive"],
  [/阵亡|复活判定失败/, "death"],
  [/使用桃子/, "heal"],
  [/使用净化/, "purify"],
  [/使用拔剑/, "card"],
  [/护盾抵挡/, "block"],
  [/使用贪吃/, "shield"],
  [/普通攻击|的熊掌|触发反咬|火爆辣椒/, "hit"],
  [/释放/, "skill"],
  [/使用「/, "card"],
];

function sfxFromLog(entries) {
  for (const line of entries) {
    for (const [re, name] of LOG_SFX) {
      if (re.test(line)) return name;
    }
  }
  return null;
}

/* ---------- 战斗特效事件识别 ---------- */
function playerIndexByName(name) {
  const st = window.__state;
  if (!st || !st.players) return -1;
  return st.players.findIndex((p) => p.name === name);
}

/* 死亡决斗中的帝皇虾玩家（血量归零的那位） */
function shrimpIndex() {
  const st = window.__state;
  if (!st || !st.players) return -1;
  return st.players.findIndex((p) => p.hp <= 0);
}

function parseBattleEvent(entries) {
  for (const line of entries) {
    let m;
    // 阵亡
    m = line.match(/(.+?) 亡语复活失败，阵亡/);
    if (m) return { kind: "death", target: playerIndexByName(m[1].trim()) };
    // 复活
    m = line.match(/(.+?) 亡语触发成功复活/);
    if (m) return { kind: "revive", target: playerIndexByName(m[1].trim()) };
    // 攻击命中（普通攻击 / 熊掌 / 反咬 / 火爆辣椒 / 扩散）
    m = line.match(/(.+?)的(普通攻击|熊掌|反咬|火爆辣椒) 对 (.+?) 造成/);
    if (m) return {
      kind: "attack",
      attacker: playerIndexByName(m[1].trim()),
      target: playerIndexByName(m[3].trim()),
    };
    m = line.match(/(.+?)的扩散 使 (.+?) 直接损失/);
    if (m) return {
      kind: "attack",
      attacker: playerIndexByName(m[1].trim()),
      target: playerIndexByName(m[2].trim()),
    };
    // 治疗
    m = line.match(/(.+?) 使用桃子，恢复/);
    if (m) return { kind: "heal", target: playerIndexByName(m[1].trim()) };
    // 加盾
    m = line.match(/(.+?) 使用贪吃，获得/);
    if (m) return { kind: "shield", target: playerIndexByName(m[1].trim()) };
    // 护盾格挡
    if (/护盾抵挡/.test(line)) return { kind: "block", target: -1 };
    // 通用技能释放
    m = line.match(/(.+?) 释放/);
    if (m) return { kind: "skill", target: playerIndexByName(m[1].trim()) };
  }
  return null;
}

function handleBattleVisual(entries) {
  const ev = parseBattleEvent(entries);
  if (!ev) return;
  switch (ev.kind) {
    case "attack":
      FX.flash("rgba(255,70,70,.22)");
      FX.slash(ev.attacker, ev.target);
      if (ev.target >= 0) FX.pulse(ev.target, "fx-hit");
      break;
    case "heal":
      FX.flash("rgba(80,220,120,.18)");
      if (ev.target >= 0) FX.burst(ev.target, ["✨", "💚", "🍀"], 6);
      break;
    case "shield":
      if (ev.target >= 0) {
        FX.burst(ev.target, ["🛡", "💙"], 5);
        FX.pulse(ev.target, "fx-shield");
      }
      break;
    case "skill":
      FX.flash("rgba(140,90,255,.16)");
      if (ev.target >= 0) FX.burst(ev.target, ["✨", "⚡", "🔥"], 6);
      break;
    case "block":
      FX.flash("rgba(96,165,250,.16)");
      break;
    case "death":
      FX.flash("rgba(0,0,0,.45)");
      FX.shakeBoard();
      if (ev.target >= 0) FX.burst(ev.target, ["💀", "🕯", "🌑"], 8);
      break;
    case "revive":
      FX.flash("rgba(255,215,0,.3)");
      FX.shakeBoard();
      if (ev.target >= 0) FX.burst(ev.target, ["🌟", "✨", "⚡", "💛"], 10);
      break;
  }
}

/* ---------------- 连接 ---------------- */
function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);

  ws.onopen = () => {
    $("roomStatus").textContent = "已连接，创建或加入房间";
  };
  ws.onclose = () => {
    if (inGame) {
      toast("连接已断开", true);
      setTimeout(() => location.reload(), 1200);
    } else {
      $("roomStatus").textContent = "连接断开，请刷新重试";
    }
  };
  ws.onerror = () => toast("连接出错", true);
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    handleMessage(msg);
  };
}

function send(obj) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

/* ---------------- 消息分发 ---------------- */
function handleMessage(msg) {
  switch (msg.type) {
    case "room_created":
      roomCode = msg.code;
      enterLobby("created");
      break;
    case "join_ok":
      roomCode = msg.code;
      enterLobby("joined");
      break;
    case "join_fail":
    case "error":
      toast(msg.msg, true);
      break;
    case "player_joined":
      $("roomStatus").textContent = "对手已加入，请点击【准备】";
      $("btnReady").disabled = false;
      break;
    case "player_ready":
      $("roomStatus").textContent = "对方已准备…";
      break;
    case "both_ready":
      $("roomStatus").textContent = "对局开始！";
      break;
    case "game_start":
      enterBattle(msg.self_index, msg.state);
      break;
    case "pick_phase":
      showPickPanel(msg.pick_pool, msg.deadline);
      break;
    case "death_rps":
      hidePickPanel();
      startDeathRps(msg.deadline);
      break;
    case "rps_phase":
      hidePickPanel();
      startRpsPhase(msg.deadline);
      break;
    case "rps_result":
      showRpsResult(msg);
      playRpsSfx(msg);
      break;
    case "action_phase":
      startActionPhase(msg.actor_index, msg.deadline);
      break;
    case "state_update":
      renderState(msg.state);
      break;
    case "log":
      appendLogs(msg.entries);
      break;
    case "game_over":
      endGame(msg);
      break;
    case "restart_request":
      if (msg.player_index === selfIndex) {
        // 自己发起的请求回显：等待对方确认
        $("headerStatus").textContent = "等待对方同意…";
      } else {
        askRestart();
      }
      break;
    case "restart_accepted":
      closeConfirm();
      toast("对方已同意，再来一局！");
      break;
    case "restart_rejected":
      closeConfirm();
      toast("对方拒绝了再来一局", true);
      setTimeout(() => {
        send({ type: "leave" });
        location.reload();
      }, 1200);
      break;
    case "player_left":
      toast("对手已离开，对局结束");
      $("headerStatus").textContent = "对手已离开";
      break;
    case "taunt":
      showTaunt(msg);
      break;
  }
}

/* ---------------- 大厅 ---------------- */
function enterLobby(kind) {
  $("roomCodeInput").value = roomCode;
  $("roomStatus").innerHTML = kind === "created"
    ? `✅ 房间已创建！把房间码 <b>${roomCode}</b> 发给朋友，让 TA 输入加入。`
    : `✅ 已加入房间！房间码 <b>${roomCode}</b>`;
  $("btnCreate").disabled = true;
  $("btnJoin").disabled = true;
  $("btnReady").style.display = "inline-block";
  $("btnReady").disabled = true;
}

function enterBattle(index, state) {
  selfIndex = index;
  inGame = true;
  $("lobby").classList.add("hidden");
  $("battle").classList.remove("hidden");
  $("gameover").classList.add("hidden");   // 再来一局时结算弹层自动关闭
  $("headerCode").textContent = roomCode || "----";
  $("headerStatus").textContent = "对局进行中";
  $("btnSurrender").disabled = false;
  $("btnTaunt").disabled = false;
  $("btnRestart").disabled = false;
  renderState(state);
}

/* ---------------- 开局选角 ---------------- */
let pickTimer = null;

function showPickPanel(pickPool, deadline) {
  const pool = pickPool && pickPool[selfIndex] ? pickPool[selfIndex] : [];
  const box = $("pickCards");
  box.innerHTML = "";
  pool.forEach((c, i) => {
    const meta = charMeta(c.id);
    const skillIcon = SKILL_EMOJI[c.skill_id] || "✨";
    const card = document.createElement("div");
    card.className = "pick-card";
    card.style.setProperty("--char-color", meta.color);
    card.style.setProperty("--char-glow", meta.glow);
    card.style.setProperty("--char-bg", meta.bg);
    card.innerHTML = `
      <div class="pc-head">
        <div class="pc-avatar">${meta.emoji}</div>
        <div class="pc-name">${escapeHtml(c.name)}</div>
      </div>
      <div class="pc-stats">
        <span>❤️ ${c.max_hp}</span><span>⚔️ ${c.base_attack}</span>
      </div>
      <div class="pc-skill">${skillIcon} ${escapeHtml(c.skill_name)}</div>
      <div class="pc-desc">${escapeHtml(c.skill_description)}</div>`;
    card.addEventListener("click", () => pickCharacter(i, card));
    box.appendChild(card);
  });
  $("pickStatus").textContent = "";
  $("pickPanel").classList.remove("hidden");
  $("btnPickSurrender").disabled = false;
  startPickCountdown(deadline);
}

function startPickCountdown(deadline) {
  stopPickCountdown();
  const el = $("pickCountdown");
  const tick = () => {
    const remain = Math.max(0, deadline - Date.now());
    if (remain <= 0) {
      el.textContent = "";
      stopPickCountdown();
      return;
    }
    el.textContent = `（剩余 ${Math.ceil(remain / 1000)}s）`;
  };
  tick();
  pickTimer = setInterval(tick, 200);
}

function stopPickCountdown() {
  if (pickTimer) {
    clearInterval(pickTimer);
    pickTimer = null;
  }
}

function pickCharacter(index, cardEl) {
  send({ type: "choose_character", choice: index });
  document.querySelectorAll(".pick-card").forEach((c) => {
    c.disabled = true;
    c.classList.toggle("selected", c === cardEl);
  });
  $("pickStatus").textContent = "已选择，等待对方挑选…";
}

function hidePickPanel() {
  $("pickPanel").classList.add("hidden");
  stopPickCountdown();
}

/* ---------------- 猜拳阶段 ---------------- */
function startRpsPhase(deadline) {
  roundNo += 1;
  deathDuel = false;
  myChoice = null;
  $("phaseText").textContent = `第 ${roundNo} 回合 · 请出拳`;
  $("phaseSub").textContent = "石头剪刀布，赢家获得行动权";
  const rb = $("headerRound");
  rb.textContent = `第 ${roundNo} 回合`;
  rb.classList.remove("hidden");
  $("rpsPanel").classList.remove("hidden");
  $("actionPanel").classList.add("hidden");
  $("rpsResult").textContent = "";
  document.querySelectorAll(".rps-btn").forEach((b) => (b.disabled = false));
  startCountdown(deadline, "rps");
}

/* 帝皇虾死亡决斗：双方出拳，帝皇虾玩家获胜才复活 */
function startDeathRps(deadline) {
  deathDuel = true;
  myChoice = null;
  $("phaseText").textContent = "⚔️ 死亡决斗！";
  $("phaseSub").textContent = "帝皇虾死亡，平局或获胜均可复活";
  $("rpsPanel").classList.remove("hidden");
  $("actionPanel").classList.add("hidden");
  $("rpsResult").textContent = "双方出拳，决定帝皇虾能否复活！";
  document.querySelectorAll(".rps-btn").forEach((b) => (b.disabled = false));
  startCountdown(deadline, "rps");
}

function submitChoice(choice) {
  if (myChoice !== null) return;
  myChoice = choice;
  send({ type: "choose_rps", choice });
  document.querySelectorAll(".rps-btn").forEach((b) => (b.disabled = true));
  $("rpsResult").textContent = `你出 ${RPS_NAMES[choice]}，等待对手…`;
}

const RPS_EMOJI = { rock: "🪨", scissors: "✂️", paper: "📄" };

function rpsChoiceText(c) {
  return c ? `${RPS_EMOJI[c]}${RPS_NAMES[c]}` : "未出拳";
}

function showRpsResult(msg) {
  if (selfIndex === null) return;
  stopCountdown();   // 双方都选定（或超时判负）→ 倒计时直接结束

  const mine = msg.choices[selfIndex];
  const theirs = msg.choices[1 - selfIndex];
  let text = `你出${rpsChoiceText(mine)}，对方出${rpsChoiceText(theirs)}。`;
  let popTitle = "";
  let popDesc = "";

  if (deathDuel) {
    // 平局或帝皇虾获胜均复活，仅落败阵亡
    const sh = shrimpIndex();
    const shrimpWon = msg.tie || msg.winner_index === sh;
    const sName = sh >= 0 ? (window.__state.players[sh].name || "帝皇虾") : "帝皇虾";
    const myOutcome = msg.tie ? "平局" : (msg.winner_index === selfIndex ? "你赢了" : "你输了");
    text += shrimpWon ? ` ${myOutcome}！${sName}复活成功！` : ` ${myOutcome}！${sName}复活失败，阵亡。`;
    popTitle = shrimpWon ? "🦐 复活成功！" : "💀 复活失败";
    popDesc = shrimpWon ? `${sName} 猜拳未败，亡语触发成功复活！` : `${sName} 猜拳落败，阵亡。`;
  } else if (msg.tie) {
    text += " 平局！回合重来。";
    popTitle = "🤝 平局";
    popDesc = "回合作废，重新猜拳";
  } else if (msg.winner_index === selfIndex) {
    text += " 你获胜，获得行动权！";
    popTitle = "🏆 你获胜！";
    popDesc = "获得行动权，请选择行动";
  } else {
    text += " 你落败，本回合无法操作。";
    const wName = window.__state && window.__state.players[msg.winner_index]
      ? window.__state.players[msg.winner_index].name : "对方";
    popTitle = "⚔️ 对方获胜";
    popDesc = `${wName} 获得行动权`;
  }

  const rEl = $("rpsResult");
  rEl.textContent = text;
  rEl.classList.remove("pop");
  void rEl.offsetWidth;
  rEl.classList.add("pop");

  showRpsModal(popTitle, popDesc);
}

/* 猜拳结果弹窗：提示谁获胜、谁可行动，3 秒后自动消失 */
function showRpsModal(title, desc) {
  const m = $("rpsModal");
  if (!m) return;
  $("rpsModalTitle").textContent = title;
  $("rpsModalDesc").textContent = desc;
  m.classList.remove("hidden");
  clearTimeout(m._t);
  m._t = setTimeout(() => m.classList.add("hidden"), 3000);
}

function playRpsSfx(msg) {
  if (msg.tie) return SFX.play("rpsTie");
  SFX.play(msg.winner_index === selfIndex ? "rpsWin" : "rpsLose");
}

/* ---------------- 行动阶段 ---------------- */
function startActionPhase(actorIndex, deadline) {
  const isMe = actorIndex === selfIndex;
  $("rpsPanel").classList.add("hidden");
  $("phaseText").textContent = isMe ? "🎯 你赢了！选择行动" : "⏳ 对方行动中…";
  $("phaseSub").textContent = isMe ? "攻击 / 技能 / 手牌，三选一" : "请稍候，对方正在操作…";
  // 我方回合显示行动面板（移动端固定底部）；对方回合整体隐藏，避免空条
  if (isMe) {
    $("actionPanel").classList.remove("hidden");
    document.querySelector(".action-btns").style.display = "flex";
    updateActionButtons(isMe);
  } else {
    $("actionPanel").classList.add("hidden");
  }
  startCountdown(deadline, "action");
}

function updateActionButtons(isMe) {
  const buttons = document.querySelectorAll(".action-btn");
  buttons.forEach((b) => (b.disabled = !isMe));
  if (!isMe) return;
  const me = getMe();
  if (!me) return;
  const skillBtn = document.querySelector('[data-action="skill"]');
  const attackBtn = document.querySelector('[data-action="attack"]');
  const cardBtn = document.querySelector('[data-action="card"]');
  const chargeBtn = document.querySelector('[data-action="charge"]');

  // 蓄力按钮：仅臭狗熊显示（主动蓄力跳过）
  if (me.skill_id === "bear_paw") {
    chargeBtn.style.display = "";
    chargeBtn.textContent = "🔋 蓄力跳过（+1）";
    chargeBtn.disabled = false;
    chargeBtn.title = "跳过本回合行动，蓄力 +1";
  } else {
    chargeBtn.style.display = "none";
  }

  // 按钮带上当前数值 / 名称，帮助新手理解选择后果
  attackBtn.textContent = `⚔️ 普通攻击（${me.attack} 伤害）`;
  attackBtn.disabled = false;
  attackBtn.title = "对敌方造成等于攻击力的伤害";

  if (me.skill_id === "drag_class") {
    // 找史君拖堂：猜拳胜利蓄力，蓄满 3 次释放，整局一次
    const required = (me.skill_params && me.skill_params.charge_required) || 3;
    skillBtn.textContent = `✨ ${me.skill_name}（蓄力 ${me.charge}/${required}）`;
    const used = !!(me.status && me.status.drag_class_used);
    if (used) {
      skillBtn.disabled = true;
      skillBtn.title = "拖堂整局只能使用一次，已释放";
    } else if (me.charge < required) {
      skillBtn.disabled = true;
      skillBtn.title = `猜拳胜利蓄力，需 ${required} 次才能释放`;
    } else {
      skillBtn.disabled = false;
      skillBtn.title = "使对方狂躁：攻击力+5、血量-70%，整局一次";
    }
  } else if (me.skill_id && PASSIVE_SKILLS.has(me.skill_id)) {
    skillBtn.textContent = `✨ 释放技能（${me.skill_name}）`;
    skillBtn.disabled = true;
    skillBtn.title = "被动技能，无法主动释放";
  } else if (me.skill_id === "bear_paw") {
    const required = (me.skill_params && me.skill_params.charge_required) || 3;
    skillBtn.textContent = `✨ ${me.skill_name}（蓄力 ${me.charge}/${required}）`;
    if (me.charge < required) {
      // 臭狗熊：满 3 层蓄力前无法攻击
      attackBtn.disabled = true;
      attackBtn.title = `蓄力不足（${me.charge}/${required}），无法攻击`;
      skillBtn.disabled = true;
      skillBtn.title = `蓄力不足（${me.charge}/${required}），无法释放熊掌`;
    } else {
      skillBtn.disabled = false;
      skillBtn.title = "释放熊掌造成等于攻击力的伤害，随后蓄力清零";
    }
  } else {
    skillBtn.textContent = `✨ 释放技能（${me.skill_name}）`;
    skillBtn.disabled = false;
    skillBtn.title = me.skill_description || "释放角色主动技能";
  }

  cardBtn.textContent = me.hand_card ? `🃏 使用手牌（${me.hand_card.name}）` : "🃏 使用手牌";
  if (!me.hand_card) {
    cardBtn.disabled = true;
    cardBtn.title = "手牌已使用或不存在";
  } else {
    cardBtn.disabled = false;
    cardBtn.title = me.hand_card.description || "使用一张一次性技能手牌";
  }
}

function getMe() {
  const state = window.__state;
  if (!state || !state.players) return null;
  return state.players[selfIndex];
}

function submitAction(action) {
  send({ type: "act", action });
}

/* ---------------- 倒计时 ---------------- */
function startCountdown(deadline, kind) {
  stopCountdown();
  countdownDeadline = deadline;
  const el = $("countdown");
  const numEl = el.querySelector("span");
  const total = Math.max(1, deadline - Date.now());
  el.classList.remove("hidden", "warn");
  el.style.setProperty("--p", 100);
  let lastSec = null;
  const tick = () => {
    const remain = Math.max(0, countdownDeadline - Date.now());
    const sec = Math.ceil(remain / 1000);
    numEl.textContent = sec;
    const pct = Math.max(0, Math.min(100, (remain / total) * 100));
    el.style.setProperty("--p", pct.toFixed(1));
    el.classList.toggle("warn", sec <= 2);
    if (sec !== lastSec) {
      lastSec = sec;
      if (sec <= 3) SFX.play("tick");   // 最后 3 秒滴答提示
    }
    if (remain <= 0) stopCountdown();
  };
  tick();
  countdownTimer = setInterval(tick, 100);
}

function stopCountdown() {
  if (countdownTimer) {
    clearInterval(countdownTimer);
    countdownTimer = null;
  }
  $("countdown").classList.add("hidden");
}

/* ---------------- 渲染 ---------------- */
function renderState(state) {
  const prev = window.__prevSnapshot || null;
  window.__state = state;

  state.players.forEach((p, i) => {
    renderPlayer(i, p);
    if (prev && prev[i]) diffAndAnimate(i, prev[i], p);
  });
  window.__prevSnapshot = {
    0: state.players[0] ? { hp: state.players[0].hp, shield: state.players[0].shield } : null,
    1: state.players[1] ? { hp: state.players[1].hp, shield: state.players[1].shield } : null,
  };

  if (state.phase === "game_over") {
    $("rpsPanel").classList.add("hidden");
    $("actionPanel").classList.add("hidden");
    $("phaseText").textContent = "对局结束";
    $("phaseSub").textContent = "";
    stopCountdown();
  }
}

/* 前后状态对比 → 飘字 / 血条闪红 / 面板抖动 */
function diffAndAnimate(i, prev, cur) {
  const hpDelta = cur.hp - prev.hp;
  const shieldDelta = cur.shield - prev.shield;
  const died = prev.hp > 0 && cur.hp <= 0;

  if (died) {
    floatText(i, "💀", "death");
    shakePanel(i);
  } else if (hpDelta < 0) {
    floatText(i, `-${-hpDelta}`, "dmg");
    flashHp(i);
    shakePanel(i);
  } else if (hpDelta > 0) {
    floatText(i, `+${hpDelta}`, "heal");
  } else if (shieldDelta > 0) {
    floatText(i, `🛡 +${shieldDelta}`, "shield");
  } else if (shieldDelta < 0) {
    floatText(i, `🛡 -${-shieldDelta}`, "block");
  }
}

function floatText(i, text, cls) {
  const panel = $("panel" + i);
  if (!panel) return;
  const el = document.createElement("div");
  el.className = "float-num " + cls;
  el.textContent = text;
  panel.appendChild(el);
  el.addEventListener("animationend", () => el.remove());
}

function flashHp(i) {
  const bar = $("hp" + i);
  if (!bar) return;
  bar.classList.remove("flash");
  void bar.offsetWidth; // 强制重启动画
  bar.classList.add("flash");
}

function shakePanel(i) {
  const panel = $("panel" + i);
  if (!panel) return;
  panel.classList.remove("shake");
  void panel.offsetWidth;
  panel.classList.add("shake");
  panel.addEventListener("animationend", () => panel.classList.remove("shake"), { once: true });
}

function renderPlayer(i, p) {
  const panel = $("panel" + i);
  panel.classList.toggle("me", i === selfIndex);
  panel.classList.toggle("opponent", i !== selfIndex);

  // 角色主题色注入
  const meta = charMeta(p.character_id);
  panel.style.setProperty("--char-color", meta.color);
  panel.style.setProperty("--char-glow", meta.glow);
  panel.style.setProperty("--char-bg", meta.bg);

  $("avatar" + i).textContent = meta.emoji;
  $("pname" + i).textContent = p.name;
  $("meTag" + i).textContent = i === selfIndex ? "我" : "对手";

  // 血条：宽度 + 随剩余比例变色（>50% 绿 → <20% 红）
  const hpEl = $("hp" + i);
  const pct = Math.max(0, Math.round((p.hp / p.max_hp) * 100));
  hpEl.style.width = `${pct}%`;
  hpEl.style.setProperty("--hppct", pct);
  $("hpText" + i).textContent = `${p.hp}/${p.max_hp}`;

  $("atk" + i).textContent = p.attack;
  $("shield" + i).textContent = p.shield;
  $("charge" + i).textContent = p.charge;

  // 护盾 > 0 时显示蓝色光环；护盾 / 蓄力行高亮
  FX.shieldRing(i, p.shield > 0);
  $("shield" + i).closest(".stat-row").classList.toggle("shield-active", p.shield > 0);
  $("charge" + i).closest(".stat-row").classList.toggle("charge-active", p.charge > 0);

  // 属性悬浮提示（新手友好）
  $("atk" + i).closest(".stat-row").title = "攻击力：每次攻击造成的伤害";
  $("shield" + i).closest(".stat-row").title = "护盾：优先抵挡伤害，先扣盾再扣血";
  $("charge" + i).closest(".stat-row").title = "蓄力：臭狗熊专属，满 3 层才能攻击";

  // 状态层数
  const chips = $("statusChips" + i);
  chips.innerHTML = "";
  const st = p.status || {};
  if (st.hats) chips.appendChild(makeChip(`🎩 帽子 ×${st.hats}`, "hat"));
  if (st.dirty) chips.appendChild(makeChip(`🤢 脏东西 ×${st.dirty}`, "dirty"));
  if (st.sleep) chips.appendChild(makeChip(`😴 嗜睡 ×${st.sleep}`, "sleep"));
  if (st.mania) chips.appendChild(makeChip("😡 狂躁", "mania"));
  if (st.revived) chips.appendChild(makeChip("♻️ 已复活过", "revived"));
  // 无状态时不占高度（移动端双方面板同屏更省空间）
  chips.style.display = chips.children.length ? "" : "none";

  const skillIcon = SKILL_EMOJI[p.skill_id] || "✨";
  $("skillName" + i).textContent = p.skill_name ? `${skillIcon} ${p.skill_name}` : "—";
  $("skillDesc" + i).textContent = p.skill_description || "";
  // 卡片存原始数据，供移动端点击查看详情
  const skillCard = $("skillName" + i).closest(".card-box");
  skillCard.dataset.name = p.skill_name || "";
  skillCard.dataset.desc = p.skill_description || "";
  skillCard.dataset.emoji = skillIcon;
  skillCard.classList.toggle("clickable", !!p.skill_name);

  const handName = $("handName" + i);
  const handDesc = $("handDesc" + i);
  const handCard = handName.closest(".card-box");
  if (p.hand_card) {
    const cardIcon = CARD_EMOJI[p.hand_card.name] || "🃏";
    handName.textContent = `${cardIcon} ${p.hand_card.name}`;
    handDesc.textContent = p.hand_card.description;
    handCard.classList.remove("empty");
    handCard.dataset.name = p.hand_card.name;
    handCard.dataset.desc = p.hand_card.description;
    handCard.dataset.emoji = cardIcon;
    handCard.classList.add("clickable");
  } else {
    handName.textContent = "（已使用/无）";
    handDesc.textContent = "";
    handCard.classList.add("empty");
    handCard.dataset.name = "";
    handCard.dataset.desc = "";
    handCard.classList.remove("clickable");
  }
}

function makeChip(text, cls) {
  const el = document.createElement("span");
  el.className = "chip" + (cls ? " " + cls : "");
  el.textContent = text;
  if (cls) el.dataset.status = cls;   // 供点击查看状态说明
  return el;
}

/* ---------------- 战斗日志 ---------------- */
function appendLogs(entries) {
  if (!entries || !entries.length) return;
  const snd = sfxFromLog(entries);
  if (snd) SFX.play(snd);
  handleBattleVisual(entries);
  const log = $("battleLog");
  const now = new Date();
  entries.forEach((line) => {
    const div = document.createElement("div");
    div.className = "log-line";
    if (/死亡|亡语|反咬/.test(line)) div.classList.add("death");
    if (/胜利|对战结束/.test(line)) div.classList.add("win");
    if (/回合|猜拳获胜|平局/.test(line)) div.classList.add("turn");
    const stamp = now.toTimeString().slice(0, 8);
    div.innerHTML = `<span class="stamp">${stamp}</span>${escapeHtml(line)}`;
    log.appendChild(div);
  });
  log.scrollTop = log.scrollHeight;
}

function escapeHtml(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

/* ---------------- 嘲讽 ---------------- */
function toggleTauntMenu() {
  $("tauntMenu").classList.toggle("hidden");
}

function closeTauntMenu() {
  $("tauntMenu").classList.add("hidden");
}

function sendTaunt(text) {
  if (!TAUNTS.includes(text)) return;
  closeTauntMenu();
  send({ type: "taunt", text });
}

/* 收到 / 发送嘲讽：在发送方面板上弹气泡，并记入战斗日志 */
function showTaunt(msg) {
  const from = msg.player_index;
  const st = window.__state;
  const name = (st && st.players && st.players[from] && st.players[from].name) || "对方";
  showTauntBubble(from, msg.text);
  appendTauntLog(name, msg.text);
}

function showTauntBubble(playerIndex, text) {
  const panel = $("panel" + playerIndex);
  if (!panel) return;
  const bubble = document.createElement("div");
  bubble.className = "taunt-bubble";
  bubble.textContent = text;
  panel.appendChild(bubble);
  clearTimeout(bubble._t);
  bubble._t = setTimeout(() => bubble.remove(), 3200);
}

function appendTauntLog(name, text) {
  const log = $("battleLog");
  const div = document.createElement("div");
  div.className = "log-line taunt";
  const stamp = new Date().toTimeString().slice(0, 8);
  div.innerHTML = `<span class="stamp">${stamp}</span>${escapeHtml(name)} 嘲讽：${escapeHtml(text)}`;
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
}

/* ---------------- 结算 ---------------- */
function endGame(msg) {
  stopCountdown();
  hidePickPanel();          // 选角阶段投降时关闭选角弹窗
  closeConfirm();           // 关闭可能还开着的投降确认
  const rpsModal = $("rpsModal");
  if (rpsModal) rpsModal.classList.add("hidden");
  $("rpsPanel").classList.add("hidden");
  $("actionPanel").classList.add("hidden");
  $("phaseText").textContent = "对局结束";
  $("phaseSub").textContent = "";
  $("btnSurrender").disabled = true;
  $("btnPickSurrender").disabled = true;
  $("btnTaunt").disabled = true;
  closeTauntMenu();

  const win = msg.winner_index !== null && msg.winner_index === selfIndex;
  const banner = $("winnerBanner");
  banner.textContent = win ? "🏆" : "💀";
  banner.classList.toggle("lose", !win);
  $("winnerText").textContent =
    win ? "胜利！" : (msg.winner_name ? `${msg.winner_name} 获得胜利` : "平局");
  $("winnerText").classList.toggle("lose", !win);

  $("gameover").classList.remove("hidden");
  $("headerStatus").textContent = "对局结束";
  if (win) spawnConfetti();   // 仅胜利时撒彩带
  if (msg.winner_index === null) {
    SFX.play("rpsTie");
  } else {
    SFX.play(win ? "win" : "lose");
  }
}

function spawnConfetti() {
  const box = $("confetti");
  box.innerHTML = "";
  const emojis = ["🎉", "🎊", "⭐", "✨", "🏆", "🦖", "🐾", "💥"];
  for (let i = 0; i < 45; i++) {
    const s = document.createElement("span");
    s.textContent = emojis[Math.floor(Math.random() * emojis.length)];
    s.style.left = Math.random() * 100 + "%";
    s.style.animationDuration = 2 + Math.random() * 3 + "s";
    s.style.animationDelay = Math.random() * 0.8 + "s";
    s.style.fontSize = 16 + Math.random() * 22 + "px";
    box.appendChild(s);
  }
}

/* ---------------- Toast ---------------- */
function toast(text, isError) {
  const t = $("toast");
  t.textContent = text;
  t.className = "toast" + (isError ? " error" : "");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add("hidden"), 3000);
}

/* ---------------- 投降 / 再来一局确认弹窗 ---------------- */
let confirmAction = null;
let confirmCancelAction = null;

function openConfirm(title, desc, okText, action, cancelAction) {
  $("confirmTitle").textContent = title;
  $("confirmDesc").textContent = desc;
  $("confirmOk").textContent = okText;
  confirmAction = action;
  confirmCancelAction = cancelAction || null;
  $("confirmModal").classList.remove("hidden");
}

function closeConfirm() {
  $("confirmModal").classList.add("hidden");
  confirmAction = null;
  confirmCancelAction = null;
}

/* 对方请求再来一局：同意即自动开局，拒绝则双方退回大厅 */
function askRestart() {
  SFX.play("click");
  openConfirm(
    "再来一局？",
    "对方想再来一局，同意后自动开房再来一局；拒绝则退回大厅。",
    "同意",
    () => send({ type: "restart_response", accept: true }),
    () => send({ type: "restart_response", accept: false })
  );
}

/* ---------------- 技能 / 手牌详情弹窗 ---------------- */
function openInfo(icon, title, desc) {
  $("infoIcon").textContent = icon;
  $("infoTitle").textContent = title;
  $("infoDesc").textContent = desc;
  $("infoModal").classList.remove("hidden");
}

function closeInfo() {
  $("infoModal").classList.add("hidden");
}

/* ---------------- 事件绑定 ---------------- */
document.addEventListener("DOMContentLoaded", () => {
  SFX.initMuted();
  // 浏览器自动播放策略：首次交互时解锁音频
  document.addEventListener("pointerdown", () => SFX.unlock(), true);
  document.addEventListener("keydown", () => SFX.unlock(), true);

  connect();

  // 玩法说明弹窗
  const openHelp = () => {
    SFX.play("click");
    $("helpModal").classList.remove("hidden");
  };
  const closeHelp = () => $("helpModal").classList.add("hidden");
  $("btnHelpLobby").addEventListener("click", openHelp);
  $("btnHelp").addEventListener("click", openHelp);
  $("btnCloseHelp").addEventListener("click", closeHelp);
  $("helpModal").addEventListener("click", (e) => {
    if (e.target === $("helpModal")) closeHelp();
  });

  // 静音开关（大厅带文字标签，战局顶部只显示图标）
  const setupMute = (btn, withLabel) => {
    const refresh = () => {
      const m = SFX.isMuted();
      btn.textContent = m
        ? (withLabel ? "🔇 音效关" : "🔇")
        : (withLabel ? "🔊 音效开" : "🔊");
    };
    btn.addEventListener("click", () => {
      SFX.setMuted(!SFX.isMuted());
      refresh();
      SFX.unlock();
    });
    refresh();
  };
  setupMute($("btnMute"), false);
  setupMute($("btnMuteLobby"), true);

  $("btnCreate").addEventListener("click", () => {
    SFX.play("click");
    send({ type: "create_room" });
  });
  $("btnJoin").addEventListener("click", () => {
    SFX.play("click");
    const code = $("roomCodeInput").value.trim();
    if (!code) return toast("请输入房间码", true);
    send({ type: "join_room", code });
  });
  $("btnReady").addEventListener("click", () => {
    SFX.play("click");
    $("btnReady").disabled = true;
    $("roomStatus").textContent = "已准备，等待对方…";
    send({ type: "ready" });
  });

  document.querySelectorAll(".rps-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      SFX.play("rpsThrow");
      submitChoice(btn.dataset.choice);
    });
  });
  document.querySelectorAll(".action-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      SFX.play("click");
      submitAction(btn.dataset.action);
    });
  });

  $("btnRestart").addEventListener("click", () => {
    SFX.play("click");
    $("gameover").classList.add("hidden");
    $("btnRestart").disabled = true;
    $("headerStatus").textContent = "等待对方同意…";
    send({ type: "restart" });
  });
  $("btnBack").addEventListener("click", () => {
    send({ type: "leave" });
    location.reload();
  });
  $("btnLeave").addEventListener("click", () => {
    send({ type: "leave" });
    location.reload();
  });

  // 投降：先弹确认，确认后才发送
  const requestSurrender = () => {
    SFX.play("click");
    openConfirm(
      "确定要投降吗？",
      "认输后本局立即结束，对方直接获胜。",
      "确定投降",
      () => {
        send({ type: "surrender" });
        $("btnSurrender").disabled = true;
        $("btnPickSurrender").disabled = true;
      }
    );
  };
  $("btnSurrender").addEventListener("click", requestSurrender);
  $("btnPickSurrender").addEventListener("click", requestSurrender);

  // 嘲讽：按钮开关菜单，点选项即发送
  $("btnTaunt").addEventListener("click", () => {
    SFX.play("click");
    toggleTauntMenu();
  });
  document.querySelectorAll(".taunt-opt").forEach((btn) => {
    btn.addEventListener("click", () => {
      SFX.play("click");
      sendTaunt(btn.dataset.taunt);
    });
  });
  document.addEventListener("pointerdown", (e) => {
    const menu = $("tauntMenu");
    if (menu.classList.contains("hidden")) return;
    if (e.target.closest(".taunt-menu") || e.target === $("btnTaunt")) return;
    closeTauntMenu();
  });

  $("confirmOk").addEventListener("click", () => {
    SFX.play("click");
    if (confirmAction) confirmAction();
    closeConfirm();
  });
  $("confirmCancel").addEventListener("click", () => {
    SFX.play("click");
    if (confirmCancelAction) confirmCancelAction();
    closeConfirm();
  });
  $("confirmModal").addEventListener("click", (e) => {
    if (e.target === $("confirmModal")) closeConfirm();
  });

  // 移动端：点击「战斗日志」标题折叠 / 展开，节省竖向空间
  const logSection = document.querySelector(".log-section");
  if (logSection) {
    logSection.querySelector("h3").addEventListener("click", () => {
      logSection.classList.toggle("collapsed");
    });
  }

  // 移动端：点击技能 / 手牌卡查看详细说明（桌面端内联展示，无需弹窗）
  document.addEventListener("click", (e) => {
    if (window.innerWidth > 900) return;
    const card = e.target.closest(".card-box.clickable");
    if (!card || !card.dataset.name) return;
    SFX.play("click");
    openInfo(card.dataset.emoji || "✨", card.dataset.name, card.dataset.desc || "暂无说明");
  });
  $("infoClose").addEventListener("click", closeInfo);
  $("infoModal").addEventListener("click", (e) => {
    if (e.target === $("infoModal")) closeInfo();
  });

  // 点击状态胶囊 → 弹出该状态的简单说明
  document.addEventListener("click", (e) => {
    const chip = e.target.closest(".chip[data-status]");
    if (!chip) return;
    const info = STATUS_INFO[chip.dataset.status];
    if (!info) return;
    SFX.play("click");
    openInfo(info.icon, info.name, info.desc);
  });
});
