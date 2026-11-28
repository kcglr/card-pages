/* PullfolioScanCore: what "Scan a card" makes of the words the text reader
   (tesseract.js) found on a photo of a card. The Pokémon's name comes from
   the big words at the top of the card, the number (025/165, TG12/TG30,
   SWSH231, 124/BW-P) from the bottom, and the catalog cards that fit both are
   the ones offered to add. There's no DOM here: scan.js is the camera sheet,
   and tests/scan-core.test.js covers this file. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.PullfolioScanCore = factory();
})(typeof window !== "undefined" ? window : this, function () {
  "use strict";

  // Letters and digits only, lower case, accents off: "Mr. Mime" and
  // "MR MIME" are both "mrmime", "Flabébé" is "flabebe", "Nidoran♀" is "nidoran".
  function fold(s) {
    s = String(s == null ? "" : s);
    if (s.normalize) s = s.normalize("NFD").replace(/[̀-ͯ]/g, "");
    return s.toLowerCase().replace(/[^a-z0-9]/g, "");
  }

  // How many letters to change to turn a into b, or max + 1 once it is more.
  function distance(a, b, max) {
    if (Math.abs(a.length - b.length) > max) return max + 1;
    var prev = [], cur, i, j;
    for (j = 0; j <= b.length; j++) prev[j] = j;
    for (i = 1; i <= a.length; i++) {
      cur = [i];
      var low = i;
      for (j = 1; j <= b.length; j++) {
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a.charAt(i - 1) === b.charAt(j - 1) ? 0 : 1));
        if (cur[j] < low) low = cur[j];
      }
      if (low > max) return max + 1;
      prev = cur;
    }
    return prev[b.length];
  }

  // What can follow a Pokémon's name on its card, sometimes read as one word
  // with it ("Charizard-GX" is "charizardgx").
  var SUFFIX = /^(?:ex|gx|v|vmax|vstar|vunion|break|lvx|lv\d*|prime|legend|star|δ|delta|sp|g|gl|fb|c|e4|4|tera)$/;
  // Words that are never the name, though they sit beside it.
  var NOT_NAME = /^(?:basic|stage\d?|stagel|hp|from|evolves|evolve|trainer|energy|item|tool|supporter|stadium|pokemon|pokémon)$/;

  // The Pokémon's name as each catalog Pokémon is written, folded, kept with
  // the list it came from so it's done once.
  var keysFor = { list: null, keys: [] };
  function nameKeys(species) {
    if (keysFor.list !== species) {
      keysFor = { list: species, keys: (species || []).filter(function (item) { return item && item.key && item.name; }).map(function (item) {
        return { item: item, f: fold(item.name) };
      }).filter(function (k) { return k.f.length >= 3; }) };
    }
    return keysFor.keys;
  }

  // How well a word (or two or three read together) spells a name: 1 when
  // it's exactly the name or the name and a suffix, less for a letter or two
  // misread, 0 when it isn't the name. Short names (Mew, Muk, Abra) need to be
  // exact.
  function likeness(word, name) {
    if (word === name) return 1;
    if (word.length > name.length && word.indexOf(name) === 0 && SUFFIX.test(word.slice(name.length))) return 0.98;
    if (name.length < 5) return 0;
    // A speck read as a letter or two before it, or one after it and its
    // suffix ("fPikachuV___4" is "fpikachuv4").
    var at = word.indexOf(name);
    if (at >= 0 && at <= 2) {
      var rest = word.slice(at + name.length);
      if (rest.length <= 1 || SUFFIX.test(rest) || SUFFIX.test(rest.slice(0, -1))) return 0.95 - at * 0.03;
    }
    // One letter wrong; two in a long name, but then not the first as well
    // ("Lag Erna" isn't Magearna).
    var max = name.length >= 8 && word[0] === name[0] ? 2 : 1;
    var d = distance(word, name, max);
    if (d <= max) return 1 - d / (name.length + 1);
    // A misread name with its suffix stuck on ("Pikachv" + "ex").
    if (word.length > name.length) {
      for (var cut = word.length - 1; cut >= name.length - max && cut >= 4; cut--) {
        if (!SUFFIX.test(word.slice(cut))) continue;
        d = distance(word.slice(0, cut), name, max);
        if (d <= max) return 0.97 - d / (name.length + 1);
      }
    }
    return 0;
  }

  // The words of tesseract's answer, line by line, with where each one is.
  // Its answer is { blocks: [{ paragraphs: [{ lines: [{ words: [{ text,
  // confidence, bbox: { x0, y0, x1, y1 } }] }] }] }] }; a plain string is
  // taken as lines without places.
  function linesOf(data) {
    var out = [];
    if (typeof data === "string") {
      data.split(/\r?\n/).forEach(function (text, i) {
        var words = text.split(/\s+/).filter(Boolean).map(function (w) { return { text: w, conf: 90, x0: 0, y0: i * 10, x1: 0, y1: i * 10 + 10 }; });
        if (words.length) out.push({ text: text.trim(), words: words, y0: i * 10, y1: i * 10 + 10 });
      });
      return out;
    }
    (data && data.blocks || []).forEach(function (block) {
      (block.paragraphs || []).forEach(function (para) {
        (para.lines || []).forEach(function (line) {
          var words = (line.words || []).map(function (w) {
            var b = w.bbox || {};
            return { text: String(w.text || ""), conf: Number(w.confidence) || 0, x0: b.x0 || 0, y0: b.y0 || 0, x1: b.x1 || 0, y1: b.y1 || 0 };
          }).filter(function (w) { return w.text.trim(); });
          if (!words.length) return;
          var b = line.bbox || {};
          out.push({
            text: words.map(function (w) { return w.text; }).join(" "), words: words,
            y0: b.y0 != null ? b.y0 : Math.min.apply(null, words.map(function (w) { return w.y0; })),
            y1: b.y1 != null ? b.y1 : Math.max.apply(null, words.map(function (w) { return w.y1; }))
          });
        });
      });
    });
    return out;
  }

  // The Pokémon a card is of, from the words at its top: [{ item, score }],
  // best first, at most `limit` (3). The name is the biggest text there, so
  // taller words count for more; "Evolves from Pichu" names another Pokémon
  // in small type, so a name right after "from" counts for little.
  function readName(lines, species, limit) {
    var keys = nameKeys(species);
    var words = [];
    (lines || []).forEach(function (line) {
      line.words.forEach(function (w) {
        words.push({ f: fold(w.text), h: Math.max(1, w.y1 - w.y0), conf: w.conf, line: line });
      });
    });
    if (!words.length || !keys.length) return [];
    var tallest = Math.max.apply(null, words.map(function (w) { return w.h; }));
    var best = {};
    for (var i = 0; i < words.length; i++) {
      var before = i > 0 && words[i - 1].line === words[i].line ? words[i - 1].f : "";
      var afterFrom = !!before && (before === "from" || distance(before, "from", 1) <= 1);
      var text = "", h = 0;
      // One word, or two or three of the same line read together ("Mr." "Mime").
      for (var n = 0; n < 3 && i + n < words.length && words[i + n].line === words[i].line; n++) {
        var w = words[i + n];
        text += w.f;
        h = Math.max(h, w.h);
        if (n === 0 && (!w.f || NOT_NAME.test(w.f))) break;
        if (text.length < 3) continue;
        for (var k = 0; k < keys.length; k++) {
          var key = keys[k];
          if (text.length + 2 < key.f.length) continue;
          if (text.charAt(0) !== key.f.charAt(0) && text.indexOf(key.f.slice(0, 4)) < 0 && distance(text.slice(0, 3), key.f.slice(0, 3), 1) > 1) continue;
          var like = likeness(text, key.f);
          if (!like) continue;
          var score = like * (0.45 + 0.55 * h / tallest) * (afterFrom ? 0.3 : 1);
          if (!best[key.item.key] || best[key.item.key].score < score) best[key.item.key] = { item: key.item, score: score };
        }
      }
    }
    return Object.keys(best).map(function (k) { return best[k]; }).sort(function (a, b) {
      return b.score - a.score || (a.item.number || 0) - (b.item.number || 0);
    }).slice(0, limit || 3);
  }

  // Letters the reader puts for digits in a number.
  var FIX = { O: "0", o: "0", D: "0", Q: "0", I: "1", l: "1", i: "1", S: "5", s: "5", B: "8", Z: "2", z: "2" };
  function digits(run) {
    return run.replace(/[^0-9]/g, function (ch) { return FIX[ch] || ""; });
  }
  function realDigits(run) { return run.replace(/[^0-9]/g, "").length; }

  // 025/165 · 4/102 · TG12/TG30 · GG01/GG70 · SV13/SV94 · RC5/RC25 · H10/H32
  // and Japan's promos: 124/BW-P, 287/S-P, 051/ADV-P.
  var DIG = "[0-9OoDQIilSsBZz]";
  var PRE = "(?:TG|GG|SV|RC|SH|H)?";
  var SLASH = new RegExp("(?:^|[^A-Za-z0-9])(" + PRE + ")(" + DIG + "{1,3})([ab]?)\\s*[/\\\\|⁄]\\s*(?:(" + PRE + ")(" + DIG + "{1,3})|([A-Z]{1,4}-P))(?![0-9A-Za-z])", "g");
  // Black Star promos with no total: SWSH231, SM198, SVP 046 (or "SVP EN 046",
  // the "SVP EN" in a little box the reader may give as brackets).
  var PROMO = new RegExp("(?:^|[^A-Za-z0-9])(SVP|SWSH|HGSS|SM|XY|BW|DP|NP|MEP|SVE|MEE)[\\s|\\])}]*(?:[Ee][Nn][\\s|\\])}]*)?(" + DIG + "{2,3})(?![0-9A-Za-z])", "g");
  // 023/165 with its slash lost, or read as a 4, 1, 7 or l ("0234 165"):
  // three digits and three more, offered last, for the catalog to settle.
  var LOST = /(?:^|[^A-Za-z0-9/])(\d{3})(?:[417lI|]\s?|\s)(\d{3})(?![0-9A-Za-z/])/g;
  // The same with a shorter number, its slash read as a 1, 4, 7 or l and run
  // into it: "41102" may be 4/102. Every place a slash could be is offered,
  // when what's either side of it could be a number and a total.
  var RUN = /(?:^|[^A-Za-z0-9/])(\d[0-9lI|]{3,6})(?![0-9A-Za-z/])/g;
  function splits(run) {
    var out = [];
    for (var i = 1; i < run.length - 2; i++) {
      if (!/[417lI|]/.test(run[i])) continue;
      var head = run.slice(0, i), tail = run.slice(i + 1);
      if (head.length > 3 || tail.length > 3 || !/^\d+$/.test(head + tail) || tail[0] === "0") continue;
      var a = parseInt(head, 10), b = parseInt(tail, 10);
      if (a >= 1 && b >= 10 && a <= b + 300) out.push(head + "/" + tail);
    }
    return out;
  }

  // The numbers the lines at the bottom of the card could be, written the
  // way they're printed ("025/165"), the one that reads most like a number
  // first, then the lowest on the card. The page tries them against the
  // catalog: one that's really there wins over one that reads a bit better.
  function readNumbers(lines) {
    var found = [];
    (lines || []).forEach(function (line, at) {
      var text = typeof line === "string" ? line : line.text;
      var m;
      SLASH.lastIndex = 0;
      while ((m = SLASH.exec(text))) {
        var head = m[2], tail = m[5] || "";
        var h = digits(head), tt = tail ? digits(tail) : "";
        var raw = head + tail;
        if (!h || realDigits(raw) * 2 < raw.length || !realDigits(head)) continue;
        if (!m[6]) {
          var hn = parseInt(h, 10), tn = parseInt(tt, 10);
          if (!(tn >= 2) || hn < 1 || hn > tn + 300) continue;
          if (tt.length === 2 && tt[0] === "0") continue; // no card's total is printed "07"
          if (m[4] && m[1] !== m[4]) continue; // TG12/GG30 isn't a number
        }
        var score = realDigits(raw) / raw.length + (head.length === 3 && tail.length === 3 ? 0.3 : 0) + (m[1] ? 0.2 : 0) + (m[6] ? 0.2 : 0);
        found.push({ text: m[1] + h + (m[3] || "") + "/" + (m[6] || (m[4] || "") + tt), score: score, at: at });
      }
      PROMO.lastIndex = 0;
      while ((m = PROMO.exec(text))) {
        if (!realDigits(m[2]) || realDigits(m[2]) * 2 < m[2].length) continue;
        found.push({ text: m[1] + digits(m[2]), score: 0.9 + realDigits(m[2]) / m[2].length * 0.2, at: at });
      }
      LOST.lastIndex = 0;
      while ((m = LOST.exec(text))) {
        var a = parseInt(m[1], 10), b = parseInt(m[2], 10);
        if (b >= 2 && a >= 1 && a <= b + 300) found.push({ text: m[1] + "/" + m[2], score: 0.4, at: at });
      }
      RUN.lastIndex = 0;
      while ((m = RUN.exec(text))) {
        splits(m[1]).forEach(function (n) { found.push({ text: n, score: 0.3, at: at }); });
      }
    });
    found.sort(function (a, b) { return b.score - a.score || b.at - a.at; });
    var seen = {};
    return found.map(function (f) { return f.text; }).filter(function (text) {
      var k = normNumber(text);
      if (seen[k]) return false;
      seen[k] = true;
      return true;
    });
  }
  // The likeliest of them; "" when there's none.
  function readNumber(lines) { return readNumbers(lines)[0] || ""; }

  // A number as the catalog and a reading are compared: no spaces, upper
  // case, no leading zeros ("025/165" and "25/165" are both "25/165";
  // "SVP 046" is "SVP46").
  function normNumber(s) {
    return String(s == null ? "" : s).toUpperCase().replace(/[\s#]+/g, "").replace(/^([A-Z]+)EN(?=\d)/, "$1")
      .replace(/\d+/g, function (d) { return String(parseInt(d, 10)); });
  }
  function headOf(n) { return n.split("/")[0]; }
  function tailOf(n) { var i = n.indexOf("/"); return i < 0 ? "" : n.slice(i + 1); }
  function bare(head) { return head.replace(/^[A-Z]+/, ""); }

  // Which variant shows first among printings that are otherwise the same;
  // others follow by name ("1st Edition (Shadowless)", "2nd Print", ...).
  var VARIANT_ORDER = { "Normal": 0, "Standard": 0, "Holo": 0, "Non-Holo": 0, "Unlimited": 1, "1st Edition": 1, "Reverse Holo": 2 };

  // The catalog cards a number fits, best first, from one or more Pokémon's
  // files: groups is [{ key, cards }]. [{ card, key, rank }]: rank 0 is the
  // same number and total, 1 the same number when no total was given (or a
  // promo's number without its letters). When nothing is either, the reader
  // may have misread a digit, and these come, in this order: rank 2 is the
  // same total with one digit of the number off (023/165 for 025/165), 3 the
  // same number where the catalog has no total, 4 the same number with
  // another total. opts.lang ("ENG") puts that language first.
  function matchCards(groups, number, opts) {
    opts = opts || {};
    var q = normNumber(number);
    if (!q || !/\d/.test(q)) return [];
    var qh = headOf(q), qt = tailOf(q);
    var out = [];
    var seen = {};
    (groups || []).forEach(function (group) {
      (group && group.cards || []).forEach(function (card) {
        if (!card || !card.id || seen[card.id]) return;
        var c = normNumber(card.cardNumber);
        if (!c) return;
        var ch = headOf(c), ct = tailOf(c);
        var rank = -1;
        if (c === q) rank = 0;
        // A number with no total: the same number in any set, and a promo the
        // catalog files as "037" while the card prints "MEP 037".
        else if (!qt && (ch === qh || !ct && bare(ch) && bare(ch) === bare(qh))) rank = 1;
        else if (qt && ct === qt && ch.length === qh.length && distance(ch, qh, 1) === 1) rank = 2;
        // The catalog has only the number (many Chinese cards).
        else if (ch === qh && !ct) rank = 3;
        else if (ch === qh) rank = 4;
        if (rank < 0) return;
        seen[card.id] = true;
        out.push({ card: card, key: group.key, rank: rank });
      });
    });
    if (out.some(function (m) { return m.rank < 2; })) out = out.filter(function (m) { return m.rank < 2; });
    out.sort(function (a, b) {
      var la = opts.lang && a.card.lang === opts.lang ? 0 : 1, lb = opts.lang && b.card.lang === opts.lang ? 0 : 1;
      var va = VARIANT_ORDER[a.card.variant], vb = VARIANT_ORDER[b.card.variant];
      return a.rank - b.rank || la - lb ||
        String(b.card.released || "").localeCompare(String(a.card.released || "")) ||
        String(a.card.setName || "").localeCompare(String(b.card.setName || "")) ||
        (va == null ? 3 : va) - (vb == null ? 3 : vb) ||
        String(a.card.variant || "").localeCompare(String(b.card.variant || "")) || String(a.card.id).localeCompare(String(b.card.id));
    });
    return out.slice(0, opts.limit || 40);
  }

  // A number as printed in full: 025/165, TG12/TG30, SVP052. A short one
  // ("1/95", "3/8") is as likely a bit of a copyright line.
  var WHOLE = /^(?:\d{3}\/\d{3}|[A-Z]{1,2}\d{1,3}\/[A-Z]{1,2}\d{1,3}|[A-Z]{2,4}\d{2,3})$/;

  // Of the numbers read, the one the catalog has for the Pokémon read (a
  // misread 3 for a 5 is caught here). When none is there, the closest, but
  // only a whole number: a short one the catalog doesn't know would offer
  // the wrong cards, and an empty field asks for the number instead. With
  // no Pokémon to check against, the likeliest.
  function pickNumber(groups, numbers) {
    var best = numbers[0] || "", rank = 9;
    if (!groups || !groups.length) return best;
    numbers.forEach(function (n) {
      var hits = matchCards(groups, n, { limit: 1 });
      var r = hits.length ? hits[0].rank : 9;
      if (r < rank) { rank = r; best = n; }
    });
    if (rank <= 1 || WHOLE.test(best)) return best;
    return numbers.filter(function (n) { return WHOLE.test(n); })[0] || "";
  }

  // Pokémon whose names start like the typed text, for the name field.
  function suggest(species, typed, limit) {
    var f = fold(typed);
    if (!f) return [];
    var starts = [], inside = [];
    nameKeys(species).forEach(function (k) {
      var at = k.f.indexOf(f);
      if (at === 0) starts.push(k.item);
      else if (at > 0 && f.length >= 3) inside.push(k.item);
    });
    return starts.concat(inside).slice(0, limit || 6);
  }

  return {
    fold: fold,
    distance: distance,
    linesOf: linesOf,
    readName: readName,
    pickNumber: pickNumber,
    readNumber: readNumber,
    readNumbers: readNumbers,
    normNumber: normNumber,
    matchCards: matchCards,
    suggest: suggest
  };
});
