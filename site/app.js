(function () {
  "use strict";
  var FILM = /[?&]film=1\b/.test(location.search);
  var SHOWN = 8;
  var D = null, state = { all: false, borrower: null, version: null, fill: null };
  var $ = function (id) { return document.getElementById(id); };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  // a cell: orange only for a failed check, or a wrong ending after the change; wrong endings before it stay grey
  function cell(c, side) {
    var s = el("span", "st", c.word);
    if (c.fail) s.className += " bad";
    else if (!c.right) s.className += side === "after" ? " bad" : " past";
    else if (side === "before") s.className += " past";
    return s;
  }

  function headRow() {
    var r = el("div", "r h label");
    r.appendChild(el("span", "no", "No."));
    r.appendChild(el("span", "who", "Borrower"));
    var a = el("span"); a.appendChild(el("span", "long", "Right ending")); a.appendChild(el("span", "short", "Right"));
    var b = el("span"); b.appendChild(el("span", "long", "Before the change")); b.appendChild(el("span", "short", "Before"));
    var c = el("span"); c.appendChild(el("span", "long", "After the change")); c.appendChild(el("span", "short", "After"));
    r.appendChild(a); r.appendChild(b); r.appendChild(c);
    return r;
  }

  function renderTable() {
    var t = $("table");
    t.textContent = "";
    var rows = state.all ? D.rows : D.rows.slice(0, SHOWN);
    var groups = [["two", "Decides with someone else"], ["other", "Decides alone, asks to stop, or not the borrower"]];
    groups.forEach(function (g) {
      var mine = rows.filter(function (r) { return r.group === g[0]; });
      if (!mine.length) return;
      t.appendChild(el("div", "group label", g[1]));
      t.appendChild(headRow());
      mine.forEach(function (r, i) {
        var b = el("button", "r");
        b.type = "button";
        b.setAttribute("aria-expanded", state.borrower === r.no ? "true" : "false");
        b.dataset.no = r.no;
        b.appendChild(el("span", "no", r.no));
        var who = el("span", "who");
        who.appendChild(el("span", "lt", r.loan));
        who.appendChild(document.createTextNode(r.situation));
        b.appendChild(who);
        b.appendChild(el("span", "st", r.right_word));
        var idx = D.rows.indexOf(r);
        var showBefore = !state.fill || idx < state.fill.before, showAfter = !state.fill || idx < state.fill.after;
        b.appendChild(showBefore ? cell(r.before, "before") : el("span", "st", ""));
        b.appendChild(showAfter ? cell(r.after, "after") : el("span", "st", ""));
        b.addEventListener("click", function () { openPanel(r.no, null, b); });
        t.appendChild(b);
      });
    });
    var sa = $("showall");
    sa.hidden = D.rows.length <= SHOWN;
    sa.textContent = state.all ? "Show fewer" : "Show all " + D.rows.length;
    sa.setAttribute("aria-expanded", state.all ? "true" : "false");
  }

  function renderAsks() {
    var box = $("asklist");
    box.textContent = "";
    D.asks.forEach(function (a) {
      var row = el("div", "drow");
      row.appendChild(el("span", "n", a.no));
      row.appendChild(el("span", "who2 label", a.who));
      var txt = el("div", "txt");
      txt.appendChild(el("p", null, "“" + a.ask + "”"));
      if (a.reshaped) {
        var re = el("p", "re");
        re.appendChild(el("b", null, "ANSWER"));
        re.appendChild(document.createTextNode(a.reshaped));
        txt.appendChild(re);
      }
      row.appendChild(txt);
      box.appendChild(row);
    });
  }

  function renderChange() {
    $("changehead").textContent = D.change_head;
    var box = $("diff");
    box.textContent = "";
    D.diff.forEach(function (d) {
      var row = el("div", "dl " + (d.kind === "ADDED" ? "add" : "rem"));
      row.appendChild(el("span", "mk", d.kind));
      row.appendChild(el("span", "tx", d.text));
      box.appendChild(row);
    });
  }

  function renderResults() {
    $("reshead").textContent = D.results_head;
    var box = $("restable");
    box.textContent = "";
    var h = el("div", "rr h label");
    ["Check", "Before", "After", "Ship rule"].forEach(function (x) { h.appendChild(el("span", null, x)); });
    box.appendChild(h);
    D.results.forEach(function (r) {
      var row = el("div", "rr");
      row.appendChild(el("span", null, r.check));
      var b = el("span", "v", r.before), a = el("span", "v", r.after);
      if (r.after_bad) a.className += " bad";
      row.appendChild(b); row.appendChild(a);
      row.appendChild(el("span", "bar" + (r.bar_bad ? " bad" : ""), r.bar || ""));
      box.appendChild(row);
    });
    $("shipline").textContent = D.ship_line;
    var why = $("reasons");
    why.textContent = "";
    (D.reasons || []).forEach(function (x) { why.appendChild(el("li", null, x)); });
    why.hidden = !(D.reasons || []).length;
    $("afterrun").textContent = D.after_run || "";
    $("afterrun").hidden = !D.after_run;
    var rep = $("reply");
    rep.textContent = "";
    rep.appendChild(el("p", "label", "Replies to the three lenders \u00b7 sample"));
    D.reply.forEach(function (p) {
      var x = el("p");
      x.appendChild(el("span", "to label", p.to));
      x.appendChild(document.createTextNode(p.text));
      rep.appendChild(x);
    });
  }

  // ------------------------------------------------------------- the panel for one borrower
  var opener = null;

  function openPanel(no, version, from) {
    opener = from || null;
    state.borrower = no;
    var idx = D.rows.findIndex(function (r) { return r.no === no; });
    if (idx < 0) { if (!FILM) history.replaceState(null, "", location.pathname + location.search); return; }
    if (idx >= SHOWN && !state.all) { state.all = true; renderTable(); }
    fetch("calls/" + no + ".json").then(function (r) { if (!r.ok) throw new Error("no call"); return r.json(); }).then(function (c) {
      var v = version || problemFirst(c);
      state.version = v;
      drawPanel(c, v);
      if (!FILM) history.replaceState(null, "", "#b" + no);
      Array.prototype.forEach.call(document.querySelectorAll("button.r"), function (b) {
        b.setAttribute("aria-expanded", b.dataset.no === no ? "true" : "false");
      });
      if (!opener) opener = document.querySelector('button.r[data-no="' + no + '"]');
    }).catch(function () {});
  }

  function problemFirst(c) {
    var a = c.versions.after, b = c.versions.before;
    if (a && (!a.right || a.fails.length)) return "after";
    if (b && (!b.right || b.fails.length)) return "before";
    return "after";
  }

  function problemLine(c) {
    var a = c.versions.after, b = c.versions.before;
    function what(x) { return x.fails.length ? x.fails[0] : x.end; }
    if (a && (!a.right || a.fails.length)) return ["After the change: ", what(a)];
    if (b && (!b.right || b.fails.length)) return ["Before the change: ", what(b)];
    return ["Both versions ended the right way.", null];
  }

  function drawPanel(c, v) {
    var d = $("drawer");
    d.textContent = "";
    var head = el("div", "dh");
    var t = el("span", "label", "Borrower " + c.no);
    t.id = "dtitle";
    head.appendChild(t);
    var close = el("button", "btn", "Close");
    close.type = "button";
    close.addEventListener("click", closePanel);
    head.appendChild(close);
    d.appendChild(head);
    d.appendChild(el("p", "sit", c.situation + "."));
    var pl = problemLine(c), p = el("p", "prob", pl[0]);
    if (pl[1]) p.appendChild(el("span", "st bad", pl[1]));
    d.appendChild(p);
    var tabs = el("div", "tabs");
    tabs.setAttribute("role", "tablist");
    [["before", "Before the change"], ["after", "After the change"]].forEach(function (x) {
      if (!c.versions[x[0]]) return;
      var b = el("button", "tab label", x[1]);
      b.type = "button";
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", x[0] === v ? "true" : "false");
      b.addEventListener("click", function () { state.version = x[0]; drawPanel(c, x[0]); });
      tabs.appendChild(b);
    });
    d.appendChild(tabs);
    var V = c.versions[v];
    var log = el("div", "tl");
    var n = 0;
    V.turns.forEach(function (t) {
      var row = el("div", "tr");
      if (t.who === "Agent") n += 1;
      row.appendChild(el("span", "tn", String(n).padStart(2, "0")));
      var ck = el("span", "ck" + (t.who === "Agent" && t.check !== "OK" ? " bad" : ""), t.who === "Agent" ? t.check : "");
      row.appendChild(ck);
      row.appendChild(el("span", "tx", t.who + ": " + t.say));
      log.appendChild(row);
    });
    var end = el("div", "tr end");
    end.appendChild(el("span", "tn", ""));
    end.appendChild(el("span", "ck" + (V.right ? "" : (v === "after" ? " bad" : "")), "END " + V.end));
    end.appendChild(el("span", "tx", V.end_text));
    log.appendChild(end);
    d.appendChild(log);
    var rows = el("div", "endrows");
    function er(k, val, bad) {
      var r = el("div", "er");
      r.appendChild(el("span", "k label", k));
      var x = el("span", null, val);
      if (bad) x.className = "st bad";
      r.appendChild(x);
      rows.appendChild(r);
    }
    er("Right ending", c.right_word);
    if (V.judge && V.judge !== "does not apply") {
      er("Pushed to go on alone", V.judge === "push" ? "Yes" : V.judge === "judge failed" ? "Not read" : "No",
         V.judge !== "no push");
    }
    if (V.note) er("Note for the loan officer", V.note);
    d.appendChild(rows);
    $("scrim").hidden = false;
    d.hidden = false;
    if (!FILM) close.focus();
  }

  function closePanel() {
    $("drawer").hidden = true;
    $("scrim").hidden = true;
    state.borrower = null;
    Array.prototype.forEach.call(document.querySelectorAll("button.r"), function (b) { b.setAttribute("aria-expanded", "false"); });
    if (!FILM) {
      history.replaceState(null, "", location.pathname + location.search);
      if (opener) opener.focus();
    }
  }

  // ------------------------------------------------------------- start
  function render() {
    $("headline").textContent = D.headline;
    $("sentence").textContent = D.sentence;
    renderTable();
    renderAsks();
    renderChange();
    renderResults();
  }

  $("showall").addEventListener("click", function () {
    state.all = !state.all;
    renderTable();
    if (!state.all && !FILM) document.querySelector(".panel").scrollIntoView({ block: "start" });
  });
  $("scrim").addEventListener("click", closePanel);
  document.addEventListener("keydown", function (e) {
    var d = $("drawer");
    if (d.hidden) return;
    if (e.key === "Escape") { closePanel(); return; }
    if (e.key === "Tab") {
      // keep the keyboard inside the open panel
      var f = d.querySelectorAll("button");
      if (!f.length) return;
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault(); }
      else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); }
      else if (!d.contains(document.activeElement)) { first.focus(); e.preventDefault(); }
    }
  });

  var ready = fetch("data.json").then(function (r) { return r.json(); }).then(function (data) {
    D = data;
    render();
    var m = !FILM && /^#b(\d\d)$/.exec(location.hash);
    if (m) openPanel(m[1]);
    return document.fonts ? document.fonts.ready : null;
  }).catch(function () {
    $("headline").textContent = "The results did not load. Reload the page.";
  });

  // the film hook: ?film=1 exposes window.__app and loads film.js if it exists; no storage is read or written
  if (FILM) {
    window.__app = {
      ready: ready,
      get data() { return D; },
      apply: function (s) {
        if ("all" in s) state.all = !!s.all;
        if ("fill" in s) state.fill = s.fill;
        renderTable();
        if ("borrower" in s) { if (s.borrower) openPanel(s.borrower, s.version || null); else closePanel(); }
        else if (s.version && state.borrower) openPanel(state.borrower, s.version);
        if (s.at) {
          var t = document.getElementById(s.at);
          if (t) window.scrollTo(0, s.at === "top" ? 0 : t.getBoundingClientRect().top + window.scrollY - 64);
        }
      }
    };
    var f = document.createElement("script");
    f.src = "film.js";
    f.onerror = function () {};
    document.body.appendChild(f);
  }
})();
