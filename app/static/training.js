/* Profiles, the coach, and critical moments.

   One subject, so one file. It is handed the shared pieces of app.js -- the
   element helper, the board, the request function -- and hands back its views,
   which app.js puts in the route table beside its own.

   Nothing here knows who is training. Every request carries the profile that is
   selected, and a page with no profile offers to make one. */
window.OrbitTraining = function (kit) {
  "use strict";

  var h = kit.h, clear = kit.clear, toast = kit.toast, request = kit.request;
  var app = kit.app, plural = kit.plural, settings = kit.settings;

  var SITES = { lichess: "Lichess", chesscom: "Chess.com" };

  var api = {
    profiles: function () { return request("/api/profiles"); },
    create: function (body) { return request("/api/profiles", { method: "POST", body: body }); },
    change: function (id, body) { return request("/api/profiles/" + id, { method: "POST", body: body }); },
    remove: function (id) { return request("/api/profiles/" + id, { method: "DELETE" }); },
    link: function (id, body) {
      return request("/api/profiles/" + id + "/accounts", { method: "POST", body: body });
    },
    count: function (id, a, on) {
      return request(accountPath(id, a), { method: "POST", body: { counted: on } });
    },
    leaveOut: function (id, a, latest) {
      return request(accountPath(id, a) + "/leave-out", { method: "POST", body: { latest: latest } });
    },
    unlink: function (id, a) { return request(accountPath(id, a), { method: "DELETE" }); },
    sync: function (id, max) {
      return request("/api/profiles/" + id + "/sync", { method: "POST", body: max ? { maxGames: max } : {} });
    },
    syncing: function (id) { return request("/api/profiles/" + id + "/sync"); },
    job: function (id) { return request("/api/jobs/" + id); },
    stop: function (id) { return request("/api/jobs/" + id + "/cancel", { method: "POST", body: {} }); },
    coach: function (minutes) {
      return request("/api/coach?player=" + encodeURIComponent(app.player || "")
        + (minutes ? "&minutes=" + minutes : ""));
    },
    set: function () {
      return request("/api/moments/set" + (hasProfile() ? "?player=" + encodeURIComponent(app.player) : ""));
    },
    answer: function (body) { return request("/api/moments/answer", { method: "POST", body: body }); },
    stats: function () { return request("/api/moments/stats?player=" + encodeURIComponent(app.player)); }
  };

  function accountPath(id, a) {
    return "/api/profiles/" + id + "/accounts/" + a.source + "/" + encodeURIComponent(a.username);
  }

  /* Profile ids are ours and start this way; anything else in app.player is a
     bare name from a pasted game, which has no training attached to it. */
  function hasProfile() { return !!app.player && app.player.slice(0, 2) === "p_"; }

  function pct(value) { return value == null ? "\u2014" : Math.round(value) + "%"; }

  function month(at) {
    return at ? new Date(at * 1000).toLocaleDateString(undefined, { month: "short", year: "numeric" }) : "";
  }

  function heading(title, text, extra) {
    return h("div", { class: "view-head" }, [
      h("div", null, [h("h1", { text: title }), text ? h("p", { text: text }) : null]), extra || null
    ]);
  }

  /* ====================================================================== */
  /* critical moments                                                        */
  /* ====================================================================== */

  function viewMoments(root) {
    var shell = kit.boardShell({});
    var side = h("div", { class: "side-col" });
    var strip = h("div", { class: "cm-strip", "aria-hidden": "true" });
    var layout = h("div", { class: "board-layout" }, [h("div", null, [strip, shell.col]), side]);
    var set = [], results = [], at = 0;
    var phase = "loading";            // loading | watch | call | move | marking | marked | over
    var called = null, marked = null, shownAt = 0, timer = null, before = null, gone = false;

    root.appendChild(heading("Critical moments",
      "Your opponent has just moved. Decide whether anything is there before you decide what to play."));
    root.appendChild(layout);

    var board = new kit.Board(shell.boardEl, {
      onMove: function (from, to, promo) { if (phase === "move") answer(from + to + (promo || "")); }
    });
    board.setInteractive(false);
    root._onLeave = function () { gone = true; clearTimeout(timer); };
    root._onKey = function (ev) {
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      var tag = document.activeElement && document.activeElement.tagName;
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      if (phase === "call" && ev.key === "1") { call("something"); ev.preventDefault(); }
      else if (phase === "call" && ev.key === "2") { call("nothing"); ev.preventDefault(); }
      else if (phase === "marked" && ev.key === "Enter" && tag !== "BUTTON" && tag !== "A") {
        next(); ev.preventDefault();
      }
    };
    begin();

    function begin() {
      phase = "loading"; results = []; at = 0; marked = null;
      layout.classList.remove("single");
      shell.col.parentNode.hidden = false;
      clear(side);
      side.appendChild(kit.loadingPanel("Choosing positions\u2026"));
      Promise.all([api.set(), hasProfile() ? api.stats() : Promise.resolve(null)]).then(function (both) {
        if (gone) return;
        set = both[0].moments;
        before = both[1];
        if (!set.length) { nothingToShow(); return; }
        present();
      }).catch(function (err) {
        if (gone) return;
        clear(side);
        side.appendChild(kit.errorPanel(err, begin));
      });
    }

    function nothingToShow() {
      phase = "over";
      shell.col.parentNode.hidden = true;
      layout.classList.add("single");
      clear(side);
      side.appendChild(kit.emptyState("No positions yet",
        "Link an account and Orbit will build these from your own games.", "Link an account", "#/profile"));
    }

    /* The position arrives the way it does in a game: theirs is the last thing
       that happened, and it happens in front of you. */
    function present() {
      var m = set[at];
      called = null; marked = null; phase = "watch";
      board.drawArrows([]);
      board.setOrientation(m.turn);
      board.set({ fen: m.beforeFen, legal: {}, turn: m.turn === "white" ? "black" : "white",
                  promotesFrom: [], lastMove: null, check: null });
      board.setInteractive(false);
      render();
      timer = setTimeout(function () {
        if (gone) return;
        board.set(position(m, false));
        kit.sound("move");
        phase = "call"; shownAt = Date.now();
        render();
      }, 700);
    }

    function position(m, playable) {
      return { fen: m.fen, legal: playable ? m.legal : {}, turn: m.turn,
               promotesFrom: playable ? m.promotesFrom : [], check: m.check,
               lastMove: [m.lastUci.slice(0, 2), m.lastUci.slice(2, 4)] };
    }

    function call(what) {
      called = what; phase = "move";
      board.set(position(set[at], true));
      board.setInteractive(true);
      render();
    }

    function answer(uci) {
      var m = set[at], seconds = (Date.now() - shownAt) / 1000;
      phase = "marking";
      board.setInteractive(false);
      render();
      api.answer({ player: hasProfile() ? app.player : null, id: m.id, called: called,
                   uci: uci, seconds: seconds })
        .then(function (data) {
          if (gone) return;
          marked = data; marked.uci = uci; phase = "marked";
          results[at] = { kind: data.kind, passed: data.passed, called: called,
                          callRight: data.callRight, seconds: seconds };
          board.set(position(m, false));
          var arrows = [{ from: data.best.uci.slice(0, 2), to: data.best.uci.slice(2, 4) }];
          if (!data.passed) arrows.push({ from: uci.slice(0, 2), to: uci.slice(2, 4), color: "var(--fail)", opacity: .6 });
          board.drawArrows(arrows);
          render();
        })
        .catch(function (err) {
          if (gone) return;
          toast(err.message, "error");
          phase = "move";
          board.set(position(m, true));
          board.setInteractive(true);
          render();
        });
    }

    function next() {
      at += 1;
      if (at < set.length) present(); else finish();
    }

    function render() {
      clear(strip);
      set.forEach(function (_, i) {
        var r = results[i];
        strip.appendChild(h("i", { class: r ? (r.passed && r.callRight ? "good" : r.passed ? "part" : "bad")
                                            : i === at ? "now" : "" }));
      });
      clear(side);
      var m = set[at];
      var who = (m.turn === "white" ? "White" : "Black") + " to move";
      var lastNo = m.turn === "white" ? m.moveNumber - 1 : m.moveNumber;
      var last = lastNo + (m.turn === "white" ? "\u2026" : ".") + m.lastSan;

      if (phase === "marked") { side.appendChild(verdict(m)); return; }
      side.appendChild(h("div", { class: "panel" }, [
        h("header", null, [who, h("span", { class: "hnote", text: (at + 1) + " of " + set.length })]),
        h("div", { class: "body" }, phase === "watch"
          ? [h("p", { class: "note", text: "Watch their move\u2026" })]
          : [
              h("div", { class: "prompt" }, [
                h("div", { class: "who", text: "They just played" }),
                h("div", { class: "cm-last mono", text: last })
              ]),
              phase === "call" ? h("div", { class: "cm-call" }, [
                h("p", { class: "ask", text: "Is something here?" }),
                h("div", { class: "cm-choices" }, [
                  choice("Something\u2019s here", "1", "Picking the wrong move would cost you", "something"),
                  choice("Nothing special", "2", "Several moves are about as good", "nothing")
                ])
              ]) : null,
              phase === "move" ? h("div", null, [
                h("p", { class: "ask", text: called === "something"
                  ? "Something\u2019s here. Play it." : "Nothing special. Play a sound move." }),
                h("button", { class: "ghost tiny", text: "Change my mind", onclick: function () {
                  phase = "call"; called = null;
                  board.setInteractive(false);
                  board.set(position(m, false));
                  render();
                } })
              ]) : null,
              phase === "marking" ? h("p", { class: "note" }, [h("span", { class: "spinner" }), " Checking\u2026"]) : null
            ])
      ]));
      if (phase === "call" && at === 0 && !(before && before.answered)) {
        side.appendChild(h("p", { class: "note cm-how", text:
          "Start with what their move changed: a line it opened, a piece it left, something it now attacks. "
          + "Some positions hold a win or a trap. Others hold nothing, and saying so counts just as much." }));
      }
    }

    function choice(label, key, note, value) {
      return h("button", { class: "cm-choice", type: "button", onclick: function () { call(value); } }, [
        h("span", { class: "cm-choice-top" }, [h("b", { text: label }), h("kbd", { text: key })]),
        h("span", { class: "note", text: note })
      ]);
    }

    function verdict(m) {
      var d = marked;
      var tone = d.passed && d.callRight ? "pass" : d.passed ? "warn" : "fail";
      var number = m.moveNumber + (m.turn === "white" ? "." : "\u2026");
      var kids = [
        h("div", { class: "verdict " + tone }, [
          h("div", { class: "head" }, [
            h("span", { text: d.headline }),
            d.lost >= 1 ? h("span", { class: "mono cm-lost", text: "\u2212" + Math.round(d.lost) + " win%" }) : null
          ]),
          h("div", { class: "detail" }, [
            d.kind === "quiet"
              ? document.createTextNode("The top four moves are within " + Math.max(1, Math.round(d.stakes))
                  + " win% of each other, so this was a move to play quickly.")
              : h("span", null, [
                  h("b", { class: "mono", text: number + d.best.san }),
                  document.createTextNode(d.yourSan === d.best.san ? " was the move."
                    : d.passed ? " was the engine\u2019s choice. Yours does the job too." : " was the move.")
                ])
          ])
        ]),
        h("div", { class: "panel" }, [
          h("header", null, ["What their move changed"]),
          h("div", { class: "body" }, [
            d.changed.length
              ? h("ul", { class: "bullets" }, d.changed.map(function (t) { return h("li", { text: t + "." }); }))
              : h("p", { class: "note", text: "No new attacks, and nothing left undefended." })
          ])
        ]),
        h("div", { class: "panel" }, [
          h("header", null, ["Your winning chances after each move"]),
          h("div", { class: "body" }, [optionBars(d)].concat(
            d.best.line.length > 1
              ? [h("p", { class: "note mono cm-line", text: numbered(m, d.best.line) })] : []))
        ])
      ];
      if (d.played && m.own) {
        kids.push(h("p", { class: "note", text: d.kind === "quiet"
          ? "From one of your own games. You played " + d.played.san + "."
          : "From one of your own games. You played " + d.played.san
            + (d.played.clock ? " with " + clockText(d.played.clock) + " left" : "")
            + ", and it cost " + Math.round(d.played.lost) + " win%." }));
      }
      kids.push(h("div", { class: "row" }, [
        h("button", { class: "primary", text: at + 1 < set.length ? "Next position" : "See how it went", onclick: next }),
        m.own ? h("a", { class: "btn", href: "#/review?game=" + encodeURIComponent(d.gameId)
          + "&ply=" + Math.max(0, d.ply - 1), text: "Open the game" }) : null,
        h("span", { class: "note" }, [h("kbd", { text: "Enter" }), " next"])
      ]));
      return h("div", { class: "cm-verdict" }, kids);
    }

    function optionBars(d) {
      var rows = d.options.map(function (o) { return { san: o.san, win: o.win, mine: o.uci === d_uci() }; });
      if (!rows.some(function (r) { return r.mine; })) rows.push({ san: d.yourSan, win: d.win, mine: true });
      return h("div", { class: "cm-options" }, rows.map(function (r) {
        return h("div", { class: "cm-option" + (r.mine ? " mine" : "") }, [
          h("span", { class: "mono", text: r.san }),
          h("span", { class: "cm-bar" }, [h("i", { style: "width:" + r.win + "%" })]),
          h("span", { class: "mono cm-pct", text: Math.round(r.win) + "%" }),
          h("span", { class: "note", text: r.mine ? "you" : "" })
        ]);
      }));
      function d_uci() { return marked.uci; }
    }

    function numbered(m, line) {
      var no = m.moveNumber, white = m.turn === "white";
      return line.slice(0, 7).map(function (san, i) {
        var text = white ? no + "." + san : (i === 0 ? no + "\u2026" : "") + san;
        if (!white) no += 1;
        white = !white;
        return text;
      }).join(" ");
    }

    function finish() {
      phase = "over";
      shell.col.parentNode.hidden = true;
      layout.classList.add("single");
      clear(side);
      var critical = results.filter(function (r) { return r.kind !== "quiet"; });
      var quiet = results.filter(function (r) { return r.kind === "quiet"; });
      var found = critical.filter(function (r) { return r.passed; }).length;
      var alarms = quiet.filter(function (r) { return r.called === "something"; }).length;
      var unseen = critical.filter(function (r) { return r.called === "nothing"; }).length;
      var times = results.map(function (r) { return r.seconds; }).sort(function (a, b) { return a - b; });
      var reading = unseen > critical.length / 3
        ? "You called " + unseen + " critical positions quiet. Before deciding, name one thing their move changed."
        : alarms > quiet.length / 2
          ? "You saw danger in most of the quiet ones. If you cannot name what changed, trust that nothing did."
          : found < critical.length / 2
            ? "You noticed most of them, and the move was the hard part. Take longer on those: list the checks and captures first."
            : "Noticing and finding are both holding up. This is the habit to take into your next game.";

      side.appendChild(h("div", { class: "panel" }, [
        h("header", null, ["That set"]),
        h("div", { class: "body" }, [
          h("div", { class: "stats" }, [
            stat("Critical ones found", found + " of " + critical.length),
            stat("False alarms", alarms + " of " + quiet.length),
            stat("Typical time", clockText(times[Math.floor(times.length / 2)] || 0))
          ]),
          h("p", { text: reading }),
          h("div", { class: "row" }, [
            h("a", { class: "btn primary", href: "#/coach", text: "Back to today\u2019s session" }),
            h("button", { text: "Another set", onclick: begin })
          ])
        ])
      ]));
      if (!hasProfile()) {
        side.appendChild(h("div", { class: "verdict" }, [
          h("div", { class: "head" }, [h("span", { text: "These were starter positions" })]),
          h("div", { class: "detail", text: "Link a Chess.com or Lichess account and the next set comes from your own games, with your progress saved." }),
          h("div", { class: "row", style: "margin-top:10px" }, [
            h("a", { class: "btn primary", href: "#/profile", text: "Link an account" })])
        ]));
        return;
      }
      api.stats().then(function (s) {
        if (gone || phase !== "over") return;
        side.appendChild(trainedPanel(s));
      }).catch(function () { /* the set itself is already saved */ });
    }
  }

  function stat(k, v) {
    return h("div", { class: "stat" }, [h("div", { class: "k", text: k }), h("div", { class: "v", text: v })]);
  }

  function clockText(seconds) {
    var s = Math.max(0, Math.round(seconds));
    return Math.floor(s / 60) + ":" + (s % 60 < 10 ? "0" : "") + (s % 60);
  }

  function trainedPanel(s) {
    var change = s.found != null && s.foundBefore != null ? Math.round(s.found - s.foundBefore) : null;
    return h("div", { class: "panel" }, [
      h("header", null, ["Across every set"]),
      h("div", { class: "body" }, [
        h("p", { text: "You have found " + pct(s.found) + " of your last "
          + plural(Math.min(s.critical, 40), "critical position") + "."
          + (change == null ? "" : change > 0 ? " That is up " + change + " points on the forty before."
             : change < 0 ? " That is down " + -change + " points on the forty before."
             : " That is level with the forty before.") }),
        s.falseAlarms == null ? null
          : h("p", { class: "note", text: "False alarms on quiet positions: " + pct(s.falseAlarms) + "." })
      ])
    ]);
  }

  /* ====================================================================== */
  /* coach                                                                   */
  /* ====================================================================== */

  function viewCoach(root, params) {
    var head = h("div"), host = h("div", { class: "coach" });
    root.appendChild(head);
    root.appendChild(host);
    head.appendChild(heading("Coach"));
    host.appendChild(kit.loadingPanel("Reading your games\u2026"));
    load(parseInt(params.get("minutes"), 10) || null);

    function load(minutes) {
      api.coach(minutes).then(function (d) {
        clear(host); clear(head);
        if (!d.linked) {
          head.appendChild(heading("Coach", "A plan built from your own games, for the time you have."));
          host.appendChild(onboarding());
          return;
        }
        var stage = d.path.filter(function (s) { return s.now; })[0];
        var number = d.path.indexOf(stage) + 1;
        head.appendChild(heading(stage ? stage.name : "You have finished the path",
          stage ? "Stage " + number + " of " + d.path.length + ". " + stage.about : "Every gate is met. Keep the numbers there."));
        host.appendChild(sessionPanel(d, load));
        if (!d.enough) host.appendChild(tooFew(d));
        d.focus.slice(0, 3).forEach(function (f, i) { host.appendChild(focusCard(f, i)); });
        host.appendChild(tractionPanel(d));
        host.appendChild(pathPanel(d));
        if (d.openings.length) host.appendChild(openingsPanel(d.openings));
        host.appendChild(h("p", { class: "corpus-note", text: basis(d) }));
      }).catch(function (err) {
        clear(host);
        host.appendChild(kit.errorPanel(err, function () { load(minutes); }));
      });
    }
  }

  function basis(d) {
    var b = d.basis;
    if (!b.games) return "No games read yet.";
    var span = month(b.from) === month(b.to) ? month(b.from) : month(b.from) + " to " + month(b.to);
    return "From your " + plural(b.games, "most recent game", "most recent games") + ", " + span + ". "
      + (b.slow ? b.slow + " of the " + b.all.toLocaleString() + " stored were rapid or slower." : "None were rapid or slower.")
      + " Bullet is left out.";
  }

  function tooFew(d) {
    return h("div", { class: "verdict" }, [
      h("div", { class: "head" }, [h("span", { text: "Not enough games for a diagnosis yet" })]),
      h("div", { class: "detail", text: "It needs " + d.need + " rated blitz or slower games and has "
        + d.basis.games + ". The session above works in the meantime." }),
      h("div", { class: "row", style: "margin-top:10px" }, [h("a", { class: "btn", href: "#/profile", text: "Bring in games" })])
    ]);
  }

  function sessionPanel(d, reload) {
    var s = d.session;
    // One thing to press. The next step is the only one dressed as the answer.
    var next = s.steps.filter(function (step) { return !step.done; })[0];
    return h("div", { class: "panel session" }, [
      h("header", null, ["Today\u2019s session", h("span", { class: "seg hright" }, d.minutesChoices.map(function (m) {
        return h("button", { type: "button", text: m + " min", "aria-pressed": m === s.minutes ? "true" : "false",
          onclick: function () { reload(m); } });
      }))]),
      h("ol", { class: "steps" }, s.steps.map(function (step) {
        return h("li", { class: step.done ? "done" : "" }, [
          h("span", { class: "tick", "aria-label": step.done ? "done" : "to do", text: step.done ? "\u2713" : "" }),
          h("div", { class: "step-main" }, [
            h("div", { class: "step-title", text: step.title }), h("div", { class: "note", text: step.how })
          ]),
          h("span", { class: "mono note step-min", text: step.minutes + " min" }),
          h("a", { class: "btn" + (step === next ? " primary" : ""), href: step.href, text: step.action })
        ]);
      })),
      h("p", { class: "note pad", text: (s.done === s.steps.length ? "All done for today. " : s.done
          ? s.done + " of " + s.steps.length + " done. " : "")
        + (d.days.total ? "Trained on " + plural(d.days.week, "day") + " of the last seven. " : "")
        + (s.kind === "play" ? "Playing days and study days take turns; this is a playing day."
                             : "Playing days and study days take turns; this is a study day.") })
    ]);
  }

  function focusCard(f, i) {
    return h("div", { class: "focus" }, [
      h("div", { class: "focus-rank mono", text: String(i + 1) }),
      h("div", { class: "focus-body" }, [
        h("h2", { text: f.title }), h("p", { class: "focus-why", text: f.why }),
        h("ul", { class: "bullets" }, f.evidence.map(function (e) { return h("li", { text: e + "." }); })),
        h("p", { class: "note", text: f.worth }),
        h("div", { class: "row" }, f.actions.map(function (a, n) {
          return h("a", { class: "btn" + (i === 0 && n === 0 ? " primary" : ""), href: a.href, text: a.label });
        }))
      ])
    ]);
  }

  /* Before and since, side by side. The point of the page is whether any of
     this is working, and the only honest answer is the same measurement twice. */
  function tractionPanel(d) {
    var b = d.before, s = d.since, n = d.now, t = d.trained;
    var ready = s.games >= 5;
    function row(label, was, is, them, unit) {
      function show(v) { return v == null ? "\u2014" : unit === "%" ? Math.round(v) + "%" : String(v); }
      return h("tr", null, [h("td", { text: label }), h("td", { class: "num", text: show(was) }),
        h("td", { class: "num", text: ready ? show(is) : "\u2014" }), h("td", { class: "num", text: show(them) })]);
    }
    return h("div", { class: "panel" }, [
      h("header", null, ["Is it working?"]),
      h("div", { class: "body tight" }, [
        h("div", { class: "tablewrap" }, [h("table", null, [
          h("thead", null, [h("tr", null, [h("th", { text: "In your games" }), h("th", { class: "num", text: "Before" }),
            h("th", { class: "num", text: "Since you started" }), h("th", { class: "num", text: "Your opponents" })])]),
          h("tbody", null, [
            row("Opponents\u2019 blunders you punished", b.taken, s.taken, n.takenOpp, "%"),
            row("Your big blunders per 40 moves", b.blunders, s.blunders, n.blundersOpp),
            row("Winning positions you won", b.converted, s.converted, null, "%"),
            row("Score", b.score, s.score, null, "%")
          ])
        ])]),
        h("p", { class: "note pad", text: ready
          ? "\u201cSince\u201d covers " + plural(s.games, "game") + ". Give it twenty before reading much into it."
          : "Play and sync, and the middle column fills in from your fifth game." })
      ]),
      t.critical ? h("div", { class: "body" }, [
        h("p", { text: "In training you have found " + pct(t.found) + " of your last "
          + plural(Math.min(t.critical, 40), "critical position")
          + (t.foundBefore != null ? ", against " + pct(t.foundBefore) + " in the forty before." : ".") }),
        d.daily.filter(function (x) { return x.found != null; }).length > 1 ? kit.dayChart({
          daily: d.daily.filter(function (x) { return x.found != null; }), kind: "line", height: 116, max: 100,
          value: function (x) { return x.found; }, tick: function (v) { return Math.round(v) + "%"; },
          label: function (x, v) { return Math.round(v) + "% of " + plural(x.critical, "critical position"); }
        }) : null
      ]) : null
    ]);
  }

  function pathPanel(d) {
    return h("div", { class: "panel" }, [
      h("header", null, ["The path"]),
      h("ol", { class: "path" }, d.path.map(function (stage, i) {
        return h("li", { class: stage.met ? "met" : stage.now ? "now" : "" }, [
          h("span", { class: "path-n mono", text: stage.met ? "\u2713" : String(i + 1) }),
          h("div", null, [
            h("div", { class: "step-title", text: stage.name }), h("div", { class: "note", text: stage.about }),
            h("div", { class: "gates" }, stage.gates.map(function (g) {
              var goal = g.target == null ? "" : (g.lower ? "at most " : "at least ") + g.target + g.unit;
              return h("div", { class: "gate" + (g.met ? " met" : "") }, [
                h("span", { text: g.label }),
                h("b", { class: "mono", text: g.value == null ? "\u2014" : (g.unit === "%" ? Math.round(g.value) : g.value) + g.unit }),
                h("span", { class: "note", text: goal + (g.progress ? " \u00b7 measured over " + g.progress : "") })
              ]);
            }))
          ])
        ]);
      }))
    ]);
  }

  function openingsPanel(list) {
    return h("details", { class: "panel fold" }, [
      h("summary", { text: "How each opening scores" }),
      h("div", { class: "tablewrap" }, [h("table", null, [
        h("thead", null, [h("tr", null, [h("th", { text: "What you play" }),
          h("th", { class: "num", text: "Games" }), h("th", { class: "num", text: "Score" }),
          h("th", { class: "num", text: "Predicted" }), h("th", { class: "num", text: "After move 10" })])]),
        h("tbody", null, list.map(function (o) {
          return h("tr", null, [
            h("td", { text: o.name }),
            h("td", { class: "num", text: o.games }), h("td", { class: "num", text: Math.round(o.score) + "%" }),
            h("td", { class: "num", text: Math.round(o.expected) + "%" }),
            h("td", { class: "num", text: o.eval10 == null ? "\u2014" : (o.eval10 > 0 ? "+" : "") + o.eval10.toFixed(1) })
          ]);
        }))
      ])]),
      h("p", { class: "note pad", text: "Predicted is what the two ratings said would happen. After move 10 is the engine\u2019s score from your side." })
    ]);
  }

  /* ====================================================================== */
  /* profile                                                                 */
  /* ====================================================================== */

  function viewProfile(root) {
    var head = h("div"), host = h("div", { class: "coach" });
    root.appendChild(head);
    root.appendChild(host);
    head.appendChild(heading("Profile"));
    host.appendChild(kit.loadingPanel("Loading\u2026"));
    var gone = false;
    root._onLeave = function () { gone = true; };
    load();

    function load() {
      api.profiles().then(function (d) {
        if (gone) return;
        clear(head); clear(host);
        var mine = d.profiles.filter(function (p) { return p.id === app.player; })[0] || d.profiles[0];
        if (!mine) {
          head.appendChild(heading("Profile", "Link the accounts you play on and Orbit builds your training from those games."));
          host.appendChild(onboarding());
          return;
        }
        if (mine.id !== app.player) kit.setPlayer(mine.id);
        show(mine, d.profiles);
      }).catch(function (err) { clear(host); host.appendChild(kit.errorPanel(err, load)); });
    }

    function show(p, all) {
      head.appendChild(heading(p.name, "Your accounts, and what Orbit reads from them."));
      var progress = h("div"), reader = h("button", { class: "primary", text: p.accounts.some(function (a) { return a.syncedAt; })
        ? "Bring in new games" : "Read my games", onclick: function () { start(p.id); } });
      host.appendChild(progress);
      host.appendChild(h("div", { class: "accounts" }, p.accounts.map(function (a) { return accountCard(p, a); })));
      if (p.accounts.length) {
        host.appendChild(h("div", { class: "row" }, [
          reader, h("a", { class: "btn", href: "#/import", text: "Paste PGN instead" })
        ]));
      }
      host.appendChild(linkForm(p));
      host.appendChild(prefs(p));
      host.appendChild(people(p, all));
      api.syncing(p.id).then(function (s) {
        if (!gone && s.job) { reader.disabled = true; follow(s.job, progress, load); }
      }).catch(function () {});

      function start(id) {
        reader.disabled = true;
        api.sync(id).then(function (job) { follow(job, progress, load); })
          .catch(function (err) { reader.disabled = false; toast(err.message, "error"); });
      }
      if (app.syncOnOpen) { app.syncOnOpen = false; if (p.accounts.length) start(p.id); }
    }

    function accountCard(p, a) {
      var ratings = ["blitz", "rapid", "classical", "puzzle"].filter(function (k) { return a.ratings[k]; });
      return h("div", { class: "panel account" + (a.counted ? "" : " off") }, [
        h("header", null, [SITES[a.source], h("span", { class: "hnote", text: a.syncedAt
          ? "last read " + new Date(a.syncedAt * 1000).toLocaleDateString() : "not read yet" })]),
        h("div", { class: "body" }, [
          h("div", { class: "account-name", text: a.display }),
          h("div", { class: "kv" }, ratings.reduce(function (out, k) {
            out.push(h("span", { text: k === "puzzle" ? "Puzzles" : k.charAt(0).toUpperCase() + k.slice(1) }));
            out.push(h("b", { class: "mono", text: String(a.ratings[k].rating) }));
            return out;
          }, [h("span", { text: "Games read" }), h("b", { class: "mono", text: a.games.toLocaleString() })])),
          a.flagged && !a.counted ? h("p", { class: "note", text: SITES[a.source]
            + " has marked this account for breaking its rules, so its games are left out of your numbers unless you count them." }) : null,
          h("div", { class: "row" }, [
            h("label", { class: "check" }, [
              h("input", { type: "checkbox", checked: a.counted, onchange: function (ev) {
                api.count(p.id, a, ev.target.checked).then(load).catch(function (e) { toast(e.message, "error"); });
              } }), document.createTextNode(" Count these games")]),
            h("button", { class: "ghost tiny", text: "Unlink", onclick: function () {
              if (!window.confirm("Unlink " + a.display + "? Its games stay in the library.")) return;
              api.unlink(p.id, a).then(load).catch(function (e) { toast(e.message, "error"); });
            } })
          ]),
          a.counted && a.games ? leftOut(p, a) : null
        ])
      ]);
    }

    /* A friend may have borrowed the account for a while. Those games are chosen
       by counting back from the newest, because that is how people remember it. */
    function leftOut(p, a) {
      var host = h("div", { class: "row left-out" }), n = a.leftOut.games;
      function save(latest) {
        api.leaveOut(p.id, a, latest).then(load).catch(function (e) { toast(e.message, "error"); });
      }
      if (n) {
        host.appendChild(h("p", { class: "note", text: plural(n, "game") + (n === 1 ? " is" : " are")
          + " left out, up to " + new Date(a.leftOut.to * 1000).toLocaleDateString()
          + ". Anything played after that counts." }));
        host.appendChild(h("button", { class: "ghost tiny", text: n === 1 ? "Count it too" : "Count them too",
          onclick: function () { save(0); } }));
        return host;
      }
      host.appendChild(h("button", { class: "ghost tiny", text: "Leave out the latest games\u2026", onclick: ask }));
      return host;

      function ask() {
        var many = h("input", { type: "number", min: "1", max: String(a.games), value: String(Math.min(20, a.games)),
          style: "width:90px", onkeydown: function (ev) { if (ev.key === "Enter") go(); } });
        clear(host);
        host.appendChild(h("label", { class: "field" }, [h("span", { text: "Latest games to leave out" }), many]));
        host.appendChild(h("button", { text: "Leave them out", onclick: go }));
        host.appendChild(h("button", { class: "ghost", text: "Never mind", onclick: load }));
        many.focus();
        function go() {
          var latest = Math.floor(Number(many.value));
          if (!(latest >= 1)) { many.focus(); return; }
          save(latest);
        }
      }
    }

    function linkForm(p) {
      var source = "lichess";
      var name = h("input", { type: "text", spellcheck: "false", autocomplete: "off", placeholder: "username",
        onkeydown: function (ev) { if (ev.key === "Enter") go(); } });
      var button = h("button", { text: "Link account", onclick: go });
      var seg = h("div", { class: "seg" }, ["lichess", "chesscom"].map(function (s) {
        return h("button", { type: "button", text: SITES[s], "aria-pressed": s === source ? "true" : "false",
          onclick: function (ev) {
            source = s;
            Array.prototype.forEach.call(seg.children, function (b) { b.setAttribute("aria-pressed", b === ev.target ? "true" : "false"); });
          } });
      }));
      return h("div", { class: "panel" }, [
        h("header", null, ["Link another account"]),
        h("div", { class: "body" }, [
          h("div", { class: "row" }, [seg, h("label", { class: "field grow" }, [h("span", { text: "Username" }), name]), button]),
          h("p", { class: "note", text: "Public games only. There is no password to give." })
        ])
      ]);
      function go() {
        if (!name.value.trim()) { name.focus(); return; }
        button.disabled = true;
        api.link(p.id, { source: source, username: name.value }).then(function () {
          app.syncOnOpen = true; load();
        }).catch(function (e) { button.disabled = false; toast(e.message, "error"); });
      }
    }

    function prefs(p) {
      var name = h("input", { type: "text", value: p.name, maxlength: "40", onchange: save });
      var minutes = p.minutes;
      var seg = h("div", { class: "seg" }, [30, 60, 90].map(function (m) {
        return h("button", { type: "button", text: m + " min", "aria-pressed": m === minutes ? "true" : "false",
          onclick: function () { minutes = m; save(); } });
      }));
      return h("div", { class: "panel" }, [
        h("header", null, ["Training"]),
        h("div", { class: "body" }, [h("div", { class: "row" }, [
          h("label", { class: "field" }, [h("span", { text: "Name" }), name]),
          h("div", { class: "field" }, [h("span", { text: "Usual session" }), seg])])])
      ]);
      function save() {
        api.change(p.id, { name: name.value, minutes: minutes }).then(function () {
          kit.refreshStatus(); load();
        }).catch(function (e) { toast(e.message, "error"); });
      }
    }

    function people(p, all) {
      return h("div", { class: "panel plain" }, [
        h("header", null, ["People using Orbit here"]),
        h("div", { class: "body" }, [
          h("div", { class: "chips" }, all.map(function (o) {
            return h("button", { class: "chip", type: "button", text: o.name, "aria-pressed": o.id === p.id ? "true" : "false",
              onclick: function () { kit.setPlayer(o.id); load(); } });
          }).concat([h("button", { class: "chip", type: "button", text: "+ Someone else", onclick: function () {
            clear(head); clear(host);
            head.appendChild(heading("Someone else", "Their games and training are kept apart from yours."));
            host.appendChild(onboarding());
            host.appendChild(h("div", { class: "row" }, [h("button", { class: "ghost", text: "Never mind", onclick: load })]));
          } })])),
          h("div", { class: "row", style: "margin-top:12px" }, [h("button", { class: "ghost tiny", text: "Remove " + p.name, onclick: function () {
            if (!window.confirm("Remove " + p.name + " and all their training results? Their games stay in the library. This cannot be undone.")) return;
            api.remove(p.id).then(function () { kit.setPlayer(null); return kit.refreshStatus(); }).then(load)
              .catch(function (e) { toast(e.message, "error"); });
          } })])
        ])
      ]);
    }
  }

  /* ---- first run -------------------------------------------------------- */

  /* Two boxes and a button. Everything else can wait until there is something
     to show for it. */
  function onboarding() {
    var chesscom = h("input", { type: "text", spellcheck: "false", autocomplete: "off", placeholder: "username" });
    var lichess = h("input", { type: "text", spellcheck: "false", autocomplete: "off", placeholder: "username" });
    var name = h("input", { type: "text", maxlength: "40", placeholder: "optional" });
    var problem = h("div"), progress = h("div");
    var button = h("button", { class: "primary", text: "Link and read my games", onclick: go });
    return h("div", { class: "coach" }, [
      h("div", { class: "panel" }, [
        h("header", null, ["Where do you play?"]),
        h("div", { class: "body" }, [
          h("div", { class: "onboard" }, [
            h("label", { class: "field" }, [h("span", { text: "Chess.com" }), chesscom]),
            h("label", { class: "field" }, [h("span", { text: "Lichess" }), lichess]),
            h("label", { class: "field" }, [h("span", { text: "Your name" }), name])
          ]),
          h("p", { class: "note", text: "Either one is enough. Orbit reads your public blitz and slower games. There is no password to give." }),
          problem,
          h("div", { class: "row" }, [button, h("a", { class: "btn", href: "#/moments", text: "Try it without an account" })])
        ])
      ]), progress
    ]);

    function go() {
      var wanted = [["chesscom", chesscom.value.trim()], ["lichess", lichess.value.trim()]].filter(function (w) { return w[1]; });
      clear(problem);
      if (!wanted.length) { problem.appendChild(h("p", { class: "field-error", text: "Enter at least one username." })); return; }
      button.disabled = true;
      // Look both up before creating anything, so a typo leaves nothing behind.
      Promise.all(wanted.map(function (w) {
        return request("/api/accounts/lookup?source=" + w[0] + "&username=" + encodeURIComponent(w[1]))
          .catch(function (e) { throw new Error(SITES[w[0]] + ": " + e.message); });
      })).then(function (found) {
        return api.create({ name: name.value.trim() || found[0].username }).then(function (p) {
          return found.reduce(function (chain, f) {
            return chain.then(function () { return api.link(p.id, { source: f.source, username: f.username }); });
          }, Promise.resolve()).then(function () { return p; });
        });
      }).then(function (p) {
        kit.setPlayer(p.id);
        return kit.refreshStatus().then(function () { return api.sync(p.id); });
      }).then(function (job) {
        follow(job, progress, function () { location.hash = "#/coach"; kit.route(); });
      }).catch(function (e) {
        button.disabled = false;
        problem.appendChild(h("p", { class: "field-error", text: e.message }));
      });
    }
  }

  function follow(job, where, done) {
    var bar = h("i"), line = h("p"), meta = h("p", { class: "note" });
    var stop = h("button", { class: "tiny", text: "Stop here", onclick: function () {
      stop.disabled = true; api.stop(job.id).catch(function () {});
    } });
    clear(where);
    where.appendChild(h("div", { class: "panel" }, [h("div", { class: "body" }, [
      line, h("div", { class: "bar" }, [bar]),
      h("div", { class: "row", style: "justify-content:space-between;align-items:center" }, [meta, stop])])]));
    (function tick() {
      if (!where.isConnected && where.parentNode === null) return;
      api.job(job.id).then(function (j) {
        if (j.state === "running") {
          bar.style.width = (j.total ? Math.round(100 * j.done / j.total) : 2) + "%";
          clear(line);
          line.appendChild(h("span", { class: "spinner" }));
          line.appendChild(document.createTextNode(" " + (j.message || "Working\u2026")));
          meta.textContent = j.eta != null ? "About " + kit.formatDuration(j.eta) + " left. Newest games first, so you can stop whenever you like."
            : "Newest games first. You can keep using Orbit meanwhile.";
          setTimeout(tick, 900);
          return;
        }
        clear(where);
        if (j.state === "failed") { toast(j.error || "Reading the games failed.", "error"); return; }
        var r = j.result || {};
        (r.problems || []).forEach(function (p) { toast(p, "error"); });
        toast(r.games ? "Read " + plural(r.games, "game") + " and found " + plural(r.moments, "position") + " to train on."
                      : "No new games.", "good");
        kit.refreshStatus().then(done);
      }).catch(function (e) { clear(where); toast(e.message, "error"); });
    })();
  }

  return { moments: viewMoments, coach: viewCoach, profile: viewProfile,
           sessionPanel: sessionPanel, coachData: api.coach, hasProfile: hasProfile, onboarding: onboarding };
};
