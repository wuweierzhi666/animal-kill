/* 对战音效：Web Audio API 合成音，无需音频文件。
 *
 * 因浏览器自动播放策略，AudioContext 需在用户首次交互后才生效；
 * 页面任何点击/按键都会调用 SFX.unlock() 激活。静音偏好存 localStorage。
 */

const SFX = (() => {
  let ctx = null;
  let master = null;
  let muted = false;

  function ensure() {
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      ctx = new AC();
      master = ctx.createGain();
      master.gain.value = muted ? 0 : 0.5;
      master.connect(ctx.destination);
    }
    if (ctx.state === "suspended") ctx.resume();
    return ctx;
  }

  function tone({ freq = 440, end = freq, type = "sine", dur = 0.15, vol = 0.3, when = 0 }) {
    const c = ensure();
    if (!c) return;
    const t0 = c.currentTime + when;
    const osc = c.createOscillator();
    const g = c.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, t0);
    if (end !== freq) osc.frequency.exponentialRampToValueAtTime(Math.max(1, end), t0 + dur);
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.linearRampToValueAtTime(vol, t0 + 0.012);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    osc.connect(g).connect(master);
    osc.start(t0);
    osc.stop(t0 + dur + 0.05);
  }

  function noise({ dur = 0.15, vol = 0.2, freq = 2000, when = 0 }) {
    const c = ensure();
    if (!c) return;
    const t0 = c.currentTime + when;
    const n = c.createBufferSource();
    const buf = c.createBuffer(1, Math.max(1, Math.floor(c.sampleRate * dur)), c.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    n.buffer = buf;
    const f = c.createBiquadFilter();
    f.type = "bandpass";
    f.frequency.value = freq;
    const g = c.createGain();
    g.gain.setValueAtTime(vol, t0);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    n.connect(f).connect(g).connect(master);
    n.start(t0);
    n.stop(t0 + dur);
  }

  /* 每种事件的合成音 */
  const SOUNDS = {
    click: () => tone({ freq: 620, dur: 0.05, vol: 0.12, type: "square" }),
    rpsThrow: () => noise({ dur: 0.12, freq: 3200, vol: 0.12 }),
    rpsWin: () => {
      tone({ freq: 440, end: 660, dur: 0.14, vol: 0.22, type: "triangle" });
      tone({ freq: 660, end: 880, dur: 0.18, vol: 0.22, type: "triangle", when: 0.11 });
    },
    rpsLose: () => tone({ freq: 300, end: 190, dur: 0.25, vol: 0.18, type: "sawtooth" }),
    rpsTie: () => {
      tone({ freq: 500, dur: 0.09, vol: 0.12, type: "sine" });
      tone({ freq: 500, dur: 0.09, vol: 0.12, type: "sine", when: 0.13 });
    },
    hit: () => {
      noise({ dur: 0.1, freq: 900, vol: 0.28 });
      tone({ freq: 210, end: 80, dur: 0.2, vol: 0.24, type: "square" });
    },
    block: () => tone({ freq: 950, end: 620, dur: 0.12, vol: 0.2, type: "square" }),
    shield: () => tone({ freq: 300, end: 520, dur: 0.2, vol: 0.18, type: "sine" }),
    skill: () => tone({ freq: 420, end: 1050, dur: 0.25, vol: 0.2, type: "sawtooth" }),
    card: () => {
      noise({ dur: 0.13, freq: 4200, vol: 0.1 });
      tone({ freq: 720, end: 1000, dur: 0.12, vol: 0.14, type: "triangle" });
    },
    heal: () => tone({ freq: 500, end: 950, dur: 0.28, vol: 0.2, type: "sine" }),
    purify: () => {
      tone({ freq: 800, end: 1250, dur: 0.24, vol: 0.14, type: "triangle" });
      tone({ freq: 1250, end: 1600, dur: 0.18, vol: 0.1, type: "triangle", when: 0.1 });
    },
    death: () => tone({ freq: 400, end: 60, dur: 0.5, vol: 0.28, type: "sawtooth" }),
    revive: () => [620, 820, 1240].forEach((f, i) =>
      tone({ freq: f, dur: 0.16, vol: 0.2, type: "sine", when: i * 0.1 })
    ),
    win: () => [523, 659, 784, 1047].forEach((f, i) =>
      tone({ freq: f, dur: 0.26, vol: 0.22, type: "triangle", when: i * 0.15 })
    ),
    lose: () => [392, 349, 311, 262].forEach((f, i) =>
      tone({ freq: f, dur: 0.3, vol: 0.18, type: "sawtooth", when: i * 0.16 })
    ),
    tick: () => tone({ freq: 1040, dur: 0.04, vol: 0.09, type: "square" }),
    go: () => tone({ freq: 880, dur: 0.09, vol: 0.14, type: "square" }),
  };

  return {
    play(name) {
      if (muted) return;
      try {
        if (SOUNDS[name]) SOUNDS[name]();
      } catch (_) { /* 音频失败不影响对局 */ }
    },
    unlock() {
      try { ensure(); } catch (_) {}
    },
    setMuted(v) {
      muted = v;
      if (master) master.gain.value = v ? 0 : 0.5;
      try { localStorage.setItem("animalkill_muted", v ? "1" : "0"); } catch (_) {}
    },
    isMuted() { return muted; },
    initMuted() {
      try { muted = localStorage.getItem("animalkill_muted") === "1"; } catch (_) {}
    },
  };
})();
