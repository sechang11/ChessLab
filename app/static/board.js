/* Orbit board.
 *
 * Renders a position and collects moves. It knows nothing about chess rules --
 * the server sends a map of legal destinations with every position, so this
 * component can never disagree with python-chess about what is playable.
 *
 * Pieces are inline SVG so nothing depends on font availability. Replace BODY
 * below to swap in a different piece set.
 */

(function (global) {
  "use strict";

  var FILES = "abcdefgh";
  /* Inline SVG pieces. Font-based glyphs lose to colour-emoji fallback on most
   * systems, which ignores `color` and renders both sides identically. These
   * take their fill from `currentColor` and their outline from --pc-stroke, so
   * a single CSS rule tints each side.
   */
  var BODY = {
    p: '<circle cx="22.5" cy="13" r="5.2"/>' +
       '<path d="M16.6 18.4h11.8c0 3.2-2.6 4.8-2.6 6.6 4.2 1.8 7 5 7.4 9.4H11.8c.4-4.4 3.2-7.6 7.4-9.4 0-1.8-2.6-3.4-2.6-6.6z"/>' +
       '<rect x="10" y="34.4" width="25" height="5.2" rx="2"/>',

    r: '<path d="M12 17.6V9.4h4.6v3h3.6v-3h4.6v3h3.6v-3H33v8.2z"/>' +
       '<rect x="12.8" y="17.4" width="19.4" height="3.6" rx="1.1"/>' +
       '<path d="M14.6 34.4 16.2 21h12.6l1.6 13.4z"/>' +
       '<rect x="9.6" y="34.4" width="25.8" height="5.2" rx="2"/>',

    b: '<circle cx="22.5" cy="7.2" r="2.4"/>' +
       '<path d="M22.5 9.2c4.8 3.2 7.8 7.6 7.8 11.2 0 2.6-3.4 4-7.8 4s-7.8-1.4-7.8-4c0-3.6 3-8 7.8-11.2z"/>' +
       '<path d="M22.5 13.4 26.6 18" fill="none"/>' +
       '<rect x="13.4" y="24" width="18.2" height="3.6" rx="1.2"/>' +
       '<path d="M15 34.4c1.6-2 3.2-4 3.2-6.9h8.6c0 2.9 1.6 4.9 3.2 6.9z"/>' +
       '<rect x="9.6" y="34.4" width="25.8" height="5.2" rx="2"/>',

    n: '<path d="M24.6 9.6c-1.5-2.8-3.2-3-3.6-.6-.3 1.7 0 2.8.5 3.7-4 1.5-7.5 4.6-9.5 8.8-1 2.2-1.3 3.6-2.5 4.9-1.8 2-2.6 4.2-1.2 5.5 1.5 1.4 3.4.4 4.6-1.2.9-1.2 1.9-2.2 2.8-2 1.1.3.9 1.8.2 3.1-.6 1.2-1.5 2.3-2.3 3.4h18.9c1-6.8.6-14.2-1.8-19.2-1.6-3.3-3.7-5.1-6.1-5.8z"/>' +
       '<circle cx="18.3" cy="20.4" r="1.3" fill="var(--pc-stroke)" stroke="none"/>' +
       '<rect x="9.6" y="34.4" width="25.8" height="5.2" rx="2"/>',

    q: '<path d="M11 22.2 9 12l5.5 5 4-7.5 4-3.2 4 3.2 4 7.5 5.5-5-2 10.2z"/>' +
       '<circle cx="9" cy="11.6" r="2.3"/><circle cx="18.5" cy="9.2" r="2.3"/>' +
       '<circle cx="22.5" cy="6.4" r="2.5"/><circle cx="26.5" cy="9.2" r="2.3"/>' +
       '<circle cx="36" cy="11.6" r="2.3"/>' +
       '<rect x="12.6" y="22" width="19.8" height="3.6" rx="1.2"/>' +
       '<path d="M14 34.4c0-4 1.5-6.3 1.5-8.8h14c0 2.5 1.5 4.8 1.5 8.8z"/>' +
       '<rect x="9" y="34.4" width="27" height="5.2" rx="2"/>',

    k: '<rect x="21.2" y="2.6" width="2.6" height="10" rx=".7"/>' +
       '<rect x="17.5" y="5.7" width="10" height="2.6" rx=".7"/>' +
       '<path d="M22.5 12.4c-5.6 0-9.6 3.5-9.6 6.6 0 1.9 1 3.3 2.1 4.1h15c1.1-.8 2.1-2.2 2.1-4.1 0-3.1-4-6.6-9.6-6.6z"/>' +
       '<rect x="12.9" y="22.6" width="19.2" height="3.6" rx="1.2"/>' +
       '<path d="M14 34.4c0-4 1.5-5.9 1.5-8.4h14c0 2.5 1.5 4.4 1.5 8.4z"/>' +
       '<rect x="9" y="34.4" width="27" height="5.2" rx="2"/>'
  };

  function glyph(type) {
    return '<svg class="pc" viewBox="0 0 45 45" aria-hidden="true">' +
      '<g fill="currentColor" stroke="var(--pc-stroke)" stroke-width="1.5"' +
      ' stroke-linejoin="round" stroke-linecap="round">' + BODY[type] + '</g></svg>';
  }

  var PIECE_WORD = { p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" };

  var PROMO = ["q", "r", "b", "n"];
  var DRAG_THRESHOLD = 4;

  function fileOf(sq) { return FILES.indexOf(sq[0]); }
  function rankOf(sq) { return parseInt(sq[1], 10) - 1; }
  function squareName(file, rank) { return FILES[file] + (rank + 1); }

  /* Expand the board part of a FEN into {square: {type, color}}. */
  function parseFen(fen) {
    var out = {};
    var rows = fen.split(" ")[0].split("/");
    for (var r = 0; r < 8; r++) {
      var rank = 7 - r;
      var file = 0;
      var row = rows[r];
      for (var i = 0; i < row.length; i++) {
        var ch = row[i];
        if (ch >= "1" && ch <= "8") { file += parseInt(ch, 10); continue; }
        out[squareName(file, rank)] = {
          type: ch.toLowerCase(),
          color: ch === ch.toUpperCase() ? "w" : "b"
        };
        file++;
      }
    }
    return out;
  }

  function Board(root, opts) {
    opts = opts || {};
    this.root = root;
    this.onMove = opts.onMove || function () {};
    this.onSelect = opts.onSelect || function () {};
    this.orientation = opts.orientation || "white";
    this.interactive = opts.interactive !== false;

    this.state = { fen: null, legal: {}, lastMove: null, check: null, turn: "white", promotesFrom: [] };
    this.pieces = {};        // square -> element
    this.selected = null;
    this.drag = null;
    this.arrows = [];
    this.cursor = null;

    this._build();
    this._bind();
    this._bindKeys();
  }

  Board.prototype._build = function () {
    var el = this.root;
    el.className = "board";
    el.innerHTML = "";

    this.squaresLayer = document.createElement("div");
    this.squaresLayer.className = "squares";
    el.appendChild(this.squaresLayer);

    this.markerLayer = document.createElement("div");
    this.markerLayer.className = "layer markers";
    el.appendChild(this.markerLayer);

    this.arrowLayer = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    this.arrowLayer.setAttribute("class", "layer arrows");
    this.arrowLayer.setAttribute("viewBox", "0 0 8 8");
    this.arrowLayer.setAttribute("preserveAspectRatio", "none");
    el.appendChild(this.arrowLayer);

    this.hintLayer = document.createElement("div");
    this.hintLayer.className = "layer hints";
    el.appendChild(this.hintLayer);

    this.pieceLayer = document.createElement("div");
    this.pieceLayer.className = "layer pieces";
    this.pieceLayer.style.pointerEvents = "auto";
    el.appendChild(this.pieceLayer);


    // Keyboard access. The board is an application widget: arrows move a
    // cursor, Enter picks up and puts down, Escape cancels. Without this the
    // board is unusable without a pointer, which is most of the app.
    el.tabIndex = 0;
    el.setAttribute("role", "application");
    el.setAttribute("aria-label", "Chess board. Arrow keys to move the cursor, Enter to select and move, Escape to cancel.");

    this.live = document.createElement("div");
    this.live.className = "sr-only";
    this.live.setAttribute("aria-live", "polite");
    this.live.setAttribute("aria-atomic", "true");
    el.appendChild(this.live);

    this.cursorLayer = document.createElement("div");
    this.cursorLayer.className = "layer cursor-layer";
    el.appendChild(this.cursorLayer);

    this._renderSquares();

    // Font size for the glyphs has to follow the rendered square size.
    var self = this;
    if (global.ResizeObserver) {
      this._ro = new ResizeObserver(function (entries) {
        var w = entries[0].contentRect.width;
        el.style.setProperty("--sq", (w / 8) + "px");
      });
      this._ro.observe(el);
    } else {
      el.style.setProperty("--sq", (el.clientWidth / 8) + "px");
    }
  };

  Board.prototype._renderSquares = function () {
    var frag = document.createDocumentFragment();
    for (var row = 0; row < 8; row++) {
      for (var col = 0; col < 8; col++) {
        var pos = this._toSquare(col, row);
        var file = fileOf(pos), rank = rankOf(pos);
        var sq = document.createElement("div");
        sq.className = "sq " + ((file + rank) % 2 === 0 ? "dark" : "light");
        sq.dataset.square = pos;
        if (row === 7) {
          var f = document.createElement("span");
          f.className = "coord file";
          f.textContent = pos[0];
          sq.appendChild(f);
        }
        if (col === 0) {
          var rk = document.createElement("span");
          rk.className = "coord rank";
          rk.textContent = pos[1];
          sq.appendChild(rk);
        }
        frag.appendChild(sq);
      }
    }
    this.squaresLayer.innerHTML = "";
    this.squaresLayer.appendChild(frag);
  };

  /* grid cell -> square name, honouring orientation */
  Board.prototype._toSquare = function (col, row) {
    if (this.orientation === "white") return squareName(col, 7 - row);
    return squareName(7 - col, row);
  };

  /* square name -> grid cell */
  Board.prototype._toCell = function (sq) {
    var file = fileOf(sq), rank = rankOf(sq);
    if (this.orientation === "white") return { col: file, row: 7 - rank };
    return { col: 7 - file, row: rank };
  };

  Board.prototype._place = function (el, sq) {
    var cell = this._toCell(sq);
    el.style.transform = "translate(" + (cell.col * 100) + "%," + (cell.row * 100) + "%)";
  };

  Board.prototype._makePiece = function (sq, piece) {
    var el = document.createElement("div");
    el.className = "piece " + piece.color;
    el.innerHTML = glyph(piece.type);
    el.dataset.square = sq;
    el.dataset.piece = piece.color + piece.type;
    this._place(el, sq);
    return el;
  };

  /* ---- public API ---------------------------------------------------- */

  Board.prototype.set = function (state) {
    var prev = this.state;
    this.state = {
      fen: state.fen,
      legal: state.legal || {},
      lastMove: state.lastMove || null,
      check: state.check || null,
      turn: state.turn || "white",
      promotesFrom: state.promotesFrom || []
    };
    if (state.orientation && state.orientation !== this.orientation) {
      this.orientation = state.orientation;
      this._renderSquares();
      this._repositionAll();
    }
    this.selected = null;
    this._syncPieces(prev.fen);
    this._renderMarkers();
    this._renderHints();
    if (this.cursor) this._renderCursor();
  };

  Board.prototype.setOrientation = function (side) {
    if (side === this.orientation) return;
    this.orientation = side;
    this._renderSquares();
    this._repositionAll();
    this._renderMarkers();
    this._renderHints();
    this.drawArrows(this.arrows);
  };

  Board.prototype.flip = function () {
    this.setOrientation(this.orientation === "white" ? "black" : "white");
  };

  Board.prototype.setInteractive = function (on) {
    this.interactive = !!on;
    this.root.classList.toggle("disabled", !on);
    if (!on) { this.selected = null; this._renderHints(); }
  };

  Board.prototype.drawArrows = function (arrows) {
    this.arrows = arrows || [];
    var svg = this.arrowLayer;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var self = this;
    this.arrows.forEach(function (a, i) {
      var from = self._toCell(a.from), to = self._toCell(a.to);
      var x1 = from.col + 0.5, y1 = from.row + 0.5;
      var x2 = to.col + 0.5, y2 = to.row + 0.5;
      var dx = x2 - x1, dy = y2 - y1;
      var len = Math.sqrt(dx * dx + dy * dy) || 1;
      // Stop short of the centre so the arrowhead sits inside the target square.
      var back = 0.34;
      var ex = x2 - (dx / len) * back, ey = y2 - (dy / len) * back;

      var head = document.createElementNS("http://www.w3.org/2000/svg", "marker");
      var id = "ah" + i + "-" + Math.random().toString(36).slice(2, 7);
      head.setAttribute("id", id);
      head.setAttribute("viewBox", "0 0 10 10");
      head.setAttribute("refX", "6"); head.setAttribute("refY", "5");
      head.setAttribute("markerWidth", "3.2"); head.setAttribute("markerHeight", "3.2");
      head.setAttribute("orient", "auto-start-reverse");
      var tip = document.createElementNS("http://www.w3.org/2000/svg", "path");
      tip.setAttribute("d", "M0,1 L8,5 L0,9 z");
      tip.setAttribute("fill", a.color || "var(--accent)");
      head.appendChild(tip);
      svg.appendChild(head);

      var line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("x1", x1); line.setAttribute("y1", y1);
      line.setAttribute("x2", ex); line.setAttribute("y2", ey);
      line.setAttribute("stroke", a.color || "var(--accent)");
      line.setAttribute("stroke-width", a.width || 0.14);
      line.setAttribute("stroke-linecap", "round");
      line.setAttribute("opacity", a.opacity == null ? 0.8 : a.opacity);
      line.setAttribute("marker-end", "url(#" + id + ")");
      svg.appendChild(line);
    });
  };

  /* ---- rendering ------------------------------------------------------ */

  Board.prototype._repositionAll = function () {
    for (var sq in this.pieces) this._place(this.pieces[sq], sq);
  };

  Board.prototype._syncPieces = function (prevFen) {
    var next = parseFen(this.state.fen);
    var old = this.pieces;
    var kept = {};
    var last = this.state.lastMove;

    // Carry the moved piece's element across so it animates instead of blinking.
    if (last && old[last[0]] && next[last[1]]) {
      var moved = old[last[0]];
      delete old[last[0]];
      // A promotion changes the glyph on the same element.
      moved.innerHTML = glyph(next[last[1]].type);
      moved.className = "piece " + next[last[1]].color;
      moved.dataset.square = last[1];
      moved.dataset.piece = next[last[1]].color + next[last[1]].type;
      if (old[last[1]] && old[last[1]] !== moved) {
        old[last[1]].remove();
        delete old[last[1]];
      }
      this._place(moved, last[1]);
      kept[last[1]] = moved;
    }

    for (var sq in next) {
      if (kept[sq]) continue;
      var want = next[sq];
      var have = old[sq];
      if (have && have.dataset.piece === want.color + want.type) {
        kept[sq] = have;
        delete old[sq];
      }
    }
    // Anything left over is gone from the board.
    for (var stale in old) old[stale].remove();

    for (var need in next) {
      if (kept[need]) continue;
      var el = this._makePiece(need, next[need]);
      this.pieceLayer.appendChild(el);
      kept[need] = el;
    }
    this.pieces = kept;
  };

  Board.prototype._marker = function (sq, cls) {
    var cell = this._toCell(sq);
    var el = document.createElement("div");
    el.className = "marker " + cls;
    el.style.transform = "translate(" + (cell.col * 100) + "%," + (cell.row * 100) + "%)";
    return el;
  };

  Board.prototype._renderMarkers = function () {
    var layer = this.markerLayer;
    layer.innerHTML = "";
    var last = this.state.lastMove;
    if (last) {
      layer.appendChild(this._marker(last[0], "lastmove"));
      layer.appendChild(this._marker(last[1], "lastmove"));
    }
    if (this.selected) layer.appendChild(this._marker(this.selected, "selected"));
    if (this.state.check) layer.appendChild(this._marker(this.state.check, "check"));
  };

  Board.prototype._renderHints = function () {
    var layer = this.hintLayer;
    layer.innerHTML = "";
    if (!this.selected || !this.interactive) return;
    var targets = this.state.legal[this.selected] || [];
    var occupied = parseFen(this.state.fen);
    for (var i = 0; i < targets.length; i++) {
      var sq = targets[i];
      var cell = this._toCell(sq);
      var hint = document.createElement("div");
      hint.className = "hint" + (occupied[sq] ? " capture" : "");
      hint.style.transform = "translate(" + (cell.col * 100) + "%," + (cell.row * 100) + "%)";
      layer.appendChild(hint);
    }
  };

  /* ---- interaction ----------------------------------------------------- */

  Board.prototype._squareAt = function (clientX, clientY) {
    var rect = this.root.getBoundingClientRect();
    var col = Math.floor(((clientX - rect.left) / rect.width) * 8);
    var row = Math.floor(((clientY - rect.top) / rect.height) * 8);
    if (col < 0 || col > 7 || row < 0 || row > 7) return null;
    return this._toSquare(col, row);
  };

  Board.prototype._canMoveFrom = function (sq) {
    var moves = this.state.legal[sq];
    return !!(moves && moves.length);
  };

  Board.prototype._bind = function () {
    var self = this;

    this.root.addEventListener("pointerdown", function (ev) {
      if (ev.button === 2) return;                 // right-click is for arrows
      if (!self.interactive) return;
      var sq = self._squareAt(ev.clientX, ev.clientY);
      if (!sq) return;

      // Completing a move onto a highlighted target.
      if (self.selected && self.selected !== sq) {
        var targets = self.state.legal[self.selected] || [];
        if (targets.indexOf(sq) !== -1) {
          ev.preventDefault();
          self._commit(self.selected, sq);
          return;
        }
      }

      if (!self._canMoveFrom(sq)) {
        self.selected = null;
        self._renderMarkers();
        self._renderHints();
        return;
      }

      ev.preventDefault();
      self.root.setPointerCapture(ev.pointerId);
      self.selected = sq;
      self._renderMarkers();
      self._renderHints();
      self.onSelect(sq);

      var el = self.pieces[sq];
      if (el) {
        var rect = self.root.getBoundingClientRect();
        self.drag = {
          from: sq, el: el, moved: false, pointerId: ev.pointerId,
          startX: ev.clientX, startY: ev.clientY, rect: rect
        };
      }
    });

    this.root.addEventListener("pointermove", function (ev) {
      var d = self.drag;
      if (!d || ev.pointerId !== d.pointerId) return;
      var dx = ev.clientX - d.startX, dy = ev.clientY - d.startY;
      if (!d.moved && Math.abs(dx) + Math.abs(dy) < DRAG_THRESHOLD) return;
      if (!d.moved) { d.moved = true; d.el.classList.add("dragging"); }
      var cell = self._toCell(d.from);
      d.el.style.transform =
        "translate(calc(" + (cell.col * 100) + "% + " + dx + "px)," +
        "calc(" + (cell.row * 100) + "% + " + dy + "px))";
    });

    function endDrag(ev) {
      var d = self.drag;
      if (!d || ev.pointerId !== d.pointerId) return;
      self.drag = null;
      d.el.classList.remove("dragging");

      if (!d.moved) { self._place(d.el, d.from); return; }   // treated as a click

      var target = self._squareAt(ev.clientX, ev.clientY);
      var targets = self.state.legal[d.from] || [];
      if (target && target !== d.from && targets.indexOf(target) !== -1) {
        self._commit(d.from, target);
      } else {
        self._place(d.el, d.from);
        self.selected = null;
        self._renderMarkers();
        self._renderHints();
      }
    }

    this.root.addEventListener("pointerup", endDrag);
    this.root.addEventListener("pointercancel", endDrag);

    // Right-drag draws an arrow, the way analysis boards usually work.
    var arrowFrom = null;
    this.root.addEventListener("contextmenu", function (ev) { ev.preventDefault(); });
    this.root.addEventListener("mousedown", function (ev) {
      if (ev.button !== 2) return;
      arrowFrom = self._squareAt(ev.clientX, ev.clientY);
    });
    this.root.addEventListener("mouseup", function (ev) {
      if (ev.button !== 2 || !arrowFrom) return;
      var to = self._squareAt(ev.clientX, ev.clientY);
      if (to && to !== arrowFrom) {
        self.arrows = self.arrows.concat([{ from: arrowFrom, to: to, color: "var(--warn)" }]);
        self.drawArrows(self.arrows);
      } else {
        self.drawArrows([]);
      }
      arrowFrom = null;
    });
  };

  Board.prototype._commit = function (from, to) {
    var self = this;
    var promotes =
      this.state.promotesFrom.indexOf(from) !== -1 &&
      (to[1] === "8" || to[1] === "1");

    this.selected = null;
    if (!promotes) {
      this._renderHints();
      this.onMove(from, to, null);
      return;
    }
    this._renderHints();
    this._askPromotion(to[1] === "8" ? "w" : "b", function (piece) {
      self.onMove(from, to, piece);
    });
  };

  Board.prototype._askPromotion = function (color, done) {
    var self = this;
    var overlay = document.createElement("div");
    overlay.className = "promo";
    var choices = document.createElement("div");
    choices.className = "choices";

    PROMO.forEach(function (type) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = color;
      btn.innerHTML = glyph(type);
      btn.title = { q: "Queen", r: "Rook", b: "Bishop", n: "Knight" }[type];
      btn.addEventListener("click", function () {
        overlay.remove();
        done(type);
      });
      choices.appendChild(btn);
    });

    overlay.appendChild(choices);
    overlay.addEventListener("pointerdown", function (ev) {
      if (ev.target === overlay) { overlay.remove(); self._renderMarkers(); }
    });
    this.root.appendChild(overlay);
    choices.querySelector("button").focus();
  };


  /* ---- keyboard ------------------------------------------------------- */

  Board.prototype.announce = function (text) {
    if (this.live) this.live.textContent = text;
  };

  Board.prototype._describe = function (sq) {
    var piece = parseFen(this.state.fen || "8/8/8/8/8/8/8/8")[sq];
    if (!piece) return sq + " empty";
    return sq + " " + (piece.color === "w" ? "white" : "black") + " " + PIECE_WORD[piece.type];
  };

  Board.prototype._defaultCursor = function () {
    if (this.selected) return this.selected;
    if (this.state.lastMove) return this.state.lastMove[1];
    var from = Object.keys(this.state.legal || {});
    if (from.length) return from[0];
    return this.orientation === "white" ? "e1" : "e8";
  };

  /* Asked at render time rather than tracked from focus events: those do not
     fire at all while the window itself is unfocused, which would leave the
     cursor invisible in exactly the cases where it is being driven by script
     or restored after a re-render. */
  Board.prototype._focused = function () {
    return document.activeElement === this.root;
  };

  Board.prototype._renderCursor = function () {
    var layer = this.cursorLayer;
    if (!layer) return;
    layer.innerHTML = "";
    if (!this.cursor || !this._focused()) return;
    var cell = this._toCell(this.cursor);
    var el = document.createElement("div");
    el.className = "sqcursor";
    el.style.transform = "translate(" + (cell.col * 100) + "%," + (cell.row * 100) + "%)";
    layer.appendChild(el);
  };

  Board.prototype._moveCursor = function (df, dr) {
    var sq = this.cursor || this._defaultCursor();
    var file = fileOf(sq), rank = rankOf(sq);
    // Arrows follow what the player sees, so they invert with the board.
    var flip = this.orientation === "white" ? 1 : -1;
    file = Math.max(0, Math.min(7, file + df * flip));
    rank = Math.max(0, Math.min(7, rank + dr * flip));
    this.cursor = squareName(file, rank);
    this._renderCursor();

    var note = this._describe(this.cursor);
    if (this.selected) {
      var targets = this.state.legal[this.selected] || [];
      note += targets.indexOf(this.cursor) !== -1 ? ", legal move" : ", not a legal move";
    }
    this.announce(note);
  };

  Board.prototype._activateCursor = function () {
    if (!this.interactive) {
      this.announce("This board is read only.");
      return;
    }
    var sq = this.cursor || this._defaultCursor();
    this.cursor = sq;

    if (this.selected === sq) {
      this.selected = null;
      this._renderMarkers();
      this._renderHints();
      this.announce("Cancelled.");
      return;
    }

    if (this.selected) {
      var targets = this.state.legal[this.selected] || [];
      if (targets.indexOf(sq) !== -1) {
        var from = this.selected;
        this.announce(from + " to " + sq + ".");
        this._commit(from, sq);
        return;
      }
    }

    if (this._canMoveFrom(sq)) {
      this.selected = sq;
      this._renderMarkers();
      this._renderHints();
      this._renderCursor();
      var moves = this.state.legal[sq] || [];
      this.announce("Selected " + this._describe(sq) + ", " + moves.length +
                    (moves.length === 1 ? " move: " : " moves: ") + moves.join(", "));
      this.onSelect(sq);
    } else {
      this.announce("No legal move from " + sq + ".");
    }
  };

  Board.prototype._bindKeys = function () {
    var self = this;
    var el = this.root;

    el.addEventListener("focus", function () {
      if (!self.cursor) self.cursor = self._defaultCursor();
      self._renderCursor();
    });
    el.addEventListener("blur", function () { self._renderCursor(); });

    el.addEventListener("keydown", function (ev) {
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      if (!self.cursor) self.cursor = self._defaultCursor();
      switch (ev.key) {
        case "ArrowLeft":  self._moveCursor(-1, 0); break;
        case "ArrowRight": self._moveCursor(1, 0); break;
        case "ArrowUp":    self._moveCursor(0, 1); break;
        case "ArrowDown":  self._moveCursor(0, -1); break;
        case "Enter":
        case " ":          self._activateCursor(); break;
        case "Escape":
          if (self.selected) {
            self.selected = null;
            self._renderMarkers();
            self._renderHints();
            self.announce("Cancelled.");
          }
          break;
        default: return;
      }
      // Only swallow keys the board actually handled, so a view's own
      // shortcuts still work when the board is not focused on them.
      ev.preventDefault();
      ev.stopPropagation();
    });
  };

  global.Board = Board;
  // Shared so other views (captured material, pickers) draw the same set.
  global.pieceBody = function (type) { return BODY[type] || ''; };
})(window);
