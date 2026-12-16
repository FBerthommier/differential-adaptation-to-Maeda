/* ============================================================
   shared.js — common runtime for the demo pages.
   Canvas helpers, playback clock (60 fps rAF), controls, audio
   pool, bipolar gauges. Vanilla JS, works from file://.
   ============================================================ */
"use strict";

window.DM = (function () {

  // ---------- palette (mirrors shared.css custom properties) ----------
  const COLORS = {
    bg: "#0b0f14", bg2: "#10161f", panel: "#141b26", panel2: "#182130",
    grid: "#1e2938", grid2: "#26334a",
    text: "#dce6f1", muted: "#9db0c4", faint: "#6b7d92",
    blue: "#4da3ff", orange: "#ffa04d", violet: "#a98bff",
    magenta: "#ef6fd8", green: "#3ecf8e", red: "#ff6b6b", cyan: "#4dd0cf",
  };

  const reducedMotion =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---------- number formatting ----------
  function fmt(x, d) {
    if (x === null || x === undefined || !isFinite(x)) return "–";
    return Number(x).toFixed(d === undefined ? 1 : d);
  }
  function fmtSigned(x, d) {
    const s = fmt(x, d);
    return (x >= 0 ? "+" : "") + s;
  }

  // ---------- canvas ----------
  // Keeps a HiDPI canvas matched to its CSS box; returns {ctx, w, h} in
  // CSS pixels. Safe to call every frame: resizing happens only when the
  // CSS box actually changed.
  function fitCanvas(canvas) {
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  // ---------- 2-D drawing helpers ----------
  function clear(ctx, w, h) {
    ctx.clearRect(0, 0, w, h);
  }

  function band(ctx, mapX, mapY, x0, x1, y0, y1, color, alpha) {
    const xa = mapX(Math.min(x0, x1)), xb = mapX(Math.max(x0, x1));
    const ya = mapY(Math.max(y0, y1)), yb = mapY(Math.min(y0, y1));
    ctx.save();
    ctx.globalAlpha = alpha === undefined ? 0.12 : alpha;
    ctx.fillStyle = color;
    ctx.fillRect(xa, ya, xb - xa, yb - ya);
    ctx.restore();
  }

  function line(ctx, pts, mapX, mapY, opts) {
    opts = opts || {};
    if (!pts || pts.length < 2) return;
    ctx.save();
    ctx.strokeStyle = opts.color || COLORS.blue;
    ctx.lineWidth = opts.width || 1.6;
    ctx.globalAlpha = opts.alpha === undefined ? 1 : opts.alpha;
    if (opts.dash) ctx.setLineDash(opts.dash);
    ctx.lineJoin = "round";
    ctx.beginPath();
    ctx.moveTo(mapX(pts[0][0]), mapY(pts[0][1]));
    for (let i = 1; i < pts.length; i++) {
      ctx.lineTo(mapX(pts[i][0]), mapY(pts[i][1]));
    }
    ctx.stroke();
    ctx.restore();
  }

  function dot(ctx, x, y, r, color, stroke) {
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    if (stroke) {
      ctx.strokeStyle = color;
      ctx.lineWidth = stroke === true ? 1.5 : stroke;
    } else {
      ctx.fillStyle = color;
    }
    ctx.fill();
    ctx.restore();
  }

  function text(ctx, str, x, y, opts) {
    opts = opts || {};
    ctx.save();
    ctx.font = (opts.style ? opts.style + " " : "") +
      (opts.weight ? opts.weight + " " : "") +
      (opts.size || 11) + "px " + (opts.mono ? "Consolas, monospace" : "Segoe UI, sans-serif");
    ctx.fillStyle = opts.color || COLORS.muted;
    ctx.textAlign = opts.align || "left";
    ctx.textBaseline = opts.baseline || "alphabetic";
    ctx.fillText(str, x, y);
    ctx.restore();
  }

  // Axes with grid + tick labels. box = {x,y,w,h}; xr = [x0,x1]; yr = [y0,y1].
  function axes(ctx, box, xr, yr, opts) {
    opts = opts || {};
    const nx = opts.xTicks || 6, ny = opts.yTicks || 4;
    const fs = opts.fontSize || 10.5;
    ctx.save();
    // frame
    ctx.strokeStyle = COLORS.grid;
    ctx.lineWidth = 1;
    ctx.strokeRect(box.x + 0.5, box.y + 0.5, box.w - 1, box.h - 1);
    // grid + labels
    ctx.fillStyle = COLORS.faint;
    for (let i = 0; i <= nx; i++) {
      const xv = xr[0] + (xr[1] - xr[0]) * i / nx;
      const px = Math.round(box.x + box.w * i / nx) + 0.5;
      if (i > 0 && i < nx) {
        ctx.strokeStyle = COLORS.grid;
        ctx.beginPath(); ctx.moveTo(px, box.y); ctx.lineTo(px, box.y + box.h); ctx.stroke();
      }
      if (!opts.noXLabels) {
        const lab = opts.xFmt ? opts.xFmt(xv) : String(Math.round(xv));
        text(ctx, lab, px, box.y + box.h + 13, { size: fs, align: "center", color: COLORS.faint });
      }
    }
    for (let i = 0; i <= ny; i++) {
      const yv = yr[0] + (yr[1] - yr[0]) * i / ny;
      const py = Math.round(box.y + box.h * (1 - i / ny)) + 0.5;
      if (i > 0 && i < ny) {
        ctx.strokeStyle = COLORS.grid;
        ctx.beginPath(); ctx.moveTo(box.x, py); ctx.lineTo(box.x + box.w, py); ctx.stroke();
      }
      if (!opts.noYLabels) {
        const lab = opts.yFmt ? opts.yFmt(yv) : String(Math.round(yv));
        text(ctx, lab, box.x - 5, py + 3.5, { size: fs, align: "right", color: COLORS.faint });
      }
    }
    if (opts.xLabel) {
      text(ctx, opts.xLabel, box.x + box.w / 2, box.y + box.h + 26,
        { size: fs + 0.5, align: "center", color: COLORS.muted });
    }
    if (opts.yLabel) {
      ctx.save();
      ctx.translate(box.x - 30, box.y + box.h / 2);
      ctx.rotate(-Math.PI / 2);
      text(ctx, opts.yLabel, 0, 0, { size: fs + 0.5, align: "center", color: COLORS.muted });
      ctx.restore();
    }
    ctx.restore();
  }

  // ---------- bipolar gauge list ----------
  // Center-zero horizontal bars for signed Maeda-unit values.
  function gauges(container, labels, opts) {
    opts = opts || {};
    const rows = labels.map(function (lab) {
      const g = document.createElement("div");
      g.className = "gauge";
      const labRow = document.createElement("div");
      labRow.className = "lab";
      const name = document.createElement("span"); name.textContent = lab;
      const val = document.createElement("span"); val.textContent = "0";
      labRow.appendChild(name); labRow.appendChild(val);
      const bar = document.createElement("div");
      bar.className = "bar";
      const fill = document.createElement("div");
      fill.className = "fill";
      bar.appendChild(fill);
      g.appendChild(labRow); g.appendChild(bar);
      container.appendChild(g);
      return { val, fill };
    });
    return {
      update(values, opts2) {
        opts2 = opts2 || {};
        const vmax = opts2.vmax || 3;
        const color = opts2.color || COLORS.blue;
        values.forEach(function (v, i) {
          const r = rows[i];
          const frac = Math.max(-1, Math.min(1, v / vmax));
          const w = Math.abs(frac) * 50;
          r.fill.style.width = w + "%";
          r.fill.style.left = frac >= 0 ? "50%" : (50 - w) + "%";
          r.fill.style.background = color;
          r.val.textContent = (opts2.fmt || fmtSigned)(v, opts2.digits === undefined ? 2 : opts2.digits) +
            (opts2.unit || "");
        });
      }
    };
  }

  // ---------- audio pool ----------
  // Plain <audio> elements (file://-safe). Clips are created lazily.
  const audio = {
    _clips: {},
    get(id, src) {
      if (!this._clips[id]) {
        const a = new Audio(src);
        a.preload = "auto";
        this._clips[id] = a;
      }
      return this._clips[id];
    },
    stopAll() {
      const clips = this._clips;
      Object.keys(clips).forEach(function (k) { clips[k].pause(); });
    },
  };

  // ---------- player ----------
  // One playback clock per page section. render(frac) is called every
  // frame while playing; frac in [0, 1]. Audio clips are attached per
  // act and kept in sync when speed is 1x (muted at other speeds).
  function Player(opts) {
    this.duration = opts.duration;
    this.render = opts.render;
    this.acts = opts.acts || [];             // [{name, t0, audio, audioOffset}]
    this.loop = !!opts.loop;
    this.speed = 1;
    this.t = 0;
    this.playing = false;
    this._raf = null;
    this._last = 0;
    this._actIdx = -1;
    this.onAct = opts.onAct || null;
    this.onEnd = opts.onEnd || null;
    this.muted = false;
    this._listeners = {};
    // standard behavior: while the page is hidden, rAF stops firing and
    // the clock would desync from the audio — pause cleanly instead
    document.addEventListener("visibilitychange", () => {
      if (document.hidden && this.playing) this.pause();
    });
  }

  Player.prototype = {
    on(evt, fn) { (this._listeners[evt] = this._listeners[evt] || []).push(fn); },
    _emit(evt, arg) {
      (this._listeners[evt] || []).forEach(function (f) { f(arg); });
    },
    play() {
      if (this.playing) return;
      if (this.t >= this.duration - 1e-6) this.seekFrac(0);
      this.playing = true;
      this._last = performance.now();
      const self = this;
      const step = function (now) {
        if (!self.playing) return;
        const dt = Math.min(0.05, (now - self._last) / 1000);
        self._last = now;
        self.t += dt * self.speed;
        if (self.t >= self.duration) {
          if (self.loop) {
            self.t = 0;
            self._enterAct(-1, true);
          } else {
            self.t = self.duration;
            self.pause();
            if (self.onEnd) self.onEnd();
          }
        }
        self._tick();
        self._raf = requestAnimationFrame(step);
      };
      this._raf = requestAnimationFrame(step);
      this._tick();
      this._emit("state");
    },
    pause() {
      this.playing = false;
      if (this._raf) cancelAnimationFrame(this._raf);
      this._raf = null;
      DM.audio.stopAll();
      this._emit("state");
    },
    toggle() { this.playing ? this.pause() : this.play(); },
    seekFrac(f) {
      this.t = Math.max(0, Math.min(1, f)) * this.duration;
      this._enterAct(this._actAt(this.t), true);
      this._tick();
      this._emit("seek", this.t);
    },
    seekTime(t) { this.seekFrac(t / this.duration); },
    setSpeed(s) {
      this.speed = s;
      this._emit("state");
    },
    nActs() { return this.acts.length; },
    actAt(t) { return this._actAt(t); },
    goToAct(i) {
      i = Math.max(0, Math.min(this.acts.length - 1, i));
      this.t = this.acts[i].t0 + 0.001;
      this._enterAct(i, true);
      this._tick();
      this._emit("seek", this.t);
      if (!this.playing) this.play();
    },
    _actAt(t) {
      if (!this.acts.length) return -1;
      let idx = 0;
      for (let i = 0; i < this.acts.length; i++) {
        if (t >= this.acts[i].t0) idx = i;
      }
      return idx;
    },
    _enterAct(idx, forceAudioRestart) {
      if (idx === this._actIdx && !forceAudioRestart) return;
      this._actIdx = idx;
      DM.audio.stopAll();
      const act = idx >= 0 ? this.acts[idx] : null;
      if (act && act.audio && this.playing && !this.muted && this.speed === 1) {
        const clip = DM.audio.get(act.audio, act.audio);
        const off = Math.max(0, this.t - act.t0) + (act.audioOffset || 0);
        try {
          if (isFinite(off) && off < (clip.duration || 1e9)) clip.currentTime = off;
          else clip.currentTime = 0;
        } catch (e) { /* not seekable yet */ }
        clip.play().catch(function () { /* autoplay refused */ });
      }
      if (this.onAct) this.onAct(idx);
    },
    _tick() {
      const frac = this.t / this.duration;
      this._enterAct(this._actAt(this.t), false);
      this.render(frac, this.t);
      this._emit("time", this.t);
    },
  };

  // ---------- control bar ----------
  // Builds play/pause + seek + speed + optional act pills; wires keyboard.
  function attachControls(container, player, opts) {
    opts = opts || {};
    container.innerHTML = "";
    container.className = "controls";

    const btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("aria-label", "Play or pause");
    btn.textContent = "\u25B6 Play";
    container.appendChild(btn);

    const slider = document.createElement("input");
    slider.type = "range";
    slider.min = "0"; slider.max = "1000"; slider.value = "0";
    slider.setAttribute("aria-label", "Timeline position");
    slider.step = "1";
    container.appendChild(slider);

    const time = document.createElement("span");
    time.className = "time";
    container.appendChild(time);

    const seg = document.createElement("div");
    seg.className = "seg";
    seg.setAttribute("role", "group");
    seg.setAttribute("aria-label", "Playback speed");
    const speeds = [0.25, 0.5, 1, 2];
    const spdBtns = speeds.map(function (s) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = s + "\u00D7";
      b.setAttribute("aria-pressed", s === 1 ? "true" : "false");
      b.addEventListener("click", function () {
        player.setSpeed(s);
        spdBtns.forEach(function (x) { x.setAttribute("aria-pressed", "false"); });
        b.setAttribute("aria-pressed", "true");
      });
      seg.appendChild(b);
      return b;
    });
    container.appendChild(seg);

    let actPills = [];
    if (opts.acts && opts.acts.length) {
      const wrap = document.createElement("div");
      wrap.className = "acts";
      actPills = opts.acts.map(function (name, i) {
        const p = document.createElement("button");
        p.type = "button";
        p.className = "actpill";
        p.textContent = (i + 1) + ". " + name;
        p.setAttribute("aria-label", "Go to act " + (i + 1) + ": " + name);
        p.addEventListener("click", function () { player.goToAct(i); });
        wrap.appendChild(p);
        return p;
      });
      container.appendChild(wrap);
    }

    btn.addEventListener("click", function () { player.toggle(); });
    slider.addEventListener("input", function () {
      player.pause();
      player.seekFrac(slider.value / 1000);
    });

    const refresh = function () {
      btn.textContent = player.playing ? "\u23F8 Pause" : "\u25B6 Play";
      if (!slider.matches(":active")) {
        slider.value = String(Math.round(1000 * player.t / player.duration));
      }
      time.textContent = player.t.toFixed(1) + " / " + player.duration.toFixed(0) + " s";
      spdBtns.forEach(function (b, i) {
        b.setAttribute("aria-pressed",
          Math.abs(speeds[i] - player.speed) < 1e-9 ? "true" : "false");
      });
      const ai = player.actAt(player.t);
      actPills.forEach(function (p, i) {
        p.classList.toggle("active", i === ai && player.playing);
        p.classList.toggle("done", i < ai);
      });
    };
    player.on("time", refresh);
    player.on("state", refresh);
    player.on("seek", refresh);

    // keyboard: space = play/pause, arrows = acts or seek
    document.addEventListener("keydown", function (ev) {
      if (ev.target && /INPUT|SELECT|TEXTAREA/.test(ev.target.tagName)) return;
      if (ev.code === "Space") {
        ev.preventDefault();
        player.toggle();
      } else if (ev.code === "ArrowRight" || ev.code === "ArrowLeft") {
        ev.preventDefault();
        if (player.acts.length) {
          const ai = player.actAt(player.t);
          player.goToAct(ai + (ev.code === "ArrowRight" ? 1 : -1));
        } else {
          player.seekTime(player.t + (ev.code === "ArrowRight" ? 5 : -5));
        }
      }
    });

    // reduced motion: start paused (caller decides initial render)
    if (reducedMotion) { /* keep paused */ }
    refresh();
    return { refresh, slider, btn };
  }

  // ---------- page chrome ----------
  const PAGES = [
    ["showcase.html", "Showcase"],
    ["experiment.html", "Experiment A\u2013D"],
    ["levels.html", "Levels & transfer"],
    ["manifold.html", "Manifold"],
    ["index.html", "Portal"],
  ];

  function header(current, subtitle) {
    const el = document.getElementById("topbar");
    if (!el) return;
    el.className = "topbar";
    el.innerHTML =
      "<h1>Auditory-feedback adaptation on timit-to-maeda</h1>" +
      "<span class='sub'>" + (subtitle || "") + "</span>" +
      "<nav>" + PAGES.map(function (p) {
        const cur = p[0] === current ? " aria-current='page'" : "";
        return "<a href='" + p[0] + "'" + cur + ">" + p[1] + "</a>";
      }).join("") + "</nav>";
  }

  function footer() {
    const el = document.getElementById("pagefooter");
    if (!el) return;
    el.innerHTML =
      "Data precomputed by <code>demos/generate_assets.py</code> from the engine at " +
      "\u03BA* = 25,154 (protocol 30/30/90/30, \u00B1125 mels on F1). " +
      "Plant: <a href='https://github.com/FBerthommier/timit-to-maeda'>timit-to-maeda</a> " +
      "(synthSYL + VLAM) \u00B7 paradigm: Elie, \u0160imko &amp; Turk, JASA 160, 2026 \u00B7 " +
      "reading: Berthommier, JEP-TALN-RECITAL 2024 \u00B7 human anchors: Zeng et al. 2025. " +
      "Keyboard: <span class='kbd'>space</span> play/pause \u00B7 " +
      "<span class='kbd'>&larr;</span><span class='kbd'>&rarr;</span> acts/seek.";
  }

  return {
    COLORS, reducedMotion, fmt, fmtSigned,
    fitCanvas, clear, line, band, dot, text, axes, gauges,
    audio, Player, attachControls, header, footer,
  };
})();
