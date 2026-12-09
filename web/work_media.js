/**
 * Agent World — Natural Creative Work Media Engine
 * 1. Procedural Hong Kong Indie / Cantopop Web Audio Synthesizer (zero external files, unique melody per work)
 * 2. Cantonese / Traditional Chinese Web Speech Aloud Reader (lyrics & prose)
 * 3. Generative Hong Kong Visual Artwork Canvas (Victoria Harbour skyline, neon, weather, tram/ferry)
 * 4. Clean Literary Markdown Formatter
 */

(function () {
  function hashStr(str) {
    let h = 2166136261 >>> 0;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  function makeRng(seed) {
    let s = seed >>> 0 || 12345;
    return () => {
      s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
      return s / 4294967296;
    };
  }

  // --- 1. Procedural Hong Kong Indie / Cantopop Ballad Synthesizer ---
  const SCALES = [
    { name: "G Major (維港民謠)", root: 196.0, intervals: [0, 2, 4, 7, 9, 12, 14, 16, 19], chords: [[0, 4, 7, 11], [7, 11, 14, 19], [9, 12, 16, 19], [5, 9, 12, 16]] },
    { name: "C Major (港島晴朗抒情)", root: 261.63, intervals: [0, 2, 4, 7, 9, 12, 14, 16], chords: [[0, 4, 7, 11], [9, 12, 16, 19], [5, 9, 12, 16], [7, 11, 14, 17]] },
    { name: "A Minor (霓虹夜雨粵語)", root: 220.0, intervals: [0, 3, 5, 7, 10, 12, 15, 17], chords: [[0, 3, 7, 10], [8, 12, 15, 19], [3, 7, 10, 14], [5, 8, 12, 15]] },
    { name: "D Major (天星渡輪日落)", root: 293.66, intervals: [0, 2, 4, 7, 9, 12, 14, 16], chords: [[0, 4, 7, 11], [7, 11, 14, 18], [9, 13, 16, 21], [5, 9, 12, 16]] },
  ];

  function semiToHz(root, semi) {
    return root * Math.pow(2, semi / 12);
  }

  class HKWorkAudio {
    constructor() {
      this.ctx = null;
      this.timer = null;
      this.playing = false;
      this.speaking = false;
      this.step = 0;
      this.totalSteps = 64;
      this.onUpdate = null;
    }

    describe(work) {
      const h = hashStr(`${work.id}|${work.title}|${work.author_name}`);
      const isMinor = /雨|風球|夜|深夜|簡樸房/.test(`${work.weather || ""}${work.title || ""}${work.author_estate || ""}`);
      const scale = isMinor ? SCALES[2] : SCALES[h % SCALES.length];
      const bpm = 74 + (h % 20);
      return { scale, bpm, seed: h };
    }

    stopMusic() {
      this.playing = false;
      if (this.timer) {
        clearInterval(this.timer);
        this.timer = null;
      }
      if (this.ctx) {
        try { this.ctx.close(); } catch {}
        this.ctx = null;
      }
      this.step = 0;
      if (this.onUpdate) this.onUpdate(this.status());
    }

    stopSpeech() {
      this.speaking = false;
      try {
        if (window.speechSynthesis) window.speechSynthesis.cancel();
      } catch {}
      if (this.onUpdate) this.onUpdate(this.status());
    }

    stopAll() {
      this.stopMusic();
      this.stopSpeech();
    }

    status() {
      return { playing: this.playing, speaking: this.speaking, step: this.step, totalSteps: this.totalSteps };
    }

    playMusic(work, onUpdate) {
      this.stopMusic();
      this.onUpdate = onUpdate || this.onUpdate;
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) {
        alert("瀏覽器不支援 Web Audio API");
        return;
      }

      const { scale, bpm, seed } = this.describe(work);
      const rng = makeRng(seed);
      // Pre-compose a structured 64-step (16-bar) Cantopop pentatonic melody
      const melody = [];
      let prevIdx = 2;
      for (let i = 0; i < this.totalSteps; i++) {
        const beatInBar = i % 4;
        if (beatInBar === 0 || rng() < 0.72) {
          const jump = Math.floor((rng() - 0.45) * 4);
          prevIdx = Math.max(0, Math.min(scale.intervals.length - 1, prevIdx + jump));
          melody.push(scale.intervals[prevIdx]);
        } else {
          melody.push(null); // musical rest
        }
      }

      const ctx = new AudioCtx();
      this.ctx = ctx;
      this.playing = true;
      this.step = 0;
      const stepMs = Math.round((60 / bpm / 2) * 1000); // eighth-note pulse

      const master = ctx.createGain();
      master.gain.value = 0.28;
      master.connect(ctx.destination);

      const playNote = (freq, durSec, type, vol, startDelay = 0) => {
        const now = ctx.currentTime + startDelay;
        const osc = ctx.createOscillator();
        const g = ctx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, now);
        g.gain.setValueAtTime(0.0001, now);
        g.gain.linearRampToValueAtTime(vol, now + 0.025);
        g.gain.exponentialRampToValueAtTime(0.0001, now + durSec);
        osc.connect(g);
        g.connect(master);
        osc.start(now);
        osc.stop(now + durSec + 0.04);
      };

      const tickNote = () => {
        if (!this.playing || !this.ctx) return;
        const i = this.step;
        const bar = Math.floor(i / 8);
        const chord = scale.chords[bar % scale.chords.length];
        const beatSec = stepMs / 1000;

        // Warm electric-piano chord pad on every new bar
        if (i % 8 === 0) {
          chord.forEach((semi, ci) => {
            playNote(semiToHz(scale.root * 0.5, semi), beatSec * 7.6, "triangle", 0.14, ci * 0.025);
          });
          // Soft bass note
          playNote(semiToHz(scale.root * 0.25, chord[0]), beatSec * 7.2, "sine", 0.22);
        }

        // Gentle arpeggio shimmer on off-beats
        if (i % 2 === 1) {
          const arpSemi = chord[(i >> 1) % chord.length];
          playNote(semiToHz(scale.root, arpSemi), beatSec * 2.2, "sine", 0.09);
        }

        // Lead Cantopop melody note
        const mSemi = melody[i % melody.length];
        if (mSemi !== null) {
          playNote(semiToHz(scale.root, mSemi), beatSec * 2.6, "triangle", 0.26);
          playNote(semiToHz(scale.root * 2, mSemi), beatSec * 1.4, "sine", 0.06);
        }

        this.step = (this.step + 1) % this.totalSteps;
        if (this.onUpdate) this.onUpdate(this.status());
      };

      tickNote();
      this.timer = setInterval(tickNote, stepMs);
    }

    speakWork(work, onUpdate) {
      this.onUpdate = onUpdate || this.onUpdate;
      if (!window.speechSynthesis) {
        alert("目前瀏覽器不支援語音朗讀功能");
        return;
      }
      this.stopSpeech();
      const plain = String(work.full_text || "")
        .replace(/^#+\s*/gm, "")
        .replace(/^>\s*/gm, "")
        .replace(/\*\*|\*|`|—+/g, "")
        .replace(/【|】/g, " ")
        .trim();
      const utter = new SpeechSynthesisUtterance(plain);
      const voices = window.speechSynthesis.getVoices() || [];
      const hkVoice =
        voices.find((v) => /zh[-_]HK/i.test(v.lang)) ||
        voices.find((v) => /zh[-_]TW/i.test(v.lang)) ||
        voices.find((v) => /zh/i.test(v.lang));
      if (hkVoice) utter.voice = hkVoice;
      utter.lang = hkVoice ? hkVoice.lang : "zh-HK";
      utter.rate = work.form_id === "cantopop_lyrics" ? 0.92 : 1.02;
      utter.onend = () => {
        this.speaking = false;
        if (this.onUpdate) this.onUpdate(this.status());
      };
      utter.onerror = () => {
        this.speaking = false;
        if (this.onUpdate) this.onUpdate(this.status());
      };
      this.speaking = true;
      if (this.onUpdate) this.onUpdate(this.status());
      window.speechSynthesis.speak(utter);
    }
  }

  // --- 2. Generative Hong Kong Visual Artwork Canvas ---
  function renderHKArtwork(canvas, work) {
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const w = canvas.width;
    const h = canvas.height;
    const rng = makeRng(hashStr(`${work.id}|${work.title}|${work.district}`));
    const hour = parseInt(String(work.time || "20:00").split(":")[0], 10) || 20;
    const isNight = hour >= 19 || hour < 6;
    const isDusk = hour >= 17 && hour < 19;
    const isRain = /雨|風球/.test(work.weather || "");

    // Sky gradient
    const sky = ctx.createLinearGradient(0, 0, 0, h * 0.68);
    if (isNight) {
      sky.addColorStop(0, "#020617");
      sky.addColorStop(0.6, "#1e1b4b");
      sky.addColorStop(1, "#312e81");
    } else if (isDusk) {
      sky.addColorStop(0, "#1e293b");
      sky.addColorStop(0.55, "#be185d");
      sky.addColorStop(1, "#f59e0b");
    } else {
      sky.addColorStop(0, "#0284c7");
      sky.addColorStop(1, "#bae6fd");
    }
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, w, h);

    // Stars or Symphony of Lights laser beams
    if (isNight) {
      for (let i = 0; i < 36; i++) {
        ctx.fillStyle = `rgba(255,255,255,${0.25 + rng() * 0.7})`;
        ctx.fillRect(rng() * w, rng() * h * 0.45, 1.5, 1.5);
      }
      // Symphony of Lights beams across Victoria Harbour
      const beamColors = ["rgba(56,189,248,0.22)", "rgba(192,132,252,0.22)", "rgba(251,191,36,0.18)"];
      for (let b = 0; b < 5; b++) {
        const bx = w * (0.15 + b * 0.18);
        ctx.strokeStyle = beamColors[b % beamColors.length];
        ctx.lineWidth = 6 + rng() * 8;
        ctx.beginPath();
        ctx.moveTo(bx, h * 0.65);
        ctx.lineTo(bx + (rng() - 0.5) * 140, 0);
        ctx.stroke();
      }
    }

    // Victoria Peak silhouette
    ctx.fillStyle = isNight ? "#0f172a" : "#1e3a5f";
    ctx.beginPath();
    ctx.moveTo(0, h * 0.68);
    ctx.quadraticCurveTo(w * 0.25, h * 0.34, w * 0.55, h * 0.55);
    ctx.quadraticCurveTo(w * 0.8, h * 0.38, w, h * 0.66);
    ctx.lineTo(w, h * 0.7);
    ctx.lineTo(0, h * 0.7);
    ctx.closePath();
    ctx.fill();

    // Hong Kong Skyscrapers (IFC / Bank of China / Kowloon skyline)
    const winColors = ["#fde047", "#38bdf8", "#f472b6", "#a7f3d0", "#ffffff"];
    for (let x = 8; x < w - 10; ) {
      const bw = 16 + Math.floor(rng() * 24);
      const bh = 36 + Math.floor(rng() * 78);
      const by = h * 0.68 - bh;
      ctx.fillStyle = isNight ? "#0b1220" : "#1e293b";
      ctx.fillRect(x, by, bw, bh);
      // Lit windows
      for (let wy = by + 5; wy < h * 0.66; wy += 7) {
        for (let wx = x + 3; wx < x + bw - 4; wx += 5) {
          if (rng() < (isNight ? 0.55 : 0.22)) {
            ctx.fillStyle = winColors[Math.floor(rng() * winColors.length)];
            ctx.fillRect(wx, wy, 2.5, 3.5);
          }
        }
      }
      x += bw + 3 + Math.floor(rng() * 6);
    }

    // Victoria Harbour water & reflections
    const sea = ctx.createLinearGradient(0, h * 0.68, 0, h);
    sea.addColorStop(0, isNight ? "#0f172a" : "#0369a1");
    sea.addColorStop(1, "#020617");
    ctx.fillStyle = sea;
    ctx.fillRect(0, h * 0.68, w, h * 0.32);
    for (let i = 0; i < 65; i++) {
      ctx.fillStyle = winColors[Math.floor(rng() * winColors.length)];
      ctx.globalAlpha = 0.28;
      ctx.fillRect(rng() * w, h * 0.7 + rng() * h * 0.27, 8 + rng() * 24, 2);
    }
    ctx.globalAlpha = 1;

    // Star Ferry silhouette on harbour
    const fx = w * (0.28 + rng() * 0.44);
    const fy = h * 0.81;
    ctx.fillStyle = "#f8fafc";
    ctx.fillRect(fx, fy - 7, 36, 7);
    ctx.fillStyle = "#047857";
    ctx.fillRect(fx - 3, fy, 42, 5);

    // Rain streaks if rainy
    if (isRain) {
      ctx.strokeStyle = "rgba(186,230,253,0.35)";
      ctx.lineWidth = 1;
      for (let r = 0; r < 60; r++) {
        const rx = rng() * w;
        const ry = rng() * h;
        ctx.beginPath();
        ctx.moveTo(rx, ry);
        ctx.lineTo(rx - 5, ry + 14);
        ctx.stroke();
      }
    }

    // Neon caption badge
    ctx.fillStyle = "rgba(2,6,23,0.68)";
    ctx.fillRect(10, h - 28, w - 20, 20);
    ctx.fillStyle = "#fde68a";
    ctx.font = "bold 11px sans-serif";
    ctx.fillText(`${work.form_icon || "🎨"} ${work.title} · ${work.district} (${work.time})`, 16, h - 14);
  }

  // --- 3. Clean Literary Markdown Renderer ---
  function escHtml(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function formatInline(line) {
    return escHtml(line)
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\*([^*]+)\*/g, "<em>$1</em>");
  }

  function renderWorkMarkdown(md) {
    const lines = String(md || "").split(/\r?\n/);
    const out = [];
    for (const raw of lines) {
      const line = raw.trim();
      if (!line) {
        out.push('<div style="height:6px"></div>');
      } else if (line.startsWith("# ")) {
        out.push(`<h2 class="work-h1">${formatInline(line.slice(2))}</h2>`);
      } else if (line.startsWith("## ")) {
        out.push(`<h3 class="work-h2">${formatInline(line.slice(3))}</h3>`);
      } else if (line.startsWith("### ")) {
        out.push(`<h4 class="work-h3">${formatInline(line.slice(4))}</h4>`);
      } else if (line.startsWith("> ")) {
        out.push(`<blockquote class="work-quote">${formatInline(line.slice(2))}</blockquote>`);
      } else if (line.startsWith("- ")) {
        out.push(`<div class="work-li">• ${formatInline(line.slice(2))}</div>`);
      } else if (line === "---") {
        out.push('<hr class="work-hr" />');
      } else {
        out.push(`<p class="work-p">${formatInline(line)}</p>`);
      }
    }
    return out.join("");
  }

  window.HKWorkMedia = {
    audio: new HKWorkAudio(),
    renderHKArtwork,
    renderWorkMarkdown,
  };
})();
