/* Orbit -- router and views. */

(function () {
  "use strict";

  /* ---- tiny DOM helper ------------------------------------------------ */

  function h(tag, props, kids) {
    var el = document.createElement(tag);
    if (props) {
      for (var k in props) {
        var v = props[k];
        if (v == null || v === false) continue;
        if (k === "class") el.className = v;
        else if (k === "text") el.textContent = v;
        else if (k === "html") el.innerHTML = v;
        else if (k.slice(0, 2) === "on") el.addEventListener(k.slice(2).toLowerCase(), v);
        else if (k === "dataset") for (var d in v) el.dataset[d] = v[d];
        else if (k === "style") el.style.cssText = v;
        else el.setAttribute(k, v === true ? "" : v);
      }
    }
    (kids || []).forEach(function (kid) {
      if (kid == null || kid === false) return;
      el.appendChild(typeof kid === "string" ? document.createTextNode(kid) : kid);
    });
    return el;
  }

  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); }

  function toast(message, kind) {
    var stack = document.getElementById("toasts");
    var el = h("div", { class: "toast " + (kind || ""), text: message });
    stack.appendChild(el);
    setTimeout(function () {
      el.style.transition = "opacity .3s";
      el.style.opacity = "0";
      setTimeout(function () { el.remove(); }, 320);
    }, kind === "error" ? 6000 : 3200);
  }

  /* ---- api ------------------------------------------------------------- */

  function request(path, options) {
    options = options || {};
    var init = { method: options.method || "GET", headers: {} };
    if (options.body !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(options.body);
    }
    return fetch(path, init).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        if (!response.ok) {
          var err = new Error(data.error || ("HTTP " + response.status));
          err.status = response.status;
          throw err;
        }
        return data;
      });
    });
  }

  var api = {
    status:     function () { return request("/api/status"); },
    newGame:    function (body) { return request("/api/game", { method: "POST", body: body }); },
    move:       function (id, uci) { return request("/api/game/" + id + "/move", { method: "POST", body: { uci: uci } }); },
    undo:       function (id) { return request("/api/game/" + id + "/undo", { method: "POST", body: {} }); },
    goto:       function (id, ply) { return request("/api/game/" + id + "/goto", { method: "POST", body: { ply: ply } }); },
    reviewGame: function (id) { return request("/api/game/" + id + "/review", { method: "POST", body: {} }); },
    flip:       function (id) { return request("/api/game/" + id + "/flip", { method: "POST", body: {} }); },
    engineMove: function (id) { return request("/api/game/" + id + "/engine", { method: "POST", body: {} }); },
    resign:     function (id) { return request("/api/game/" + id + "/resign", { method: "POST", body: {} }); },
    pgn:        function (id) { return request("/api/game/" + id + "/pgn"); },
    analyse:    function (body) { return request("/api/analyse", { method: "POST", body: body }); },
    patterns:   function (q) { return request("/api/patterns" + q); },
    drillNext:  function (q) { return request("/api/drill/next" + q); },
    attempt:    function (body) { return request("/api/drill/attempt", { method: "POST", body: body }); },
    schedule:   function (body) { return request("/api/drill/schedule", { method: "POST", body: body }); },
    hint:       function (fen) { return request("/api/drill/hint", { method: "POST", body: { fen: fen } }); },
    candidates: function (fen, ucis) {
      return request("/api/candidates", { method: "POST", body: { fen: fen, ucis: ucis } });
    },
    explorer:   function (moves, source) {
      return request("/api/explorer", {
        method: "POST", body: { moves: moves, source: source || "", player: app.player }
      });
    },
    mastersLibrary: function (q) { return request("/api/masters/library" + (q || "")); },
    mastersRosters: function () { return request("/api/masters/rosters"); },
    endgames:   function () { return request("/api/endgames"); },
    evalScale:  function () { return request("/api/evalscale"); },
    ratings:         function (q) { return request("/api/ratings" + q); },
    ratingsCalc:     function (body) { return request("/api/ratings/calc", { method: "POST", body: body }); },
    competeGuide:    function () { return request("/api/compete/guide"); },
    study:      function (id, player) {
      return request("/api/masters/game/" + encodeURIComponent(id) + "/study"
        + (player ? "?player=" + encodeURIComponent(player) : ""));
    },
    mastersFetch:   function (body) {
      return request("/api/masters/fetch", { method: "POST", body: body });
    },
    mastersGames:   function (q) { return request("/api/masters/games" + (q || "")); },
    mastersGame:    function (id) { return request("/api/masters/game/" + encodeURIComponent(id)); },
    mastersForget:  function (player) {
      return request("/api/masters/" + encodeURIComponent(player), { method: "DELETE" });
    },
    explorerSummary: function () { return request("/api/explorer/summary" + playerQuery()); },
    openingDamage:   function (q) { return request("/api/openings/damage" + q); },
    glossary:        function (q) { return request("/api/glossary" + q); },
    glossaryExamples: function (motif, q) {
      return request("/api/glossary/examples?motif=" + encodeURIComponent(motif) + (q || ""));
    },
    progress:        function (q) { return request("/api/progress" + q); },
    coach:           function (q) { return request("/api/coach" + q); },
    course:          function (q) { return request("/api/course" + q); },
    markLesson:      function (body) {
      return request("/api/course/lesson", { method: "POST", body: body });
    },
    games:      function (q) { return request("/api/games" + q); },
    game_:      function (id) { return request("/api/games/" + encodeURIComponent(id) + playerQuery()); },
    importer:   function (body) { return request("/api/import", { method: "POST", body: body }); },
    importPgn:  function (body) { return request("/api/import/pgn", { method: "POST", body: body }); },
    job:        function (id) { return request("/api/jobs/" + id); },
    stars:      function () { return request("/api/stars" + playerQuery()); },
    starsFor:   function (id) { return request("/api/stars/" + encodeURIComponent(id)); },
    toggleStar: function (body) {
      return request("/api/stars/toggle", { method: "POST", body: body });
    },
    starNote:   function (body) {
      return request("/api/stars/note", { method: "POST", body: body });
    },
    openingNames: function () {
      return request("/api/reference/openings", { method: "POST", body: {} });
    },
    cancelJob:  function (id) { return request("/api/jobs/" + id + "/cancel", { method: "POST", body: {} }); }
  };

  /* ---- app state -------------------------------------------------------- */

  /* Reset on reload by design: this is "how am I doing right now", not a
     statistic worth persisting. */
  var app = { status: null, player: null,
              session: { done: 0, passed: 0, hinted: 0, log: [] } };
  // Remembered between visits, so the first draw asks for the right person
  // rather than for everybody and then again for you.
  try { app.player = localStorage.getItem("orbit-player") || null; } catch (e) {}

  function setPlayer(id) {
    app.player = id || null;
    try {
      if (id) localStorage.setItem("orbit-player", id);
      else localStorage.removeItem("orbit-player");
    } catch (e) {}
    if (app.status) renderPlayerPicker(app.status.corpus.players);
  }

  /* Endings, master games and blind reviews. Losing one of these to a dropped
     request is not worth interrupting anybody for. */
  function logPractice(entry) {
    if (!training.hasProfile()) return;
    entry.player = app.player;
    request("/api/practice", { method: "POST", body: entry }).catch(function () {});
  }

  function playerQuery(extra) {
    var parts = [];
    if (app.player) parts.push("player=" + encodeURIComponent(app.player));
    (extra || []).forEach(function (p) { parts.push(p); });
    return parts.length ? "?" + parts.join("&") : "";
  }

  function formatDuration(seconds) {
    if (seconds < 60) return Math.max(1, Math.round(seconds)) + "s";
    var m = Math.floor(seconds / 60), sec = Math.round(seconds % 60);
    return m + "m" + (sec ? " " + sec + "s" : "");
  }

  function plural(n, one, many) {
    return n + " " + (n === 1 ? one : (many || one + "s"));
  }

  /* A board whose session the server has forgotten -- almost always because it
     was restarted -- should quietly rebuild itself rather than sit there dead. */
  function gone(err, restart) {
    if (err && err.status === 410) {
      toast("That board was reset by a server restart. Starting a fresh one.");
      restart();
      return true;
    }
    return false;
  }

  /* View-level shortcuts stand down while the user is typing, or while the
     board itself has focus and is using the arrow keys for its own cursor. */
  function typingOrOnBoard() {
    var el = document.activeElement;
    if (!el) return false;
    var tag = el.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
    return !!(el.closest && el.closest(".board"));
  }

  function engineOn() { return !!(app.status && app.status.engine && app.status.engine.available); }

  /* Centipawns in, pawns out, the sign following the chosen perspective: in
     White's view "+1.20" is White a pawn and a bit up; in Black's it is Black.
     "#3" is mate in three for the side the sign favours, and a bare "#" is a
     mate already on the board. */
  function povCp(cp) { return settings.pov === "black" ? -cp : cp; }

  function formatEval(cp) {
    var v = povCp(cp);
    if (Math.abs(v) >= 9000) {
      var mate = 10000 - Math.abs(v);
      return mate <= 0 ? "#" : (v > 0 ? "#" : "#-") + mate;
    }
    var pawns = v / 100;
    return (pawns > 0 ? "+" : "") + pawns.toFixed(2);
  }

  /* Which side a score favours. Deliberately blind to perspective: a chip is
     shaded like the side that is better, so flipping to Black's view changes
     what the numbers say and never what the colours mean. */
  function evalSide(cp) {
    if (cp == null || Math.abs(cp) < 30) return "level";
    return cp > 0 ? "white" : "black";
  }

  /* ---- settings ---------------------------------------------------------- */

  /* Square colours are chosen in pairs so the light square stays light enough
     for a dark piece and the dark square stays dark enough for a light one --
     the pieces are a fixed near-white and near-black, so the board has to make
     room for both. */
  var BOARD_THEMES = [
    { id: "tournament", name: "Tournament", light: "#DEDBC3", dark: "#56744A" },
    { id: "walnut",     name: "Walnut",     light: "#E9D6B4", dark: "#9A6B45" },
    { id: "slate",      name: "Slate",      light: "#D9DFE6", dark: "#5C7492" },
    { id: "ink",        name: "Ink",        light: "#D9D8D4", dark: "#575754" },
    { id: "marine",     name: "Marine",     light: "#DAE7E3", dark: "#48796D" },
    { id: "clay",       name: "Clay",       light: "#E7D9CE", dark: "#8C5F55" }
  ];

  var DEFAULTS = {
    board: "tournament",
    coords: "inside",     // inside | off
    sound: true,
    animate: true,
    playEval: false,      // the score during a game is the answer, so: opt in
    shortlist: false,     // collect candidate moves before committing to one
    // Scores are White-relative, the convention every chess site uses: + means
    // White is better. "black" flips the sign on every number Orbit prints; the
    // eval bar and the graph picture both sides at once and stay as they are.
    pov: "white",
    // Per board: { eval, lines, multipv }. Anything missing falls back to
    // ENGINE_DEFAULTS, so a board added later needs no migration.
    engine: {}
  };

  var settings = (function () {
    var saved = {};
    try { saved = JSON.parse(localStorage.getItem("orbit-settings") || "{}"); } catch (e) {}
    var out = {};
    for (var k in DEFAULTS) out[k] = saved[k] === undefined ? DEFAULTS[k] : saved[k];
    return out;
  })();

  function saveSettings() {
    try { localStorage.setItem("orbit-settings", JSON.stringify(settings)); } catch (e) {}
    applySettings();
  }

  function applySettings() {
    var theme = BOARD_THEMES.filter(function (t) { return t.id === settings.board; })[0]
      || BOARD_THEMES[0];
    var root = document.documentElement;
    root.style.setProperty("--sq-light", theme.light);
    root.style.setProperty("--sq-dark", theme.dark);
    root.dataset.coords = settings.coords;
    root.dataset.animate = settings.animate ? "on" : "off";
    Sound.enabled = !!settings.sound;
  }

  /* ---- sound ------------------------------------------------------------- */

  /* Synthesised rather than sampled: three short tones need no assets, no
     network, and no licence, and a move click is not the kind of sound anyone
     wants to wait on. Created lazily because browsers refuse an AudioContext
     before the first gesture. */
  var Sound = {
    enabled: true,
    ctx: null,
    ready: function () {
      if (!this.enabled) return null;
      if (!this.ctx) {
        var AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) { this.enabled = false; return null; }
        try { this.ctx = new AC(); } catch (e) { this.enabled = false; return null; }
      }
      if (this.ctx.state === "suspended") this.ctx.resume();
      return this.ctx;
    },
    blip: function (freq, ms, type, gain) {
      var ctx = this.ready();
      if (!ctx) return;
      var osc = ctx.createOscillator();
      var amp = ctx.createGain();
      osc.type = type || "triangle";
      osc.frequency.setValueAtTime(freq, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(freq * 0.72, ctx.currentTime + ms / 1000);
      amp.gain.setValueAtTime(0.0001, ctx.currentTime);
      amp.gain.exponentialRampToValueAtTime(gain || 0.16, ctx.currentTime + 0.008);
      amp.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + ms / 1000);
      osc.connect(amp); amp.connect(ctx.destination);
      osc.start(); osc.stop(ctx.currentTime + ms / 1000 + 0.02);
    },
    move:    function () { this.blip(320, 70, "triangle", 0.13); },
    capture: function () { this.blip(180, 110, "sawtooth", 0.11); },
    check:   function () { var s = this; s.blip(520, 70, "square", 0.09);
                           setTimeout(function () { s.blip(700, 90, "square", 0.09); }, 80); },
    win:     function () { var s = this; [523, 659, 784].forEach(function (f, i) {
                             setTimeout(function () { s.blip(f, 130, "triangle", 0.1); }, i * 110); }); },
    lose:    function () { this.blip(196, 220, "sine", 0.1); }
  };

  /* Play the right sound for a position change, from what the board reports. */
  function soundFor(prev, next) {
    if (!next || !next.lastMove) return;
    if (prev && prev.fen === next.fen) return;
    if (next.outcome) { Sound[next.outcome.winner ? "win" : "lose"](); return; }
    if (next.check) { Sound.check(); return; }
    // A capture shows up as one fewer piece on the board.
    var count = function (fen) { return (fen.split(" ")[0].match(/[a-zA-Z]/g) || []).length; };
    if (prev && prev.fen && count(next.fen) < count(prev.fen)) Sound.capture();
    else Sound.move();
  }

  function openSettings() {
    var dlg = document.getElementById("settings");
    var body = document.getElementById("settings-body");
    clear(body);

    body.appendChild(h("div", { class: "set-group" }, [
      h("div", { class: "set-label", text: "Board" }),
      h("div", { class: "swatches" }, BOARD_THEMES.map(function (t) {
        return h("button", {
          class: "swatch", type: "button", title: t.name,
          "aria-pressed": settings.board === t.id ? "true" : "false",
          onclick: function () { settings.board = t.id; saveSettings(); openSettings(); }
        }, [
          h("span", { class: "sw-grid" }, [
            h("i", { style: "background:" + t.light }), h("i", { style: "background:" + t.dark }),
            h("i", { style: "background:" + t.dark }), h("i", { style: "background:" + t.light })
          ]),
          h("span", { class: "sw-name", text: t.name })
        ]);
      }))
    ]));

    body.appendChild(toggleRow("Coordinates", "Rank and file letters on the board",
      settings.coords === "inside", function (on) {
        settings.coords = on ? "inside" : "off"; saveSettings();
      }));

    body.appendChild(toggleRow("Move sounds", "Short synthesised tones, no files to load",
      settings.sound, function (on) {
        settings.sound = on; saveSettings(); if (on) Sound.move();
      }));

    body.appendChild(toggleRow("Animate moves", "Slide pieces instead of jumping",
      settings.animate, function (on) { settings.animate = on; saveSettings(); }));

    body.appendChild(toggleRow("Shortlist before answering",
      "In drills, collect the moves you are considering and commit to the list. Slower, and the point",
      settings.shortlist, function (on) {
        settings.shortlist = on; saveSettings();
        if (location.hash.indexOf("drills") >= 0) route();
      }));

    body.appendChild(toggleRow("Evaluation while playing",
      "Show the running score during a game. It is the answer, so it is off by default",
      engineSetting("play", "eval"), function (on) {
        setEngineSetting("play", "eval", on);
        liveKits.slice().forEach(function (kit) { kit.redraw(); kit.refresh(0); });
      }));

    body.appendChild(toggleRow("Scores from Black\u2019s side",
      "Flip the sign on every evaluation, so + means Black is better. White\u2019s side is the convention on every chess site",
      settings.pov === "black", function (on) { setPov(on ? "black" : "white"); }));

    if (typeof dlg.showModal === "function") dlg.showModal();
    else dlg.setAttribute("open", "");
  }

  function toggleRow(label, note, on, onChange) {
    var btn = h("button", {
      class: "toggle", type: "button", role: "switch",
      "aria-checked": on ? "true" : "false",
      onclick: function () {
        var next = btn.getAttribute("aria-checked") !== "true";
        btn.setAttribute("aria-checked", next ? "true" : "false");
        onChange(next);
      }
    }, [h("span", { class: "knob" })]);
    return h("div", { class: "set-row" }, [
      h("div", null, [
        h("div", { class: "set-name", text: label }),
        h("div", { class: "note", text: note })
      ]),
      btn
    ]);
  }

  /* ---- shared widgets ---------------------------------------------------- */

  function boardShell(opts) {
    opts = opts || {};
    var boardEl = h("div");
    var wrap = h("div", { class: "board-wrap" }, [boardEl]);
    var bits = [];
    var bar = null;
    if (opts.evalbar) {
      var fill = h("div", { class: "fill" });
      var num = h("div", { class: "num" });
      bar = h("div", { class: "evalbar" }, [
        fill,
        h("div", { class: "tick", style: "top:25%" }),
        h("div", { class: "mid" }),
        h("div", { class: "tick", style: "top:75%" }),
        num
      ]);
      bar._fill = fill;
      bar._num = num;
      bits.push(bar);
    }
    bits.push(wrap);
    var col = h("div", { class: "board-col" }, bits);
    return { col: col, boardEl: boardEl, evalbar: bar };
  }

  function setEvalBar(bar, whitePct, orientation, cp) {
    if (!bar) return;
    var pct = Math.max(0, Math.min(100, whitePct));
    var flipped = orientation === "black";
    bar.dataset.flipped = flipped ? "true" : "false";
    bar._fill.style.height = pct + "%";
    if (bar._num) {
      var whiteLeads = pct >= 50;
      // Pawns, like every other score on the page. The end of the bar it sits
      // on already says whose they are, so it carries no sign.
      var mate = cp == null ? null : 10000 - Math.abs(cp);
      bar._num.textContent = cp == null ? Math.round(whiteLeads ? pct : 100 - pct)
        : Math.abs(cp) >= 9000 ? (mate <= 0 ? "#" : "M" + mate)
        : (Math.abs(cp) / 100).toFixed(1);
      bar._num.dataset.side = whiteLeads ? "white" : "black";
      // The leader's end of the bar is the bottom, unless the board is flipped.
      bar._num.dataset.at = whiteLeads !== flipped ? "bottom" : "top";
    }
    bar.title = cp == null
      ? "White " + Math.round(pct) + "% win probability"
      : evalVerdict(cp).text + " (" + formatEval(cp) + ") \u00b7 White "
        + Math.round(pct) + "% to win";
  }

  /* One dot per answered card. `log` holds "pass" / "fail" / "hinted". */
  function sessionStrip(pending) {
    var dots = app.session.log.map(function (result) {
      return h("i", { class: result });
    });
    dots.push(h("i", { class: "now" }));
    for (var i = 1; i < (pending || 0); i += 1) dots.push(h("i", null));
    return h("div", { class: "session-strip" }, dots);
  }

  /* "2nd", "3rd", "11th" -- the ordinal a scoresheet would use. */
  function nth(n) {
    var mod100 = n % 100;
    if (mod100 >= 11 && mod100 <= 13) return "th";
    return ["th", "st", "nd", "rd"][n % 10] || "th";
  }

  /* `evals` is ply -> centipawns after that move, White-relative. Sparse by
     design: it fills in as you step through a game and fills in wholesale when
     the game is analysed, and a move with no score simply shows none. */
  /* Centipawns are White-relative everywhere in Orbit -- the engine wrapper
     calls `.white()` before storing them -- so a positive number always means
     White, whoever is to move. That is the convention every chess site uses and
     the one people read without thinking. */
  function evalVerdict(cp) {
    if (cp == null) return { text: "Not evaluated", side: null };
    if (Math.abs(cp) >= 9000) {
      var mate = 10000 - Math.abs(cp);
      var who = cp > 0 ? "White" : "Black";
      return { text: mate <= 0 ? "Checkmate \u2014 " + who + " wins"
                               : "Mate in " + mate + " for " + who,
               side: cp > 0 ? "white" : "black" };
    }
    var lead = cp > 0 ? "White" : "Black";
    var size = Math.abs(cp);
    if (size < 30) return { text: "Level", side: null };
    if (size < 90) return { text: lead + " is slightly better", side: lead.toLowerCase() };
    if (size < 250) return { text: lead + " is better", side: lead.toLowerCase() };
    if (size < 600) return { text: lead + " is winning", side: lead.toLowerCase() };
    return { text: lead + " is completely winning", side: lead.toLowerCase() };
  }

  /* The score, big enough to read at a glance, with a sentence under it --
     "+1.24" means nothing to a beginner and "White is better" means nothing
     precise to anyone else, so both are shown. */
  function evalReadout(opts) {
    opts = opts || {};
    var num = h("div", { class: "ev-num mono", text: "\u2014" });
    var say = h("div", { class: "ev-say", text: "Waiting for the engine\u2026" });
    var meta = h("span", {
      class: "mono note",
      style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0"
    });
    var panel = h("div", { class: "panel eval-panel" }, [
      h("header", null, [opts.title || "Evaluation", meta]),
      h("div", { class: "body" }, [num, say])
    ]);
    panel.set = function (cp, note) {
      var verdict = evalVerdict(cp);
      num.textContent = cp == null ? "\u2014" : formatEval(cp);
      num.dataset.side = verdict.side || "level";
      say.textContent = verdict.text;
      meta.textContent = note || "";
    };
    panel.thinking = function () {
      say.textContent = "Thinking\u2026";
      meta.textContent = "";
    };
    panel.unavailable = function (why) {
      num.textContent = "\u2014";
      num.dataset.side = "level";
      say.textContent = why;
      meta.textContent = "";
    };
    return panel;
  }

  /* ====================================================================== */
  /* the engine beside a board                                               */
  /* ====================================================================== */

  /* What each board shows until someone changes it. The exploring boards open
     with everything on; the ones where the engine's answer is the thing being
     tested -- a game, an ending held against the engine, a master game being
     guessed through -- open with it off, one click away. */
  var ENGINE_DEFAULTS = {
    analysis: { eval: true,  lines: true,  multipv: 3 },
    openings: { eval: true,  lines: true,  multipv: 3 },
    review:   { eval: true,  lines: false, multipv: 3 },
    play:     { eval: false, lines: false, multipv: 3 },
    endgames: { eval: false, lines: false, multipv: 3 },
    study:    { eval: false, lines: false, multipv: 3 }
  };

  function engineSetting(view, key) {
    var saved = (settings.engine || {})[view] || {};
    if (saved[key] !== undefined) return saved[key];
    // Play's score had a switch of its own before every board had one.
    if (view === "play" && key === "eval") return !!settings.playEval;
    return (ENGINE_DEFAULTS[view] || ENGINE_DEFAULTS.analysis)[key];
  }

  function setEngineSetting(view, key, value) {
    var all = {};
    for (var k in (settings.engine || {})) all[k] = settings.engine[k];
    var mine = {};
    for (var j in (all[view] || {})) mine[j] = all[view][j];
    mine[key] = value;
    all[view] = mine;
    settings.engine = all;
    if (view === "play" && key === "eval") settings.playEval = !!value;
    saveSettings();
  }

  /* Every mounted engine panel, so a change of perspective repaints the one on
     screen in place. Re-routing would throw away the position being studied. */
  var liveKits = [];

  function setPov(side) {
    if (settings.pov === side) return;
    settings.pov = side;
    saveSettings();
    liveKits.slice().forEach(function (kit) { kit.redraw(); });
  }

  /* A score belongs to a position, not to a place in a list. Keying on the
     first four FEN fields -- placement, side to move, castling, en passant --
     means a score survives rewinding and playing something else, transpositions
     share one, and a number can never sit beside a move it was not computed for. */
  function posKey(fen) { return fen.split(" ").slice(0, 4).join(" "); }

  /* The bands come from the server, so a live mark and a stored review cannot
     disagree about where a mistake starts. "good" is a band, not a mark. */
  function classifyLoss(lost, scale) {
    for (var i = 0; i < scale.bands.length; i += 1) {
      if (lost >= scale.bands[i].lost) {
        return GLYPH[scale.bands[i].severity] ? scale.bands[i].severity : null;
      }
    }
    return null;
  }

  function loadScale(done) {
    if (app.scale) { done(); return; }
    if (app.scaleWaiters) { app.scaleWaiters.push(done); return; }
    app.scaleWaiters = [done];
    api.evalScale().then(function (scale) {
      app.scale = scale;
      var waiting = app.scaleWaiters || [];
      app.scaleWaiters = null;
      waiting.forEach(function (fn) { fn(); });
    }).catch(function () { app.scaleWaiters = null; });
  }

  /* A principal variation with its move numbers, the way it would be written. */
  function pvKids(fen, sans) {
    var parts = fen.split(" ");
    var white = parts[1] === "w";
    var number = parseInt(parts[5], 10) || 1;
    var out = [];
    (sans || []).forEach(function (san, i) {
      var label = white ? number + ". " : (i === 0 ? number + "\u2026 " : "");
      if (!white) number += 1;
      white = !white;
      out.push(i === 0
        ? h("b", { text: label + san })
        : document.createTextNode(" " + label + san));
    });
    return out;
  }

  /* A score beside a move: shaded like the side that is better, signed for the
     chosen perspective, and on hover it says what the move itself gave away. */
  function evalChip(cp, mark) {
    var title = evalVerdict(cp).text;
    if (mark && mark.severity && mark.lostPct != null) {
      title += " \u00b7 this move gave away " + mark.lostPct + " win%";
    }
    return h("span", { class: "mv-ev ev-chip", "data-side": evalSide(cp),
                       text: formatEval(cp), title: title });
  }

  /* Swap a move list in place. A repaint that only added scores keeps the
     reader's scroll; one that moved the cursor follows the cursor. */
  function swapMoveList(host, panel, at) {
    var old = host.querySelector(".moves");
    var keep = old && host._at === at ? old.scrollTop : null;
    clear(host);
    host.appendChild(panel);
    host._at = at;
    var grid = panel.querySelector(".moves");
    if (grid && keep != null) setTimeout(function () { grid.scrollTop = keep; }, 0);
  }

  /* One engine controller per board.

     Each board that wanted the engine used to carry its own copy of the same
     sixty lines, and the copies had drifted: Analysis scored moves by their
     place in the list, so rewinding and playing something else left the old
     numbers beside the new moves; Openings, Endgames and Study never asked at
     all; Review went blank on any game imported without evaluations.

     The view supplies `position()` -- what is on the board, the moves that led
     there, whether the engine may be asked right now -- and places the three
     elements it gets back: a toolbar, the score, the best moves. The engine is
     a single shared process, so the order is strict: the position on screen
     first, then whatever the view wants priced, then the other moves in the
     list, nearest the cursor first, each abandoned the moment anything newer
     is asked. */
  function engineKit(opts) {
    var view = opts.view;
    var cache = {};           // posKey -> { cp, win, uci, san, depth }; win is White's %
    var linesCache = {};      // posKey|count -> analyse payload
    var seq = 0, sweepSeq = 0, timer = null, dead = false;
    var baseArrows = [];
    var shown = null;         // { fen, data } behind the lines on screen
    var drawnAs = null;

    var readout = evalReadout({});
    var depthNote = h("span", { class: "hnote mono" });
    var linesBody = h("div", { class: "body tight" }, [
      h("p", { class: "note pad", text: "\u2026" })
    ]);
    var linesPanel = h("div", { class: "panel engine-lines" }, [
      h("header", null, [
        "Best moves", depthNote,
        h("button", {
          class: "tiny ghost", type: "button", text: "Deeper",
          title: "Search this position for longer",
          onclick: function () { clearTimeout(timer); run(4.0); }
        })
      ]),
      linesBody
    ]);
    var toolbar = h("div", { class: "engine-bar" });

    var kit = {
      toolbar: toolbar,
      readout: readout,
      linesPanel: linesPanel,
      refresh: refresh,
      redraw: redraw,
      stop: stop,
      restoreArrows: restoreArrows,
      showsEval: function () { return engineOn() && !!engineSetting(view, "eval"); },
      showsLines: function () { return engineOn() && !!engineSetting(view, "lines"); },
      evals: evals,
      marks: marks,
      evalAt: function (fen) {
        var c = fen && cache[posKey(fen)];
        return c ? c.cp : null;
      },
      cached: function (fen) { return (fen && cache[posKey(fen)]) || null; },
      seed: function (fen, cp, win) {
        if (!fen || cp == null || win == null) return;
        var key = posKey(fen);
        if (!cache[key]) cache[key] = { cp: cp, win: win, depth: 0 };
      }
    };
    liveKits.push(kit);
    drawToolbar();
    applyVisibility();
    loadScale(function () { if (!dead && opts.onUpdate) opts.onUpdate(); });
    return kit;

    function stop() {
      dead = true;
      clearTimeout(timer);
      seq += 1;
      sweepSeq += 1;
      var i = liveKits.indexOf(kit);
      if (i >= 0) liveKits.splice(i, 1);
    }

    function setArrows(list) {
      baseArrows = list;
      opts.board.drawArrows(list);
    }

    function restoreArrows() { opts.board.drawArrows(baseArrows); }

    function arrowFor(uci, rank) {
      return {
        from: uci.slice(0, 2), to: uci.slice(2, 4),
        width: rank === 0 ? 0.17 : 0.11,
        opacity: rank === 0 ? 0.85 : rank === 1 ? 0.5 : 0.35
      };
    }

    /* ---- the toolbar ------------------------------------------------- */

    function drawToolbar() {
      var signature = [
        app.status ? (engineOn() ? "on" : "off") : "?",
        engineSetting(view, "eval"), engineSetting(view, "lines"),
        engineSetting(view, "multipv"), settings.pov
      ].join("|");
      if (signature === drawnAs) return;
      drawnAs = signature;
      clear(toolbar);
      if (app.status && !engineOn()) {
        toolbar.appendChild(h("span", { class: "eb-off",
          text: "No engine found \u2014 install Stockfish and restart Orbit for scores and best moves." }));
        return;
      }
      toolbar.appendChild(switchButton("Evaluation", "eval",
        "The score of this position, and of every move in the list"));
      toolbar.appendChild(switchButton("Best moves", "lines",
        "The engine's top choices, drawn on the board as arrows"));
      var lines = !!engineSetting(view, "lines");
      var count = engineSetting(view, "multipv");
      toolbar.appendChild(h("span", { class: "eb-group" }, [
        h("span", { class: "eb-label", text: "Lines" }),
        h("span", { class: "seg" }, [1, 2, 3, 5].map(function (n) {
          return h("button", {
            type: "button", text: String(n), disabled: !lines,
            "aria-pressed": count === n ? "true" : "false",
            title: n === 1 ? "Just the best move" : "The best " + n + " moves",
            onclick: function () {
              setEngineSetting(view, "multipv", n);
              drawToolbar();
              refresh(0);
            }
          });
        }))
      ]));
      toolbar.appendChild(h("span", { class: "eb-group" }, [
        h("span", { class: "eb-label", text: "Perspective" }),
        h("span", { class: "seg" }, ["white", "black"].map(function (side) {
          return h("button", {
            type: "button", text: side === "white" ? "White" : "Black",
            "aria-pressed": settings.pov === side ? "true" : "false",
            title: side === "white"
              ? "+ means White is better \u2014 the convention on every chess site"
              : "+ means Black is better",
            onclick: function () { setPov(side); }
          });
        }))
      ]));
    }

    function switchButton(label, key, title) {
      var on = !!engineSetting(view, key);
      return h("button", {
        class: "eb-switch", type: "button", title: title,
        "aria-pressed": on ? "true" : "false",
        onclick: function () {
          setEngineSetting(view, key, !on);
          drawToolbar();
          applyVisibility();
          refresh(0);
          if (opts.onUpdate) opts.onUpdate();
        }
      }, [h("span", { class: "dot" }), document.createTextNode(label)]);
    }

    function applyVisibility() {
      var pos = opts.position();
      var quiet = !pos || pos.quiet;
      var ev = engineOn() && !!engineSetting(view, "eval") && !quiet;
      var ln = engineOn() && !!engineSetting(view, "lines") && !quiet;
      readout.hidden = !ev;
      linesPanel.hidden = !ln;
      if (opts.col) opts.col.dataset.evalbar = ev ? "on" : "off";
      if (!ln) setArrows([]);
    }

    /* ---- asking ------------------------------------------------------ */

    function refresh(delay) {
      if (dead) return;
      clearTimeout(timer);
      // Old arrows on a new position point at squares that no longer mean
      // anything, so they go now rather than when the new answer lands.
      setArrows([]);
      applyVisibility();
      // Short enough not to be felt, long enough that stepping through five
      // moves asks about the fifth rather than queueing all of them.
      timer = setTimeout(function () { run(); }, delay == null ? 140 : delay);
    }

    function run(movetime) {
      if (dead) return;
      var mine = ++seq;
      sweepSeq += 1;
      // Status arrives after the first render. Until it does, whether there is
      // an engine at all is unknown, which is not the same as "no".
      if (!app.status) {
        timer = setTimeout(function () { run(movetime); }, 400);
        return;
      }
      drawToolbar();
      applyVisibility();
      var pos = opts.position();
      if (!pos || pos.quiet || !engineOn()) return;
      var wantEval = !!engineSetting(view, "eval");
      var wantLines = !!engineSetting(view, "lines");
      if (!wantEval && !wantLines) return;

      if (pos.gameOver) {
        setArrows([]);
        readout.unavailable(pos.gameOver);
        clear(linesBody);
        linesBody.appendChild(h("p", { class: "note pad", text: "Game over \u2014 nothing left to suggest." }));
        if (wantEval) sweep(pos, mine);
        return;
      }
      // The engine is choosing a move for the game. A question now would queue
      // behind that search and describe a position that is about to be gone.
      if (pos.busy) {
        setArrows([]);
        if (wantEval) readout.thinking();
        clear(linesBody);
        linesBody.appendChild(h("p", { class: "note pad", text: "Waiting for the other move\u2026" }));
        return;
      }

      var key = posKey(pos.fen);
      var count = wantLines ? engineSetting(view, "multipv") : 1;
      var hit = !movetime && (wantLines ? linesCache[key + "|" + count] : cache[key]);
      if (hit) {
        paint(pos, wantLines ? hit : null);
        after(pos, mine);
        return;
      }

      if (wantEval) readout.thinking();
      if (wantLines) {
        depthNote.textContent = "";
        clear(linesBody);
        linesBody.appendChild(h("p", { class: "note pad" }, [
          h("span", { class: "spinner" }), " thinking\u2026"
        ]));
      }
      api.analyse({ fen: pos.fen, movetime: movetime || 1.0, multipv: count })
        .then(function (data) {
          if (dead || mine !== seq) return;
          store(pos.fen, data);
          if (data.gameOver) {
            clear(linesBody);
            linesBody.appendChild(h("p", { class: "note pad", text: "Game over \u2014 nothing left to suggest." }));
            paint(pos, null);
            after(pos, mine);
            return;
          }
          if (!(data.lines || []).length) {
            readout.unavailable("The engine returned nothing for this position.");
            return;
          }
          if (wantLines) linesCache[key + "|" + count] = data;
          paint(pos, wantLines ? data : null);
          after(pos, mine);
        })
        .catch(function (err) {
          if (dead || mine !== seq) return;
          readout.unavailable(err.message);
          clear(linesBody);
          linesBody.appendChild(h("p", { class: "note pad", text: err.message }));
        });
    }

    function store(fen, data) {
      var key = posKey(fen);
      var entry;
      if (data.gameOver) {
        if (data.cp == null) return;
        entry = { cp: data.cp, win: data.whiteWinPct, depth: 99 };
      } else {
        var top = (data.lines || [])[0];
        if (!top) return;
        entry = {
          cp: top.cp, win: data.turn === "white" ? top.winPct : 100 - top.winPct,
          uci: top.uci, san: top.san, depth: data.depth || 0
        };
      }
      // A deeper search replaces a shallower one, never the other way round.
      if (!cache[key] || (cache[key].depth || 0) <= entry.depth) cache[key] = entry;
    }

    function paint(pos, data) {
      var entry = cache[posKey(pos.fen)];
      if (engineSetting(view, "eval") && entry) {
        readout.set(entry.cp, noteFor(pos, entry));
        setEvalBar(opts.evalbar, entry.win, pos.orientation, entry.cp);
      }
      if (engineSetting(view, "lines") && data && !data.gameOver) {
        shown = { fen: pos.fen, data: data };
        drawLines(pos.fen, data);
        setArrows(data.lines.slice(0, 3).map(function (line, i) { return arrowFor(line.uci, i); }));
      }
      if (opts.onUpdate) opts.onUpdate();
    }

    function after(pos, mine) {
      var extra = opts.extra ? opts.extra(pos) : null;
      Promise.resolve(extra).catch(function () {}).then(function () {
        if (dead || mine !== seq) return;
        if (engineSetting(view, "eval")) sweep(pos, mine);
      });
    }

    /* The score of the position on screen, with what the last move did to it. */
    function noteFor(pos, entry) {
      var bits = [];
      var change = moveChange(pos);
      if (change) bits.push(change);
      if (entry.depth && entry.depth < 99) bits.push("depth " + entry.depth);
      if (pos.note) bits.push(pos.note);
      return bits.join("  \u00b7  ");
    }

    function moveChange(pos) {
      var at = pos.at || 0;
      var history = pos.history || [];
      if (at < 1 || !history[at - 1]) return "";
      var move = history[at - 1];
      var beforeFen = at >= 2 ? history[at - 2].fen : pos.startFen;
      var a = beforeFen && cache[posKey(beforeFen)];
      var b = move.fen && cache[posKey(move.fen)];
      if (!a || !b) return "";
      if (Math.abs(a.cp) >= 9000 || Math.abs(b.cp) >= 9000) {
        return move.san + " \u2192 " + formatEval(b.cp);
      }
      // A delta sign, not a bare number beside the move: "g6 +0.05" reads as
      // the score of g6, when it is what g6 did to the score.
      var change = povCp(b.cp - a.cp) / 100;
      return move.san + " \u0394 " + (change > 0 ? "+" : change < 0 ? "\u2212" : "\u00b1")
        + Math.abs(change).toFixed(2);
    }

    function drawLines(fen, data) {
      clear(linesBody);
      depthNote.textContent = data.depth ? "depth " + data.depth : "";
      if (!data.lines.length) {
        linesBody.appendChild(h("p", { class: "note pad", text: "No lines." }));
        return;
      }
      var playable = !!opts.onPlay;
      linesBody.appendChild(h("div", { class: "lines" }, data.lines.map(function (line, i) {
        return h(playable ? "button" : "div", {
          class: "line" + (i === 0 ? " best" : ""),
          type: playable ? "button" : null,
          title: playable ? "Play " + line.san : null,
          onmouseenter: function () { opts.board.drawArrows([arrowFor(line.uci, 0)]); },
          onmouseleave: restoreArrows,
          onclick: playable ? function () { opts.onPlay(line.uci); } : null
        }, [
          h("span", { class: "score ev-chip", "data-side": evalSide(line.cp),
                      text: formatEval(line.cp) }),
          h("span", { class: "pv" }, pvKids(fen, line.pv))
        ]);
      })));
    }

    /* A new perspective or a flipped board: repaint from what is known. */
    function redraw() {
      if (dead) return;
      drawToolbar();
      applyVisibility();
      var pos = opts.position();
      if (pos && !pos.quiet) {
        var entry = cache[posKey(pos.fen)];
        if (engineSetting(view, "eval") && entry) {
          readout.set(entry.cp, noteFor(pos, entry));
          setEvalBar(opts.evalbar, entry.win, pos.orientation, entry.cp);
        }
        if (engineSetting(view, "lines") && shown && shown.fen === pos.fen) {
          drawLines(pos.fen, shown.data);
          setArrows(shown.data.lines.slice(0, 3).map(function (line, i) {
            return arrowFor(line.uci, i);
          }));
        }
      }
      if (opts.onUpdate) opts.onUpdate();
    }

    /* ---- the rest of the list ---------------------------------------- */

    /* Lowest priority by construction: one position at a time, a short search,
       started only once the position on screen has its number, and abandoned
       the moment anything newer is asked. A sweep competing with the live
       search would make the number being waited for arrive later. */
    function sweep(pos, mine) {
      var fens = [];
      if (pos.startFen) fens.push(pos.startFen);
      (pos.history || []).forEach(function (e) { if (e && e.fen) fens.push(e.fen); });
      var here = Math.min(pos.at || 0, fens.length - 1);
      var pending = [];
      fens.forEach(function (fen, i) {
        if (!cache[posKey(fen)]) pending.push({ fen: fen, dist: Math.abs(i - here) });
      });
      if (!pending.length) return;
      // Nearest the cursor first: those are the moves being looked at.
      pending.sort(function (a, b) { return a.dist - b.dist; });
      var run = ++sweepSeq;
      (function next() {
        if (dead || run !== sweepSeq || mine !== seq || !pending.length) return;
        var fen = pending.shift().fen;
        if (cache[posKey(fen)]) { next(); return; }
        api.analyse({ fen: fen, movetime: 0.3, multipv: 1 }).then(function (data) {
          if (dead || run !== sweepSeq) return;
          store(fen, data);
          // The readout's "what the last move did" needs the position before
          // this one, which is usually the first thing the sweep scores -- so
          // the line is repainted as the sweep goes, not only when it started.
          var here = cache[posKey(pos.fen)];
          if (here && !pos.gameOver && engineSetting(view, "eval")) {
            readout.set(here.cp, noteFor(pos, here));
          }
          if (opts.onUpdate) opts.onUpdate();
          next();
        }).catch(function () { /* a gap in the sweep is not worth a message */ });
      })();
    }

    function evals(history) {
      var out = {};
      (history || []).forEach(function (e, i) {
        var c = e && e.fen && cache[posKey(e.fen)];
        if (c) out[i] = c.cp;
      });
      return out;
    }

    /* ?!, ? and ?? for every move with a score at both ends, using the miner's
       own rule that a position already decided teaches nothing. */
    function marks(history, startFen) {
      var out = {};
      var scale = app.scale;
      if (!scale || !history) return out;
      for (var i = 0; i < history.length; i += 1) {
        var beforeFen = i ? history[i - 1].fen : startFen;
        if (!beforeFen || !history[i].fen) continue;
        var a = cache[posKey(beforeFen)], b = cache[posKey(history[i].fen)];
        if (!a || !b || a.win == null || b.win == null) continue;
        if (Math.abs(a.cp) > scale.decidedCp) continue;
        var white = history[i].white != null
          ? history[i].white
          : beforeFen.split(" ")[1] === "w";
        var lost = (white ? a.win : 100 - a.win) - (white ? b.win : 100 - b.win);
        var severity = classifyLoss(lost, scale);
        if (severity) out[i] = { severity: severity, lostPct: Math.round(lost * 10) / 10 };
      }
      return out;
    }
  }

  /* Lay a flat list of plies into "number, White, Black" rows.

     Not by index parity: a board set from a FEN can start with Black to move,
     and pairing plies 0-1 there puts every Black move in White's column and
     every White move in Black's. Each entry says which side played it, and a
     game that opens on a Black move gets an empty White cell to sit beside. */
  function layoutMoves(grid, entries, cell) {
    var i = 0;
    while (i < entries.length) {
      var entry = entries[i];
      var isWhite = entry.white !== undefined
        ? entry.white
        : i % 2 === 0;                       // older payloads had no colour
      var number = entry.moveNumber != null ? entry.moveNumber : Math.floor(i / 2) + 1;
      grid.appendChild(h("div", { class: "num", text: number + "." }));
      if (!isWhite) {
        grid.appendChild(h("button", { class: "mv blank", disabled: true, text: "\u2026" }));
        grid.appendChild(cell(entry, i));
        i += 1;
        continue;
      }
      grid.appendChild(cell(entry, i));
      var reply = entries[i + 1];
      if (reply) grid.appendChild(cell(reply, i + 1));
      else grid.appendChild(h("button", { class: "mv blank", disabled: true, text: "" }));
      i += 2;
    }
  }

  var STAR_ON = "\u2605";      // filled
  var STAR_OFF = "\u2606";     // outline

  /* One button, two states. Optimistic: the star flips immediately and is put
     back if the write fails, because a bookmark that lags a click feels broken
     however fast the round-trip actually is. */
  function starButton(opts) {
    var on = !!opts.starred;
    var btn = h("button", {
      class: "starbtn" + (on ? " on" : ""),
      type: "button",
      "aria-pressed": on ? "true" : "false",
      title: opts.title || (on ? "Remove star" : "Star this"),
      onclick: function () {
        var next = !on;
        set(next);
        api.toggleStar(opts.body())
          .then(function (r) { set(r.starred); if (opts.onChange) opts.onChange(r.starred); })
          .catch(function (e) { set(!next); toast(e.message, "error"); });
      }
    }, [h("span", { class: "star-g" }), h("span", { class: "star-t" })]);

    function set(value) {
      on = value;
      btn.classList.toggle("on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.querySelector(".star-g").textContent = on ? STAR_ON : STAR_OFF;
      btn.querySelector(".star-t").textContent = opts.label
        ? " " + (on ? opts.label.on : opts.label.off)
        : "";
      btn.title = on ? "Remove star" : (opts.title || "Star this");
    }
    set(on);
    return btn;
  }

  /* Shown while a view is waiting on the network. A heading with nothing under
     it reads as "there is nothing here", which is a different and much worse
     message than "this is on its way". */
  function loadingPanel(label) {
    return h("div", { class: "panel loading-panel" }, [
      h("div", { class: "body" }, [
        h("p", { class: "note" }, [
          h("span", { class: "spinner" }),
          document.createTextNode(" " + (label || "Loading…"))
        ])
      ])
    ]);
  }

  /* A request that failed should say so. Silence looks identical to empty. */
  function errorPanel(err, retry) {
    return h("div", { class: "verdict fail" }, [
      h("div", { class: "head" }, [h("span", { text: "That did not load" })]),
      h("div", { class: "detail", text: (err && err.message) || String(err) }),
      retry
        ? h("div", { class: "row", style: "margin-top:10px" }, [
            h("button", { class: "tiny", text: "Try again", onclick: retry })
          ])
        : null
    ]);
  }

  function moveListPanel(state, onJump, marks, evals, opts) {
    opts = opts || {};
    var history = state.history || [];
    var scored = evals && Object.keys(evals).length;
    var head = (opts.header || ["Moves"]).slice();
    if (scored) {
      head.push(h("span", { class: "hnote",
        text: settings.pov === "black" ? "scores from Black\u2019s side" : "scores from White\u2019s side" }));
    }
    var top = opts.before ? h("div", { class: "ml-top" }, opts.before) : null;
    if (!history.length) {
      return h("div", { class: "panel movelist" }, [
        h("header", null, head),
        h("div", { class: "body" + (top ? " tight" : "") }, [
          top,
          h("p", { class: "empty", text: opts.empty || "No moves yet." })
        ])
      ]);
    }
    var grid = h("div", {
      class: "moves" + (marks ? " annotated" : "") + (scored ? " scored" : "")
    });
    var current = (state.at != null ? state.at : history.length) - 1;
    layoutMoves(grid, history, function (entry, index) {
      var mark = marks && marks[index];
      var kids = [h("span", { class: "san", text: entry.san })];
      if (mark && mark.severity) {
        kids.push(h("span", {
          class: "sev " + mark.severity, text: GLYPH[mark.severity],
          title: mark.lostPct != null ? "gave away " + mark.lostPct + " win%" : null
        }));
      } else if (mark && mark.isSetup) {
        kids.push(h("span", { class: "sev setup", text: "\u25cb" }));
      }
      var cp = evals ? evals[index] : null;
      if (cp != null) kids.push(evalChip(cp, mark));
      return h("button", {
        class: "mv",
        "aria-current": index === current ? "true" : "false",
        onclick: function () { if (onJump) onJump(index + 1); }
      }, kids);
    });
    var panel = h("div", { class: "panel movelist" }, [
      h("header", null, head),
      h("div", { class: "body tight" }, [top, grid])
    ]);
    // Follow the cursor rather than the end: a game stepped back through keeps
    // the move being looked at in view.
    setTimeout(function () {
      var cur = grid.querySelector('.mv[aria-current="true"]');
      if (cur) grid.scrollTop = Math.max(0, cur.offsetTop - grid.clientHeight / 2 + cur.offsetHeight / 2);
      else grid.scrollTop = grid.scrollHeight;
    }, 0);
    return panel;
  }

  function statStrip(items) {
    return h("div", { class: "stats" }, items.map(function (item) {
      return h("div", { class: "stat" }, [
        h("div", { class: "k", text: item.k }),
        h("div", { class: "v", text: String(item.v) })
      ]);
    }));
  }

  function emptyState(title, body, actionLabel, actionHref) {
    return h("div", { class: "panel" }, [
      h("div", { class: "empty" }, [
        h("h3", { text: title }),
        h("p", { text: body }),
        actionLabel ? h("a", { class: "btn primary", href: actionHref, text: actionLabel }) : null
      ])
    ]);
  }

  /* ====================================================================== */
  /* Home                                                                    */
  /* ====================================================================== */

  /* Two measures of different scale get two charts, never two y-axes: volume
     answers "am I showing up", accuracy answers "am I getting better". Colours
     were checked with the palette validator against both surfaces. */

  function niceMax(v) {
    if (v <= 5) return 5;
    var step = Math.pow(10, Math.floor(Math.log10(v)));
    return Math.ceil(v / step) * step;
  }

  function shortDay(iso) {
    var d = new Date(iso + "T00:00:00");
    return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }

  /* Daily volume. One series, so no legend -- the title names it. */
  /* One day-indexed chart, drawn two ways.

     Bars and line live in the same function because they share an x axis, a
     tick treatment and a hover layer; split in two they drifted, which is how
     the accuracy chart ended up labelling its horizontal axis with
     percentages. `kind` picks the marks and nothing else. */
  function dayChart(opts) {
    var daily = opts.daily, n = daily.length;
    var W = 720, H = opts.height;
    var PAD_L = 34, PAD_R = 10, PAD_T = 10, PAD_B = 20;
    var plotW = W - PAD_L - PAD_R, plotH = H - PAD_T - PAD_B;
    var values = daily.map(opts.value);
    var max = opts.max || niceMax(Math.max.apply(null, values.concat([1])));

    var svg = svgEl("svg", { viewBox: "0 0 " + W + " " + H, "class": "chart" });
    var yOf = function (v) { return PAD_T + plotH * (1 - (max ? v / max : 0)); };
    var slot = plotW / Math.max(n, 1);
    var xOf = function (i) {
      if (opts.kind === "bar") return PAD_L + slot * (i + 0.5);
      return PAD_L + (n < 2 ? plotW / 2 : (i / (n - 1)) * plotW);
    };

    // y axis: three real values, the baseline drawn heavier than the grid.
    [1, 0.5, 0].forEach(function (t) {
      var y = PAD_T + plotH * (1 - t);
      svg.appendChild(svgEl("line", {
        x1: PAD_L, y1: y, x2: W - PAD_R, y2: y, "class": t ? "c-grid" : "c-axis"
      }));
      var tick = svgEl("text", {
        x: PAD_L - 7, y: y + 3.2, "class": "c-tick", "text-anchor": "end"
      });
      tick.textContent = opts.tick(max * t);
      svg.appendChild(tick);
    });

    // x axis: the span, named at its ends. Every day in between is on hover.
    if (n) {
      var from = svgEl("text", { x: PAD_L, y: H - 6, "class": "c-tick" });
      from.textContent = shortDay(daily[0].day);
      svg.appendChild(from);
      if (n > 1) {
        var to = svgEl("text", {
          x: W - PAD_R, y: H - 6, "class": "c-tick", "text-anchor": "end"
        });
        to.textContent = shortDay(daily[n - 1].day);
        svg.appendChild(to);
      }
    }

    if (opts.kind === "bar") {
      var barW = Math.max(3, Math.min(26, slot - 3));   // 2px+ surface gap
      daily.forEach(function (d, i) {
        var v = values[i];
        var y = yOf(v), base = PAD_T + plotH, x = xOf(i) - barW / 2;
        var r = Math.min(4, barW / 2, base - y);
        // Rounded data-end, square where it meets the baseline.
        svg.appendChild(svgEl("path", {
          "class": "c-bar",
          d: "M" + x + "," + base +
             " L" + x + "," + (y + r) +
             " Q" + x + "," + y + " " + (x + r) + "," + y +
             " L" + (x + barW - r) + "," + y +
             " Q" + (x + barW) + "," + y + " " + (x + barW) + "," + (y + r) +
             " L" + (x + barW) + "," + base + " Z"
        }));
      });
    } else {
      var path = daily.map(function (d, i) {
        return (i ? "L" : "M") + xOf(i).toFixed(1) + "," + yOf(values[i]).toFixed(1);
      }).join(" ");
      svg.appendChild(svgEl("path", {
        "class": "c-area",
        d: path + " L" + xOf(n - 1).toFixed(1) + "," + (PAD_T + plotH) +
           " L" + xOf(0).toFixed(1) + "," + (PAD_T + plotH) + " Z"
      }));
      svg.appendChild(svgEl("path", { "class": "c-line", d: path }));
      daily.forEach(function (d, i) {
        svg.appendChild(svgEl("circle", {
          cx: xOf(i), cy: yOf(values[i]), r: 4, "class": "c-dot"
        }));
      });
    }

    // Hover layer: a crosshair, a highlighted mark and a tooltip that names
    // the day. Hit slots are wider than the marks, centred on them.
    var cross = svgEl("line", {
      x1: 0, x2: 0, y1: PAD_T, y2: PAD_T + plotH, "class": "c-cross", opacity: "0"
    });
    svg.appendChild(cross);
    var focus = svgEl("circle", { r: 5.5, "class": "c-focus", opacity: "0" });
    svg.appendChild(focus);

    var tip = h("div", { class: "chart-tip", hidden: true });
    daily.forEach(function (d, i) {
      var hit = svgEl("rect", {
        x: xOf(i) - slot / 2, y: PAD_T, width: slot, height: plotH, "class": "c-hit"
      });
      hit.addEventListener("mouseenter", function () {
        cross.setAttribute("x1", xOf(i));
        cross.setAttribute("x2", xOf(i));
        cross.setAttribute("opacity", "1");
        focus.setAttribute("cx", xOf(i));
        focus.setAttribute("cy", yOf(values[i]));
        focus.setAttribute("opacity", "1");
        clear(tip);
        tip.appendChild(h("div", { class: "t-main", text: shortDay(d.day) }));
        tip.appendChild(h("div", { class: "t-sub", text: opts.label(d, values[i]) }));
        // Percentages, so the tooltip tracks the chart as the panel resizes.
        tip.style.left = Math.max(9, Math.min(91, (xOf(i) / W) * 100)) + "%";
        tip.style.top = ((yOf(values[i]) / H) * 100) + "%";
        tip.hidden = false;
      });
      svg.appendChild(hit);
    });
    svg.addEventListener("mouseleave", function () {
      cross.setAttribute("opacity", "0");
      focus.setAttribute("opacity", "0");
      tip.hidden = true;
    });

    return h("div", { class: "chart-holder" }, [svg, tip]);
  }

  function chartPanel(title, note, chart) {
    return h("div", { class: "panel chart-panel" }, [
      h("header", null, [title, note
        ? h("span", { class: "note", style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0", text: note })
        : null]),
      h("div", { class: "body tight" }, [chart])
    ]);
  }

  function viewHome(root) {
    var head = h("div", { class: "view-head" });
    var host = h("div", { class: "home" });
    root.appendChild(head);
    root.appendChild(host);
    // Something on screen immediately, replaced when the data lands.
    head.appendChild(h("div", null, [h("h1", { text: greeting() })]));
    host.appendChild(loadingPanel("Reading your corpus…"));

    Promise.all([
      api.progress(playerQuery(["days=30"])),
      api.drillNext(playerQuery()),
      api.patterns(playerQuery()),
      api.games(playerQuery()),
      training.hasProfile() ? training.coachData() : Promise.resolve({ linked: false })
    ]).then(function (res) {
      var prog = res[0], queue = res[1].queue, pats = res[2], games = res[3].games;
      var plan = res[4], t = prog.totals;

      clear(host);
      clear(head);
      head.appendChild(h("div", null, [
        h("h1", { text: greeting() }),
        h("p", { text: t.attempts
          ? "You have solved " + t.passed + " of " + plural(t.attempts, "card") +
            " across " + plural(t.days, "day") + "."
          : plan.linked ? "Today\u2019s session is ready."
            : "Link the accounts you play on, and Orbit builds your training from those games." })
      ]));

      // With somebody training here, the day's plan is the page. Without, the
      // only useful thing on it is the way to start.
      if (plan.linked) {
        host.appendChild(training.sessionPanel(plan, function (minutes) {
          location.hash = "#/coach?minutes=" + minutes;
        }));
      } else {
        host.appendChild(training.onboarding());
        if (!games.length) return;
      }

      /* --- the one thing to do next, before any detail --- */
      var waiting = queue.due + queue.new;
      host.appendChild(h("div", { class: "hero" + (waiting ? "" : " quiet") }, [
        h("div", { class: "hero-main" }, [
          h("div", { class: "hero-n mono", text: String(waiting) }),
          h("div", null, [
            h("div", { class: "hero-label", text: waiting === 1 ? "card waiting" : "cards waiting" }),
            h("div", { class: "note", text: waiting
              ? queue.due + " due, " + queue.new + " new today"
              : "Nothing is due. That is the schedule working." })
          ])
        ]),
        h("div", { class: "row" }, [
          waiting
            ? h("a", { class: "btn" + (plan.linked ? "" : " primary"), href: "#/drills", text: "Start drilling" })
            : h("a", { class: "btn", href: "#/drills", text: "Drill ahead anyway" })
        ])
      ]));

      host.appendChild(h("div", { class: "tiles" }, [
        tile("Accuracy", t.accuracy == null ? "\u2014" : t.accuracy + "%",
             t.hinted ? t.hinted + " with a hint" : "cards solved first try"),
        // Days, not a streak: training every other day is a good habit, and a
        // streak would call it a broken one three times a week.
        tile("This week", plan.linked ? plural(plan.days.week, "day") : "\u2014",
             "with some training in the last seven"),
        tile("Patterns", String(pats.patterns.length),
             pats.patterns.length ? "recurring shapes found" : "import games to find some"),
        tile("Games", (res[3].total || games.length).toLocaleString(), "of yours stored here")
      ]));

      if (prog.daily.length) {
        host.appendChild(chartPanel(
          "Cards drilled", "last " + plural(prog.daily.length, "day"),
          dayChart({
            daily: prog.daily, kind: "bar", height: 132,
            value: function (d) { return d.attempts; },
            tick: function (v) { return String(Math.round(v)); },
            label: function (d) {
              return plural(d.attempts, "card") + ", " + d.passed + " solved";
            }
          })
        ));
        host.appendChild(chartPanel(
          "Accuracy", "share solved each day",
          dayChart({
            daily: prog.daily, kind: "line", height: 116, max: 100,
            value: function (d) {
              return d.attempts ? (d.passed / d.attempts) * 100 : 0;
            },
            tick: function (v) { return Math.round(v) + "%"; },
            label: function (d, v) {
              return Math.round(v) + "% of " + plural(d.attempts, "card");
            }
          })
        ));
      }

      var pair = h("div", { class: "pair" });
      host.appendChild(pair);

      pair.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Hardest for you"]),
        h("div", { class: "body tight" }, [
          prog.hardest.length
            ? h("div", { class: "hardlist" }, prog.hardest.map(function (p) {
                return h("a", {
                  class: "hard", href: "#/drills?pattern=" + encodeURIComponent(p.pattern)
                }, [
                  h("span", { class: "hard-name", text: p.pattern }),
                  h("span", { class: "hard-bar" }, [h("i", { style: "width:" + p.rate + "%" })]),
                  h("span", { class: "hard-rate mono", text: p.rate + "%" })
                ]);
              }))
            : h("p", { class: "empty", text: "Answer a few cards and the patterns you keep missing will show up here." })
        ])
      ]));

      // Stars are the one thing here you chose yourself, so they sit beside
      // the two lists the miner chose for you.
      api.stars().then(function (d) {
        var list = (d.stars || []).slice(0, 6);
        if (!list.length) return;
        pair.appendChild(h("div", { class: "panel" }, [
          h("header", null, ["Starred", h("a", {
            class: "note", style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
            href: "#/review", text: "all games" })]),
          h("div", { class: "body tight" }, [
            h("div", { class: "hardlist" }, list.map(function (s) {
              var where = "#/review?game=" + encodeURIComponent(s.gameId)
                + (s.ply == null ? "" : "&ply=" + s.ply);
              return h("a", { class: "hard", href: where }, [
                h("span", { class: "hard-name" }, [
                  h("span", { class: "sev star", text: STAR_ON }),
                  document.createTextNode(" " + (s.note || s.label
                    || (s.white + " – " + s.black)))
                ]),
                h("span", { class: "hard-rate mono", text: s.ply == null
                  ? "game" : (s.label || "move") })
              ]);
            }))
          ])
        ]));
      }).catch(function () { /* optional panel */ });

      var recent = games.slice().sort(function (a, b) { return b.mistakes - a.mistakes; }).slice(0, 6);
      pair.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Worst games", h("a", {
          class: "note", style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
          href: "#/review", text: "all games" })]),
        h("div", { class: "body tight" }, [
          recent.length
            ? h("div", { class: "hardlist" }, recent.map(function (g) {
                return h("a", { class: "hard", href: "#/review?game=" + encodeURIComponent(g.gameId) }, [
                  h("span", { class: "hard-name", text: (g.opening || (g.white + " \u2013 " + g.black)) }),
                  h("span", { class: "hard-rate mono", text: g.mistakes ? plural(g.mistakes, "mistake") : "clean" })
                ]);
              }))
            : h("p", { class: "empty", text: "No games imported yet." })
        ])
      ]));
    }).catch(function (err) {
      // A toast vanishes and leaves a page that looks finished and empty.
      clear(host);
      host.appendChild(errorPanel(err, function () { route(); }));
    });

    function tile(k, v, note) {
      return h("div", { class: "tile" }, [
        h("div", { class: "k", text: k }),
        h("div", { class: "v mono", text: v }),
        h("div", { class: "note", text: note })
      ]);
    }

    function greeting() {
      var hr = new Date().getHours();
      if (hr < 5) return "Still up";
      if (hr < 12) return "Good morning";
      if (hr < 18) return "Good afternoon";
      return "Good evening";
    }
  }

  /* ====================================================================== */
  /* Drills                                                                  */
  /* ====================================================================== */

  function viewDrills(root, params) {
    var pattern = params.get("pattern");
    var card = null, board = null, answered = false;
    var hintLevel = 0, hintData = null, ahead = false, queueLeft = 0;
    /* Shortlist mode. `shortlist` holds {uci, san} in the order you thought of
       them; `scored` holds what the engine made of them once committed. */
    var listing = !!settings.shortlist;
    var shortlist = [];
    var scored = null;
    var checking = false;
    var shell = boardShell({});
    var panelHost = h("div", { class: "side-col" });
    var head = h("div", { class: "view-head" });

    var layout = h("div", { class: "board-layout" }, [shell.col, panelHost]);
    root.appendChild(head);
    root.appendChild(layout);

    board = new Board(shell.boardEl, { onMove: onAttempt });
    board.setInteractive(false);

    load();

    function load() {
      var extra = pattern ? ["pattern=" + encodeURIComponent(pattern)] : [];
      if (ahead) extra.push("ahead=1");
      api.drillNext(playerQuery(extra)).then(function (data) {
        queueLeft = data.queue ? data.queue.due + data.queue.new : 0;
        renderHead(data.queue);
        card = data.card;
        answered = false;
        hintLevel = 0;
        hintData = null;
        shortlist = [];
        scored = null;
        checking = false;
        if (!card) {
          clear(panelHost);
          if (app.session.done) {
            var pct = Math.round(100 * app.session.passed / app.session.done);
            panelHost.appendChild(h("div", { class: "verdict " + (pct >= 60 ? "pass" : "warn") }, [
              h("div", { class: "head" }, [
                h("span", { text: "Session done" }),
                h("span", { class: "mono", style: "font-weight:400;font-size:.82rem",
                            text: app.session.passed + " of " + app.session.done })
              ]),
              h("div", { class: "detail", text: pct + "% solved" +
                (app.session.hinted ? ", " + app.session.hinted + " with a hint" : "") + "." })
            ]));
          }
          panelHost.appendChild(emptyState(
            data.queue.total ? "Nothing due right now" : "No drills yet",
            data.queue.total
              ? "Every card is scheduled for later. That is the schedule working — but you can drill ahead if you want more practice."
              : "Drills are built from your own mistakes. Import your games and Orbit will mine them for recurring patterns.",
            data.queue.total ? null : "Link an account", "#/profile"
          ));
          if (data.queue.total) {
            panelHost.appendChild(h("div", { class: "row", style: "justify-content:center" }, [
              h("button", { class: "primary", text: "Drill ahead anyway", onclick: function () {
                ahead = true; load();
              } }),
              h("a", { class: "btn", href: "#/profile", text: "Bring in new games" })
            ]));
          }
          // An empty board next to "nothing due" just looks broken, so drop
          // the board column entirely and let the panel have the width.
          shell.col.hidden = true;
          layout.classList.add("single");
          board.setInteractive(false);
          return;
        }
        shell.col.hidden = false;
        layout.classList.remove("single");
        board.setOrientation(card.turn);
        board.set({
          fen: card.fen, legal: {}, turn: card.turn,
          lastMove: null, check: null, promotesFrom: []
        });
        // Legality comes from a scratch session so the board can accept a move.
        // Match the session orientation to the solver, or applying its state
        // later would spin the board round mid-drill.
        api.newGame({ mode: "analysis", fen: card.fen, color: card.turn })
          .then(function (state) {
          card.sessionId = state.id;
          board.set({
            fen: state.fen, legal: state.legal, turn: state.turn,
            promotesFrom: state.promotesFrom, check: state.check, lastMove: null
          });
          board.setInteractive(true);
        });
        renderPrompt();
      }).catch(function (err) { toast(err.message, "error"); });
    }

    function renderHead(queue) {
      clear(head);
      head.appendChild(h("div", null, [
        h("h1", { text: "Drills" }),
        h("p", {
          text: pattern
            ? "Filtered to: " + pattern
            : "Positions you got wrong, scheduled so they come back until they stick."
        })
      ]));
      if (queue) {
        // Due + New + Later must equal Total, or the reader does the sum,
        // finds it short, and stops trusting the rest of the page. "Later" is
        // the cards the schedule is deliberately holding back.
        var later = Math.max(0, queue.total - queue.new - queue.due);
        var tiles = [
          { k: "Due now", v: queue.due },
          { k: "New today", v: queue.new },
          { k: "For later", v: later.toLocaleString() },
          { k: "Total", v: queue.total.toLocaleString() }
        ];
        if (app.session.done) {
          tiles.push({ k: "This session", v: app.session.passed + "/" + app.session.done });
        }
        head.appendChild(statStrip(tiles));
        var pip = document.getElementById("pip-due");
        var count = queue.due + queue.new;
        pip.hidden = !count;
        pip.textContent = count;
      }
      if (pattern) {
        head.appendChild(h("a", { class: "btn", href: "#/drills", text: "Clear filter" }));
      }
    }

    function renderPrompt() {
      clear(panelHost);
      panelHost.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Your move"]),
        h("div", { class: "body" }, [
          h("div", { class: "prompt" }, [
            h("div", { class: "who", text: (card.turn === "white" ? "White" : "Black") + " to play" }),
            h("div", { class: "ask", text: "You played " + card.playedSan + " here. Find something better." }),
            queueLeft
              ? h("div", { class: "who", style: "margin-top:4px",
                           text: "Card " + (app.session.done + 1) + " of "
                                 + (app.session.done + queueLeft) + " waiting" })
              : null
          ]),
          h("p", { class: "detail", style: "font-size:.85rem;color:var(--ink-2)",
                   text: "That move cost " + card.lostPct + " win%." }),
          cardMeta(),
          hintBox(),
          h("div", { class: "row" }, [
            h("button", { text: "Hint", onclick: nextHint, disabled: hintLevel >= 2 }),
            listing ? null : h("button", { text: "Show answer", onclick: reveal }),
            h("button", { class: "ghost", text: "Skip", onclick: function () { grade(false, true); } })
          ]),
          h("p", { class: "note keys" }, [
            h("kbd", { text: "H" }), " hint  ",
            h("kbd", { text: "A" }), " answer  ",
            h("kbd", { text: "N" }), " skip  ",
            h("kbd", { text: "F" }), " flip"
          ])

        ])
      ]));
      if (listing) panelHost.appendChild(shortlistPanel());
      panelHost.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["This session"]),
        h("div", { class: "body" }, [
          sessionStrip(queueLeft),
          h("p", { class: "note", text: app.session.done
            ? app.session.passed + " of " + app.session.done + " solved"
              + (app.session.hinted ? ", " + app.session.hinted + " with a hint" : "")
            : "First card. Answer on the board, or reveal it." })
        ])
      ]));
      if (!engineOn()) {
        panelHost.appendChild(h("div", { class: "panel" }, [
          h("div", { class: "body" }, [
            h("p", { style: "font-size:.84rem;color:var(--ink-2)",
                     text: "No engine detected, so answers are graded only against the move you originally played. Install Stockfish for real grading." })
          ])
        ]));
      }
    }

    /* ---- shortlist ------------------------------------------------------ */

    /* The board is the input: clicking a move adds it rather than playing it.
       The position is put straight back, so the diagram never moves on and you
       keep calculating from the same picture. */
    function addCandidate(uci) {
      if (shortlist.length >= 6) {
        toast("Six is plenty. Commit and see how you did.", "error");
        resetBoard();
        return;
      }
      if (shortlist.some(function (c) { return c.uci === uci; })) {
        resetBoard();
        return;
      }
      shortlist.push({ uci: uci, san: uci });
      resetBoard();
      renderPrompt();
      // The server names the move properly; until it answers, the raw UCI
      // stands in so the chip appears the instant you click.
      api.move(card.sessionId, uci)
        .then(function (state) {
          var last = state.history[state.history.length - 1];
          var entry = shortlist.filter(function (c) { return c.uci === uci; })[0];
          if (entry && last) entry.san = last.san;
          return api.undo(card.sessionId);
        })
        .then(function (state) {
          board.set({
            fen: state.fen, legal: state.legal, turn: state.turn,
            promotesFrom: state.promotesFrom, check: state.check, lastMove: null
          });
          board.setInteractive(true);
          renderPrompt();
        })
        .catch(function () { renderPrompt(); });
    }

    function resetBoard() {
      board.set({ fen: card.fen, legal: board.legal || {}, turn: card.turn, lastMove: null });
    }

    function dropCandidate(uci) {
      shortlist = shortlist.filter(function (c) { return c.uci !== uci; });
      renderPrompt();
    }

    /* Committing is the answer. Your move is the best one you actually
       considered -- which is what you would have played -- and the shortlist
       itself is graded separately. */
    function commitShortlist() {
      if (!shortlist.length || checking) return;
      checking = true;
      renderPrompt();
      api.candidates(card.fen, shortlist.map(function (c) { return c.uci; }))
        .then(function (data) {
          scored = data;
          checking = false;
          answered = true;
          board.setInteractive(false);
          var mine = data.candidates[0];
          return api.attempt({
            cardId: card.cardId, fen: card.fen,
            uci: mine.uci, playedUci: card.playedUci
          });
        })
        .then(function (verdict) { renderVerdict(verdict); })
        .catch(function (err) {
          checking = false;
          toast(err.message, "error");
          renderPrompt();
        });
    }

    function shortlistPanel() {
      var chips = shortlist.map(function (c) {
        return h("button", {
          class: "cand-chip", type: "button", title: "Remove " + c.san,
          onclick: function () { dropCandidate(c.uci); }
        }, [
          h("span", { class: "mono", text: c.san }),
          h("span", { class: "x", text: "\u00d7" })
        ]);
      });
      return h("div", { class: "panel" }, [
        h("header", null, ["Your shortlist", h("span", {
          class: "note", style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
          text: shortlist.length ? plural(shortlist.length, "move") : "click the board"
        })]),
        h("div", { class: "body" }, [
          shortlist.length
            ? h("div", { class: "cand-list" }, chips)
            : h("p", { class: "note", text: "Play the moves you are considering on the board. "
                + "They are collected here instead of being answered, so you can look at "
                + "three ideas before choosing between them." }),
          h("div", { class: "row" }, [
            h("button", {
              class: "primary", disabled: !shortlist.length || checking,
              text: checking ? "Checking\u2026" : "Commit the list",
              onclick: commitShortlist
            }),
            h("button", {
              class: "ghost", text: "Answer directly instead",
              onclick: function () {
                listing = false; shortlist = []; resetBoard(); renderPrompt();
              }
            })
          ])
        ])
      ]);
    }

    /* What the shortlist itself was worth, which is a different question from
       whether the move was right. */
    function shortlistVerdict() {
      if (!scored) return null;
      var lines = [];
      if (scored.foundBest) {
        lines.push(h("div", { class: "quiz-verdict pass" }, [
          h("b", { text: scored.best.san }),
          document.createTextNode(" was on your list. Seeing it is most of the work.")
        ]));
      } else {
        lines.push(h("div", { class: "quiz-verdict fail" }, [
          h("b", { text: scored.best.san }),
          document.createTextNode(" was the move, and it was not on your list \u2014 "
            + "so this was a board-vision miss rather than a bad choice between ideas.")
        ]));
      }
      lines.push(h("div", { class: "cand-table" }, scored.candidates.map(function (c) {
        return h("div", { class: "cand-row" }, [
          h("span", { class: "mono cand-san", text: c.san }),
          h("span", { class: "sev " + c.severity, text: GLYPH[c.severity] || "" }),
          h("span", { class: "cand-note", text: c.isBest ? "best" : c.severity }),
          h("span", { class: "mono cand-loss",
                      text: c.lostPct ? "\u2212" + c.lostPct + "%" : "\u2014" })
        ]);
      })));
      return h("div", { class: "panel" }, [
        h("header", null, ["How you were thinking"]),
        h("div", { class: "body" }, lines)
      ]);
    }

    /* Where the position came from and how well you know it. None of it gives
       the move away -- the move number and the repeat count are things you
       would see on any scoresheet -- and it turns an anonymous diagram back
       into a position from one of your own games. */
    function cardMeta() {
      var bits = [];
      if (card.ply != null) {
        bits.push(h("span", null, [
          "move ", h("b", { text: String(Math.floor(card.ply / 2) + 1) })
        ]));
      }
      if (card.reviews) {
        bits.push(h("span", null, [
          h("b", { text: String(card.reviews + 1) }), nth(card.reviews + 1) + " time seen"
        ]));
      } else {
        bits.push(h("span", { text: "first time seen" }));
      }
      if (card.gameId) {
        bits.push(h("a", { href: "#/review?game=" + encodeURIComponent(card.gameId),
                           text: "open the game" }));
      }
      return h("div", { class: "card-meta" }, bits);
    }

    /* Two graduated hints. The first names the threat, which narrows what you
       are looking for; the second names the piece to move but never the square,
       so the position still has to be solved. */
    function hintBox() {
      if (!hintLevel) return null;
      var lines = [];
      if (hintLevel >= 1 && card.motifLabel) {
        lines.push("The danger here is a " + card.motifLabel.toLowerCase() + ".");
      } else if (hintLevel >= 1) {
        lines.push("There is no single tactic here — the position just gets worse.");
      }
      if (hintLevel >= 2) {
        if (hintData && hintData.available) {
          lines.push("Move your " + hintData.piece +
            (hintData.givesCheck ? ", and it comes with check." :
             hintData.isCapture ? ", and it takes something." : "."));
        } else if (hintData) {
          lines.push(hintData.reason);
        } else {
          lines.push("Working it out…");
        }
      }
      return h("div", { class: "hintbox" }, lines.map(function (t) {
        return h("div", { text: t });
      }));
    }

    function nextHint() {
      if (answered || hintLevel >= 2) return;
      hintLevel += 1;
      if (hintLevel === 2 && !hintData) {
        renderPrompt();
        api.hint(card.fen)
          .then(function (d) { hintData = d; renderPrompt(); })
          .catch(function (e) { hintData = { available: false, reason: e.message }; renderPrompt(); });
        return;
      }
      renderPrompt();
    }

    function onAttempt(from, to, promo) {
      if (!card || answered) return;
      if (listing) { addCandidate(from + to + (promo || "")); return; }
      answered = true;
      board.setInteractive(false);
      var uci = from + to + (promo || "");
      api.move(card.sessionId, uci).then(function (state) {
        board.set(state);
        return api.attempt({
          cardId: card.cardId, fen: card.fen, uci: uci, playedUci: card.playedUci
        });
      }).then(function (verdict) {
        renderVerdict(verdict);
      }).catch(function (err) {
        if (gone(err, load)) return;
        toast(err.message, "error");
        answered = false;
        board.setInteractive(true);
      });
    }

    function reveal() {
      answered = true;
      board.setInteractive(false);
      renderVerdict(null);
    }

    function renderVerdict(verdict) {
      clear(panelHost);

      if (verdict) {
        var pass = verdict.passed;
        var kids = [
          h("div", { class: "head" }, [
            h("span", { text: verdict.gradedByEngine
              ? verdict.headline
              : (pass ? "Not the losing move" : "That is the move that lost") }),
            h("span", { class: "mono", style: "font-size:.82rem;font-weight:400",
                        text: verdict.yourSan })
          ])
        ];

        if (verdict.gradedByEngine) {
          // Two numbers, because either alone misleads: distance from the
          // engine's best, and how much of your own damage you undid.
          kids.push(h("div", { class: "recovery" }, [
            h("div", { class: "track" }, [
              h("i", { style: "width:" + Math.max(0, Math.min(100, verdict.recoveredPct)) + "%" })
            ]),
            h("span", { class: "mono pct", text: verdict.recoveredPct + "%" })
          ]));
          kids.push(h("div", { class: "detail" }, [
            h("span", { text: verdict.recoveredPct + "% of the damage undone. " }),
            verdict.bestSan && verdict.lostPct >= 1
              ? h("span", { html: "Best was <b>" + verdict.bestSan + "</b>, "
                  + verdict.lostPct + "% ahead of yours." })
              : h("span", { text: "That is the engine's own first choice." })
          ]));
          if (verdict.playedSan && verdict.playedSan !== verdict.yourSan) {
            kids.push(h("div", { class: "detail",
              text: "In the game you played " + verdict.playedSan + "." }));
          }
        } else {
          kids.push(h("div", { class: "detail",
            text: "Graded without an engine — only checked that you avoided the losing move." }));
        }

        panelHost.appendChild(h("div", { class: "verdict " + (pass ? "pass" : "fail") }, kids));
      }

      var listVerdict = shortlistVerdict();
      if (listVerdict) panelHost.appendChild(listVerdict);

      var chain = [];
      if (card.setupLabel) {
        chain.push(h("div", { class: "chain-step" }, [
          h("span", { class: "tag setup", text: "Setup" }),
          h("span", { class: "what", html: card.setupLabel + (card.pliesBefore
            ? ' &mdash; created <b>' + card.pliesBefore + ' plies</b> earlier' : "") })
        ]));
      }
      chain.push(h("div", { class: "chain-step" }, [
        h("span", { class: "tag error", text: "You played" }),
        h("span", { class: "what", html: "<b>" + card.playedSan + "</b>" })
      ]));
      if (card.refutationSan) {
        chain.push(h("div", { class: "chain-step" }, [
          h("span", { class: "tag punish", text: "Punished" }),
          h("span", { class: "what", html: "<b>" + card.refutationSan + "</b>" +
            (card.motifDetail ? " &mdash; " + card.motifDetail : "") })
        ]));
      }

      // Steps you can put on the board. Naming the punishment is not the same
      // as watching it land, and the setup move is the whole point of the card.
      var steps = [];
      if (card.precursorFen && card.precursorMove) {
        steps.push({
          key: "setup", label: "The setup",
          fen: card.precursorFen, arrow: card.precursorMove
        });
      }
      steps.push({ key: "before", label: "Your turn", fen: card.fen });
      if (card.fenAfterPlayed) {
        steps.push({
          key: "played", label: "You played " + card.playedSan,
          fen: card.fenAfterPlayed, last: card.playedUci
        });
      }
      if (card.fenAfterRefutation) {
        steps.push({
          key: "punish", label: card.refutationSan + " punishes it",
          fen: card.fenAfterRefutation, last: card.refutationUci
        });
      }

      var stepBar = h("div", { class: "seg stepbar" });
      var showing = steps.length - 1;

      function showStep(index) {
        showing = index;
        var step = steps[index];
        board.set({
          fen: step.fen, legal: {}, turn: "white",
          lastMove: step.last ? [step.last.slice(0, 2), step.last.slice(2, 4)] : null
        });
        board.setInteractive(false);
        board.drawArrows(step.arrow
          ? [{ from: step.arrow.slice(0, 2), to: step.arrow.slice(2, 4), color: "var(--warn)" }]
          : []);
        Array.prototype.forEach.call(stepBar.children, function (b, i) {
          b.setAttribute("aria-pressed", i === index ? "true" : "false");
        });
      }

      steps.forEach(function (step, index) {
        stepBar.appendChild(h("button", {
          type: "button", text: step.label,
          "aria-pressed": index === steps.length - 1 ? "true" : "false",
          onclick: function () { showStep(index); }
        }));
      });

      panelHost.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["What happened"]),
        h("div", { class: "body" }, [
          card.pattern ? h("div", null, [h("span", { class: "patternchip", text: card.pattern })]) : null,
          h("div", { class: "reveal" }, [h("div", { class: "chain" }, chain)]),
          stepBar
        ])
      ]));

      showStep(steps.length - 1);

      panelHost.appendChild(h("div", { class: "panel" }, [
        h("div", { class: "body" }, [
          h("div", { class: "row" }, [
            h("button", { class: "primary", text: "Got it", onclick: function () { grade(true); } }),
            h("button", { text: "Show again soon", onclick: function () { grade(false); } }),
            h("a", {
              class: "btn", text: "See the game",
              href: "#/review?game=" + encodeURIComponent(card.gameId)
            })
          ]),
          h("p", { class: "note keys" }, [
            h("kbd", { text: "\u21b5" }), " got it  ",
            h("kbd", { text: "N" }), " show again soon"
          ])
        ])
      ]));
    }

    /* Drilling is repetitive by design, so it should be playable without
       reaching for the mouse between every card. */
    root._onKey = function (ev) {
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      if (typingOrOnBoard()) return;
      if (!card) return;

      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        if (answered) grade(true); else reveal();
      } else if (ev.key === "n" || ev.key === "N") {
        ev.preventDefault();
        grade(false, true);
      } else if (ev.key === "a" || ev.key === "A") {
        ev.preventDefault();
        if (!answered) reveal();
      } else if (ev.key === "h" || ev.key === "H") {
        ev.preventDefault();
        nextHint();
      } else if (ev.key === "f" || ev.key === "F") {
        ev.preventDefault();
        board.flip();
      }
    };

    function grade(passed, silent) {
      if (!silent) {
        app.session.done += 1;
        if (passed) app.session.passed += 1;
        if (hintLevel) app.session.hinted += 1;
        app.session.log.push(!passed ? "fail" : hintLevel ? "hinted" : "pass");
      }
      api.schedule({ cardId: card.cardId, passed: passed, hinted: hintLevel > 0,
                     pattern: card.pattern, player: app.player })
        .then(function (sched) {
          if (!silent) {
            toast(passed
              ? "Back in " + sched.intervalDays + " day" +
                (sched.intervalDays === 1 ? "" : "s") + (hintLevel ? " (hinted)" : "")
              : "Queued to come back soon", passed ? "good" : "");
          }
          load();
        })
        .catch(function (err) { toast(err.message, "error"); });
    }
  }

  /* ====================================================================== */
  /* Patterns                                                                */
  /* ====================================================================== */

  /* Ten inaccuracies and ten blunders are not the same problem, so show the
     mix rather than a single count. */
  /* Motif keys are stored snake_case for stability; nobody wants to read that. */
  function humanKey(key) {
    return String(key || "").replace(/_/g, " ");
  }

  function severityMix(row) {
    var parts = [
      { n: row.blunders, cls: "blunder", label: "blunder" },
      { n: row.mistakes, cls: "mistake", label: "mistake" },
      { n: row.inaccuracies, cls: "inaccuracy", label: "inaccuracy" }
    ].filter(function (p) { return p.n > 0; });
    return h("span", { class: "mix" }, parts.map(function (p) {
      return h("span", {
        class: "mix-part " + p.cls, text: String(p.n),
        title: plural(p.n, p.label, p.label === "inaccuracy" ? "inaccuracies" : p.label + "s")
      });
    }));
  }

  /* A pattern needs a shape to recur, so a small corpus yields almost none.
     Saying so is the difference between "there is nothing here" and "there is
     not enough here yet" -- opposite instructions to whoever is reading. */
  function corpusNote(found) {
    var corpus = (app.status && app.status.corpus) || {};
    var games = corpus.importedGames || 0;
    var sample = corpus.sampleGames || 0;
    if (!games) return null;
    var bits = [
      h("b", { text: plural(found, "pattern") }),
      document.createTextNode(" from " + plural(corpus.nodes || 0, "mistake")
        + " across " + plural(games, "game") + ". ")
    ];
    if (sample) {
      bits.push(document.createTextNode(sample >= games
        ? "These are the bundled sample games, so this shows the mechanism "
          + "rather than anything about your play. "
        : sample + " of those are bundled samples rather than your games. "));
      bits.push(h("a", { href: "#/profile", text: "Import your own" }));
      bits.push(document.createTextNode(" and the list becomes yours."));
    } else if (found < 3) {
      bits.push(document.createTextNode(
        "A shape has to cost you something more than once before it counts as a "
        + "pattern, so the list stays short until the corpus is large."));
    }
    return h("p", { class: "corpus-note" }, bits);
  }

  function viewPatterns(root) {
    root.appendChild(h("div", { class: "view-head" }, [
      h("div", null, [
        h("h1", { text: "Patterns" }),
        h("p", { text: "Shapes that keep costing you games, pooled across every occurrence. Ranked by total damage, not by how often they happen." })
      ])
    ]));
    var host = h("div", { style: "display:grid;gap:18px" });
    root.appendChild(host);
    host.appendChild(loadingPanel("Looking for recurring shapes…"));

    api.patterns(playerQuery()).then(function (data) {
      clear(host);
      if (!data.patterns.length) {
        host.appendChild(emptyState(
          "Nothing mined yet",
          "Import your games and Orbit will pull out the recurring shapes behind your losses.",
          "Link an account", "#/profile"
        ));
        return;
      }

      var worst = data.patterns[0].totalCost || 1;
      var q = app.player ? "?player=" + encodeURIComponent(app.player) : "";
      host.appendChild(h("div", { class: "row", style: "justify-content:flex-end" }, [
        h("span", { class: "note", style: "margin-right:auto",
                    text: "Take these somewhere else:" }),
        h("a", { class: "btn tiny", href: "/api/export/drills.csv" + q,
                 download: "orbit-drills.csv", text: "Export CSV" }),
        h("a", { class: "btn tiny", href: "/api/export/drills.pgn" + q,
                 download: "orbit-drills.pgn", text: "Export PGN" })
      ]));
      host.appendChild(corpusNote(data.patterns.length));
      host.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Recurring patterns"]),
        h("div", { class: "body tight" }, [
          h("div", { class: "tablewrap" }, [
            h("table", null, [
              h("thead", null, [h("tr", null, [
                h("th", { text: "Pattern" }),
                h("th", { text: "Severity" }),
                h("th", { class: "num", text: "Games" }),
                h("th", { class: "num", text: "Avg cost" }),
                h("th", { class: "num", text: "Warning" }),
                h("th", { text: "Total damage" }),
                h("th", { text: "" })
              ])]),
              h("tbody", null, data.patterns.map(function (row) {
                var drill = "#/drills?pattern=" + encodeURIComponent(row.pattern);
                return h("tr", { class: "clickable",
                  onclick: function (ev) {
                    if (ev.target.closest("a")) return;
                    location.hash = drill;
                  }
                }, [
                  h("td", null, [
                    h("div", { text: row.pattern }),
                    row.motif ? h("div", { class: "motif-key", text: humanKey(row.motif) }) : null
                  ]),
                  h("td", null, [severityMix(row)]),
                  h("td", { class: "num", text: row.games }),
                  h("td", { class: "num", text: row.avgCost + "%" }),
                  h("td", { class: "num", text: row.avgWarningPlies ? row.avgWarningPlies + " ply" : "—" }),
                  h("td", null, [h("div", { class: "bar" }, [
                    h("i", { style: "width:" + Math.round(100 * row.totalCost / worst) + "%" })
                  ])]),
                  h("td", null, [h("a", { class: "btn tiny", href: drill, text: "Drill" })])
                ]);
              }))
            ])
          ])
        ])
      ]));

      if (data.setups.length) {
        host.appendChild(h("div", { class: "panel" }, [
          h("header", null, ["Root causes"]),
          h("div", { class: "body tight" }, [
            h("div", { class: "tablewrap" }, [
              h("table", null, [
                h("thead", null, [h("tr", null, [
                  h("th", { text: "Setup shape" }),
                  h("th", { class: "num", text: "Times" }),
                  h("th", { class: "num", text: "Ways punished" }),
                  h("th", { class: "num", text: "Avg cost" }),
                  h("th", { class: "num", text: "Warning" })
                ])]),
                h("tbody", null, data.setups.map(function (row) {
                  return h("tr", null, [
                    h("td", { text: row.label }),
                    h("td", { class: "num", text: row.occurrences }),
                    h("td", { class: "num", text: row.distinctPunishments }),
                    h("td", { class: "num", text: row.avgCost + "%" }),
                    h("td", { class: "num", text: row.avgWarningPlies ? row.avgWarningPlies + " ply" : "—" })
                  ]);
                }))
              ])
            ])
          ])
        ]));
      }
    }).catch(function (err) { toast(err.message, "error"); });
  }

  /* ====================================================================== */
  /* Analysis                                                                */
  /* ====================================================================== */

  function viewAnalysis(root) {
    var shell = boardShell({ evalbar: true });
    var side = h("div", { class: "side-col" });
    var graphHost = h("div", { style: "margin-top:14px" });
    var movesHost = h("div");
    var state = null, board = null;
    var review = null, marks = null, graph = null, reviewing = false;

    root.appendChild(h("div", { class: "view-head" }, [
      h("div", null, [
        h("h1", { text: "Analysis" }),
        h("p", { text: "Play through a position with the engine running. Right-drag on the board to draw arrows." })
      ])
    ]));
    root.appendChild(h("div", { class: "board-layout" }, [
      h("div", null, [shell.col, graphHost]), side
    ]));

    board = new Board(shell.boardEl, {
      onMove: function (from, to, promo) { playUci(from + to + (promo || "")); }
    });

    var kit = engineKit({
      view: "analysis", board: board, evalbar: shell.evalbar, col: shell.col,
      position: function () {
        if (!state) return null;
        return {
          fen: state.fen, orientation: state.orientation,
          history: state.history, startFen: state.startFen,
          at: state.at != null ? state.at : state.history.length,
          gameOver: state.outcome ? state.outcome.result + " \u2014 " + state.outcome.reason : null
        };
      },
      onPlay: function (uci) { playUci(uci); },
      onUpdate: function () { if (state) renderMoves(); }
    });
    root._onLeave = kit.stop;

    function playUci(uci) {
      api.move(state.id, uci).then(apply).catch(function (e) {
        if (!gone(e, fresh)) toast(e.message, "error");
      });
    }

    var handoff = null;
    try { handoff = sessionStorage.getItem("orbit-pgn"); } catch (e) {}
    if (handoff) {
      try { sessionStorage.removeItem("orbit-pgn"); } catch (e) {}
      api.newGame({ mode: "analysis", pgn: handoff })
        .then(apply)
        .catch(function (e) {
          toast(e.message, "error");
          api.newGame({ mode: "analysis" }).then(apply);
        });
    } else {
      api.newGame({ mode: "analysis" }).then(apply).catch(function (e) { toast(e.message, "error"); });
    }

    function loadPgn(text) {
      if (!text.trim()) return;
      api.newGame({ mode: "analysis", pgn: text })
        .then(function (next) {
          apply(next);
          toast("Loaded " + plural(next.history.length, "move") + ".", "good");
        })
        .catch(function (e) { toast(e.message, "error"); });
    }

    function fresh() { api.newGame({ mode: "analysis" }).then(apply); }

    function seek(ply) {
      api.goto(state.id, ply).then(apply).catch(function (e) {
        if (!gone(e, fresh)) toast(e.message, "error");
      });
    }

    root._onKey = function (ev) {
      if (!state || ev.metaKey || ev.ctrlKey || ev.altKey) return;
      if (typingOrOnBoard()) return;
      var at = state.at != null ? state.at : state.history.length;
      if (ev.key === "ArrowLeft") { seek(at - 1); ev.preventDefault(); }
      else if (ev.key === "ArrowRight") { seek(at + 1); ev.preventDefault(); }
      else if (ev.key === "Home") { seek(0); ev.preventDefault(); }
      else if (ev.key === "End") { seek(state.history.length); ev.preventDefault(); }
    };

    function apply(next, keepReview) {
      soundFor(state, next);
      var changed = state && next.history.length !== state.history.length;
      state = next;
      if (changed && !keepReview) { review = null; marks = null; renderGraph(); }
      board.set(state);
      render();
      kit.refresh();
      if (graph) graph.setCursor(state.at != null ? state.at : state.history.length);
    }

    function renderGraph() {
      clear(graphHost);
      graph = null;
      if (!review) return;
      graph = makeEvalGraph(review.plies, function (i) { seek(i + 1); });
      graphHost.appendChild(graph.panel);
      graph.setCursor(state.at != null ? state.at : state.history.length);
    }

    /* Running the miner over the board you are looking at, so a pasted game
       gets the same graph and annotations as an imported one -- without
       having to import it. */
    function analyseGame() {
      if (reviewing || !state.history.length) return;
      reviewing = true;
      render();
      api.reviewGame(state.id).then(function (job) {
        (function poll() {
          api.job(job.id).then(function (j) {
            if (j.state === "running") { setTimeout(poll, 600); return; }
            reviewing = false;
            if (j.state === "failed") { toast(j.error || "Analysis failed.", "error"); render(); return; }
            review = j.result;
            marks = {};
            review.plies.forEach(function (p) {
              kit.seed(p.fenAfter, p.cp, p.winPct);
              if (p.severity || p.isSetup) marks[p.ply] = p;
            });
            renderGraph();
            render();
            var c = review.counts || {};
            toast("Found " + ((c.blunder || 0) + (c.mistake || 0)) + " real mistakes.", "good");
          }).catch(function (e) { reviewing = false; toast(e.message, "error"); render(); });
        })();
      }).catch(function (e) { reviewing = false; toast(e.message, "error"); render(); });
    }

    function render() {
      clear(side);

      side.appendChild(h("div", { class: "panel" }, [
        h("div", { class: "body" }, [
          h("div", { class: "row" }, [
            h("button", { text: "Flip", onclick: function () { api.flip(state.id).then(apply); } }),
            h("button", { text: "Undo", disabled: !state.history.length,
                           onclick: function () { api.undo(state.id).then(apply); } }),
            h("button", { text: "Reset", onclick: function () {
              review = null; marks = null; renderGraph();
              api.newGame({ mode: "analysis" }).then(apply);
            } }),
            h("button", {
              class: review ? "" : "primary",
              disabled: reviewing || !state.history.length || !engineOn(),
              title: engineOn() ? "" : "Needs Stockfish",
              onclick: analyseGame
            }, reviewing
              ? [h("span", { class: "spinner" }), " Analysing…"]
              : [document.createTextNode(review ? "Re-analyse" : "Analyse whole game")])
          ]),
          h("label", { class: "field" }, [
            h("span", { text: "Position (FEN)" }),
            h("input", {
              type: "text", value: state.fen, spellcheck: "false",
              title: "Paste a FEN and press Enter",
              onchange: function (ev) {
                api.newGame({ mode: "analysis", fen: ev.target.value.trim() })
                  .then(apply)
                  .catch(function (e) { toast(e.message, "error"); });
              }
            })
          ]),
          h("details", { class: "loader" }, [
            h("summary", { text: "Load a game (PGN)" }),
            h("div", { class: "loader-body" }, [
              h("textarea", { id: "pgn-in", spellcheck: "false", style: "min-height:120px",
                placeholder: "1. e4 e5 2. Nf3 Nc6 ..." }),
              h("div", { class: "row" }, [
                h("button", { class: "primary tiny", text: "Load", onclick: function () {
                  loadPgn(document.getElementById("pgn-in").value);
                } }),
                h("button", { class: "tiny", text: "Copy current PGN", onclick: function () {
                  api.pgn(state.id).then(function (d) {
                    if (navigator.clipboard) navigator.clipboard.writeText(d.pgn);
                    document.getElementById("pgn-in").value = d.pgn;
                    toast("PGN copied and shown below.", "good");
                  }).catch(function (e) { toast(e.message, "error"); });
                } })
              ])
            ])
          ])
        ])
      ]));

      side.appendChild(kit.toolbar);
      side.appendChild(kit.readout);
      side.appendChild(kit.linesPanel);
      if (state.live === false) {
        side.appendChild(h("div", { class: "verdict warn" }, [
          h("div", { class: "head" }, [h("span", { text: "Viewing an earlier position" })]),
          h("div", { class: "detail", text: "Playing a move from here replaces the rest of the game." }),
          h("div", { class: "row", style: "margin-top:8px" }, [
            h("button", { class: "tiny", text: "Back to the end",
              onclick: function () { seek(state.history.length); } })
          ])
        ]));
      }
      side.appendChild(movesHost);
      renderMoves();

      if (review) {
        var at = (state.at != null ? state.at : state.history.length) - 1;
        var here = marks && marks[at];
        if (here) {
          side.appendChild(h("div", { class: "verdict " + (here.severity === "blunder" ? "fail" : "warn") }, [
            h("div", { class: "head" }, [
              h("span", { text: (GLYPH[here.severity] || "○") + " " + (here.severity || "setup move") }),
              here.lostPct != null
                ? h("span", { class: "mono", style: "font-weight:400;font-size:.82rem",
                              text: "−" + here.lostPct + " win%" })
                : null
            ]),
            here.motif ? h("div", { class: "detail", text: here.motif + (here.detail ? " — " + here.detail : "") }) : null,
            here.pattern ? h("div", null, [h("span", { class: "patternchip", text: here.pattern })]) : null
          ]));
        }
      }

      if (state.outcome) {
        side.appendChild(h("div", { class: "panel" }, [
          h("div", { class: "body" }, [
            h("strong", { text: state.outcome.result }),
            h("span", { style: "color:var(--ink-2)", text: " " + state.outcome.reason })
          ])
        ]));
      }
    }

    /* Scores and marks change as the sweep fills in, so only the list
       repaints -- an open PGN box or a half-typed FEN is not wiped each time a
       move gets its number. */
    function renderMoves() {
      var scored = kit.showsEval();
      var merged = scored ? kit.marks(state.history, state.startFen) : {};
      // A whole-game analysis knows more than a live score -- motifs, the setup
      // move behind a mistake -- so where both have a mark, it wins.
      if (marks) for (var ply in marks) merged[ply] = marks[ply];
      swapMoveList(movesHost, moveListPanel(state, seek, merged,
        scored ? kit.evals(state.history) : null),
        state.at != null ? state.at : state.history.length);
    }
  }

  /* ====================================================================== */
  /* Play                                                                    */
  /* ====================================================================== */

  var LEVEL_NOTE = {
    1: "barely looks ahead",
    2: "sees one move deep",
    3: "spots simple threats",
    4: "punishes loose pieces",
    5: "finds most tactics",
    6: "strong club player",
    7: "very hard to beat",
    8: "full strength"
  };

  var START_COUNT = { p: 8, n: 2, b: 2, r: 2, q: 1 };
  var PIECE_VALUE = { p: 1, n: 3, b: 3, r: 5, q: 9 };

  /* What each side has captured, worked out from the FEN. */
  function captured(fen) {
    var placement = fen.split(" ")[0];
    var have = { w: {}, b: {} };
    for (var i = 0; i < placement.length; i++) {
      var ch = placement[i];
      if (!/[a-zA-Z]/.test(ch)) continue;
      var side = ch === ch.toUpperCase() ? "w" : "b";
      var t = ch.toLowerCase();
      have[side][t] = (have[side][t] || 0) + 1;
    }
    var out = { w: [], b: [], score: 0 };
    ["q", "r", "b", "n", "p"].forEach(function (t) {
      var lostByWhite = START_COUNT[t] - (have.w[t] || 0);
      var lostByBlack = START_COUNT[t] - (have.b[t] || 0);
      for (var i = 0; i < lostByBlack; i++) out.w.push(t);   // White took these
      for (var j = 0; j < lostByWhite; j++) out.b.push(t);
      out.score += (lostByBlack - lostByWhite) * PIECE_VALUE[t];
    });
    return out;
  }

  function playerCard(opts) {
    var kids = [
      h("span", { class: "pc-dot " + opts.color }),
      h("span", { class: "pc-name", text: opts.name })
    ];
    if (opts.taken && opts.taken.length) {
      kids.push(h("span", { class: "pc-taken" }, opts.taken.map(function (t) {
        return h("span", { class: "cap " + (opts.color === "white" ? "b" : "w"),
                           html: capGlyph(t) });
      })));
    }
    if (opts.edge > 0) kids.push(h("span", { class: "pc-edge", text: "+" + opts.edge }));
    if (opts.thinking) {
      kids.push(h("span", { class: "pc-state" }, [h("span", { class: "spinner" }), " thinking"]));
    } else if (opts.turn) {
      kids.push(h("span", { class: "pc-state", text: "to move" }));
    }
    return h("div", { class: "playercard" + (opts.turn ? " active" : "") }, kids);
  }

  function capGlyph(type) {
    return '<svg viewBox="0 0 45 45" class="pc-svg">' + window.pieceBody(type) + "</svg>";
  }

  function viewPlay(root) {
    var shell = boardShell({ evalbar: true });
    var side = h("div", { class: "side-col" });
    var topCard = h("div"), bottomCard = h("div");
    var movesHost = h("div");
    var state = null, board = null, thinking = false;
    var config = { color: "white", level: 4 };

    root.appendChild(h("div", { class: "view-head" }, [
      h("div", null, [
        h("h1", { text: "Play" }),
        h("p", { text: "Eight strength rungs. The lower ones cap the engine's search so it genuinely misses things, rather than playing random moves." })
      ])
    ]));
    root.appendChild(h("div", { class: "board-layout" }, [
      h("div", null, [topCard, shell.col, bottomCard]), side
    ]));

    board = new Board(shell.boardEl, {
      onMove: function (from, to, promo) {
        board.setInteractive(false);
        api.move(state.id, from + to + (promo || ""))
          .then(function (next) { apply(next); return maybeEngine(); })
          .catch(function (e) {
            if (gone(e, start)) return;
            toast(e.message, "error");
            board.setInteractive(true);
          });
      }
    });

    var kit = engineKit({
      view: "play", board: board, evalbar: shell.evalbar, col: shell.col,
      position: function () {
        if (!state) return null;
        return {
          fen: state.fen, orientation: state.orientation,
          history: state.history, startFen: state.startFen, at: state.history.length,
          busy: !!(state.engineToMove || thinking),
          gameOver: state.outcome ? state.outcome.result + " \u2014 " + state.outcome.reason : null
        };
      },
      onUpdate: function () { if (state) renderMoves(); }
    });
    root._onLeave = kit.stop;

    start();

    function start() {
      thinking = false;
      api.newGame({ mode: "play", color: config.color, level: config.level })
        .then(function (next) { apply(next); return maybeEngine(); })
        .catch(function (e) { toast(e.message, "error"); });
    }

    /* The player's move is on screen before the engine is asked for its reply,
       so the wait reads as the opponent thinking rather than the app hanging. */
    function maybeEngine() {
      if (!state || !state.engineToMove) return Promise.resolve();
      thinking = true;
      render();
      return api.engineMove(state.id)
        .then(function (next) { thinking = false; apply(next); })
        .catch(function (e) {
          thinking = false;
          if (gone(e, start)) return;
          toast(e.message, "error");
          render();
        });
    }

    function apply(next) {
      soundFor(state, next);
      state = next;
      board.setOrientation(state.orientation);
      board.set(state);
      board.setInteractive(!state.outcome && !state.resigned && !state.engineToMove);
      render();
      kit.refresh();
    }

    function render() {
      var me = state.orientation;
      var them = me === "white" ? "black" : "white";
      var caps = captured(state.fen);
      var edge = me === "white" ? caps.score : -caps.score;

      clear(topCard); clear(bottomCard);
      topCard.appendChild(playerCard({
        color: them, name: "Stockfish \u00b7 level " + state.level,
        taken: caps[them === "white" ? "w" : "b"],
        edge: Math.max(0, -edge),
        turn: state.turn === them && !state.outcome,
        thinking: thinking
      }));
      bottomCard.appendChild(playerCard({
        color: me, name: "You",
        taken: caps[me === "white" ? "w" : "b"],
        edge: Math.max(0, edge),
        turn: state.turn === me && !state.outcome && !thinking
      }));

      clear(side);

      if (state.outcome || state.resigned) {
        var won, label, reason;
        if (state.resigned) {
          won = false; label = "You resigned"; reason = "Better luck next game.";
        } else {
          won = state.outcome.winner === me;
          label = state.outcome.winner == null ? "Draw" : (won ? "You won" : "You lost");
          reason = state.outcome.reason;
        }
        side.appendChild(h("div", { class: "verdict " + (won ? "pass" : "fail") }, [
          h("div", { class: "head" }, [
            h("span", { text: label }),
            state.outcome ? h("span", { class: "mono", style: "font-weight:400;font-size:.8rem",
                                        text: state.outcome.result }) : null
          ]),
          h("div", { class: "detail", text: reason }),
          h("div", { class: "row", style: "margin-top:10px" }, [
            h("button", { class: "primary", text: "Play again", onclick: start }),
            h("button", { text: "Analyse it", onclick: toAnalysis })
          ])
        ]));
      }

      side.appendChild(kit.toolbar);
      side.appendChild(kit.readout);
      side.appendChild(kit.linesPanel);
      side.appendChild(movesHost);
      renderMoves();

      side.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["New game"]),
        h("div", { class: "body" }, [
          h("div", { class: "row" }, [
            h("label", { class: "field" }, [
              h("span", { text: "You play" }),
              h("div", { class: "seg" }, ["white", "black"].map(function (c) {
                return h("button", {
                  type: "button", text: c === "white" ? "White" : "Black",
                  "aria-pressed": config.color === c ? "true" : "false",
                  onclick: function () { config.color = c; render(); }
                });
              }))
            ]),
            h("label", { class: "field" }, [
              h("span", { text: "Strength" }),
              h("select", {
                onchange: function (ev) { config.level = parseInt(ev.target.value, 10); render(); }
              }, [1, 2, 3, 4, 5, 6, 7, 8].map(function (n) {
                return h("option", { value: n, selected: n === config.level, text: "Level " + n });
              }))
            ])
          ]),
          h("p", { class: "note", text: "Level " + config.level + " \u2014 " + LEVEL_NOTE[config.level] }),
          h("div", { class: "row" }, [
            h("button", { class: "primary", text: "Start", onclick: start }),
            h("button", {
              text: "Take back", disabled: !state.history.length || thinking,
              onclick: function () {
                api.undo(state.id).then(apply).catch(function (e) { toast(e.message, "error"); });
              }
            }),
            h("button", { text: "Flip", onclick: function () {
              api.flip(state.id).then(apply).catch(function (e) { toast(e.message, "error"); });
            } }),
            (!state.outcome && !state.resigned && state.history.length)
              ? h("button", { text: "Resign", onclick: function () {
                  api.resign(state.id).then(apply).catch(function (e) { toast(e.message, "error"); });
                } })
              : null
          ]),
          !engineOn()
            ? h("p", { class: "note",
                       text: "No engine found, so nothing will answer your moves. Install Stockfish to play." })
            : null
        ])
      ]));

    }

    function renderMoves() {
      var scored = kit.showsEval();
      swapMoveList(movesHost, moveListPanel(state, null,
        scored ? kit.marks(state.history, state.startFen) : null,
        scored ? kit.evals(state.history) : null), state.history.length);
    }

    function toAnalysis() {
      api.pgn(state.id).then(function (d) {
        sessionStorage.setItem("orbit-pgn", d.pgn);
        location.hash = "#/analysis?from=play";
      }).catch(function (e) { toast(e.message, "error"); });
    }
  }

  /* ====================================================================== */
  /* Openings                                                                */
  /* ====================================================================== */

  function viewOpenings(root, params) {
    /* "" means your own imported games; anything else is a collection key from
       the master library, so the same board answers "what do I play here" and
       "what does Alekhine play here". */
    var source = (params && params.get("source")) || "";
    var sourceHost = h("div", { class: "chips", style: "margin-bottom:14px" });
    var shell = boardShell({ evalbar: true });
    var side = h("div", { class: "side-col" });
    var path = [];       // ucis
    var sans = [];
    // Moves stepped back over, so Forward and the right arrow can replay them.
    // Playing anything else from here forgets them, as a browser does.
    var forward = [];
    var movesHost = h("div");
    var noteHost = h("div");
    // uci -> { cp, winPct, behind, best } for every move on the two lists.
    var candidateScores = null;
    var candidateCache = {};
    var evalCells = {};
    /* Null until quiz mode is on; then it holds the scratch session the board
       gets its legal moves from, the running score, and what has been tried
       from this position so a repeat guess is not counted twice. */
    var quiz = null;
    var latest = null;   // the last explorer payload, for the quiz to check
    var board = new Board(shell.boardEl, {
      onMove: function (from, to, promo) {
        if (quiz) { onQuizMove(from, to, promo); return; }
        board.setInteractive(false);
        step(from + to + (promo || ""));
      }
    });

    var kit = engineKit({
      view: "openings", board: board, evalbar: shell.evalbar, col: shell.col,
      position: function () {
        // A quiz asks for the book move, and the engine's arrow would answer it.
        if (!latest || quiz) return null;
        return {
          fen: latest.fen, orientation: board.orientation,
          history: latest.history || [], startFen: latest.startFen,
          at: (latest.history || []).length
        };
      },
      onPlay: function (uci) { if (!quiz) step(uci); },
      // The lists are priced after the position's own number is in, so they
      // never hold up the score being read.
      extra: function () { return scoreCandidates(); },
      onUpdate: function () { if (latest) renderLive(); }
    });
    root._onLeave = kit.stop;

    root._onKey = function (ev) {
      if (quiz || !latest || ev.metaKey || ev.ctrlKey || ev.altKey) return;
      if (typingOrOnBoard()) return;
      if (ev.key === "ArrowLeft" && path.length) { back(1); ev.preventDefault(); }
      else if (ev.key === "ArrowRight" && forward.length) { step(forward[0]); ev.preventDefault(); }
      else if (ev.key === "Home" && path.length) { back(path.length); ev.preventDefault(); }
      else if (ev.key === "End" && forward.length) {
        path = path.concat(forward);
        forward = [];
        load();
        ev.preventDefault();
      }
    };

    root.appendChild(h("div", { class: "view-head" }, [
      h("div", null, [
        h("h1", { text: "Openings" }),
        h("p", { text: "Play any move on the board, in the book or not, and the engine scores it along with every continuation below. Read your own games or any grandmaster collection; positions are keyed on the position itself, so transpositions merge." })
      ])
    ]));
    root.appendChild(sourceHost);
    root.appendChild(h("div", { class: "board-layout" }, [shell.col, side]));
    loadSources();

    var summaryHost = h("div", { style: "margin-top:18px" });
    root.appendChild(summaryHost);

    board.setInteractive(false);
    side.appendChild(loadingPanel(source ? "Reading those games\u2026" : "Reading your games\u2026"));
    load();
    // Both of these describe *your* corpus, so they have nothing to say about
    // a grandmaster's games and are left off when one is selected.
    if (!source) { loadSummary(); loadDamage(); }

    /* ---- quiz mode ------------------------------------------------------ */

    function startQuiz() {
      quiz = { sessionId: null, right: 0, wrong: 0, tried: [] };
      forward = [];
      kit.refresh(0);
      armQuiz();
    }

    function stopQuiz() {
      quiz = null;
      board.drawArrows([]);
      // Back to exploring: the board takes any move again and the engine returns.
      load();
    }

    /* A scratch session per position, the same trick drills use: the server
       owns move legality, so the board cannot accept a move without one. */
    function armQuiz() {
      if (!quiz || !latest) return;
      quiz.tried = [];
      // A verdict is set just before the position advances, so it has to
      // survive the reload that follows -- but a crumb jump, which sets no
      // pending verdict, must clear it.
      quiz.feedback = quiz.pending || null;
      quiz.pending = null;
      board.setInteractive(false);
      api.newGame({ mode: "analysis", fen: latest.fen, color: latest.turn })
        .then(function (state) {
          if (!quiz) return;
          quiz.sessionId = state.id;
          quiz.state = {
            fen: state.fen, legal: state.legal, turn: state.turn,
            promotesFrom: state.promotesFrom, check: state.check, lastMove: null
          };
          board.set(quiz.state);
          board.setInteractive(true);
          render(latest);
        })
        .catch(function (e) { toast(e.message, "error"); });
    }

    function onQuizMove(from, to, promo) {
      if (!quiz || !latest) return;
      var uci = from + to + (promo || "");
      var hit = (latest.book || []).filter(function (b) { return b.uci === uci; })[0];
      var repeat = quiz.tried.indexOf(uci) >= 0;
      if (!repeat) quiz.tried.push(uci);

      if (hit) {
        // Credit only for a first-guess hit; finding it after three misses is
        // not the same as knowing it, and scoring it the same would say so.
        if (quiz.tried.length === 1) quiz.right += 1;
        quiz.pending = { ok: true, name: hit.name, eco: hit.eco, san: hit.san,
                         cold: quiz.tried.length === 1 };
        path.push(hit.uci); sans.push(hit.san);
        load();
        return;
      }
      if (!repeat) quiz.wrong += 1;
      quiz.feedback = { ok: false, uci: uci };
      // Put the piece back: a move that is not in the book leads nowhere here.
      if (quiz.state) board.set(quiz.state);
      render(latest);
    }

    function revealBookMove() {
      var top = (latest && latest.book || [])[0];
      if (!top) return;
      if (quiz) { quiz.wrong += 1; quiz.pending = null; }
      path.push(top.uci); sans.push(top.san);
      load();
    }

    function quizPanel(data) {
      var lines = data.book || [];
      var fb = quiz.feedback;
      var body = [];

      if (fb && fb.ok) {
        body.push(h("div", { class: "quiz-verdict pass" }, [
          h("b", { text: fb.san }),
          document.createTextNode(fb.cold
            ? " \u2014 book. " + fb.name
            : " \u2014 book, but not first try. " + fb.name)
        ]));
      } else if (fb) {
        body.push(h("div", { class: "quiz-verdict fail",
                             text: "Not a named line from here. Try another." }));
      }

      if (!lines.length) {
        body.push(h("p", { class: "note",
          text: "The book ends here \u2014 no named line continues. Step back to keep going." }));
      } else {
        body.push(h("div", { class: "prompt" }, [
          h("div", { class: "who",
                     text: (data.turn === "white" ? "White" : "Black") + " to play" }),
          h("div", { class: "ask", text: lines.length === 1
            ? "One named move from here. Find it."
            : plural(lines.length, "named move") + " from here. Find one." })
        ]));
      }

      body.push(h("div", { class: "row" }, [
        lines.length
          ? h("button", { text: "Show me", onclick: revealBookMove })
          : null,
        h("button", { class: "ghost", text: "Stop quiz", onclick: stopQuiz })
      ]));

      side.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Quiz", h("span", {
          class: "note mono",
          style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
          text: quiz.right + " right \u00b7 " + quiz.wrong + " wrong"
        })]),
        h("div", { class: "body" }, body)
      ]));
    }

    /* Named theory one move away, so the explorer keeps going past the edge of
       your own games -- which is exactly where knowing the line matters. */
    function bookPanel(data) {
      var lines = data.book || [];
      if (!lines.length) return;
      var shown = lines.slice(0, 14);
      side.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Book", h("span", {
          class: "note",
          style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
          text: lines.length > shown.length
            ? shown.length + " of " + lines.length + " named lines"
            : plural(lines.length, "named line")
        })]),
        h("div", { class: "body tight" }, [
          h("div", { class: "bookhead" }, [
            h("span", { text: "Move" }), h("span", { text: "Eval" }),
            h("span", { text: "Opening" }),
            h("span", { text: "Lines" }), h("span", { text: "ECO" })
          ]),
          h("div", { class: "booklist" }, shown.map(function (b) {
            return h("button", {
              class: "bookrow", type: "button",
              onmouseenter: function () {
                board.drawArrows([{ from: b.uci.slice(0, 2), to: b.uci.slice(2, 4) }]);
              },
              onmouseleave: function () { kit.restoreArrows(); },
              onclick: function () { step(b.uci); }
            }, [
              h("span", { class: "mono bk-san", text: b.san }),
              h("span", { class: "bk-ev" }, [evalCell(b.uci)]),
              h("span", { class: "bk-name", text: b.name }),
              // How much theory runs through this move -- the difference
              // between a main line and a curiosity, in one number.
              h("span", { class: "bk-lines mono",
                          text: b.lines ? String(b.lines) : "—",
                          title: b.lines
                            ? b.lines + " named lines continue from here"
                            : "no deeper named lines" }),
              h("span", { class: "eco", text: b.eco })
            ]);
          }))
        ])
      ]));
    }

    /* The parameter must not be called `sans`, or it shadows the closure
       variable the breadcrumbs are read from. */
    function jumpTo(ucis, labels) {
      path = ucis.slice();
      sans = (labels || []).slice();
      forward = [];
      load();
    }

    /* Any legal move extends the line, in the book or out of it. The explorer
       used to be a read-only walk through games that happened; the move worth
       asking about in an opening is usually the one nobody in the list played. */
    function step(uci) {
      if (forward.length && forward[0] === uci) forward.shift();
      else forward = [];
      path.push(uci);
      load();
    }

    function back(count) {
      if (!count || !path.length) return;
      forward = path.splice(path.length - count, count).concat(forward);
      load();
    }

    function toAnalysis() {
      var hist = (latest && latest.history) || [];
      if (!hist.length) return;
      var text = hist.map(function (e) {
        return (e.white ? e.moveNumber + ". " : "") + e.san;
      }).join(" ");
      try { sessionStorage.setItem("orbit-pgn", text); } catch (e) {}
      location.hash = "#/analysis";
    }


    /* One chip per source. Your own games are always first and always there;
       the rest are whatever the master library has been asked to keep. */
    function loadSources() {
      api.mastersLibrary("?limit=60").then(function (data) {
        var loaded = (data.collections || []).filter(function (c) { return c.loaded; });
        clear(sourceHost);
        sourceHost.appendChild(sourceChip("Your games", ""));
        loaded.forEach(function (c) {
          sourceChip(c.name + " (" + c.loaded + ")", c.key);
        });
        sourceHost.appendChild(h("a", {
          class: "chip", href: "#/masters",
          text: loaded.length ? "+ more" : "+ add a grandmaster"
        }));
      }).catch(function () { /* the picker is optional; the board is not */ });
    }

    function sourceChip(label, key) {
      var btn = h("button", {
        class: "chip", type: "button", text: label,
        "aria-pressed": source === key ? "true" : "false",
        onclick: function () {
          if (source === key) return;
          source = key;
          path = []; sans = []; forward = [];
          quiz = null;
          board.setInteractive(false);
          loadSources();
          clear(summaryHost);
          if (!source) { loadSummary(); loadDamage(); }
          load();
        }
      });
      sourceHost.appendChild(btn);
      return btn;
    }

    function loadDamage() {
      api.openingDamage(playerQuery()).then(function (data) {
        if (!data.hasNames) {
          summaryHost.appendChild(h("div", { class: "panel" }, [
            h("div", { class: "body" }, [
              h("p", { class: "note", html: "Opening names are not loaded. Run <b>python scripts/fetch_reference.py</b> to fetch the ECO list (0.4 MB) and every game gets named." })
            ])
          ]));
          return;
        }
        if (!data.openings.length) return;
        summaryHost.appendChild(h("div", { class: "panel" }, [
          h("header", null, ["Where your mistakes happen"]),
          h("div", { class: "body tight" }, [
            h("div", { class: "tablewrap" }, [
              h("table", null, [
                h("thead", null, [h("tr", null, [
                  h("th", { text: "Opening" }),
                  h("th", { class: "num", text: "Games" }),
                  h("th", { class: "num", text: "Mistakes" }),
                  h("th", { class: "num", text: "Blunders" }),
                  h("th", { class: "num", text: "Damage / game" })
                ])]),
                h("tbody", null, data.openings.map(function (o) {
                  return h("tr", { class: "opening-row" }, [
                    h("td", null, [
                      h("span", { class: "eco", text: o.eco || "" }),
                      document.createTextNode(o.opening)
                    ]),
                    h("td", { class: "num", text: o.games }),
                    h("td", { class: "num", text: o.mistakes || "\u2014" }),
                    h("td", { class: "num", text: o.blunders || "\u2014" }),
                    h("td", { class: "num", text: o.perGame ? o.perGame + "%" : "\u2014" })
                  ]);
                }))
              ])
            ])
          ])
        ]));
      }).catch(function () { /* optional panel */ });
    }

    function loadSummary() {
      api.explorerSummary().then(function (sum) {
        clear(summaryHost);
        if (sum.empty) return;

        function lineRow(label, ln, note) {
          if (!ln || !ln.moves.length) return null;
          return h("div", { class: "linerow" }, [
            h("div", { class: "flabel", text: label }),
            h("div", { class: "mono linetext", text: ln.text }),
            h("div", { class: "note", text: note(ln) })
          ]);
        }

        summaryHost.appendChild(h("div", { class: "panel" }, [
          h("header", null, ["Your repertoire", h("span", {
            class: "note", style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
            text: sum.games + " games" })]),
          h("div", { class: "body" }, [
            lineRow("Most played", sum.popular, function (ln) {
              return ln.games + " of your games reach the end of this line";
            }),
            lineRow("Your book ends here", sum.book, function (ln) {
              return ln.plies
                ? "after " + Math.ceil(ln.plies / 2) + " moves you stop repeating yourself — "
                  + ln.games + " games reach this far, then every game goes its own way"
                : "no position recurs across your games yet";
            })
          ])
        ]));

        if (sum.branches.length) {
          summaryHost.appendChild(h("div", { class: "panel" }, [
            h("header", null, ["Decision points"]),
            h("div", { class: "body" }, [
              h("p", { class: "note", text: "Positions your games actually split at. A line you always answer the same way is memorised; these are the ones still costing you thought." }),
              h("div", { class: "branches" }, sum.branches.map(function (b) {
                return h("button", { class: "branch", onclick: function () {
                  jumpTo(b.path, b.line);
                } }, [
                  h("span", { class: "mono branch-line", text: b.line.join(" ") || "start" }),
                  h("span", { class: "branch-replies" }, b.replies.map(function (r) {
                    return h("span", { class: "reply", text: r.san + " " + r.share + "%" });
                  })),
                  h("span", { class: "branch-games mono", text: b.games + "g" })
                ]);
              }))
            ])
          ]));
        }
      }).catch(function () { /* summary is a bonus; the explorer still works */ });
    }

    function load() {
      var asked = path.join(" ");
      api.explorer(path, source).then(function (data) {
        // Stepping quickly can land answers out of order; only the newest
        // question gets to draw.
        if (asked !== path.join(" ")) return;
        latest = data;
        sans = (data.history || []).map(function (e) { return e.san; });
        candidateScores = candidateCache[source + "|" + data.fen] || null;
        board.set({
          fen: data.fen, turn: data.turn,
          legal: quiz ? {} : (data.legal || {}),
          promotesFrom: data.promotesFrom || [],
          lastMove: data.lastMove || null, check: data.check || null
        });
        board.setInteractive(!quiz);
        render(data);
        // Quiz mode needs a fresh scratch session for the new position before
        // the board will accept anything.
        if (quiz) armQuiz();
        kit.refresh();
      }).catch(function (err) {
        toast(err.message, "error");
        // Put the line back to the last position that loaded.
        if (latest) path = (latest.history || []).map(function (e) { return e.uci; });
        board.setInteractive(!quiz);
      });
    }

    function render(data) {
      clear(side);
      evalCells = {};

      if (!quiz) {
        side.appendChild(kit.toolbar);
        side.appendChild(kit.readout);
        side.appendChild(kit.linesPanel);
      }
      side.appendChild(movesHost);
      renderMoves();

      // In quiz mode the answers are the thing being asked for, so the panels
      // that list them are replaced rather than merely collapsed.
      if (quiz) {
        quizPanel(data);
        return;
      }

      side.appendChild(noteHost);

      if (data.empty) {
        // Which games are missing decides the advice -- your own corpus and an
        // unfetched grandmaster need different buttons. Neither stops the
        // board: the book and the engine work without a single game.
        side.appendChild(h("div", { class: "panel" }, [
          h("div", { class: "body" }, [
            h("p", { class: "note", text: source
              ? source + " has not been fetched, so there are no games to count. The book and the engine still work."
              : "No games imported, so there are no games to count. The book and the engine still work." }),
            h("div", { class: "row" }, [
              h("a", { class: "btn tiny", href: source ? "#/masters" : "#/profile",
                       text: source ? "Open the library" : "Link an account" })
            ])
          ])
        ]));
      } else if (!data.moves.length) {
        side.appendChild(h("div", { class: "panel" }, [
          h("div", { class: "body" }, [h("p", { class: "note", text: (data.book || []).length
            ? "None of these games continue from here \u2014 but the book does."
            : path.length
              ? "Out of the games and out of the book. The engine is the guide from here."
              : "No continuations recorded from here." })])
        ]));
      } else {
        side.appendChild(h("div", { class: "panel" }, [
          h("header", null, ["Continuations", h("span", { class: "hnote",
            text: source ? "in " + source + "\u2019s games" : "in your games" })]),
          h("div", { class: "body tight" }, [
            h("table", null, [
              h("thead", null, [h("tr", null, [
                h("th", { text: "Move" }),
                h("th", { class: "num", text: "Eval",
                          title: "The engine's score after this move" }),
                h("th", { class: "num", text: "Games" }),
                h("th", { class: "num", text: "Share" }),
                h("th", { class: "num", text: "Scored",
                          title: "What the side to move scored in these games" })
              ])]),
              h("tbody", null, data.moves.map(function (mv) {
                return h("tr", {
                  class: "clickable",
                  onmouseenter: function () {
                    board.drawArrows([{ from: mv.uci.slice(0, 2), to: mv.uci.slice(2, 4) }]);
                  },
                  onmouseleave: function () { kit.restoreArrows(); },
                  onclick: function () { step(mv.uci); }
                }, [
                  h("td", { class: "mono", text: mv.san }),
                  h("td", { class: "num" }, [evalCell(mv.uci)]),
                  h("td", { class: "num", text: mv.games }),
                  h("td", { class: "num", text: mv.share + "%" }),
                  h("td", { class: "num", text: mv.scoreForMover + "%" })
                ]);
              }))
            ])
          ])
        ]));
      }

      bookPanel(data);
      renderLive();
    }

    /* The line so far as a move list: navigation on top, the opening's name,
       and a score against every move once the engine has been round. */
    function renderMoves() {
      if (!latest) return;
      var data = latest;
      var hist = data.history || [];
      var scored = kit.showsEval() && !quiz;
      var header = ["Line"];
      if ((data.book || []).length && !quiz) {
        header.push(h("button", { class: "tiny", text: "Quiz me", onclick: startQuiz }));
      }
      var nav = h("div", { class: "row line-nav" }, [
        h("button", { class: "tiny", text: "\u23ee", title: "Back to the start (Home)",
                      disabled: !path.length || !!quiz,
                      onclick: function () { back(path.length); } }),
        h("button", { class: "tiny", text: "\u2039", title: "Back a move (\u2190)",
                      disabled: !path.length || !!quiz,
                      onclick: function () { back(1); } }),
        h("button", { class: "tiny", text: "\u203a", title: "Forward again (\u2192)",
                      disabled: !forward.length || !!quiz,
                      onclick: function () { step(forward[0]); } }),
        h("button", { class: "tiny", text: "Flip",
                      onclick: function () { board.flip(); kit.redraw(); } }),
        h("button", { class: "tiny", text: "Open in Analysis", disabled: !hist.length,
                      onclick: toAnalysis })
      ]);
      var about = [nav];
      if (data.opening) {
        about.push(h("div", null, [h("span", { class: "patternchip", text: data.opening })]));
      }
      about.push(h("p", { class: "note", text: source
        ? data.games + " of " + source + "\u2019s games reached this position."
        : data.games + " of your games reached this position." }));
      swapMoveList(movesHost, moveListPanel(
        { history: hist, at: hist.length },
        quiz ? null : function (count) { if (count < path.length) back(path.length - count); },
        scored ? kit.marks(hist, data.startFen) : null,
        scored ? kit.evals(hist) : null,
        { header: header, before: about,
          empty: "Play a move on the board, or pick one from the lists below." }
      ), hist.length);
    }

    function renderLive() {
      renderMoves();
      Object.keys(evalCells).forEach(function (uci) {
        evalCells[uci].forEach(function (span) { paintCell(span, uci); });
      });
      paintEngineNote();
    }

    function evalCell(uci) {
      var span = h("span", { class: "ev-chip cand-ev", "data-side": "level" });
      (evalCells[uci] = evalCells[uci] || []).push(span);
      paintCell(span, uci);
      return span;
    }

    function paintCell(span, uci) {
      if (!kit.showsEval()) { span.hidden = true; return; }
      span.hidden = false;
      var s = candidateScores && candidateScores[uci];
      if (!s) {
        span.textContent = candidateScores ? "\u2014" : "\u2026";
        span.dataset.side = "level";
        span.title = candidateScores ? "Not scored" : "Scoring\u2026";
        span.classList.remove("is-best");
        return;
      }
      span.textContent = formatEval(s.cp);
      span.dataset.side = evalSide(s.cp);
      span.classList.toggle("is-best", !!s.best);
      span.title = s.best
        ? "The best of these moves, by the engine"
        : "Gives away " + s.behind + " win% against the engine\u2019s choice here";
    }

    /* Every move on both lists, priced by one search restricted to those moves.
       "Behind" is measured against the engine's own choice when that is known,
       so a list whose best entry is still a mistake says so. */
    function scoreCandidates() {
      if (!latest || quiz || !kit.showsEval()) return null;
      var data = latest;
      var cacheKey = source + "|" + data.fen;
      if (candidateCache[cacheKey]) {
        candidateScores = candidateCache[cacheKey];
        renderLive();
        return null;
      }
      var ucis = [];
      (data.moves || []).forEach(function (m) { if (ucis.indexOf(m.uci) < 0) ucis.push(m.uci); });
      (data.book || []).slice(0, 14).forEach(function (b) { if (ucis.indexOf(b.uci) < 0) ucis.push(b.uci); });
      if (!ucis.length) {
        candidateScores = {};
        renderLive();
        return null;
      }
      return api.analyse({ fen: data.fen, moves: ucis.slice(0, 20), movetime: 1.2 })
        .then(function (res) {
          if (latest !== data) return;
          var scores = {};
          var bestWin = null;
          (res.lines || []).forEach(function (line) {
            scores[line.uci] = { cp: line.cp, winPct: line.winPct };
            if (bestWin == null || line.winPct > bestWin) bestWin = line.winPct;
          });
          var top = kit.cached(data.fen);
          var whiteToMove = data.turn === "white";
          var ceiling = top && top.win != null ? (whiteToMove ? top.win : 100 - top.win) : bestWin;
          if (bestWin != null && (ceiling == null || bestWin > ceiling)) ceiling = bestWin;
          Object.keys(scores).forEach(function (uci) {
            var s = scores[uci];
            s.behind = Math.max(0, Math.round((ceiling - s.winPct) * 10) / 10);
            s.best = s.winPct === bestWin;
          });
          candidateCache[cacheKey] = scores;
          candidateScores = scores;
          renderLive();
        });
    }

    /* The engine's first choice, when it is on neither list. The move the games
       never tried and the book does not name is exactly the one worth seeing. */
    function paintEngineNote() {
      clear(noteHost);
      if (quiz || !latest || !kit.showsEval()) return;
      var top = kit.cached(latest.fen);
      if (!top || !top.uci) return;
      var listed = (latest.moves || []).some(function (m) { return m.uci === top.uci; })
        || (latest.book || []).some(function (b) { return b.uci === top.uci; });
      if (listed) return;
      var anyList = (latest.moves || []).length || (latest.book || []).length;
      noteHost.appendChild(h("div", { class: "engine-note" }, [
        h("span", { class: "note", text: anyList
          ? "The engine\u2019s first choice is on neither list:"
          : "Out of the games and the book. The engine\u2019s choice:" }),
        h("button", {
          class: "tiny", type: "button", title: "Play it",
          onmouseenter: function () {
            board.drawArrows([{ from: top.uci.slice(0, 2), to: top.uci.slice(2, 4) }]);
          },
          onmouseleave: function () { kit.restoreArrows(); },
          onclick: function () { step(top.uci); }
        }, [
          h("b", { class: "mono", text: top.san }),
          h("span", { class: "ev-chip", "data-side": evalSide(top.cp), text: formatEval(top.cp) })
        ])
      ]));
    }
  }

  /* ====================================================================== */
  /* Import                                                                  */
  /* ====================================================================== */

  function viewImport(root) {
    root.appendChild(h("div", { class: "view-head" }, [
      h("div", null, [
        h("h1", { text: "Paste PGN" }),
        h("p", { text: "Reads your games, mines them for mistakes, and builds your pattern list. Games need evaluations to be mined \u2014 either the ones Lichess embeds in analysed games, or ones a local Stockfish works out." })
      ])
    ]));

    var host = h("div", { class: "import-layout" });
    var main = h("div", { style: "display:grid;gap:18px" });
    var aside = h("div", { style: "display:grid;gap:14px;align-content:start" });
    root.appendChild(host);

    var pgnText = "", pgnName = "";
    var formHost = h("div");
    var result = h("div");
    main.appendChild(h("div", { class: "row" }, [
      h("p", { class: "note", text: "Games from an account come in on their own once it is linked." }),
      h("a", { class: "btn tiny", href: "#/profile", text: "Link an account" })
    ]));
    main.appendChild(formHost);
    main.appendChild(result);
    host.appendChild(main);
    host.appendChild(aside);
    renderAside();

    render();

    function render() {
      clear(formHost);
      formHost.appendChild(pasteForm());
    }

    function pasteForm() {
      return h("div", { class: "panel" }, [
        h("header", null, ["Paste PGN"]),
        h("div", { class: "body" }, [
          h("label", { class: "field" }, [
            h("span", { text: "PGN \u2014 one game or many" }),
            h("textarea", {
              placeholder: "[Event \"Rated blitz game\"]\n[White \"...\"]\n[Black \"...\"]\n\n1. e4 { [%eval 0.17] } e5 { [%eval 0.22] } ...",
              spellcheck: "false",
              oninput: function (e) { pgnText = e.target.value; }
            })
          ]),
          h("label", { class: "field", style: "max-width:280px" }, [
            h("span", { text: training.hasProfile()
              ? "Your name in them, if it is not a linked account" : "Your name in these games (optional)" }),
            h("input", { type: "text", placeholder: "matches the White or Black tag",
              spellcheck: "false", oninput: function (e) { pgnName = e.target.value; } })
          ]),
          h("div", { class: "row" }, [
            h("button", { class: "primary", text: "Mine this PGN", onclick: runPaste })
          ]),
          h("div", { class: "howto" }, [
            h("h4", { text: "Getting PGN that carries evaluations" }),
            h("ul", null, [
              h("li", { html: "On a Lichess game page, open the <b>\u22ee</b> menu and choose <b>Download PGN</b>. Run computer analysis on the game first, or the export has no evaluations in it." }),
              h("li", { html: "For your whole history: <b>lichess.org/@/&lt;you&gt;/download</b>, ticking <b>Include analysis evals</b> and <b>Include clock times</b>." }),
              h("li", { html: "Files too big to paste go through <b>scripts/import_pgn.py</b> instead." })
            ])
          ])
        ])
      ]);
    }

    /* What is already here, and the two conditions that decide whether an
       import produces anything: an engine to evaluate unanalysed games, and the
       ECO list to name positions. Both were previously invisible. */
    function renderAside() {
      clear(aside);
      var corpus = (app.status && app.status.corpus) || {};
      var engine = (app.status && app.status.engine) || {};

      aside.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["In your corpus"]),
        h("div", { class: "body" }, [
          h("div", { class: "kv" }, [
            h("span", { text: "Games" }),
            h("b", { class: "mono", text: String(corpus.importedGames || 0) }),
            h("span", { text: "Mistakes found" }),
            h("b", { class: "mono", text: String(corpus.nodes || 0) }),
            h("span", { text: "Patterns" }),
            h("b", { class: "mono", text: String(corpus.patterns || 0) }),
            h("span", { text: "Players" }),
            h("b", { class: "mono", text: String((corpus.players || []).length) })
          ]),
          corpus.importedGames
            ? h("a", { class: "btn", href: "#/patterns", text: "See the patterns" })
            : h("p", { class: "note",
                       text: "Nothing imported yet. Everything else in Orbit is built from this." })
        ])
      ]));

      aside.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Engine"]),
        h("div", { class: "body" }, [
          h("p", { class: "note" }, [
            h("span", { class: "dot", "data-state": engine.available ? "on" : "off" }),
            document.createTextNode(" " + (engine.available
              ? (engine.name || "Engine") + " found. Games without embedded evaluations get analysed here."
              : "No engine found. Only games that already carry evaluations can be mined \u2014 which means Lichess games you ran computer analysis on, and no Chess.com games at all."))
          ])
        ])
      ]));

      var named = corpus.openings || 0;
      aside.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Opening names"]),
        h("div", { class: "body" }, [
          named
            ? h("p", { class: "note",
                       text: named.toLocaleString() + " openings loaded. Positions get named, and transpositions still resolve." })
            : h("p", { class: "note",
                       text: "Not loaded. Without them nothing can be named \u2014 no opening column, no book, no repertoire quiz. 0.4 MB from the Lichess ECO list." }),
          h("button", {
            class: named ? "" : "primary",
            text: named ? "Refresh names" : "Fetch opening names",
            onclick: fetchNames
          })
        ])
      ]));
    }

    function fetchNames() {
      var ui = busy("Fetching opening names\u2026");
      ui.meta.textContent = "About 0.4 MB, then every imported game gets named.";
      api.openingNames()
        .then(function (job) { follow(job, ui, namesDone); })
        .catch(function (err) { failed(err); });
    }

    function namesDone(data) {
      clear(result);
      result.appendChild(h("div", { class: "verdict pass" }, [
        h("div", { class: "head" }, [h("span", { text: "Opening names loaded" })]),
        h("div", { class: "detail", text: (data.openings || 0).toLocaleString()
          + " openings. " + (data.named
            ? plural(data.named, "game") + " already imported got named."
            : "Nothing imported yet needed naming.") })
      ]));
      refreshStatus().then(renderAside);
    }

    var polling = null;

    function busy(label) {
      clear(result);
      var bar = h("i");
      var line = h("p", null, [h("span", { class: "spinner" }), " " + label]);
      var meta = h("p", { class: "note", text: "Games that need local analysis take a second or two each." });
      var stop = h("button", { class: "tiny", text: "Stop", disabled: true });
      result.appendChild(h("div", { class: "panel" }, [
        h("div", { class: "body" }, [
          line,
          h("div", { class: "bar" }, [bar]),
          h("div", { class: "row", style: "justify-content:space-between;align-items:center" }, [meta, stop])
        ])
      ]));
      return { line: line, bar: bar, meta: meta, stop: stop };
    }

    function follow(job, ui, finish) {
      finish = finish || done;
      ui.stop.disabled = false;
      ui.stop.onclick = function () {
        ui.stop.disabled = true;
        api.cancelJob(job.id).catch(function () {});
      };

      function tick() {
        api.job(job.id).then(function (j) {
          if (j.state === "running") {
            var pct = j.total ? Math.round(100 * j.done / j.total) : 0;
            ui.bar.style.width = pct + "%";
            clear(ui.line);
            ui.line.appendChild(h("span", { class: "spinner" }));
            ui.line.appendChild(document.createTextNode(" " + (j.message || "Working…")));
            ui.meta.textContent = j.eta != null
              ? "About " + formatDuration(j.eta) + " left."
              : "Started " + formatDuration(j.elapsed) + " ago.";
            polling = setTimeout(tick, 700);
            return;
          }
          ui.stop.disabled = true;
          if (j.state === "failed") { failed(new Error(j.error || "Import failed.")); return; }
          if (j.result) finish(j.result, j.state === "cancelled");
          else failed(new Error("The import stopped without a result."));
        }).catch(function (err) { failed(err); });
      }
      tick();
    }

    function runPaste() {
      if (!pgnText.trim()) { toast("Paste some PGN first.", "error"); return; }
      var ui = busy("Reading pasted games\u2026");
      // Reading games takes a while, so the server answers with a job to follow
      // rather than a result. This page used to treat the one as the other, and
      // announced that nothing had been imported while the import was running.
      var name = pgnName.trim();
      if (training.hasProfile() && !name) {
        request("/api/profiles/" + app.player + "/paste", { method: "POST", body: { pgn: pgnText } })
          .then(function (job) { follow(job, ui, pasted); }).catch(failed);
        return;
      }
      api.importPgn({ pgn: pgnText, username: name })
        .then(function (job) { follow(job, ui, done); })
        .catch(failed);
    }

    function pasted(data) {
      clear(result);
      result.appendChild(h("div", { class: "verdict " + (data.games ? "pass" : "fail") }, [
        h("div", { class: "head" }, [h("span", { text: data.games
          ? "Read " + plural(data.games, "game") + " of yours" : "None of these games were yours" })]),
        h("div", { class: "detail", text: data.games
          ? "Found " + plural(data.moments, "position") + " to train on and " + plural(data.mistakes, "mistake") + "."
          : "No linked account is playing in them. Type the name you use there and try again." })
      ].concat(data.problems && data.problems.length ? [h("div", { class: "note", text: data.problems.join(" ") })] : [])));
      if (data.games) result.appendChild(h("div", { class: "row", style: "margin-top:14px" }, [
        h("a", { class: "btn primary", href: "#/coach", text: "Go to Coach" })]));
      refreshStatus().then(renderAside);
    }

    function done(data, stopped) {
      clear(result);

      if (!data.usable) {
        result.appendChild(h("div", { class: "verdict fail" }, [
          h("div", { class: "head" }, [
            h("span", { text: "Read " + plural(data.games, "game") + ", mined none" })
          ]),
          h("div", { class: "detail", text: "None of them carried evaluations, and there is no engine here to work them out. The games are stored for the opening explorer, but no mistakes could be extracted." })
        ]));
        result.appendChild(h("div", { class: "panel", style: "margin-top:14px" }, [
          h("div", { class: "body" }, [
            h("h4", { text: "Two ways to fix this" }),
            h("ul", { class: "howto-list" }, [
              h("li", { html: "Install Stockfish (<b>winget install --id Stockfish.Stockfish</b>) and restart Orbit. Then anything can be mined." }),
              h("li", { html: "Or run computer analysis on the games in Lichess first, then re-import \u2014 the evaluations come across with them." })
            ])
          ])
        ]));
        refreshStatus().then(renderAside);
        return;
      }

      var bits = ["Mined " + data.mined + " of " + plural(data.games, "game") + "."];
      if (data.skipped) {
        bits.push(data.skipped + " skipped \u2014 no evaluations, and no engine to supply them.");
      }
      bits.push("Found " + plural(data.nodes, "mistake") + "; the corpus now holds " +
                data.corpus.nodes + " across " + data.corpus.patterns + " named patterns.");

      result.appendChild(h("div", { class: "verdict pass" }, [
        h("div", { class: "head" }, [h("span", { text: (stopped ? "Stopped after " : "Imported ") + plural(data.games, "game") })]),
        h("div", { class: "detail", text: bits.join(" ") })
      ]));
      result.appendChild(h("div", { class: "row", style: "margin-top:14px" }, [
        h("a", { class: "btn primary", href: "#/drills", text: "Start drilling" }),
        h("a", { class: "btn", href: "#/patterns", text: "See patterns" })
      ]));
      refreshStatus().then(renderAside);
    }

    function failed(err) {
      clear(result);
      result.appendChild(h("div", { class: "verdict fail" }, [
        h("div", { class: "head" }, [h("span", { text: "Import failed" })]),
        h("div", { class: "detail", text: err.message })
      ]));
    }
  }

  var GLYPH = { blunder: "??", mistake: "?", inaccuracy: "?!" };

  /* ---- evaluation graph (shared by Review and Analysis) ---------------- */

  var GRAPH_W = 720, GRAPH_H = 132;

  function svgEl(tag, attrs) {
    var e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }

  /* Returns { panel, setCursor(index) }. Draws White's share of the position
     as a filled area, so the graph reads like the eval bar laid on its side. */
  function makeEvalGraph(plies, onSeek) {
    var n = plies.length;
    var xs = function (i) { return n < 2 ? 0 : (i / (n - 1)) * GRAPH_W; };
    var ys = function (pct) { return GRAPH_H - (pct / 100) * GRAPH_H; };

    var last = 50, pts = [];
    for (var i = 0; i < n; i++) {
      var v = plies[i].winPct;
      if (v == null) v = last; else last = v;
      pts.push([xs(i), ys(v)]);
    }

    var line = pts.map(function (p, i) {
      return (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1);
    }).join(" ");
    var area = line + " L" + GRAPH_W + "," + GRAPH_H + " L0," + GRAPH_H + " Z";

    var svg = svgEl("svg", {
      viewBox: "0 0 " + GRAPH_W + " " + GRAPH_H,
      "class": "evalgraph", preserveAspectRatio: "none"
    });
    svg.appendChild(svgEl("rect", { x: 0, y: 0, width: GRAPH_W, height: GRAPH_H, "class": "g-black" }));
    svg.appendChild(svgEl("path", { d: area, "class": "g-white" }));
    svg.appendChild(svgEl("line", { x1: 0, y1: GRAPH_H / 2, x2: GRAPH_W, y2: GRAPH_H / 2, "class": "g-mid" }));
    svg.appendChild(svgEl("path", { d: line, "class": "g-line" }));

    plies.forEach(function (p, i) {
      if (p.isSetup) {
        svg.appendChild(svgEl("circle", { cx: xs(i), cy: pts[i][1], r: 4.5, "class": "g-dot setup" }));
      }
      if (p.severity && p.severity !== "inaccuracy") {
        svg.appendChild(svgEl("circle", { cx: xs(i), cy: pts[i][1], r: 4, "class": "g-dot " + p.severity }));
      }
    });

    var marker = svgEl("line", { x1: 0, y1: 0, x2: 0, y2: GRAPH_H, "class": "g-cursor" });
    svg.appendChild(marker);

    if (onSeek) {
      svg.addEventListener("click", function (ev) {
        var r = svg.getBoundingClientRect();
        onSeek(Math.round(((ev.clientX - r.left) / r.width) * (n - 1)));
      });
    }

    var panel = h("div", { class: "panel graphpanel" }, [
      // Not "Evaluation": the side column now has a panel by that name showing
      // the score of the position you are on. This one is the shape of the
      // whole game, and two identical headers on one screen help nobody.
      h("header", null, ["How the game went", h("span", {
        "class": "note", style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
        text: onSeek ? "click to jump" : "" })]),
      h("div", { class: "body tight" }, [svg])
    ]);

    return {
      panel: panel,
      setCursor: function (at) {
        var x = n < 2 ? 0 : (at / (n - 1)) * GRAPH_W;
        marker.setAttribute("x1", x);
        marker.setAttribute("x2", x);
      }
    };
  }

  /* ====================================================================== */
  /* Review                                                                  */
  /* ====================================================================== */

  function viewReview(root, params) {
    var gameId = params.get("game");
    if (!gameId) return reviewList(root);
    // A starred move links here with its ply, so it opens where you left it
    // rather than at the end of the game.
    var ply = parseInt(params.get("ply"), 10);
    return reviewGame(root, gameId, isNaN(ply) ? null : ply);
  }

  function reviewList(root) {
    root.appendChild(h("div", { class: "view-head" }, [
      h("div", null, [
        h("h1", { text: "Review" }),
        h("p", { text: "Your games, worst first by number of real mistakes. Open one, judge it yourself, then see what the engine thinks." })
      ])
    ]));
    var host = h("div");
    root.appendChild(host);

    host.appendChild(loadingPanel("Reading your games…"));
    api.games(playerQuery()).then(function (data) {
      clear(host);
      if (!data.games.length) {
        host.appendChild(emptyState(
          "No games imported",
          "Review works from the games you have imported. Bring some in and every mistake in them becomes reviewable.",
          "Link an account", "#/profile"
        ));
        return;
      }
      var all = data.games.slice().sort(function (a, b) { return b.mistakes - a.mistakes; });
      var starredGames = {};       // gameId -> true, filled below
      var onlyStarred = false;
      var tbody = h("tbody");
      var count = h("span", {
        style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0"
      });
      var filter = h("input", {
        type: "search", class: "listfilter", autocomplete: "off",
        placeholder: "Filter by player, opening, ECO or date\u2026",
        oninput: function () { draw(); }
      });
      var starChip = h("button", {
        class: "chip", type: "button", hidden: true,
        "aria-pressed": "false",
        onclick: function () {
          onlyStarred = !onlyStarred;
          starChip.setAttribute("aria-pressed", onlyStarred ? "true" : "false");
          starChip.textContent = (onlyStarred ? STAR_ON : STAR_OFF) + starChip.dataset.rest;
          draw();
        }
      });
      var chips = h("div", { class: "chips", style: "margin-top:9px" }, [starChip]);

      function draw() {
        var q = filter.value.trim().toLowerCase();
        var rows = !q ? all : all.filter(function (g) {
          return [g.white, g.black, g.opening, g.eco, g.playedAt, g.result]
            .join(" ").toLowerCase().indexOf(q) >= 0;
        });
        if (onlyStarred) {
          rows = rows.filter(function (g) { return starredGames[g.gameId]; });
        }
        count.textContent = q
          ? rows.length + " of " + all.length
          : plural(all.length, "game") + " imported";
        clear(tbody);
        if (!rows.length) {
          tbody.appendChild(h("tr", null, [
            h("td", { colspan: "6", class: "empty",
                      text: "No game matches \u201c" + filter.value.trim() + "\u201d." })
          ]));
          return;
        }
        rows.forEach(function (g) {
          tbody.appendChild(h("tr", {
            class: "clickable",
            onclick: function () { location.hash = "#/review?game=" + encodeURIComponent(g.gameId); }
          }, [
            h("td", null, [
              starredGames[g.gameId]
                ? h("span", { class: "sev star", text: STAR_ON, title: "Starred" })
                : null,
              document.createTextNode(g.white)
            ]),
            h("td", { text: g.black }),
            h("td", { class: "gm-open" }, g.opening
              ? [h("span", { class: "eco", text: g.eco || "" }),
                 document.createTextNode(g.opening)]
              : [h("span", { style: "color:var(--ink-3)", text: "\u2014" })]),
            h("td", { class: "mono", text: g.result }),
            h("td", { class: "mono", style: "color:var(--ink-3)", text: g.playedAt || "\u2014" }),
            h("td", { class: "num" }, [
              g.mistakes
                ? h("span", { class: "sev-count", text: String(g.mistakes) })
                : h("span", { style: "color:var(--ink-3)", text: "\u2014" })
            ])
          ]));
        });
      }

      // Anything with a star on it -- the game itself, or a move inside it.
      api.stars().then(function (d) {
        (d.stars || []).forEach(function (s) { starredGames[s.gameId] = true; });
        var n = Object.keys(starredGames).length;
        if (!n) return;
        starChip.hidden = false;
        starChip.dataset.rest = " Starred (" + n + ")";
        starChip.textContent = STAR_OFF + starChip.dataset.rest;
        // The table was drawn before this resolved, so it has no stars on it.
        draw();
      }).catch(function () { /* the filter is optional */ });

      host.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Games", count]),
        h("div", { class: "body tight" }, [
          h("div", { class: "filterbar" }, [filter, chips]),
          h("div", { class: "tablewrap" }, [
            h("table", null, [
              h("thead", null, [h("tr", null, [
                h("th", { text: "White" }), h("th", { text: "Black" }),
                h("th", { text: "Opening" }),
                h("th", { text: "Result" }), h("th", { text: "Date" }),
                h("th", { class: "num", text: "Mistakes" })
              ])]),
              tbody
            ])
          ])
        ])
      ]));
      draw();
    }).catch(function (err) { toast(err.message, "error"); });
  }

  function reviewGame(root, gameId, startPly) {
    var shell = boardShell({ evalbar: true });
    var side = h("div", { class: "side-col" });
    var head = h("div", { class: "view-head" });
    var graphHost = h("div", { style: "margin-top:14px" });
    var movesHost = h("div");
    var board = new Board(shell.boardEl, {});
    board.setInteractive(false);
    var plyHistory = null;      // the plies in the shape the engine kit reads

    var kit = engineKit({
      view: "review", board: board, evalbar: shell.evalbar, col: shell.col,
      position: function () {
        // A blind review with the engine's opinion on screen is not one.
        if (!game || !game.plies.length || blind) return null;
        var p = game.plies[at];
        return {
          fen: p.fenAfter, orientation: board.orientation,
          history: plyHistory, startFen: game.plies[0].fenBefore, at: at + 1,
          note: p.clock != null ? formatDuration(p.clock) + " left" : ""
        };
      },
      onUpdate: function () { if (game) { renderMoves(); liveGraph(); } }
    });
    root._onLeave = kit.stop;

    root.appendChild(head);
    root.appendChild(h("div", { class: "board-layout" }, [
      h("div", null, [shell.col, graphHost]), side
    ]));

    var game = null, at = 0;
    /* Your own judgement first. A game opened from the list hides everything the
       engine thinks until you have said what you think and asked to see it; one
       opened at a particular move is being looked up, not reviewed, and is not
       hidden. */
    var blind = false, verdicts = {}, outcome = null;
    /* { game: bool, plies: { ply: note } } -- loaded alongside the game so the
       move list can mark the starred plies on its first render. */
    var stars = { game: false, plies: {} };

    Promise.all([
      api.game_(gameId),
      api.starsFor(gameId).catch(function () { return { game: false, plies: {} }; }),
      training.hasProfile()
        ? request("/api/practice" + playerQuery(["kind=review"])).catch(function () { return { practice: [] }; })
        : Promise.resolve({ practice: [] })
    ]).then(function (both) {
      var data = both[0];
      game = data;
      plyHistory = game.plies.map(function (p) {
        return { san: p.san, uci: p.uci, white: p.white, moveNumber: p.moveNumber, fen: p.fenAfter };
      });
      // Stored evaluations go straight in; the engine only fills the gaps.
      game.plies.forEach(function (p) { kit.seed(p.fenAfter, p.cp, p.winPct); });
      stars = { game: !!both[1].game, plies: both[1].plies || {} };
      var reviewed = both[2].practice.some(function (r) { return r.ref === gameId; });
      blind = startPly == null && !reviewed && game.hasEvals && game.plies.length > 12;
      if (game.you) board.setOrientation(game.you);
      renderHead();
      var last = data.plies.length ? data.plies.length - 1 : 0;
      goto(blind ? 0 : startPly == null ? last : Math.max(0, Math.min(last, startPly)));
      renderGraph();
    }).catch(function (err) {
      // A stale link -- most often a game cleared by a re-seed. An empty board
      // with a toast is a dead end; say what happened and offer a way out.
      clear(head);
      head.appendChild(h("div", null, [h("h1", { text: "Review" })]));
      shell.col.hidden = true;
      clear(side);
      side.appendChild(h("div", { class: "verdict fail" }, [
        h("div", { class: "head" }, [h("span", { text: "That game is not here" })]),
        h("div", { class: "detail", text: err.message +
          " It may have been cleared by a re-seed, or the link may be from an older corpus." }),
        h("div", { class: "row", style: "margin-top:10px" }, [
          h("a", { class: "btn primary", href: "#/review", text: "All games" }),
          h("a", { class: "btn", href: "#/profile", text: "Bring in games" })
        ])
      ]));
    });

    function renderHead() {
      clear(head);
      var c = game.counts || {};
      head.appendChild(h("div", null, [
        h("h1", { text: game.white + " \u2013 " + game.black }),
        h("p", { text: [game.result, game.playedAt, game.opening].filter(Boolean).join("  \u00b7  ") })
      ]));
      var acc = game.accuracy || {};
      var tiles = [
        { k: "Blunders", v: c.blunder || 0 },
        { k: "Mistakes", v: c.mistake || 0 },
        { k: "Inaccuracies", v: c.inaccuracy || 0 }
      ];
      // Accuracy needs evaluations, so a game imported without them has none.
      if (acc.white != null || acc.black != null) {
        tiles.push({ k: "White accuracy",
                     v: acc.white == null ? "—" : acc.white + "%" });
        tiles.push({ k: "Black accuracy",
                     v: acc.black == null ? "—" : acc.black + "%" });
      }
      head.appendChild(starButton({
        starred: stars.game,
        label: { on: "Starred", off: "Star game" },
        title: "Keep this game to come back to",
        body: function () { return { gameId: gameId }; },
        onChange: function (on) { stars.game = on; }
      }));
      if (!blind) head.appendChild(h("div", { class: "stats" }, tiles.map(function (s) {
        return h("div", { class: "stat" }, [
          h("div", { class: "k", text: s.k }), h("div", { class: "v", text: String(s.v) })
        ]);
      })));
      head.appendChild(h("div", { class: "row" }, [
        h("a", { class: "btn", href: "#/review", text: "All games" }),
        h("button", { text: "Open in Analysis", onclick: function () {
          var lines = [
            '[White "' + game.white + '"]',
            '[Black "' + game.black + '"]',
            '[Result "' + game.result + '"]',
            "",
            game.plies.map(function (p, i) {
              return (p.white ? (i / 2 + 1) + ". " : "") + p.san;
            }).join(" ")
          ];
          try { sessionStorage.setItem("orbit-pgn", lines.join("\n")); } catch (e) {}
          location.hash = "#/analysis";
        } })
      ]));
    }

    function goto(index) {
      if (!game || !game.plies.length) return;
      at = Math.max(0, Math.min(game.plies.length - 1, index));
      var p = game.plies[at];
      board.set({
        fen: p.fenAfter, legal: {}, turn: p.white ? "black" : "white",
        lastMove: [p.uci.slice(0, 2), p.uci.slice(2, 4)]
      });
      renderSide();
      markGraph();
      kit.refresh();
    }

    function renderSide() {
      clear(side);
      var p = game.plies[at];

      // Stored scores are used as they are. The engine is asked only for what
      // the review does not already know, and for the best moves when they are on.
      if (blind) side.appendChild(blindPanel(p));
      else {
        if (outcome) side.appendChild(outcomePanel());
        side.appendChild(kit.toolbar);
        side.appendChild(kit.readout);
        side.appendChild(kit.linesPanel);
      }

      if (!blind && (p.severity || p.isSetup)) {
        var cls = p.severity === "blunder" ? "fail" : p.severity ? "warn" : "warn";
        var bits = [];
        if (p.severity) {
          bits.push(h("div", { class: "head" }, [
            h("span", { text: (GLYPH[p.severity] || "") + " " + p.severity }),
            h("span", { class: "mono", style: "font-weight:400;font-size:.82rem",
                        text: "\u2212" + p.lostPct + " win%" })
          ]));
          if (p.motif) bits.push(h("div", { class: "detail", text: p.motif + (p.detail ? " \u2014 " + p.detail : "") }));
          if (p.pattern) bits.push(h("div", null, [h("span", { class: "patternchip", text: p.pattern })]));
        }
        if (p.isSetup) {
          bits.push(h("div", { class: "detail",
            text: "This quiet move is what set up a later mistake" + (p.setupFor ? ": " + p.setupFor : ".") }));
        }
        side.appendChild(h("div", { class: "verdict " + cls }, bits));
      }

      side.appendChild(starPanel(p));

      side.appendChild(h("div", { class: "panel" }, [
        h("div", { class: "body" }, [
          h("div", { class: "row" }, [
            h("button", { class: "tiny", text: "\u23ee", title: "Start", onclick: function () { goto(0); } }),
            h("button", { class: "tiny", text: "\u2039", title: "Back (\u2190)", onclick: function () { goto(at - 1); } }),
            h("button", { class: "tiny", text: "\u203a", title: "Forward (\u2192)", onclick: function () { goto(at + 1); } }),
            h("button", { class: "tiny", text: "\u23ed", title: "End", onclick: function () { goto(game.plies.length - 1); } }),
            h("button", { class: "tiny", text: "Flip", onclick: function () { board.flip(); goto(at); } })
          ]),
          h("p", { class: "note", text: "Arrow keys step through the game." })
        ])
      ]));

      side.appendChild(movesHost);
      renderMoves();
    }

    function renderMoves() {
      swapMoveList(movesHost, moveGrid(), at);
    }

    /* ---- reviewing blind ------------------------------------------------- */

    function blindPanel(p) {
      var count = Object.keys(verdicts).length, chosen = verdicts[p.ply];
      return h("div", { class: "panel" }, [
        h("header", null, ["Your judgement first"]),
        h("div", { class: "body" }, [
          h("p", { text: "Step through and stop where the game turned. Say who stood better there, then see what the engine thinks." }),
          h("div", { class: "field" }, [
            // Not the label style: capitals turn a pawn move into a bishop's.
            h("span", { class: "asis", text: "After " + (p.white ? p.moveNumber + "." : p.moveNumber + "\u2026") + p.san }),
            h("div", { class: "seg" }, [["white", "White better"], ["level", "Level"], ["black", "Black better"]].map(function (v) {
              return h("button", {
                type: "button", text: v[1], "aria-pressed": chosen === v[0] ? "true" : "false",
                onclick: function () {
                  if (verdicts[p.ply] === v[0]) delete verdicts[p.ply];
                  else verdicts[p.ply] = v[0];
                  renderSide();
                }
              });
            }))
          ]),
          h("div", { class: "row" }, [
            h("button", { class: count >= 3 ? "primary" : "", text: "Show the engine\u2019s verdict", onclick: reveal }),
            h("span", { class: "note", text: count
              ? plural(count, "position") + " judged" + (count < 3 ? ", three or more is better" : "")
              : "Judge at least three positions" })
          ])
        ])
      ]);
    }

    function reveal() {
      var judged = Object.keys(verdicts).map(Number);
      var turning = game.plies.filter(function (p) { return p.severity === "blunder"; });
      var right = judged.filter(function (ply) {
        var win = game.plies[ply] && game.plies[ply].winPct;
        if (win == null) return false;
        return verdicts[ply] === (win >= 60 ? "white" : win <= 40 ? "black" : "level");
      });
      // Within a move either side: stopping just before the blunder is, if
      // anything, the better place to have stopped.
      var found = turning.filter(function (p) {
        return judged.some(function (ply) { return Math.abs(ply - p.ply) <= 2; });
      });
      outcome = { judged: judged.length, right: right.length, turning: turning.length, found: found.length };
      blind = false;
      if (judged.length) {
        logPractice({ kind: "review", ref: gameId, passed: judged.length >= 3,
                      score: Math.round(100 * right.length / judged.length), detail: outcome });
      }
      renderHead();
      renderGraph();
      goto(turning.length ? turning[0].ply : at);
    }

    function outcomePanel() {
      var o = outcome;
      return h("div", { class: "verdict" }, [
        h("div", { class: "head" }, [h("span", { text: o.judged
          ? "You judged " + o.right + " of " + plural(o.judged, "position") + " as the engine does"
          : "Revealed without a judgement" })]),
        h("div", { class: "detail", text: o.turning
          ? "The game turned " + (o.turning === 1 ? "once" : o.turning + " times") + ", and you stopped at "
            + (o.found === o.turning ? (o.turning === 1 ? "it" : "all of them") : o.found + ".") + (o.found === o.turning ? "." : "")
            + " You are looking at the first one now."
          : "Neither side made a big blunder in this one." })
      ]);
    }

    /* A star on one move, with a note. The note is what makes it useful a
       month later: "star" on its own tells you something mattered here and not
       what. Saved on blur rather than per keystroke. */
    function starPanel(p) {
      var key = String(p.ply);
      var starred = Object.prototype.hasOwnProperty.call(stars.plies, key);
      var note = h("input", {
        type: "text", class: "listfilter starnote",
        placeholder: "Why is this worth coming back to?",
        value: stars.plies[key] || "",
        onchange: function () {
          stars.plies[key] = note.value;
          api.starNote({ gameId: gameId, ply: p.ply, label: p.san, note: note.value })
            .then(function () { renderSide(); })
            .catch(function (e) { toast(e.message, "error"); });
        }
      });
      var body = [
        h("div", { class: "row", style: "align-items:center" }, [
          starButton({
            starred: starred,
            label: { on: "Starred", off: "Star this move" },
            title: "Mark " + p.san + " as worth coming back to",
            body: function () { return { gameId: gameId, ply: p.ply, label: p.san }; },
            onChange: function (on) {
              if (on) stars.plies[key] = note.value || "";
              else delete stars.plies[key];
              renderSide();
            }
          }),
          h("span", { class: "note mono", text: p.san })
        ])
      ];
      if (starred) body.push(note);
      return h("div", { class: "panel plain" }, [h("div", { class: "body" }, body)]);
    }

    function moveGrid() {
      var showEval = kit.showsEval() && !blind;
      // Stored marks come from the import-time analysis and know about motifs;
      // live marks only speak for a game imported without scores.
      var live = showEval ? kit.marks(plyHistory, game.plies[0].fenBefore) : {};
      var scored = showEval && game.plies.some(function (p) {
        return p.cp != null || kit.evalAt(p.fenAfter) != null;
      });
      var grid = h("div", { class: "moves annotated" + (scored ? " scored" : "") });
      layoutMoves(grid, game.plies, function (p, i) { return cell(i); });
      function cell(index) {
        var p = game.plies[index];
        var kids = [h("span", { class: "san", text: p.san })];
        if (blind) {
          if (verdicts[p.ply]) kids.push(h("span", { class: "sev setup", text: "\u25cf", title: "You judged this position" }));
        } else if (p.severity) kids.push(h("span", { class: "sev " + p.severity, text: GLYPH[p.severity] }));
        else if (p.isSetup) kids.push(h("span", { class: "sev setup", text: "\u25cb" }));
        else if (live[index]) {
          kids.push(h("span", { class: "sev " + live[index].severity, text: GLYPH[live[index].severity],
                                title: "gave away " + live[index].lostPct + " win%" }));
        }
        if (Object.prototype.hasOwnProperty.call(stars.plies, String(p.ply))) {
          kids.push(h("span", { class: "sev star", text: STAR_ON,
                                title: stars.plies[String(p.ply)] || "Starred" }));
        }
        var cpHere = !showEval ? null : p.cp != null ? p.cp : kit.evalAt(p.fenAfter);
        if (cpHere != null) kids.push(evalChip(cpHere, p.severity ? p : live[index]));
        return h("button", {
          class: "mv", "aria-current": index === at ? "true" : "false",
          onclick: function () { goto(index); }
        }, kids);
      }
      var panel = h("div", { class: "panel movelist" }, [
        h("header", null, scored
          ? ["Moves", h("span", { class: "hnote", text: settings.pov === "black"
              ? "scores from Black\u2019s side" : "scores from White\u2019s side" })]
          : ["Moves"]),
        h("div", { class: "body tight" }, [grid])
      ]);
      // Follow the move being looked at.
      setTimeout(function () {
        var cur = grid.querySelector('.mv[aria-current="true"]');
        if (cur) grid.scrollTop = Math.max(0, cur.offsetTop - grid.clientHeight / 2 + cur.offsetHeight / 2);
      }, 0);
      return panel;
    }

    /* ---- evaluation graph ------------------------------------------- */

    var graph = null;

    function renderGraph() {
      clear(graphHost);
      graph = null;
      if (blind) return;
      if (!game.hasEvals) {
        graphHost.appendChild(h("div", { class: "panel" }, [
          h("div", { class: "body" }, [h("p", { class: "note",
            text: engineOn()
              ? "No evaluations were stored with this game. With Evaluation on, the engine scores every move and the graph appears once it has."
              : "No evaluations stored for this game, and no engine to score it. Install Stockfish and the graph fills in." })])
        ]));
        return;
      }
      graph = makeEvalGraph(game.plies, goto);
      graphHost.appendChild(graph.panel);
      markGraph();
    }

    /* A game imported without scores gets its graph once the sweep has been
       round every move, drawn from the same numbers as the move list. */
    function liveGraph() {
      if (!game || game.hasEvals || graph || !kit.showsEval()) return;
      var plies = [];
      for (var i = 0; i < game.plies.length; i += 1) {
        var c = kit.cached(game.plies[i].fenAfter);
        if (!c || c.win == null) return;
        plies.push({ winPct: c.win, severity: game.plies[i].severity, isSetup: game.plies[i].isSetup });
      }
      clear(graphHost);
      graph = makeEvalGraph(plies, goto);
      graphHost.appendChild(graph.panel);
      markGraph();
    }

    function markGraph() {
      if (graph) graph.setCursor(at);
    }

    root._onKey = function (ev) {
      if (!game) return;
      if (ev.key === "ArrowLeft") { goto(at - 1); ev.preventDefault(); }
      else if (ev.key === "ArrowRight") { goto(at + 1); ev.preventDefault(); }
      else if (ev.key === "Home") { goto(0); ev.preventDefault(); }
      else if (ev.key === "End") { goto(game.plies.length - 1); ev.preventDefault(); }
    };
  }

  /* ====================================================================== */
  /* Glossary                                                                */
  /* ====================================================================== */

  function viewGlossary(root, params) {
    var only = params.get("only");

    root.appendChild(h("div", { class: "view-head" }, [
      h("div", null, [
        h("h1", { text: "Glossary" }),
        h("p", { text: "The vocabulary, and which of it Orbit finds in your games by itself. Terms it detects carry your own count; the rest are here because you will meet the word even though nothing here looks for it." })
      ])
    ]));

    var host = h("div", { style: "display:grid;gap:18px" });
    root.appendChild(host);

    api.glossary(playerQuery()).then(function (data) {
      var seen = data.terms.filter(function (t) { return t.count > 0; });
      var detected = data.terms.filter(function (t) { return t.detected; });

      root.querySelector(".view-head").appendChild(statStrip([
        { k: "Terms", v: data.terms.length },
        { k: "Detected", v: detected.length },
        { k: "Seen in your games", v: seen.length }
      ]));

      var filters = h("div", { class: "chips", style: "margin-bottom:4px" }, [
        chip("All", !only, "#/glossary"),
        chip("Detected", only === "detected", "#/glossary?only=detected"),
        chip("Happened to you", only === "mine", "#/glossary?only=mine")
      ]);
      host.appendChild(filters);

      data.categories.forEach(function (cat) {
        var terms = data.terms.filter(function (t) {
          if (t.category !== cat) return false;
          if (only === "detected") return t.detected;
          if (only === "mine") return t.count > 0;
          return true;
        });
        if (!terms.length) return;

        host.appendChild(h("div", { class: "panel" }, [
          h("header", null, [cat, h("span", {
            class: "note", style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
            text: plural(terms.length, "term") })]),
          h("div", { class: "body tight" }, [
            h("div", { class: "terms" }, terms.map(renderTerm))
          ])
        ]));
      });

      if (!host.querySelector(".terms")) {
        host.appendChild(emptyState(
          "Nothing to show",
          only === "mine"
            ? "None of these have happened in your games yet. Import some and come back."
            : "No terms match this filter.",
          "Link an account", "#/profile"
        ));
      }
    }).catch(function (err) { toast(err.message, "error"); });

    function chip(label, active, href) {
      return h("a", {
        class: "chip", href: href, "aria-pressed": active ? "true" : "false", text: label
      });
    }

    function renderTerm(t) {
      var head = [h("span", { class: "term-name", text: t.term })];
      if (t.aka) head.push(h("span", { class: "term-aka", text: "also: " + t.aka }));
      if (t.detected) {
        head.push(h("span", { class: "term-tag detected", text: "detected" }));
      } else {
        head.push(h("span", { class: "term-tag", text: "reference" }));
      }
      if (t.count) {
        head.push(h("a", {
          class: "term-count",
          href: "#/patterns",
          title: "Times this has happened in your games",
          text: t.count + "\u00d7 in your games"
        }));
      }
      // Only a detected term has anything to show, so only those open.
      var body = [
        h("div", {
          class: "term-head" + (t.detected ? " clickable" : ""),
          onclick: t.detected ? function () { toggle(); } : null
        }, head.concat(t.detected
          ? [h("span", { class: "caret", text: "\u25be" })]
          : [])),
        h("p", { class: "term-def", text: t.definition }),
        t.note ? h("p", { class: "term-note", text: t.note }) : null
      ];
      var row = h("div", { class: "term" }, body);
      var panel = null;

      function toggle() {
        if (panel) {
          row.removeChild(panel);
          panel = null;
          row.classList.remove("open");
          return;
        }
        panel = examplePanel(t);
        row.appendChild(panel);
        row.classList.add("open");
      }
      return row;
    }
  }

  /* A worked example of one motif, on a board.

     A definition tells you the word; it cannot show you the shape, and the
     shape is the part that transfers. Two sources, kept apart because they are
     not equally trustworthy: puzzle positions where a human tagger and our own
     detector independently agreed on the name, and positions out of your own
     games where only the detector has spoken. */
  function examplePanel(term) {
    var host = h("div", { class: "ex-panel" }, [
      h("p", { class: "note" }, [h("span", { class: "spinner" }), " Finding examples\u2026"])
    ]);
    var sets = { book: [], yours: [] };
    var which = "book", index = 0, shown = "after";
    var board = null;

    api.glossaryExamples(term.motif, playerQuery(["limit=4"]).replace("?", "&"))
      .then(function (data) {
        sets.book = data.book || [];
        sets.yours = data.yours || [];
        if (!sets.book.length && sets.yours.length) which = "yours";
        render();
      })
      .catch(function (e) {
        clear(host);
        host.appendChild(h("p", { class: "note", text: e.message }));
      });

    function current() {
      var list = sets[which] || [];
      return list[Math.min(index, Math.max(0, list.length - 1))] || null;
    }

    function render() {
      var list = sets[which] || [];
      var ex = current();
      clear(host);

      if (!sets.book.length && !sets.yours.length) {
        host.appendChild(h("p", { class: "note", text:
          "No example on file for this one yet. It is detected, but nothing in "
          + "the puzzle set or your games has been kept to show it." }));
        return;
      }

      var tabs = [];
      if (sets.book.length) tabs.push(tab("Worked example", "book", sets.book.length));
      if (sets.yours.length) tabs.push(tab("In your games", "yours", sets.yours.length));

      var boardEl = h("div");
      var wrap = h("div", { class: "ex-board" }, [boardEl]);

      host.appendChild(h("div", { class: "seg ex-tabs" }, tabs));
      host.appendChild(h("div", { class: "ex-body" }, [
        wrap,
        h("div", { class: "ex-side" }, [
          h("p", { class: "ex-move" }, [
            h("b", { class: "mono", text: ex ? ex.san : "" }),
            document.createTextNode(ex ? " creates it." : "")
          ]),
          h("p", { class: "note", text: which === "book"
            ? (ex && ex.confirmed
                ? "A tagged puzzle position, kept because our detector found the "
                  + "same thing there."
                : "Kept on the detector's word alone \u2014 there is no matching "
                  + "puzzle tag to confirm this one against.")
            : "From one of your own games." }),
          h("div", { class: "row" }, [
            h("button", {
              class: "tiny", text: shown === "after" ? "Before the move" : "After the move",
              onclick: function () { shown = shown === "after" ? "before" : "after"; render(); }
            }),
            list.length > 1
              ? h("button", { class: "tiny", text: "Next", onclick: function () {
                  index = (index + 1) % list.length; shown = "after"; render();
                } })
              : null,
            (which === "yours" && ex && ex.gameId)
              ? h("a", { class: "tiny btn", text: "Open the game",
                         href: "#/review?game=" + encodeURIComponent(ex.gameId)
                               + "&ply=" + (ex.ply || 0) })
              : null
          ]),
          list.length > 1
            ? h("p", { class: "note mono",
                       text: (index + 1) + " of " + list.length })
            : null
        ])
      ]));

      if (!ex) return;
      board = new Board(boardEl, { onMove: null });
      board.setInteractive(false);
      var fen = shown === "after" && ex.fenAfter ? ex.fenAfter : ex.fen;
      var mover = ex.fen.split(" ")[1];
      board.setOrientation(mover === "b" ? "black" : "white");
      board.set({
        fen: fen, legal: {}, promotesFrom: [],
        turn: mover === "b" ? "black" : "white",
        // The board reads lastMove as [from, to], not {from, to}.
        lastMove: shown === "after"
          ? [ex.uci.slice(0, 2), ex.uci.slice(2, 4)]
          : null,
        check: null
      });
      if (shown === "before") {
        board.drawArrows([{ from: ex.uci.slice(0, 2), to: ex.uci.slice(2, 4) }]);
      }
    }

    function tab(label, key, count) {
      return h("button", {
        type: "button", text: label + " (" + count + ")",
        "aria-pressed": which === key ? "true" : "false",
        onclick: function () { which = key; index = 0; shown = "after"; render(); }
      });
    }

    return host;
  }

  /* ====================================================================== */
  /* command palette                                                         */
  /* ====================================================================== */

  /* One keystroke to anywhere. Orbit has nine views, a glossary, a pattern
     list, a game corpus and a 3,500-entry opening book; a nav rail can only
     address the first of those. */

  var PALETTE_VIEWS = [
    ["Home", "Your progress at a glance", "#/home"],
    ["Coach", "Today's session, and whether it is working", "#/coach"],
    ["Critical moments", "Is something there? Then find it", "#/moments"],
    ["Profile", "Link accounts and bring in games", "#/profile"],
    ["Course", "The whole syllabus, in order", "#/course"],
    ["Drills", "Cards built from your own mistakes", "#/drills"],
    ["Patterns", "Shapes that keep costing you games", "#/patterns"],
    ["Review", "Walk a game with the engine's verdict", "#/review"],
    ["Analysis", "Play through any position", "#/analysis"],
    ["Play", "A game against the engine", "#/play"],
    ["Openings", "Which of your openings cost most", "#/openings"],
    ["Masters", "Grandmaster games, by player", "#/masters"],
    ["Endgames", "The positions you are meant to know", "#/endgames"],
    ["Compete", "How rating works, standings, tournaments", "#/compete"],
    ["Rating calculator", "What a result does to your rating", "#/compete?tab=rating"],
    ["Standings", "The library's strongest players, counted", "#/compete?tab=standings"],
    ["Tournaments", "How to enter one and what happens", "#/compete?tab=tournaments"],
    ["Glossary", "The vocabulary Orbit uses", "#/glossary"],
    ["Paste PGN", "Games from a file or another site", "#/import"]
  ];

  var palette = {
    items: [], cursor: 0, seq: 0,
    cache: { glossary: null, patterns: null, games: null }
  };

  function paletteEl() { return document.getElementById("palette"); }
  function paletteIsOpen() {
    var dlg = paletteEl();
    return !!(dlg && dlg.open);
  }

  /* Rank by *where* the match lands: the start of the text beats the start of
     a word beats the middle of a word. Without that, searching "fork" puts
     "Queen fork" above "Fork" purely on alphabetical luck. */
  function matchScore(text, q) {
    var at = String(text).toLowerCase().indexOf(q);
    if (at < 0) return -1;
    if (at === 0) return 0;
    return /[\s:,\-(\/]/.test(text.charAt(at - 1)) ? 1 : 2;
  }

  function paletteWarm() {
    if (palette.cache.glossary) return;
    palette.cache.glossary = [];
    palette.cache.patterns = [];
    palette.cache.games = [];
    api.glossary("").then(function (d) {
      palette.cache.glossary = d.terms || [];
      paletteRender();
    }).catch(function () {});
    api.patterns(playerQuery()).then(function (d) {
      palette.cache.patterns = d.patterns || [];
      paletteRender();
    }).catch(function () {});
    api.games(playerQuery()).then(function (d) {
      palette.cache.games = d.games || [];
      paletteRender();
    }).catch(function () {});
  }

  function paletteBuild(q) {
    var out = [];
    function add(group, label, note, run, score) {
      out.push({ group: group, label: label, note: note, run: run, score: score });
    }

    PALETTE_VIEWS.forEach(function (v, i) {
      var s = q ? matchScore(v[0], q) : 0;
      if (s < 0) return;
      add("Go to", v[0], v[1], function () { location.hash = v[2]; }, q ? s : i / 100);
    });

    [["Toggle light / dark theme", function () {
        var btn = document.getElementById("theme-toggle");
        if (btn) btn.click();
      }],
     ["Open settings", openSettings],
     ["Export drills as CSV", function () { window.location.href = "/api/export/drills.csv"; }],
     ["Export drills as PGN", function () { window.location.href = "/api/export/drills.pgn"; }]
    ].forEach(function (a, i) {
      var s = q ? matchScore(a[0], q) : 0;
      if (s < 0) return;
      add("Do", a[0], "", a[1], q ? s : 1 + i / 100);
    });

    if (q) {
      (palette.openings || []).forEach(function (o, i) {
        add("Openings", o.name, o.eco + " \u00b7 " + plural(o.ply, "ply", "plies"), function () {
          openLineInAnalysis(o);
        }, i / 100);
      });
      (palette.cache.glossary || []).forEach(function (t) {
        var s = matchScore(t.term, q);
        if (s < 0) return;
        add("Glossary", t.term, t.definition || "", function () {
          location.hash = "#/glossary?q=" + encodeURIComponent(t.term);
        }, s);
      });
      (palette.cache.patterns || []).forEach(function (p) {
        var s = matchScore(p.label || p.pattern || "", q);
        if (s < 0) return;
        var name = p.label || p.pattern;
        add("Patterns", name, plural(p.games || 0, "game") + " affected", function () {
          location.hash = "#/drills?pattern=" + encodeURIComponent(p.pattern || name);
        }, s);
      });
      (palette.cache.games || []).forEach(function (g) {
        var name = (g.white || "?") + " vs " + (g.black || "?");
        var s = Math.min(matchScore(name, q) < 0 ? 9 : matchScore(name, q),
                         matchScore(g.opening || "", q) < 0 ? 9 : matchScore(g.opening || "", q));
        if (s > 2) return;
        add("Games", name, g.opening || g.playedAt || "", function () {
          location.hash = "#/review?game=" + encodeURIComponent(g.gameId);
        }, s);
      });
    }

    var order = ["Go to", "Do", "Openings", "Glossary", "Patterns", "Games"];
    var caps = { "Go to": 6, "Do": 4, Openings: 8, Glossary: 5, Patterns: 5, Games: 5 };
    var kept = [];
    order.forEach(function (group) {
      kept = kept.concat(
        out.filter(function (r) { return r.group === group; })
           .sort(function (a, b) { return a.score - b.score; })
           .slice(0, caps[group])
      );
    });
    return kept;
  }

  /* Openings are stored as the line that reaches them, so the book entry can
     be replayed rather than only jumped to -- you arrive with the moves in the
     list, which is what makes the position make sense. */
  function openLineInAnalysis(opening) {
    var pgn = "[Event \"" + opening.eco + " " + opening.name + "\"]\n\n" +
              (opening.pgn || "") + " *";
    try { sessionStorage.setItem("orbit-pgn", pgn); } catch (e) {}
    paletteClose();
    if (location.hash.replace(/^#\/?/, "").split("?")[0] === "analysis") {
      location.hash = "#/home";
      setTimeout(function () { location.hash = "#/analysis"; }, 0);
    } else {
      location.hash = "#/analysis";
    }
  }

  function paletteRender() {
    var host = document.getElementById("palette-results");
    if (!host) return;
    var q = (document.getElementById("palette-q").value || "").trim().toLowerCase();
    palette.items = paletteBuild(q);
    if (palette.cursor >= palette.items.length) palette.cursor = 0;
    clear(host);

    paletteActive();
    if (!palette.items.length) {
      host.appendChild(h("p", { class: "pal-empty", text:
        q ? "Nothing matches \u201c" + q + "\u201d."
          : "Type to search." }));
      return;
    }

    var group = null;
    palette.items.forEach(function (item, i) {
      if (item.group !== group) {
        group = item.group;
        host.appendChild(h("div", { class: "pal-group", role: "presentation",
                                    text: group }));
      }
      var row = h("div", {
        class: "pal-row", role: "option", id: "pal-opt-" + i,
        "aria-selected": i === palette.cursor ? "true" : "false",
        onclick: function () { paletteRun(i); }
      }, [
        h("span", { class: "pal-label", text: item.label }),
        item.note ? h("span", { class: "pal-note", text: item.note }) : null
      ]);
      row._index = i;
      host.appendChild(row);
    });
    paletteScrollTo();
  }

  /* The input keeps focus while the list is navigated, so the highlighted
     option has to be named rather than focused. */
  function paletteActive() {
    var input = document.getElementById("palette-q");
    if (!input) return;
    if (palette.items.length) input.setAttribute("aria-activedescendant", "pal-opt-" + palette.cursor);
    else input.removeAttribute("aria-activedescendant");
  }

  function paletteScrollTo() {
    var host = document.getElementById("palette-results");
    var row = host && host.querySelector('.pal-row[aria-selected="true"]');
    if (row && row.scrollIntoView) row.scrollIntoView({ block: "nearest" });
  }

  function paletteMove(delta) {
    if (!palette.items.length) return;
    palette.cursor = (palette.cursor + delta + palette.items.length) % palette.items.length;
    var host = document.getElementById("palette-results");
    host.querySelectorAll(".pal-row").forEach(function (row) {
      row.setAttribute("aria-selected", row._index === palette.cursor ? "true" : "false");
    });
    paletteActive();
    paletteScrollTo();
  }

  function paletteRun(index) {
    var item = palette.items[index == null ? palette.cursor : index];
    if (!item) return;
    // Openings close the dialog themselves, after stashing the line.
    if (item.group !== "Openings") paletteClose();
    item.run();
  }

  function paletteOpen() {
    var dlg = paletteEl();
    if (!dlg) return;
    palette.cursor = 0;
    palette.openings = [];
    paletteWarm();
    var input = document.getElementById("palette-q");
    input.value = "";
    paletteRender();
    if (typeof dlg.showModal === "function" && !dlg.open) dlg.showModal();
    else dlg.setAttribute("open", "");
    input.focus();
  }

  function paletteClose() {
    var dlg = paletteEl();
    if (dlg && dlg.open && typeof dlg.close === "function") dlg.close();
    else if (dlg) dlg.removeAttribute("open");
  }

  function paletteWire() {
    var dlg = document.getElementById("palette");
    var input = document.getElementById("palette-q");
    if (!dlg || !input) return;

    var timer = null;
    input.addEventListener("input", function () {
      palette.cursor = 0;
      var q = input.value.trim();
      paletteRender();
      clearTimeout(timer);
      if (q.length < 2) { palette.openings = []; return; }
      // Debounced, and stamped: a slow response for an older query must not
      // overwrite the results for what is being typed now.
      var seq = ++palette.seq;
      timer = setTimeout(function () {
        request("/api/openings/search?q=" + encodeURIComponent(q))
          .then(function (d) {
            if (seq !== palette.seq || !paletteIsOpen()) return;
            palette.openings = d.openings || [];
            paletteRender();
          })
          .catch(function () {});
      }, 130);
    });

    // Handled on the dialog so the view-level shortcuts underneath never see
    // the keystrokes -- typing "h" in here must not fire the drill hint.
    dlg.addEventListener("keydown", function (ev) {
      if (ev.key === "ArrowDown") { ev.preventDefault(); paletteMove(1); }
      else if (ev.key === "ArrowUp") { ev.preventDefault(); paletteMove(-1); }
      else if (ev.key === "Enter") { ev.preventDefault(); paletteRun(); }
      ev.stopPropagation();
    });
    dlg.addEventListener("click", function (ev) {
      if (ev.target === dlg) paletteClose();     // click the backdrop
    });

    document.addEventListener("keydown", function (ev) {
      if (paletteIsOpen()) return;
      var key = (ev.key || "").toLowerCase();
      var typing = /^(input|textarea|select)$/i.test((ev.target.tagName || ""))
                   || ev.target.isContentEditable;
      if ((ev.ctrlKey || ev.metaKey) && key === "k") {
        ev.preventDefault();
        paletteOpen();
      } else if (key === "/" && !typing && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
        ev.preventDefault();
        paletteOpen();
      }
    });
  }

  /* ====================================================================== */
  /* Masters                                                                 */
  /* ====================================================================== */

  /* A library of grandmaster games, one collection per player or event.
     Collections are pulled down whole and kept, so once a player is here they
     work with no network at all -- including as a source for the opening
     explorer, which is the point of having them. */
  function viewMasters(root, params) {
    var chosen = params.get("player") || "";
    var kind = "player";
    var query = "";
    var rosterHost = h("div", { style: "margin-bottom:18px" });
    var libHost = h("div");
    var gamesHost = h("div", { style: "margin-top:18px" });
    var jobHost = h("div", { style: "margin-top:14px" });

    root.appendChild(h("div", { class: "view-head" }, [
      h("div", null, [
        h("h1", { text: "Masters" }),
        h("p", { text: "Grandmaster games by player, and historic tournaments. "
          + "Fetch a collection once and it stays \u2014 you can browse it, open any game "
          + "on the board, and point the opening explorer at it to see what that player "
          + "actually plays." })
      ])
    ]));

    var search = h("input", {
      type: "search", class: "listfilter", autocomplete: "off",
      placeholder: "Search the library \u2014 Alekhine, Carlsen, Hastings1895\u2026",
      oninput: function () { query = search.value.trim(); loadLibrary(); }
    });
    var kinds = h("div", { class: "chips", style: "margin-top:9px" }, [
      chip("Players", "player"), chip("Events", "event"), chip("Everything", "")
    ]);
    function chip(label, value) {
      return h("button", {
        class: "chip", type: "button",
        "aria-pressed": kind === value ? "true" : "false",
        text: label,
        onclick: function () {
          kind = value;
          Array.prototype.forEach.call(kinds.children, function (b, i) {
            b.setAttribute("aria-pressed",
              [ "player", "event", "" ][i] === kind ? "true" : "false");
          });
          loadLibrary();
        }
      });
    }

    root.appendChild(h("div", { class: "panel", style: "max-width:760px" }, [
      h("div", { class: "body" }, [search, kinds])
    ]));
    root.appendChild(jobHost);
    root.appendChild(rosterHost);
    root.appendChild(libHost);
    root.appendChild(gamesHost);

    loadRosters();
    loadLibrary();
    if (chosen) loadGames();

    function loadLibrary() {
      var q = "?limit=40" + (query ? "&q=" + encodeURIComponent(query) : "")
        + (kind ? "&kind=" + kind : "");
      api.mastersLibrary(q).then(render).catch(function (e) {
        clear(libHost);
        libHost.appendChild(h("div", { class: "verdict fail" }, [
          h("div", { class: "head" }, [h("span", { text: "The library is not reachable" })]),
          h("div", { class: "detail", text: e.message
            + " Collections you have already fetched still work." })
        ]));
      });
    }

    function render(data) {
      clear(libHost);
      libHost.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Library", h("span", {
          class: "note", style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
          text: data.total + " matching \u00b7 " + plural(data.loadedCount, "collection") + " here"
        })]),
        h("div", { class: "body tight" }, [
          h("div", { class: "tablewrap" }, [
            h("table", null, [
              h("thead", null, [h("tr", null, [
                h("th", { text: "Collection" }),
                h("th", { text: "" }),
                h("th", { class: "num", text: "Size" }),
                h("th", { class: "num", text: "Here" }),
                h("th", { text: "" })
              ])]),
              h("tbody", null, data.collections.map(row))
            ])
          ])
        ])
      ]));
    }

    function row(c) {
      var actions = [
        h("button", {
          class: c.loaded ? "tiny" : "tiny primary",
          text: c.loaded ? "Refresh" : "Fetch",
          onclick: function () { fetchOne(c); }
        })
      ];
      if (c.loaded) {
        actions.unshift(h("button", {
          class: "tiny", text: "Browse",
          onclick: function () { chosen = c.key; loadGames(); }
        }));
        actions.push(h("button", {
          class: "tiny ghost", text: "Forget",
          onclick: function () {
            api.mastersForget(c.key).then(function (r) {
              toast("Removed " + plural(r.removed, "game") + ".", "good");
              if (chosen === c.key) { chosen = ""; clear(gamesHost); }
              loadLibrary();
            }).catch(function (e) { toast(e.message, "error"); });
          }
        }));
      }
      return h("tr", { class: chosen === c.key ? "is-current" : "" }, [
        h("td", null, [
          h("b", { text: c.name }),
          c.kind === "event"
            ? h("span", { class: "eco", style: "margin-left:8px", text: "EVENT" })
            : null
        ]),
        h("td", { class: "note", text: c.kind === "event" ? "tournament" : "player" }),
        h("td", { class: "num mono", text: c.kb + " KB" }),
        h("td", { class: "num mono", text: c.loaded ? String(c.loaded) : "\u2014" }),
        h("td", null, [h("div", { class: "row", style: "gap:6px" }, actions)])
      ]);
    }

    function fetchOne(c) {
      startFetch({ key: c.key }, c.name, c.kb, c.key);
    }

    function fetchRoster(r) {
      startFetch(
        { keys: r.keys },
        r.name,
        r.kb,
        null,
        plural(r.keys.length, "collection") + ", "
          + (r.kb / 1024).toFixed(1) + " MB. This takes a few minutes; you can "
          + "stop it and keep whatever finished."
      );
    }

    /* One progress panel for both, because a batch is only a single fetch
       repeated and there is no reason for it to look different. Stopping keeps
       whatever collections already landed. */
    function startFetch(body, label, kb, selectAfter, note) {
      clear(jobHost);
      var bar = h("i");
      var line = h("p", null, [h("span", { class: "spinner" }), " Fetching " + label + "\u2026"]);
      var meta = h("p", { class: "note", text: note || (kb + " KB, read once and kept.") });
      var stop = h("button", { class: "tiny", text: "Stop", disabled: true });
      jobHost.appendChild(h("div", { class: "panel" }, [
        h("div", { class: "body" }, [
          line,
          h("div", { class: "bar" }, [bar]),
          h("div", { class: "row", style: "justify-content:space-between;align-items:center" },
            [meta, stop])
        ])
      ]));

      api.mastersFetch(Object.assign({ limit: 8000 }, body)).then(function (job) {
        stop.disabled = false;
        stop.onclick = function () {
          stop.disabled = true;
          api.cancelJob(job.id).catch(function () {});
        };
        (function poll() {
          api.job(job.id).then(function (j) {
            if (j.state === "running") {
              bar.style.width = (j.total ? Math.round(100 * j.done / j.total) : 0) + "%";
              clear(line);
              line.appendChild(h("span", { class: "spinner" }));
              line.appendChild(document.createTextNode(" " + (j.message || "Working\u2026")));
              meta.textContent = j.eta != null
                ? "About " + formatDuration(j.eta) + " left."
                : (note || "");
              setTimeout(poll, 600);
              return;
            }
            clear(jobHost);
            if (j.state === "failed") { toast(j.error || "Fetch failed.", "error"); return; }
            var result = j.result || {};
            var got = result.games || 0;
            var failed = result.failed || [];
            toast(label + ": " + plural(got, "game") + " ready"
              + (failed.length ? ", " + failed.length + " could not be fetched" : "")
              + (j.state === "cancelled" ? " (stopped early)" : "") + ".",
              failed.length ? "error" : "good");
            if (selectAfter) { chosen = selectAfter; loadGames(); }
            loadLibrary();
            loadRosters();
          }).catch(function (e) { clear(jobHost); toast(e.message, "error"); });
        })();
      }).catch(function (e) { clear(jobHost); toast(e.message, "error"); });
    }

    function loadRosters() {
      api.mastersRosters().then(function (data) {
        clear(rosterHost);
        rosterHost.appendChild(h("div", { class: "panel" }, [
          h("header", null, ["Collections"]),
          h("div", { class: "body" }, [
            h("div", { class: "rosters" }, (data.rosters || []).map(function (r) {
              var complete = r.loaded >= r.keys.length;
              return h("div", { class: "roster" + (complete ? " done" : "") }, [
                h("div", { class: "r-name", text: r.name }),
                h("p", { class: "note", text: r.blurb }),
                h("div", { class: "r-meta mono" }, [
                  h("span", { text: plural(r.keys.length, "player") }),
                  h("span", { text: (r.kb / 1024).toFixed(1) + " MB" }),
                  h("span", { text: r.loaded
                    ? r.loaded + " here \u00b7 " + r.games.toLocaleString() + " games"
                    : "none yet" })
                ]),
                h("button", {
                  class: complete ? "tiny" : "tiny primary",
                  text: complete ? "Refresh all" : (r.loaded ? "Fetch the rest" : "Fetch all"),
                  onclick: function () { fetchRoster(r); }
                })
              ]);
            }))
          ])
        ]));
      }).catch(function () { /* rosters are a shortcut, not the feature */ });
    }

    function loadGames() {
      api.mastersGames("?player=" + encodeURIComponent(chosen) + "&limit=200")
        .then(function (data) {
          clear(gamesHost);
          if (!data.games.length) return;
          var all = data.games;
          var tbody = h("tbody");
          var count = h("span", {
            style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0"
          });
          var filter = h("input", {
            type: "search", class: "listfilter", autocomplete: "off",
            placeholder: "Filter by opponent, event, ECO or year\u2026",
            oninput: draw
          });

          function draw() {
            var q = filter.value.trim().toLowerCase();
            var rows = !q ? all : all.filter(function (g) {
              return [g.white, g.black, g.event, g.eco, g.playedAt, g.result]
                .join(" ").toLowerCase().indexOf(q) >= 0;
            });
            count.textContent = q ? rows.length + " of " + all.length
              : plural(all.length, "game");
            clear(tbody);
            rows.slice(0, 200).forEach(function (g) {
              tbody.appendChild(h("tr", {
                class: "clickable",
                onclick: function () { openGame(g); }
              }, [
                h("td", null, [h("button", {
                  class: "tiny", text: "Study",
                  onclick: function (ev) {
                    ev.stopPropagation();
                    location.hash = "#/study?game=" + encodeURIComponent(g.gameId)
                      + "&player=" + encodeURIComponent(chosen);
                  }
                })]),
                h("td", { class: "mono", style: "color:var(--ink-3)", text: g.playedAt || "\u2014" }),
                h("td", { text: g.white }),
                h("td", { text: g.black }),
                h("td", { class: "mono", text: g.result }),
                h("td", null, [h("span", { class: "eco", text: g.eco || "" })]),
                h("td", { class: "gm-open", text: g.event || "" })
              ]));
            });
          }

          gamesHost.appendChild(h("div", { class: "panel" }, [
            h("header", null, [chosen, count]),
            h("div", { class: "body tight" }, [
              h("div", { class: "filterbar" }, [
                filter,
                h("p", { class: "note", style: "margin-top:8px" }, [
                  document.createTextNode("Click a game to open it on the board. "),
                  h("a", { href: "#/openings?source=" + encodeURIComponent(chosen),
                           text: "Or explore this player's openings." })
                ])
              ]),
              h("div", { class: "tablewrap" }, [
                h("table", null, [
                  h("thead", null, [h("tr", null, [
                    h("th", { text: "" }),
                    h("th", { text: "Date" }), h("th", { text: "White" }),
                    h("th", { text: "Black" }), h("th", { text: "Result" }),
                    h("th", { text: "ECO" }), h("th", { text: "Event" })
                  ])]),
                  tbody
                ])
              ])
            ])
          ]));
          draw();
        })
        .catch(function (e) { toast(e.message, "error"); });
    }

    function openGame(g) {
      api.mastersGame(g.gameId).then(function (d) {
        try { sessionStorage.setItem("orbit-pgn", d.pgn); } catch (e) {}
        location.hash = "#/analysis";
      }).catch(function (e) { toast(e.message, "error"); });
    }
  }

  /* ====================================================================== */
  /* Endgames                                                                */
  /* ====================================================================== */

  /* The one part of the app that is not built from your own games. These are
     positions with known results, and the way a lesson teaches them is not
     "find the move" but "here is the idea -- now hold it against me". So the
     practice is a game against the engine at full strength, judged on whether
     you got the result the position is supposed to give. */
  function viewEndgames(root, params) {
    var groups = [], group = null, chosen = null;
    var state = null, session = null, playing = false, thinking = false;
    var logged = null;          // the session whose result has been saved
    var shell = boardShell({ evalbar: true });
    var side = h("div", { class: "side-col" });
    var movesHost = h("div");
    var chipHost = h("div", { class: "chips", style: "margin-bottom:16px" });
    var listHost = h("div", { style: "margin-top:18px" });

    var board = new Board(shell.boardEl, {
      onMove: function (from, to, promo) {
        if (!playing || !session) return;
        board.setInteractive(false);
        api.move(session.id, from + to + (promo || ""))
          .then(apply)
          .then(engineReply)
          .catch(function (e) {
            toast(e.message, "error");
            board.setInteractive(true);
          });
      }
    });
    board.setInteractive(false);

    var kit = engineKit({
      view: "endgames", board: board, evalbar: shell.evalbar, col: shell.col,
      position: function () {
        if (!chosen) return null;
        if (!state) {
          return { fen: chosen.fen, orientation: chosen.you, history: [], startFen: chosen.fen, at: 0 };
        }
        return {
          fen: state.fen, orientation: state.orientation,
          history: state.history, startFen: state.startFen, at: state.history.length,
          busy: !!(thinking || state.engineToMove),
          gameOver: state.outcome ? state.outcome.result + " \u2014 " + state.outcome.reason : null
        };
      },
      onUpdate: function () { renderMoves(); }
    });
    root._onLeave = kit.stop;

    root.appendChild(h("div", { class: "view-head" }, [
      h("div", null, [
        h("h1", { text: "Endgames" }),
        h("p", { text: "Positions whose result is already known, which makes them "
          + "the one part of chess where memorising the answer is correct. Read the "
          + "idea, then hold it against the engine at full strength \u2014 knowing "
          + "the technique and executing it are different skills." })
      ])
    ]));
    root.appendChild(chipHost);
    root.appendChild(h("div", { class: "board-layout" }, [shell.col, side]));
    root.appendChild(listHost);

    api.endgames().then(function (data) {
      groups = data.groups || [];
      group = groups.length ? groups[0].name : null;
      var want = params && params.get("id");
      if (want) {
        groups.forEach(function (g) {
          g.items.forEach(function (item) {
            if (item.id === want) { group = g.name; chosen = item; }
          });
        });
      }
      if (!chosen && groups.length && groups[0].items.length) chosen = groups[0].items[0];
      renderChips();
      show();
    }).catch(function (e) { toast(e.message, "error"); });

    function renderChips() {
      clear(chipHost);
      groups.forEach(function (g) {
        chipHost.appendChild(h("button", {
          class: "chip", type: "button", text: g.name,
          "aria-pressed": g.name === group ? "true" : "false",
          onclick: function () {
            group = g.name;
            chosen = g.items[0] || null;
            stop();
            renderChips();
            show();
          }
        }));
      });
    }

    function current() {
      for (var i = 0; i < groups.length; i += 1) {
        if (groups[i].name === group) return groups[i].items;
      }
      return [];
    }

    function show() {
      if (!chosen) return;
      playing = false;
      session = null;
      state = null;
      board.setOrientation(chosen.you);
      board.set({ fen: chosen.fen, legal: {}, turn: chosen.you, lastMove: null, check: null });
      board.setInteractive(false);
      renderSide();
      renderList();
      kit.refresh();
    }

    function renderList() {
      clear(listHost);
      listHost.appendChild(h("div", { class: "panel" }, [
        h("header", null, [group || "Positions"]),
        h("div", { class: "body tight" }, [
          h("div", { class: "hardlist" }, current().map(function (item) {
            return h("button", {
              class: "hard eg-row",
              "aria-current": chosen && item.id === chosen.id ? "true" : "false",
              onclick: function () { chosen = item; stop(); show(); }
            }, [
              h("span", { class: "hard-name", text: item.name }),
              h("span", { class: "goal " + item.goal, text: item.goal }),
              h("span", { class: "hard-rate note",
                          text: item.you === "white" ? "you are White" : "you are Black" })
            ]);
          }))
        ])
      ]));
    }

    function renderSide() {
      clear(side);
      if (!chosen) return;

      side.appendChild(h("div", { class: "panel" }, [
        h("header", null, [chosen.name, h("span", {
          class: "goal " + chosen.goal, style: "margin-left:auto", text: chosen.goal
        })]),
        h("div", { class: "body" }, [
          h("p", { class: "eg-idea", text: chosen.idea }),
          chosen.watch
            ? h("div", { class: "eg-note" }, [
                h("b", { text: "Where it goes wrong. " }),
                document.createTextNode(chosen.watch)
              ])
            : null,
          chosen.also
            ? h("div", { class: "note", text: chosen.also })
            : null
        ])
      ]));

      side.appendChild(kit.toolbar);
      side.appendChild(kit.readout);
      side.appendChild(kit.linesPanel);

      if (!playing) {
        side.appendChild(h("div", { class: "panel" }, [
          h("div", { class: "body" }, [
            h("p", { class: "note", text: chosen.goal === "win"
              ? "You are " + chosen.you + ". Win it. The engine defends at full strength."
              : "You are " + chosen.you + ". Hold the draw. The engine tries to win it." }),
            h("div", { class: "row" }, [
              h("button", { class: "primary", text: "Play it out", onclick: start }),
              h("button", {
                text: "Open in Analysis",
                onclick: function () {
                  try { sessionStorage.setItem("orbit-fen", chosen.fen); } catch (e) {}
                  location.hash = "#/analysis?fen=" + encodeURIComponent(chosen.fen);
                }
              })
            ])
          ])
        ]));
        return;
      }

      var done = state && state.outcome;
      if (done) {
        var held = chosen.goal === "draw"
          ? !state.outcome.winner
          : state.outcome.winner === chosen.you;
        side.appendChild(h("div", { class: "verdict " + (held ? "pass" : "fail") }, [
          h("div", { class: "head" }, [
            h("span", { text: held
              ? (chosen.goal === "draw" ? "Held it." : "Converted.")
              : (chosen.goal === "draw" ? "Lost the draw." : "Did not convert.") }),
            h("span", { class: "mono", style: "font-weight:400;font-size:.82rem",
                        text: state.outcome.result })
          ]),
          h("div", { class: "detail", text: state.outcome.reason })
        ]));
      }
      side.appendChild(h("div", { class: "panel" }, [
        h("div", { class: "body" }, [
          thinking
            ? h("p", { class: "note" }, [h("span", { class: "spinner" }), " Engine thinking\u2026"])
            : h("p", { class: "note", text: done ? "Try it again, or pick another position."
                : "Your move." }),
          h("div", { class: "row" }, [
            h("button", { text: "Start again", onclick: start }),
            h("button", { class: "ghost", text: "Back to the idea", onclick: function () {
              stop(); show();
            } })
          ])
        ])
      ]));
      side.appendChild(movesHost);
      renderMoves();
    }

    function renderMoves() {
      if (!state) { clear(movesHost); return; }
      var scored = kit.showsEval();
      swapMoveList(movesHost, moveListPanel(state, null,
        scored ? kit.marks(state.history, state.startFen) : null,
        scored ? kit.evals(state.history) : null), state.history.length);
    }

    function start() {
      if (!chosen) return;
      playing = true;
      thinking = false;
      api.newGame({ mode: "play", fen: chosen.fen, color: chosen.you, level: 8 })
        .then(function (next) {
          session = next;
          return apply(next);
        })
        .then(engineReply)
        .catch(function (e) { toast(e.message, "error"); });
    }

    function stop() {
      playing = false;
      session = null;
      state = null;
      thinking = false;
      board.setInteractive(false);
    }

    function apply(next) {
      soundFor(state, next);
      state = next;
      session = next;
      board.setOrientation(next.orientation);
      board.set(next);
      board.setInteractive(!next.outcome && !next.engineToMove);
      renderSide();
      kit.refresh();
      if (playing && next.outcome && next.id !== logged) {
        logged = next.id;
        logPractice({ kind: "endgame", ref: chosen.id,
          passed: next.outcome.winner === chosen.you || (chosen.goal === "draw" && !next.outcome.winner),
          detail: { result: next.outcome.result, moves: next.history.length } });
      }
      return next;
    }

    /* The player's move is drawn before the engine is asked, so the pause reads
       as the opponent thinking rather than the app hanging. */
    function engineReply(next) {
      if (!next || !next.engineToMove) return next;
      thinking = true;
      renderSide();
      return api.engineMove(next.id)
        .then(function (after) { thinking = false; return apply(after); })
        .catch(function (e) {
          thinking = false;
          toast(e.message, "error");
          renderSide();
        });
    }
  }

  /* ====================================================================== */
  /* Study                                                                   */
  /* ====================================================================== */

  /* Guess your way through a master game.

     Reading one teaches almost nothing: every move looks obvious once you have
     seen it. Covering the moves and choosing for yourself is how the game is
     actually studied, and it is the oldest teaching method there is. The score
     that matters is not how often you matched -- you will not match a world
     champion -- but how much your choices cost against theirs. */
  function viewStudy(root, params) {
    var gameId = params.get("game");
    var who = params.get("player") || "";
    var data = null, at = 0, session = null;
    var busy = false, waiting = false, feedback = null;
    // Only moves actually chosen and priced are averaged. One that was shown, or
    // that no engine could compare, would otherwise count as costing nothing.
    var score = { asked: 0, matched: 0, lost: 0, shown: 0, unpriced: 0 };
    var saved = false, stopped = false;

    var shell = boardShell({ evalbar: true });
    var side = h("div", { class: "side-col" });
    var head = h("div", { class: "view-head" });
    var movesHost = h("div");
    root.appendChild(head);
    root.appendChild(h("div", { class: "board-layout" }, [shell.col, side]));

    var board = new Board(shell.boardEl, {
      onMove: function (from, to, promo) { guess(from + to + (promo || "")); }
    });
    board.setInteractive(false);

    var kit = engineKit({
      view: "study", board: board, evalbar: shell.evalbar, col: shell.col,
      position: function () {
        if (!session) return null;
        return {
          fen: session.fen, orientation: session.orientation,
          history: session.history, startFen: session.startFen,
          at: session.history.length, busy: busy
        };
      },
      onUpdate: function () { renderMoves(); }
    });
    root._onLeave = kit.stop;

    if (!gameId) {
      clear(head);
      head.appendChild(h("div", null, [h("h1", { text: "Study" })]));
      side.appendChild(emptyState(
        "Pick a game first",
        "Studying works from a master game. Open one from the library and choose Study.",
        "Open the library", "#/masters"
      ));
      return;
    }

    api.study(gameId, who).then(function (payload) {
      data = payload;
      renderHead();
      // The session carries the orientation, and `board.set` follows it -- so
      // asking for the right side here is what keeps the board from flipping
      // back to White on the first move.
      return api.newGame({ mode: "analysis", fen: data.startFen, color: data.you });
    }).then(function (state) {
      session = state;
      board.setOrientation(data.you);
      apply(state);
      advance();
    }).catch(function (e) {
      clear(head);
      head.appendChild(h("div", null, [h("h1", { text: "Study" })]));
      side.appendChild(emptyState("That game could not be opened", e.message,
        "Open the library", "#/masters"));
    });

    function renderHead() {
      clear(head);
      head.appendChild(h("div", null, [
        h("h1", { text: data.white + " \u2013 " + data.black }),
        h("p", { text: [data.event, data.playedAt, data.result].filter(Boolean).join("  \u00b7  ") })
      ]));
    }

    function apply(state) {
      session = state;
      board.set(state);
      kit.refresh();
    }

    /* Play the opponent's moves automatically and stop on yours. The board is
       only ever handed over when it is your turn to choose. */
    function advance() {
      if (!data) return;
      if (over()) {
        waiting = false;
        board.setInteractive(false);
        render();
        if (!saved && score.asked >= 5) {
          saved = true;
          logPractice({ kind: "study", ref: gameId,
                        score: perMove(),
                        detail: { asked: score.asked, matched: score.matched, shown: score.shown } });
        }
        return;
      }
      var ply = data.plies[at];
      var mine = (ply.white && data.you === "white") || (!ply.white && data.you === "black");
      if (mine) {
        waiting = true;
        board.setInteractive(true);
        render();
        return;
      }
      waiting = false;
      board.setInteractive(false);
      render();
      push(ply.uci).then(function () { at += 1; advance(); });
    }

    function over() { return stopped || at >= data.plies.length; }

    /* Without an engine only the matches have a price, and they are all zero. */
    function perMove() {
      return score.asked && !score.unpriced ? Math.round(10 * score.lost / score.asked) / 10 : null;
    }

    /* A master game is often longer than the time there is for one. What was
       guessed before stopping is still worth keeping. */
    function stopHere() {
      if (!waiting || busy) return;
      stopped = true; feedback = null;
      advance();
    }

    function push(uci) {
      return api.move(session.id, uci).then(apply).catch(function (e) {
        toast(e.message, "error");
      });
    }

    function guess(uci) {
      if (!waiting || busy) return;
      var ply = data.plies[at];
      waiting = false;
      busy = true;
      board.setInteractive(false);
      score.asked += 1;

      if (uci === ply.uci) {
        score.matched += 1;
        feedback = { same: true, san: ply.san };
        busy = false;
        push(uci).then(function () { at += 1; advance(); });
        return;
      }

      // Different from the game. Price both, because "not what they played" is
      // not the same as "worse" -- often it is a second good move, and being
      // told only that you missed it teaches the wrong lesson.
      feedback = { same: false, pending: true, san: ply.san };
      render();
      api.candidates(ply.fenBefore, [uci, ply.uci])
        .then(function (scored) {
          var yours = scored.candidates.filter(function (c) { return c.uci === uci; })[0];
          var theirs = scored.candidates.filter(function (c) { return c.uci === ply.uci; })[0];
          var gap = yours && theirs ? Math.max(0, theirs.winPct - yours.winPct) : 0;
          score.lost += gap;
          feedback = {
            same: false, yours: yours, theirs: theirs, gap: Math.round(gap * 10) / 10,
            best: scored.best
          };
        })
        .catch(function () {
          score.unpriced += 1;
          feedback = { same: false, san: ply.san, failed: true };
        })
        .then(function () {
          busy = false;
          // The game continues down its own line whatever you chose.
          return push(ply.uci);
        })
        .then(function () { at += 1; advance(); });
    }

    function showMove() {
      if (!waiting || busy) return;
      var ply = data.plies[at];
      waiting = false;
      score.shown += 1;
      feedback = { shown: true, san: ply.san };
      board.setInteractive(false);
      push(ply.uci).then(function () { at += 1; advance(); });
    }

    function render() {
      if (!data) return;
      clear(side);
      var done = over();
      var ply = done ? null : data.plies[at];

      side.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["Your move", h("span", {
          class: "note mono",
          style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
          text: score.asked ? score.matched + "/" + score.asked + " matched" : ""
        })]),
        h("div", { class: "body" }, [
          done
            ? h("p", { class: "ask", text: stopped ? "Stopped at move " + data.plies[at].moveNumber + "."
                                                   : "That is the whole game." })
            : waiting
              ? h("div", { class: "prompt" }, [
                  h("div", { class: "who", text: "Move " + ply.moveNumber
                    + (data.you === "white" ? ", White" : ", Black") }),
                  h("div", { class: "ask", text: "What did "
                    + (data.you === "white" ? data.white : data.black) + " play?" })
                ])
              : h("p", { class: "note" }, [h("span", { class: "spinner" }), " \u2026"]),
          feedbackBox(),
          h("div", { class: "row" }, [
            done ? null : h("button", { text: "Show me", onclick: showMove, disabled: !waiting }),
            done || score.asked < 5 ? null
              : h("button", { text: "Stop here", onclick: stopHere, disabled: !waiting }),
            done && training.hasProfile() ? h("a", { class: "btn primary", href: "#/coach", text: "Back to today\u2019s session" }) : null,
            h("a", { class: "btn ghost", href: "#/masters", text: "Library" })
          ])
        ])
      ]));

      if (score.asked) {
        var cost = perMove();
        side.appendChild(h("div", { class: "panel" }, [
          h("header", null, ["How you are doing"]),
          h("div", { class: "body" }, [
            h("div", { class: "kv" }, [
              h("span", { text: "Moves chosen" }),
              h("b", { class: "mono", text: String(score.asked) }),
              h("span", { text: "Same as the game" }),
              h("b", { class: "mono", text: String(score.matched) }),
              h("span", { text: "Given away per move" }),
              h("b", { class: "mono", text: cost == null ? "\u2014" : cost.toFixed(1) + "%" })
            ]),
            h("p", { class: "note", text: "Matching a world champion is not the "
              + "target. What your choices cost is." })
          ])
        ]));
      }
      side.appendChild(kit.toolbar);
      side.appendChild(kit.readout);
      side.appendChild(kit.linesPanel);
      side.appendChild(movesHost);
      renderMoves();
    }

    function renderMoves() {
      if (!session) { clear(movesHost); return; }
      var scored = kit.showsEval();
      swapMoveList(movesHost, moveListPanel(session, null,
        scored ? kit.marks(session.history, session.startFen) : null,
        scored ? kit.evals(session.history) : null), session.history.length);
    }

    function feedbackBox() {
      if (!feedback) return null;
      if (feedback.shown) {
        return h("div", { class: "quiz-verdict fail" }, [
          h("b", { text: feedback.san }), document.createTextNode(" was played.")
        ]);
      }
      if (feedback.same) {
        return h("div", { class: "quiz-verdict pass" }, [
          h("b", { text: feedback.san }),
          document.createTextNode(" \u2014 exactly what was played.")
        ]);
      }
      if (feedback.pending) {
        return h("div", { class: "note" }, [h("span", { class: "spinner" }),
          " Comparing your move with the game\u2026"]);
      }
      if (feedback.failed) {
        return h("div", { class: "quiz-verdict fail" }, [
          h("b", { text: feedback.san }),
          document.createTextNode(" was played. No engine, so no comparison.")
        ]);
      }
      var gap = feedback.gap || 0;
      var kind = gap < 2 ? "pass" : gap < 8 ? "warn" : "fail";
      var verdict = gap < 2
        ? "Just as good."
        : gap < 8 ? "Playable, a little worse." : "That one costs.";
      return h("div", null, [
        h("div", { class: "quiz-verdict " + kind, text: verdict }),
        h("div", { class: "cand-table" }, [
          row("You", feedback.yours),
          row("Game", feedback.theirs)
        ])
      ]);
      function row(label, entry) {
        if (!entry) return null;
        return h("div", { class: "cand-row" }, [
          h("span", { class: "mono cand-san", text: entry.san }),
          h("span", { class: "sev " + entry.severity, text: GLYPH[entry.severity] || "" }),
          h("span", { class: "cand-note", text: label }),
          h("span", { class: "mono cand-loss", text: entry.winPct + "%" })
        ]);
      }
    }
  }

  /* ====================================================================== */
  /* Course                                                                  */
  /* ====================================================================== */

  /* The syllabus. Everything else in Orbit reacts to games you have already
     played; this is the other half of coaching -- a route through the material
     in the order that works rather than the order it gets asked for. */
  function viewCourse(root, params) {
    var head = h("div", { class: "view-head" });
    var host = h("div", { style: "display:grid;gap:14px" });
    root.appendChild(head);
    root.appendChild(host);
    head.appendChild(h("div", null, [
      h("h1", { text: "The course" }),
      h("p", { text: "Eight modules, in the order that works rather than the "
        + "order it is usually asked for. Tick a lesson when you have actually "
        + "done the work, not when you have read it." })
    ]));
    host.appendChild(loadingPanel("Loading the syllabus\u2026"));

    var open = params && params.get("module");

    api.course("").then(render).catch(function (err) {
      clear(host);
      host.appendChild(errorPanel(err, function () { route(); }));
    });

    function render(data) {
      clear(host);
      var hours = Math.round(data.minutes / 60);
      head.appendChild(statStrip([
        { k: "Lessons", v: data.done + " / " + data.total },
        { k: "Time", v: "~" + hours + "h" },
        { k: "Modules", v: String(data.modules.length) }
      ]));

      data.modules.forEach(function (m) {
        var expanded = open ? open === m.id : m.done < m.lessons.length;
        var body = h("div", { class: "body", hidden: !expanded });
        m.lessons.forEach(function (l) { body.appendChild(lessonRow(m, l)); });

        var panel = h("div", { class: "panel mod" + (m.done >= m.lessons.length ? " done" : "") }, [
          h("header", {
            class: "mod-head",
            onclick: function () { body.hidden = !body.hidden; }
          }, [
            m.title,
            h("span", { class: "note mono", style: "margin-left:auto;font-weight:400;text-transform:none;letter-spacing:0",
                        text: m.done + "/" + m.lessons.length + " \u00b7 " + m.minutes + "m" })
          ]),
          h("div", { class: "mod-goal" }, [
            h("p", { class: "goal-line", text: m.goal }),
            h("p", { class: "note", text: m.why })
          ]),
          body
        ]);
        host.appendChild(panel);
      });
    }

    function lessonRow(module, lesson) {
      var box = h("button", {
        class: "tickbox" + (lesson.done ? " on" : ""),
        type: "button",
        "aria-pressed": lesson.done ? "true" : "false",
        title: lesson.done ? "Mark as not done" : "Mark as done",
        text: lesson.done ? "\u2713" : ""
      });
      box.onclick = function () {
        var next = !lesson.done;
        lesson.done = next;
        box.classList.toggle("on", next);
        box.textContent = next ? "\u2713" : "";
        box.setAttribute("aria-pressed", next ? "true" : "false");
        api.markLesson({ lessonId: lesson.id, done: next })
          .catch(function (e) { toast(e.message, "error"); });
      };

      return h("div", { class: "lesson" + (lesson.done ? " done" : "") }, [
        box,
        h("div", { class: "lesson-body" }, [
          h("div", { class: "lesson-top" }, [
            h("h3", { text: lesson.title }),
            h("span", { class: "note mono", text: lesson.minutes + "m" })
          ]),
          h("p", { class: "lesson-idea", html: markish(lesson.idea) }),
          h("ul", { class: "howto-list" }, lesson.work.map(function (w) {
            return h("li", { text: w });
          })),
          h("p", { class: "lesson-check" }, [
            h("b", { text: "You have it when: " }),
            document.createTextNode(lesson.check)
          ]),
          lesson.diagrams && lesson.diagrams.length
            ? diagramStrip(lesson.diagrams)
            : null,
          lesson.puzzles && lesson.puzzles.length
            ? exerciseStrip(lesson.puzzles)
            : null,
          lesson.links.length
            ? h("div", { class: "row" }, lesson.links.map(function (a, i) {
                return h("a", { class: "btn" + (i === 0 ? " primary" : ""),
                                href: a.href, text: a.label });
              }))
            : null
        ])
      ]);
    }

    /* An exercise is a position with an answer. The lesson has just shown four
       worked examples of the motif; these are the ones it held back, so the
       reader is solving rather than recognising. */
    function exerciseStrip(sets) {
      var flat = [];
      (sets || []).forEach(function (s) {
        (s.positions || []).forEach(function (p) { flat.push(p); });
      });
      if (!flat.length) return null;

      var host = h("div", { class: "exercise" });
      var index = 0;
      var state = "asking";          // asking | right | wrong | shown
      draw();
      return host;

      function draw() {
        var ex = flat[index];
        clear(host);
        var boardEl = h("div");

        host.appendChild(h("div", { class: "ex-head" }, [
          h("b", { text: "Exercise " + (index + 1) + " of " + flat.length }),
          h("span", { class: "note", text: (ex.turn === "white" ? "White" : "Black")
            + " to play. Find the move." })
        ]));
        host.appendChild(h("div", { class: "ex-row" }, [
          h("div", { class: "dg-board" }, [boardEl]),
          h("div", { class: "ex-side" }, [
            verdict(ex),
            h("div", { class: "row" }, [
              state === "asking"
                ? h("button", { class: "tiny", text: "Show me",
                                onclick: function () { state = "shown"; draw(); } })
                : null,
              flat.length > 1
                ? h("button", { class: "tiny", text: "Next", onclick: function () {
                    index = (index + 1) % flat.length; state = "asking"; draw();
                  } })
                : null
            ])
          ])
        ]));

        var board = new Board(boardEl, {
          onMove: function (from, to, promo) {
            if (state !== "asking") return;
            state = (from + to + (promo || "")) === ex.uci ? "right" : "wrong";
            draw();
          }
        });
        board.setInteractive(false);
        board.setOrientation(ex.turn);
        board.set({
          fen: ex.fen, legal: {}, promotesFrom: [], turn: ex.turn,
          lastMove: null, check: null
        });

        if (state === "right" || state === "shown") {
          board.drawArrows([{ from: ex.uci.slice(0, 2), to: ex.uci.slice(2, 4) }]);
          return;
        }
        // A scratch session, only so the board will accept a move at all. If it
        // fails the diagram still reads; it just cannot be played on.
        api.newGame({ mode: "analysis", fen: ex.fen, color: ex.turn })
          .then(function (s) {
            if (state !== "asking") return;
            board.set({
              fen: s.fen, legal: s.legal, turn: s.turn,
              promotesFrom: s.promotesFrom, check: s.check, lastMove: null
            });
            board.setInteractive(true);
          })
          .catch(function () {});
      }

      function verdict(ex) {
        var name = ex.motif.replace(/_/g, " ");
        if (state === "right") {
          return h("div", { class: "quiz-verdict pass" }, [
            h("b", { text: ex.san }), document.createTextNode(" \u2014 that is it.")
          ]);
        }
        if (state === "wrong") {
          return h("div", { class: "quiz-verdict fail",
                            text: "Not that one. Look again \u2014 what is on the "
                                  + "board is a " + name + "." });
        }
        if (state === "shown") {
          return h("div", { class: "quiz-verdict warn" }, [
            h("b", { text: ex.san }),
            document.createTextNode(" \u2014 a " + name + ".")
          ]);
        }
        return h("p", { class: "note", text: "Play the move on the board." });
      }
    }

    /* The diagrams. A lesson about a hole with no board showing one is a
       lesson about the word rather than the thing. */
    function diagramStrip(list) {
      return h("div", { class: "diagrams" }, list.map(function (d) {
        var boardEl = h("div");
        var body = [
          h("div", { class: "dg-board" }, [boardEl]),
          h("p", { class: "dg-caption", text: d.caption }),
          h("p", { class: "dg-source note", text: d.source })
        ];
        if (d.href) {
          body.push(h("a", { class: "tiny btn", href: d.href, text: "Play it out" }));
        }
        var cell = h("div", { class: "diagram" }, body);
        // Built after the element exists so the board can measure itself.
        setTimeout(function () {
          var board = new Board(boardEl, { onMove: null });
          board.setInteractive(false);
          var mover = d.fen.split(" ")[1] === "b" ? "black" : "white";
          board.setOrientation(d.kind === "endgame" ? mover : "white");
          board.set({
            fen: d.fen, legal: {}, promotesFrom: [], turn: mover,
            lastMove: d.highlight && d.highlight.length === 2 ? d.highlight : null,
            check: null
          });
        }, 0);
        return cell;
      }));
    }

    /* The lesson text uses **bold** for the opening names, and nothing else. */
    function markish(text) {
      var escaped = text.replace(/&/g, "&amp;").replace(/</g, "&lt;");
      return escaped.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
    }
  }


  /* ====================================================================== */
  /* compete: ratings, standings, tournaments                                */
  /* ====================================================================== */

  function viewCompete(root, params) {
    var tab = params.get("tab") || "rating";
    var head = h("div", { class: "head" }, [
      h("div", null, [
        h("h1", { text: "Compete" }),
        h("p", { text: "What a rating actually claims, who is at the top of "
                       + "the library, and what happens when you enter an event." })
      ])
    ]);
    root.appendChild(head);

    var TABS = [
      { id: "rating", label: "How rating works" },
      { id: "standings", label: "Standings" },
      { id: "tournaments", label: "Tournaments" }
    ];
    root.appendChild(h("div", { class: "tabs" }, TABS.map(function (t) {
      return h("a", {
        class: "tab" + (t.id === tab ? " on" : ""),
        href: "#/compete?tab=" + t.id, text: t.label
      });
    })));

    var body = h("div", { class: "stack" });
    root.appendChild(body);

    if (tab === "standings") return standings(body);
    if (tab === "tournaments") return tournaments(body);
    return ratingMaths(body);
  }

  /* ---- how rating works ------------------------------------------------ */

  function ratingMaths(host) {
    host.appendChild(loadingPanel("Loading the library's rating record…"));
    api.ratings("?limit=1").then(function (data) {
      clear(host);
      host.appendChild(calculator());
      host.appendChild(auditPanel(data));
      host.appendChild(performancePanel());
      host.appendChild(whyDifferentPanel());
    }).catch(function (err) {
      clear(host);
      host.appendChild(errorPanel(err, function () { ratingMaths(host); }));
    });
  }

  /* A rating is a forecast. The calculator makes that concrete: you set the
     two numbers, and it tells you the prediction before it tells you the
     points. Every figure comes from the server so the formula lives in one
     place -- on localhost the round trip costs less than a second copy of the
     maths drifting out of step with the first. */
  function calculator() {
    var state = { rating: 1500, opponent: 1700, k: 20 };
    var out = h("div", { class: "calc-out" });
    var panel = h("div", { class: "panel" }, [
      h("header", null, ["What the rating predicts"]),
      h("div", { class: "body stack" }, [
        h("p", { class: "note", text:
          "Elo makes one claim, and it is a forecast rather than a reward: "
          + "given two ratings, here is the share of the points the favourite "
          + "takes. A 400-point gap is defined as 10:1 odds — every other "
          + "number in the system falls out of that one choice." }),
        h("div", { class: "calc-row" }, [
          numberField("Your rating", state.rating, function (v) { state.rating = v; run(); }),
          numberField("Opponent", state.opponent, function (v) { state.opponent = v; run(); }),
          kField(function (v) { state.k = v; run(); })
        ]),
        out
      ])
    ]);
    run();
    return panel;

    function run() {
      api.ratingsCalc(state).then(function (d) {
        clear(out);
        out.appendChild(h("div", { class: "calc-headline" }, [
          h("div", { class: "big mono", text: d.expected + "%" }),
          h("div", { class: "note", text:
            "predicted score for you, over many games at this gap" })
        ]));
        out.appendChild(h("div", { class: "calc-grid" }, d.outcomes.map(function (o) {
          var sign = o.delta > 0 ? "+" : "";
          return h("div", { class: "calc-cell " + (o.delta > 0 ? "up" : "down") }, [
            h("div", { class: "k", text: o.label }),
            h("div", { class: "v mono", text: sign + o.delta.toFixed(1) }),
            h("div", { class: "note mono", text: "→ " + Math.round(o.after) })
          ]);
        })));
        out.appendChild(h("p", { class: "note", text:
          "K is " + d.k + ", so one game can move you at most " + d.k
          + " points. That asymmetry is the system working: beating someone far "
          + "below you was already predicted, so it pays almost nothing." }));
        if (d.observed) {
          out.appendChild(h("div", { class: "verdict " +
            (Math.abs(d.observed.actual - d.observed.predicted) < 3 ? "pass" : "warn") }, [
            h("div", { class: "head" }, [h("span", { text: "And in real games" })]),
            h("div", { class: "detail", text:
              "Across " + d.observed.games.toLocaleString() + " library games with a "
              + d.observed.low + "–" + d.observed.high + " point gap, the favourite "
              + "scored " + d.observed.actual + "%. Elo predicted "
              + d.observed.predicted + "%." })
          ]));
        }
      }).catch(function (err) {
        clear(out);
        out.appendChild(errorPanel(err, run));
      });
    }
  }

  function numberField(label, value, onChange) {
    var input = h("input", { type: "number", value: String(value), step: "10" });
    var timer = null;
    input.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        var n = parseFloat(input.value);
        if (!isNaN(n)) onChange(n);
      }, 220);
    });
    return h("label", { class: "field" }, [h("span", { text: label }), input]);
  }

  function kField(onChange) {
    var select = h("select", null, [
      h("option", { value: "40", text: "40 — under 30 games, or a junior" }),
      h("option", { value: "20", text: "20 — most rated players" }),
      h("option", { value: "10", text: "10 — has reached 2400" })
    ]);
    select.value = "20";
    select.addEventListener("change", function () { onChange(parseInt(select.value, 10)); });
    return h("label", { class: "field" }, [h("span", { text: "K factor" }), select]);
  }

  /* The audit. A prediction printed without its track record is just a number
     with a history, so the formula and what actually happened go side by side
     -- and the systematic drift at the wide end is left visible rather than
     rounded away, because it is the interesting part. */
  function auditPanel(data) {
    var curve = data.curve || [];
    var totals = data.totals || {};
    if (!curve.length) {
      return emptyState("No rated games to check against",
        "Run scripts/build_ratings.py once the master library is loaded, and "
        + "this becomes an audit of Elo against real games.",
        "Master library", "#/masters");
    }
    var worst = curve.reduce(function (a, b) {
      return Math.abs(b.actual - b.predicted) > Math.abs(a.actual - a.predicted) ? b : a;
    });
    return h("div", { class: "panel" }, [
      h("header", null, ["Elo, checked against the library"]),
      h("div", { class: "body stack" }, [
        h("p", { class: "note", text:
          "Orbit does not get to state the theory without stating the check. "
          + "Every library game with both ratings and a date from "
          + (totals.fromYear || 1971) + " — " + (totals.audited || 0).toLocaleString()
          + " of them — sorted by the gap between the two players, against what "
          + "the formula said would happen." }),
        dumbbell(curve),
        auditTable(curve),
        h("div", { class: "verdict warn" }, [
          h("div", { class: "head" }, [h("span", { text: "Read this before quoting it" })]),
          h("div", { class: "detail", text:
            "Elo is close everywhere and it is close in one direction: "
            + "favourites underperform their prediction, and the error grows "
            + "with the gap — " + worst.actual + "% instead of " + worst.predicted
            + "% at " + worst.low + "–" + worst.high + " points. Part of that is "
            + "real (the curve's tails are too thin, which is why FIDE's own "
            + "table flattens above 80%), and part is this library: these are "
            + "elite games, and elite players draw more than the average, which "
            + "pulls every band toward 50%." })
        ])
      ])
    ]);
  }

  /* Two marks on one scale per band: what was predicted, what happened. A
     dumbbell rather than paired bars because the quantity of interest is the
     distance between them, and paired bars make you measure it by eye. */
  function dumbbell(curve) {
    var W = 640, ROW = 26, PAD_L = 92, PAD_R = 54, PAD_T = 24;
    var H = PAD_T + curve.length * ROW + 16;
    var lo = 45, hi = 95;
    function x(pct) { return PAD_L + (pct - lo) / (hi - lo) * (W - PAD_L - PAD_R); }

    var parts = [];
    for (var t = 50; t <= 90; t += 10) {
      parts.push('<line x1="' + x(t) + '" y1="' + (PAD_T - 8) + '" x2="' + x(t)
        + '" y2="' + (H - 14) + '" stroke="var(--line-soft)" stroke-width="1"/>');
      parts.push('<text x="' + x(t) + '" y="' + (PAD_T - 12)
        + '" fill="var(--ink-2)" font-size="10" text-anchor="middle">' + t + '%</text>');
    }
    parts.push('<text x="' + (W - PAD_R + 8) + '" y="' + (PAD_T - 12)
      + '" fill="var(--ink-2)" font-size="10">off by</text>');
    curve.forEach(function (c, i) {
      var y = PAD_T + i * ROW + ROW / 2;
      parts.push('<text x="' + (PAD_L - 10) + '" y="' + (y + 4)
        + '" fill="var(--ink-2)" font-size="11" text-anchor="end">'
        + c.low + '\u2013' + c.high + '</text>');
      parts.push('<line x1="' + x(c.actual) + '" y1="' + y + '" x2="' + x(c.predicted)
        + '" y2="' + y + '" stroke="var(--line)" stroke-width="2"/>');
      parts.push('<circle cx="' + x(c.predicted) + '" cy="' + y
        + '" r="4.5" fill="var(--accent)"/>');
      parts.push('<circle cx="' + x(c.actual) + '" cy="' + y
        + '" r="4.5" fill="var(--warn)"/>');
      parts.push('<text x="' + (W - PAD_R + 8) + '" y="' + (y + 4)
        + '" fill="var(--ink-2)" font-size="10">' + (c.actual - c.predicted).toFixed(1) + '</text>');
    });

    var wrap = h("div", { class: "chart-wrap" });
    wrap.innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" '
      + 'aria-label="Predicted versus actual score by rating gap">' + parts.join("") + '</svg>';
    wrap.appendChild(h("div", { class: "legend" }, [
      h("span", { class: "key" }, [h("i", { class: "dot-pred" }),
        document.createTextNode("Elo predicts")]),
      h("span", { class: "key" }, [h("i", { class: "dot-act" }),
        document.createTextNode("actually scored")]),
      h("span", { class: "note", text: "rating gap, in points, down the side" })
    ]));
    return wrap;
  }

  function auditTable(curve) {
    return h("div", { class: "table-wrap" }, [
      h("table", { class: "grid" }, [
        h("thead", null, [h("tr", null, [
          h("th", { text: "Rating gap" }), h("th", { text: "Games" }),
          h("th", { text: "Elo says" }), h("th", { text: "Actual" }),
          h("th", { text: "Off by" })
        ])]),
        h("tbody", null, curve.map(function (c) {
          var off = c.actual - c.predicted;
          return h("tr", null, [
            h("td", { text: c.low + "–" + c.high }),
            h("td", { class: "mono", text: c.games.toLocaleString() }),
            h("td", { class: "mono", text: c.predicted + "%" }),
            h("td", { class: "mono", text: c.actual + "%" }),
            h("td", { class: "mono " + (Math.abs(off) < 2 ? "" : "warnish"),
                      text: (off > 0 ? "+" : "") + off.toFixed(1) })
          ]);
        }))
      ])
    ]);
  }

  /* Performance rating is the number people actually want after an event:
     not what their rating became, but how well they played. */
  function performancePanel() {
    var out = h("div", { class: "calc-out" });
    var field = h("input", { type: "text", value: "1820, 1755, 1910, 1680, 1875",
                             placeholder: "opponent ratings, comma separated" });
    var score = h("input", { type: "text", value: "3.5",
                             placeholder: "your score, e.g. 3.5" });
    [field, score].forEach(function (input) {
      var timer = null;
      input.addEventListener("input", function () {
        clearTimeout(timer); timer = setTimeout(run, 250);
      });
    });
    run();
    return h("div", { class: "panel" }, [
      h("header", null, ["Performance rating"]),
      h("div", { class: "body stack" }, [
        h("p", { class: "note", text:
          "The rating that would have predicted your result exactly — the "
          + "honest read on a tournament, and the thing norms are awarded for. "
          + "Solved on the real curve rather than looked up in FIDE's table, "
          + "which applies one number to the average opponent and drifts as "
          + "soon as the field is spread out." }),
        h("div", { class: "calc-row" }, [
          h("label", { class: "field wide" }, [h("span", { text: "Opponents faced" }), field]),
          h("label", { class: "field" }, [h("span", { text: "Your score" }), score])
        ]),
        out
      ])
    ]);

    function run() {
      var opponents = field.value.split(/[,\s]+/)
        .map(function (t) { return parseFloat(t); })
        .filter(function (n) { return !isNaN(n); });
      var points = parseFloat(score.value);
      clear(out);
      if (!opponents.length || isNaN(points)) {
        out.appendChild(h("p", { class: "note", text: "Enter some opponents and a score." }));
        return;
      }
      if (points < 0 || points > opponents.length) {
        out.appendChild(h("p", { class: "note", text:
          "A score of " + points + " is not possible in " + opponents.length + " games." }));
        return;
      }
      api.ratingsCalc({
        rating: 1500, opponent: 1500, k: 20,
        opponents: opponents, score: points / opponents.length
      }).then(function (d) {
        clear(out);
        if (d.performance == null) {
          out.appendChild(h("div", { class: "verdict warn" }, [
            h("div", { class: "head" }, [h("span", { text: "No finite answer" })]),
            h("div", { class: "detail", text:
              "A perfect or zero score has no performance rating — the formula "
              + "says \u201cat least this much\u201d and stops. Saying so beats "
              + "the +800 a lookup table hands back." })
          ]));
          return;
        }
        out.appendChild(h("div", { class: "calc-headline" }, [
          h("div", { class: "big mono", text: String(d.performance) }),
          h("div", { class: "note", text:
            points + "/" + opponents.length + " against an average of " + d.field })
        ]));
        out.appendChild(h("p", { class: "note", text:
          "Over " + opponents.length + " games the standard error on this is "
          + "roughly " + Math.round(400 / Math.sqrt(opponents.length))
          + " points. One tournament is weather; two in a row is a signal." }));
      }).catch(function (err) {
        clear(out); out.appendChild(errorPanel(err, run));
      });
    }
  }

  function whyDifferentPanel() {
    return h("div", { class: "panel" }, [
      h("header", null, ["Why your rating is different on every site"]),
      h("div", { class: "body stack" }, [
        h("p", { text:
          "Because they are not measuring the same thing, and two of them are "
          + "not even using the same system." }),
        h("ul", { class: "bullets" }, [
          h("li", null, [h("b", { text: "Elo carries one K per band." }),
            document.createTextNode(" How fast your rating moves is decided by "
            + "which bucket you fall into: under thirty games, over 2400, or "
            + "everybody else.")]),
          h("li", null, [h("b", { text: "Glicko carries an uncertainty per player." }),
            document.createTextNode(" Alongside the rating sits a deviation — "
            + "RD — that grows while you are away and shrinks as you play, and "
            + "it multiplies every update. That is why an online rating lurches "
            + "after a month off and a FIDE rating never does. Both major sites "
            + "run a descendant of it.")]),
          h("li", null, [h("b", { text: "The pools are separate." }),
            document.createTextNode(" A rating only means something relative to "
            + "the players it was earned against. Comparing across sites is "
            + "comparing two different populations that were never calibrated "
            + "to each other.")]),
          h("li", null, [h("b", { text: "Speed is a different skill." }),
            document.createTextNode(" Your classical, rapid and blitz ratings "
            + "are three separate measurements, and FIDE rates them separately "
            + "for that reason.")])
        ])
      ])
    ]);
  }

  /* ---- standings -------------------------------------------------------- */

  function standings(host) {
    var sort = "peak";
    var body = h("div", { class: "stack" });
    host.appendChild(body);
    load();

    function load() {
      clear(body);
      body.appendChild(loadingPanel("Counting the library…"));
      api.ratings("?limit=100&sort=" + sort).then(function (data) {
        clear(body);
        var rows = data.standings || [];
        var totals = data.totals || {};
        if (!rows.length) {
          body.appendChild(emptyState("No standings yet",
            "Standings are counted from the ratings in the master library. "
            + "Load a collection, then run scripts/build_ratings.py.",
            "Master library", "#/masters"));
          return;
        }
        body.appendChild(h("p", { class: "note", text:
          "Counted from " + (totals.games || 0).toLocaleString() + " library games, "
          + "not fetched from a published list. Peak and most recent are the "
          + "highest and latest ratings Orbit has actually seen on a game — so "
          + "this is the library's record of a player, not today's world "
          + "ranking." }));
        body.appendChild(h("div", { class: "tabs sub" }, [
          ["peak", "By peak rating"], ["recent", "Most recent"],
          ["score", "By score"], ["games", "By games held"]
        ].map(function (pair) {
          return h("button", {
            class: "tab" + (sort === pair[0] ? " on" : ""), text: pair[1],
            onclick: function () { sort = pair[0]; load(); }
          });
        })));
        body.appendChild(h("div", { class: "table-wrap" }, [
          h("table", { class: "grid" }, [
            h("thead", null, [h("tr", null, [
              h("th", { text: "#" }), h("th", { text: "Player" }),
              h("th", { text: "Peak" }), h("th", { text: "Most recent" }),
              h("th", { text: "Games" }), h("th", { text: "Score" }),
              h("th", { text: "Span" }), h("th", { text: "" })
            ])]),
            h("tbody", null, rows.map(function (r, i) {
              return h("tr", null, [
                h("td", { class: "mono dim", text: String(i + 1) }),
                h("td", { text: r.name }),
                h("td", { class: "mono", text: String(r.peak) + (r.peakYear ? "" : "") }),
                h("td", { class: "mono", text: r.last + (r.lastYear ? " (" + r.lastYear + ")" : "") }),
                h("td", { class: "mono", text: r.games.toLocaleString() }),
                h("td", { class: "mono", text: r.score + "%" }),
                h("td", { class: "mono dim", text: (r.firstYear || "?") + "–" + (r.lastYear || "?") }),
                h("td", null, [r.collection
                  ? h("a", { class: "tiny btn",
                             href: "#/masters?player=" + encodeURIComponent(r.collection),
                             text: "Games" })
                  : null])
              ]);
            }))
          ])
        ]));
        body.appendChild(h("p", { class: "note", text:
          "Players are merged on surname and first initial, which is how chess "
          + "archives are keyed — it joins \u201cKasparov, Gary\u201d to "
          + "\u201cKasparov,G\u201d, and will occasionally merge two people who "
          + "share both. The game count is where that shows." }));
      }).catch(function (err) {
        clear(body); body.appendChild(errorPanel(err, load));
      });
    }
  }

  /* ---- tournaments ------------------------------------------------------ */

  function tournaments(host) {
    host.appendChild(loadingPanel("Loading…"));
    api.competeGuide().then(function (data) {
      clear(host);
      host.appendChild(h("div", { class: "verdict" }, [
        h("div", { class: "head" }, [h("span", { text: "This page is the one that is not measured" })]),
        h("div", { class: "detail", text:
          "Everything else in Orbit is mined or checked against an engine. "
          + "This is practical knowledge with no dataset behind it, so it "
          + "avoids anything that goes stale — fees, floors, this year's "
          + "rules — and says where things vary by federation. Read the "
          + "event's own announcement before you enter it." })
      ]));
      (data.sections || []).forEach(function (s) {
        host.appendChild(h("div", { class: "panel" }, [
          h("header", null, [s.title]),
          h("div", { class: "body stack" }, [
            h("p", { text: s.lead }),
            h("ul", { class: "bullets" }, s.points.map(function (p) {
              var li = h("li");
              li.innerHTML = boldish(p);
              return li;
            })),
            s.note ? h("p", { class: "note", text: s.note }) : null
          ])
        ]));
      });
      host.appendChild(h("div", { class: "row" }, [
        h("a", { class: "btn primary", href: "#/course?module=openings",
                 text: "Fix your openings first" }),
        h("a", { class: "btn", href: "#/endgames", text: "Drill the endings" }),
        h("a", { class: "btn", href: "#/profile", text: "Import the games after" })
      ]));
    }).catch(function (err) {
      clear(host);
      host.appendChild(errorPanel(err, function () { tournaments(host); }));
    });
  }

  function boldish(text) {
    return text.replace(/&/g, "&amp;").replace(/</g, "&lt;")
               .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  }

  /* ====================================================================== */
  /* router                                                                  */
  /* ====================================================================== */

  var training = window.OrbitTraining({
    h: h, clear: clear, toast: toast, request: request, app: app, plural: plural,
    settings: settings, Board: Board, boardShell: boardShell, loadingPanel: loadingPanel,
    errorPanel: errorPanel, emptyState: emptyState, formatDuration: formatDuration,
    dayChart: dayChart, setPlayer: setPlayer, refreshStatus: refreshStatus, route: route,
    sound: function (kind) { Sound[kind](); }
  });

  var ROUTES = {
    home: viewHome,
    coach: training.coach,
    moments: training.moments,
    profile: training.profile,
    course: viewCourse,
    drills: viewDrills,
    review: viewReview,
    patterns: viewPatterns,
    analysis: viewAnalysis,
    play: viewPlay,
    openings: viewOpenings,
    masters: viewMasters,
    endgames: viewEndgames,
    compete: viewCompete,
    study: viewStudy,
    glossary: viewGlossary,
    "import": viewImport
  };

  function route() {
    var hash = location.hash.replace(/^#\/?/, "") || "home";
    var parts = hash.split("?");
    var name = parts[0] || "drills";
    var params = new URLSearchParams(parts[1] || "");
    var known = Object.prototype.hasOwnProperty.call(ROUTES, name);
    var view = known ? ROUTES[name] : function (root) {
      root.appendChild(h("div", { class: "view-head" }, [
        h("div", null, [h("h1", { text: "No such page" })])
      ]));
      root.appendChild(emptyState(
        "“" + name + "” is not a page here",
        "The address may be from an older version, or mistyped. Everything "
        + "Orbit has is in the rail on the left, or under Ctrl+K.",
        "Go home", "#/home"));
    };

    document.querySelectorAll("#nav a").forEach(function (a) {
      if (a.dataset.route === name) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });

    var root = document.getElementById("view");
    if (root._onKey) { document.removeEventListener("keydown", root._onKey); root._onKey = null; }
    if (root._onLeave) { try { root._onLeave(); } catch (e) {} root._onLeave = null; }
    clear(root);
    view(root, params);
    if (root._onKey) document.addEventListener("keydown", root._onKey);
    root.focus();
  }

  function refreshStatus() {
    return api.status().then(function (data) {
      app.status = data;
      var chip = document.getElementById("engine-chip");
      var label = document.getElementById("engine-label");
      var dot = chip.querySelector(".dot");
      if (data.engine.available) {
        dot.dataset.state = "on";
        label.textContent = (data.engine.name || "engine").split(" ").slice(0, 2).join(" ");
        chip.title = data.engine.name;
      } else {
        dot.dataset.state = "off";
        label.textContent = "no engine";
        chip.title = data.engine.error || "Stockfish not found";
      }
      var known = data.corpus.players.some(function (p) { return p.id === app.player; });
      if (!known) setPlayer(data.corpus.players.length ? data.corpus.players[0].id : null);
      renderPlayerPicker(data.corpus.players);
    }).catch(function () {
      document.getElementById("engine-label").textContent = "server offline";
    });
  }

  function renderPlayerPicker(players) {
    var wrap = document.getElementById("player-pick");
    var select = document.getElementById("player-select");
    if (!wrap || !select) return;
    if (!players || players.length < 2) { wrap.hidden = true; return; }
    wrap.hidden = false;
    clear(select);
    players.forEach(function (p) {
      select.appendChild(h("option", { value: p.id, text: p.name, selected: p.id === app.player }));
    });
    select.onchange = function (ev) {
      setPlayer(ev.target.value);
      app.session = { done: 0, passed: 0, hinted: 0, log: [] };
      route();
    };
  }

  /* ---- theme ------------------------------------------------------------- */

  function initTheme() {
    var saved = null;
    try { saved = localStorage.getItem("orbit-theme"); } catch (e) {}
    var theme = saved || "dark";
    document.documentElement.dataset.theme = theme;
    var btn = document.getElementById("theme-toggle");
    function sync() {
      btn.textContent = document.documentElement.dataset.theme === "dark" ? "Light theme" : "Dark theme";
    }
    btn.addEventListener("click", function () {
      var next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem("orbit-theme", next); } catch (e) {}
      sync();
    });
    sync();
  }

  function on(id, evt, fn) {
    var el = document.getElementById(id);
    if (el) el.addEventListener(evt, fn);
  }

  window.addEventListener("hashchange", route);
  applySettings();
  // Null-safe: a stale cached page missing these elements should not take the
  // whole app down on boot.
  on("open-settings", "click", openSettings);
  on("close-settings", "click", function () {
    var dlg = document.getElementById("settings");
    if (dlg) dlg.close();
  });
  initTheme();
  paletteWire();
  on("open-palette", "click", paletteOpen);
  /* Draw the app, then ask about the engine -- not the other way round.
     `/api/status` reads the database, so while a long import or a master-library
     fetch holds the write lock it can take seconds, and gating the first render
     on it left the whole window blank for that entire time. Every view already
     copes with `app.status` being null; only the engine notices, so re-render
     once if it turns out there is one. */
  route();
  var drawnFor = app.player;
  refreshStatus().then(function () {
    // Not under somebody's hands: drawing the page again empties whatever they
    // have started typing into it, and a first visit starts with typing a name.
    var el = document.activeElement;
    var typing = el && /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName);
    if (app.player !== drawnFor || (engineOn() && !typing)) route();
  });
})();
