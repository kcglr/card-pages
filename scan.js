/* PullfolioScan: "Scan a card". A sheet with the camera and a card-shaped
   frame. A shot of the card (or a photo of it) is read on this device by
   tesseract.js (vendor/tesseract, fetched the first time a card is read,
   never with the page) for the Pokémon's name at the top and the number at
   the bottom; scan-core.js makes sense of the words, and the catalog's
   printings that fit are offered to add. The picture never leaves the device.

   app.js hands over the catalog and the binder with attach(); any button
   with data-open-scan opens the sheet. */
(function (root) {
  "use strict";

  var Core = root.PullfolioScanCore;
  var READER = "vendor/tesseract/";
  var READER_V = "7.0.0"; // the reader's saved language file is kept under this (vendor/tesseract/NOTICE.txt)
  var CARD = 63 / 88; // a card's width over its height

  function t(key, vars) { return root.CardI18n ? root.CardI18n.t(key, vars) : key; }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function said(tag, key, attrs) {
    return "<" + tag + (attrs ? " " + attrs : "") + ' data-i18n="' + key + '">' + esc(t(key)) + "</" + tag + ">";
  }

  var hooks = null;
  var el = null;
  var parts = {};
  // step: "camera" | "nocam" | "reading" | "found". token ends a reading or
  // a camera start that's no longer wanted; look does the same for a lookup.
  var state = {
    step: "", stream: null, opener: null, token: 0, look: 0, mode: "",
    names: [], readAs: "", latin: false, found: [], files: {},
    hint: null, msg: null, status: null
  };
  var reader = null; // a Promise of the tesseract worker, while the sheet is open
  var reading = Promise.resolve(); // the step the reader is on, settled or not

  var CAMERA_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M3.5 8h3.4l1.7-2.5h6.8L17.1 8h3.4v11h-17z"/><circle cx="12" cy="13.2" r="3.4"/></svg>';

  function build() {
    el = document.createElement("div");
    el.className = "scan";
    el.id = "scan";
    el.hidden = true;
    el.innerHTML =
      '<div class="scan-backdrop" data-scan="close"></div>' +
      '<div class="scan-panel" role="dialog" aria-modal="true" aria-labelledby="scan-title" tabindex="-1">' +
        '<div class="scan-head">' + said("h2", "scan.title", 'class="scan-title" id="scan-title"') +
          '<button type="button" class="scan-x" data-scan="close" aria-label="' + esc(t("scan.close")) + '" data-i18n-attr="aria-label:scan.close">&times;</button></div>' +
        '<div class="scan-body">' +
          '<div class="scan-stage">' +
            '<video class="scan-video" playsinline muted autoplay></video>' +
            '<canvas class="scan-still"></canvas>' +
            '<div class="scan-frame" aria-hidden="true"><i></i><i></i><i></i><i></i></div>' +
            '<b class="scan-sweep" aria-hidden="true"></b>' +
            '<p class="scan-hint"></p>' +
          "</div>" +
          '<div class="scan-progress" hidden><div class="scan-progress-bar"></div></div>' +
          '<p class="scan-status" role="status" aria-live="polite"></p>' +
          '<div class="scan-actions">' +
            '<button type="button" class="scan-shoot" data-scan="shoot">' + CAMERA_ICON + said("span", "scan.shoot") + "</button>" +
            '<label class="scan-photo"><input type="file" accept="image/*" class="scan-file"><span></span></label>' +
          "</div>" +
          '<form class="scan-found" autocomplete="off" hidden>' +
            '<div class="scan-fields">' +
              '<label class="scan-field">' + said("span", "scan.name", 'class="scan-field-label"') +
                '<input name="name" list="scan-names" autocomplete="off" spellcheck="false" autocapitalize="words" enterkeyhint="search"></label>' +
              '<label class="scan-field is-number">' + said("span", "scan.number", 'class="scan-field-label"') +
                '<input name="number" autocomplete="off" spellcheck="false" autocapitalize="characters" enterkeyhint="search" placeholder="025/165"></label>' +
            "</div>" +
            '<datalist id="scan-names"></datalist>' +
            '<p class="scan-note" aria-live="polite"></p>' +
            '<ul class="scan-matches"></ul>' +
            '<div class="scan-more"><button type="button" class="scan-again" data-scan="again">' + CAMERA_ICON + said("span", "scan.again") + "</button></div>" +
          "</form>" +
        "</div>" +
      "</div>";
    document.body.appendChild(el);
    ["panel", "stage", "video", "still", "frame", "hint", "progress", "status", "actions", "shoot", "file", "found", "note", "matches"].forEach(function (name) {
      parts[name] = el.querySelector(".scan-" + name);
    });
    parts.bar = el.querySelector(".scan-progress-bar");
    parts.photo = el.querySelector(".scan-photo span");
    parts.name = parts.found.elements.name;
    parts.number = parts.found.elements.number;
    parts.list = el.querySelector("#scan-names");

    el.addEventListener("click", function (ev) {
      var btn = ev.target.closest && ev.target.closest("[data-scan]");
      if (btn) {
        var act = btn.getAttribute("data-scan");
        if (act === "close") close();
        else if (act === "shoot") shoot();
        else if (act === "again") startCamera();
        return;
      }
      var pick = ev.target.closest && ev.target.closest(".scan-card");
      if (pick) addFound(Number(pick.getAttribute("data-i")), pick);
    });
    parts.file.addEventListener("change", function () {
      var file = parts.file.files && parts.file.files[0];
      parts.file.value = "";
      if (file) readPhoto(file);
    });
    var later = 0;
    function typed() {
      clearTimeout(later);
      later = setTimeout(lookUp, 250);
    }
    parts.name.addEventListener("input", typed);
    parts.number.addEventListener("input", typed);
    parts.found.addEventListener("submit", function (ev) { ev.preventDefault(); clearTimeout(later); lookUp(); });
    el.addEventListener("keydown", onKey);
    root.addEventListener("resize", placeFrame);
    document.addEventListener("visibilitychange", function () {
      if (!isOpen()) return;
      if (document.hidden) stopCamera();
      else if (state.step === "camera" && !state.stream) startCamera();
    });
    if (root.CardI18n) root.CardI18n.onChange(function () {
      root.CardI18n.apply(el);
      if (!isOpen()) return;
      drawText();
      if (state.step === "found") drawMatches();
    });
    if (hooks.onChange) hooks.onChange(function () { if (isOpen() && state.step === "found") drawMatches(); });
  }

  function isOpen() { return !!el && !el.hidden; }

  function open(opener) {
    if (!Core || !hooks) return;
    if (!el) build();
    if (isOpen()) return;
    state.opener = opener || document.activeElement;
    el.hidden = false;
    document.body.classList.add("is-scanning");
    // The sheet slides up on the next frame (theme.css, .scan.is-open).
    root.requestAnimationFrame(function () { if (isOpen()) el.classList.add("is-open"); });
    startCamera();
    parts.panel.focus({ preventScroll: true });
  }

  function close() {
    if (!isOpen()) return;
    state.token++;
    state.look++;
    stopCamera();
    if (reader) {
      var going = reader;
      reader = null;
      // Stopped once the step it's on is done: recognize() readies the
      // picture before it sends the job, and a job sent to a stopped reader
      // throws where nothing can catch it.
      going.then(function (w) {
        return reading.then(function () { return w.terminate(); });
      }).catch(function () { /* already gone */ });
    }
    el.classList.remove("is-open");
    el.hidden = true;
    document.body.classList.remove("is-scanning");
    var back = state.opener;
    state.opener = null;
    if (back && back.isConnected && back.focus) back.focus({ preventScroll: true });
  }

  // Tab stays in the sheet; Escape closes it.
  function onKey(ev) {
    if (ev.key === "Escape") {
      ev.preventDefault();
      close();
      return;
    }
    if (ev.key !== "Tab") return;
    var items = [].slice.call(parts.panel.querySelectorAll("button, input")).filter(function (x) {
      return !x.disabled && x.getClientRects().length && !x.closest("[hidden]");
    });
    if (!items.length) return;
    var first = items[0], last = items[items.length - 1];
    if (ev.shiftKey && (document.activeElement === first || document.activeElement === parts.panel)) { ev.preventDefault(); last.focus(); }
    else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
  }

  function showStep(step) {
    state.step = step;
    el.setAttribute("data-step", step);
    if (step === "camera") state.hint = { key: "scan.fit" };
    else if (step !== "nocam") state.hint = null;
    if (step !== "reading") progress(null);
    if (step !== "found") state.status = null;
    parts.actions.hidden = step === "reading" || step === "found";
    parts.shoot.hidden = step !== "camera";
    parts.found.hidden = step !== "found";
    drawText();
    placeFrame();
  }

  // Everything the sheet says, again in the site's language.
  function drawText() {
    parts.hint.textContent = state.hint ? t(state.hint.key, state.hint.vars) : "";
    parts.hint.hidden = !state.hint;
    parts.status.textContent = state.status ? t(state.status.key, state.status.vars) : "";
    parts.status.hidden = !state.status;
    parts.note.textContent = state.msg ? t(state.msg.key, state.msg.vars) : "";
    parts.photo.textContent = t(state.step === "camera" ? "scan.photo" : "scan.photoOnly");
    parts.actions.classList.toggle("is-photo-first", state.step !== "camera");
  }
  function status(key, vars) { state.status = key ? { key: key, vars: vars } : null; drawText(); }
  function note(key, vars) { state.msg = key ? { key: key, vars: vars } : null; drawText(); }
  function progress(k) {
    parts.progress.hidden = k == null;
    if (k != null) parts.bar.style.transform = "scaleX(" + Math.max(0.03, Math.min(1, k)) + ")";
  }

  // The frame is as big as the camera view allows, a card's shape.
  function placeFrame() {
    if (!isOpen()) return;
    var box = parts.stage.getBoundingClientRect();
    if (!box.width || !box.height) return;
    var h = box.height * 0.86, w = h * CARD;
    if (w > box.width * 0.86) { w = box.width * 0.86; h = w / CARD; }
    parts.frame.style.width = Math.round(w) + "px";
    parts.frame.style.height = Math.round(h) + "px";
  }

  function noCamera(key) {
    showStep("nocam");
    state.hint = { key: key };
    drawText();
  }

  function startCamera() {
    state.token++;
    state.look++;
    stopCamera();
    var media = root.navigator && root.navigator.mediaDevices;
    if (!media || !media.getUserMedia) { noCamera("scan.camNone"); return; }
    showStep("camera");
    var token = state.token;
    media.getUserMedia({ audio: false, video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 } } }).then(function (stream) {
      if (token !== state.token || !isOpen()) {
        stream.getTracks().forEach(function (track) { track.stop(); });
        return;
      }
      state.stream = stream;
      parts.video.srcObject = stream;
      var playing = parts.video.play();
      if (playing && playing.catch) playing.catch(function () { /* it plays once the page may; the shot waits for a picture */ });
    }).catch(function (err) {
      if (token !== state.token) return;
      var name = err && err.name;
      noCamera(name === "NotAllowedError" || name === "SecurityError" ? "scan.camDenied" :
        name === "NotFoundError" || name === "OverconstrainedError" ? "scan.camNone" : "scan.camFailed");
    });
  }

  function stopCamera() {
    if (state.stream) state.stream.getTracks().forEach(function (track) { track.stop(); });
    state.stream = null;
    if (parts.video) parts.video.srcObject = null;
  }

  // What's inside the frame, at the camera's own size, with a little room
  // round it for a card held a bit big.
  function grabFrame() {
    var v = parts.video, vw = v.videoWidth, vh = v.videoHeight;
    if (!vw || !vh) return null;
    var box = v.getBoundingClientRect(), f = parts.frame.getBoundingClientRect();
    var scale = Math.max(box.width / vw, box.height / vh); // the video is object-fit: cover
    var ox = box.left + (box.width - vw * scale) / 2, oy = box.top + (box.height - vh * scale) / 2;
    var pad = 0.04;
    var x = Math.max(0, (f.left - f.width * pad - ox) / scale), y = Math.max(0, (f.top - f.height * pad - oy) / scale);
    var w = Math.min(vw - x, f.width * (1 + 2 * pad) / scale), h = Math.min(vh - y, f.height * (1 + 2 * pad) / scale);
    if (w < 40 || h < 40) return null;
    var c = document.createElement("canvas");
    c.width = Math.round(w);
    c.height = Math.round(h);
    c.getContext("2d").drawImage(v, x, y, w, h, 0, 0, c.width, c.height);
    return c;
  }

  function shoot() {
    var shot = grabFrame();
    if (!shot) return;
    stopCamera();
    readCard(shot, "frame");
  }

  // A photo picked or taken with the phone's own camera app. Its card can be
  // anywhere in it, so the whole picture is read.
  function readPhoto(file) {
    stopCamera();
    var token = ++state.token;
    var url = root.URL.createObjectURL(file);
    var img = new root.Image();
    img.onload = function () {
      root.URL.revokeObjectURL(url);
      if (token !== state.token) return;
      var k = Math.min(1, 2400 / Math.max(img.naturalWidth, img.naturalHeight));
      var c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(img.naturalWidth * k));
      c.height = Math.max(1, Math.round(img.naturalHeight * k));
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      readCard(c, "photo");
    };
    img.onerror = function () {
      root.URL.revokeObjectURL(url);
      if (token === state.token) noCamera("scan.badPhoto");
    };
    img.src = url;
  }

  function loadScript(src) {
    return new Promise(function (resolve, reject) {
      if (root.Tesseract) { resolve(); return; }
      var s = document.createElement("script");
      s.src = src;
      s.async = true;
      s.onload = function () { resolve(); };
      s.onerror = function () { s.remove(); reject(new Error("reader script")); };
      document.head.appendChild(s);
    });
  }

  // The text reader. Its files come from this site the first time (about 7
  // MB; the browser keeps them after that). Its paths are whole addresses:
  // the worker would read them from its own folder.
  function getReader() {
    if (reader) return reader;
    var base = new root.URL(READER, document.baseURI).href;
    var made = reader = loadScript(READER + "tesseract.min.js").then(function () {
      return root.Tesseract.createWorker("eng", 1, {
        workerPath: base + "worker.min.js",
        corePath: base + "core",
        langPath: base + "lang",
        cachePath: "pullfolio-reader-" + READER_V,
        workerBlobURL: false,
        logger: onProgress,
        errorHandler: function () { /* the job's own promise fails too */ }
      });
    }).then(function (worker) {
      return worker.setParameters({ preserve_interword_spaces: "1" }).then(function () { return worker; });
    });
    made.catch(function () { if (reader === made) reader = null; });
    return made;
  }

  function onProgress(m) {
    if (!m || state.step !== "reading") return;
    if (m.status === "recognizing text") {
      if (!state.status || state.status.key !== "scan.reading") status("scan.reading");
      progress(null);
    } else if (/^loading/.test(m.status || "")) {
      if (!state.status || state.status.key !== "scan.getting") status("scan.getting");
      progress(typeof m.progress === "number" ? m.progress : 0);
    }
  }

  // A band of the card, from `from` to `to` of its height (see crop).
  function band(src, from, to, width, how) {
    var sy = Math.round(src.height * from);
    return crop(src, 0, sy, src.width, Math.max(1, Math.round(src.height * to) - sy), width, how);
  }

  // Part of a picture, scaled to `width` (up to 4 times bigger), grey, with
  // its contrast stretched, which the reader does best with; how "inv" makes
  // it a negative, for light type on a dark picture. The canvas remembers
  // where it came from, so words found on it can be placed back.
  function crop(src, sx, sy, sw, sh, width, how) {
    sx = Math.max(0, Math.round(sx));
    sy = Math.max(0, Math.round(sy));
    sw = Math.max(1, Math.min(src.width - sx, Math.round(sw)));
    sh = Math.max(1, Math.min(src.height - sy, Math.round(sh)));
    var k = Math.min(4, width / sw);
    var out = document.createElement("canvas");
    out.width = Math.max(1, Math.round(sw * k));
    out.height = Math.max(1, Math.round(sh * k));
    out.from = { x: sx, y: sy, k: k };
    var g = out.getContext("2d", { willReadFrequently: true });
    g.imageSmoothingEnabled = true;
    g.imageSmoothingQuality = "high";
    g.drawImage(src, sx, sy, sw, sh, 0, 0, out.width, out.height);
    var img = g.getImageData(0, 0, out.width, out.height), d = img.data, hist = new Uint32Array(256), i, n = d.length / 4;
    for (i = 0; i < d.length; i += 4) {
      var y = (d[i] * 299 + d[i + 1] * 587 + d[i + 2] * 114) / 1000 | 0;
      d[i] = y;
      hist[y]++;
    }
    var lo = 0, hi = 255, seen = 0;
    for (i = 0; i < 256; i++) { seen += hist[i]; if (seen > n * 0.01) { lo = i; break; } }
    seen = 0;
    for (i = 255; i >= 0; i--) { seen += hist[i]; if (seen > n * 0.01) { hi = i; break; } }
    var span = Math.max(1, hi - lo), flip = how === "inv";
    for (i = 0; i < d.length; i += 4) {
      var v = Math.max(0, Math.min(255, (d[i] - lo) * 255 / span));
      d[i] = d[i + 1] = d[i + 2] = flip ? 255 - v : v;
    }
    g.putImageData(img, 0, 0);
    return out;
  }

  // Read a canvas. psm is the reader's idea of the layout: 11 looks for
  // words anywhere, 6 reads one block of text. Each step first checks the
  // read is still wanted: once the sheet closes the reader is stopped, and
  // an answer it sent just before must not start another step on it.
  function pass(worker, canvas, psm) {
    var token = state.token;
    function wanted() { if (token !== state.token) throw new Error("no longer wanted"); }
    var step = Promise.resolve().then(function () {
      wanted();
      return worker.setParameters({ tessedit_pageseg_mode: String(psm || 11) });
    }).then(function () {
      wanted();
      return worker.recognize(canvas, {}, { text: true, blocks: true });
    });
    reading = step.catch(function () { /* the read's own chain has it */ });
    return step.then(function (r) {
      var lines = Core.linesOf(r.data);
      lines.from = canvas.from;
      return lines;
    });
  }

  // How the strip with the number is tried, in turn, until a number the
  // catalog has turns up: [how, psm, part]. In tests on catalog pictures a
  // block read of the whole strip found the most; its left half alone (where
  // newer cards have the number) found more of those, zoomed in; words
  // anywhere found the old cards' number on the right; the negative finds
  // white type on full-art cards.
  var NUMBER_TRIES = [["grey", 6, "all"], ["grey", 6, "left"], ["grey", 11, "all"], ["inv", 6, "all"], ["inv", 6, "left"]];
  var PARTS = { all: [0, 1], left: [0, 0.5] };

  // Where the card's text is in a photo, from the words read on it (in the
  // photo's own pixels), or null when too little was read to tell.
  function textBox(lines) {
    var at = lines.from || { x: 0, y: 0, k: 1 };
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, n = 0;
    lines.forEach(function (line) {
      line.words.forEach(function (w) {
        if (w.conf < 55 || !/[A-Za-z]{3}/.test(w.text)) return;
        n++;
        x0 = Math.min(x0, w.x0); y0 = Math.min(y0, w.y0); x1 = Math.max(x1, w.x1); y1 = Math.max(y1, w.y1);
      });
    });
    if (n < 6 || x1 <= x0 || y1 <= y0) return null;
    return { x: at.x + x0 / at.k, y: at.y + y0 / at.k, w: (x1 - x0) / at.k, h: (y1 - y0) / at.k };
  }

  // The Pokémon's files, for the Pokémon named: [{ key, cards, file }].
  function loadGroups(items) {
    return Promise.all(items.map(function (item) {
      return hooks.load(item.key).then(function (file) { return { key: item.key, cards: file && file.cards || [], file: file }; }, function () { return null; });
    })).then(function (groups) {
      groups = groups.filter(Boolean);
      groups.forEach(function (g) { state.files[g.key] = g.file; });
      return groups;
    });
  }

  function bestRank(groups, number) {
    var hits = Core.matchCards(groups, number, {});
    return hits.length ? hits[0].rank : 9;
  }

  function readCard(shot, mode) {
    var token = ++state.token;
    state.look++;
    state.mode = mode;
    var still = parts.still;
    still.width = shot.width;
    still.height = shot.height;
    still.getContext("2d").drawImage(shot, 0, 0);
    showStep("reading");
    status(reader ? "scan.reading" : "scan.getting");
    var worker = null, groups = Promise.resolve([]);
    var got = { top: [], bottom: [] };
    function live() { return token === state.token; }

    // The Pokémon from the words at the top, and its files, fetched while
    // the number is read.
    function nameFrom(lines) {
      got.top = lines;
      var names = Core.readName(lines, hooks.species(), 3);
      var best = names.length ? names[0].score : 0;
      state.names = names.filter(function (n) { return n.score >= best * 0.85; }).map(function (n) { return n.item; });
      state.latin = !!names.length;
      groups = state.names.length ? loadGroups(state.names).catch(function () { return []; }) : Promise.resolve([]);
    }
    // Done once a number fits the Pokémon read (or, with no Pokémon to
    // check against, once there's any number at all).
    function settled() {
      return groups.then(function (g) {
        var numbers = Core.readNumbers(got.bottom);
        return g.length ? numbers.some(function (n) { return bestRank(g, n) <= 1; }) : numbers.length > 0;
      });
    }
    // The strip with the number, tried each way in NUMBER_TRIES in turn.
    function numberFrom(strip) {
      var i = 0;
      function next() {
        if (i >= NUMBER_TRIES.length || !live()) return Promise.resolve();
        var how = NUMBER_TRIES[i++];
        return pass(worker, strip(how[0], PARTS[how[2]]), how[1]).then(function (lines) {
          got.bottom = got.bottom.concat(lines);
          return settled().then(function (done) { if (!done) return next(); });
        });
      }
      return next();
    }
    // The whole picture, words anywhere; then the strip below where the
    // card's text ends, zoomed in, for the number in small type.
    function whole(width) {
      return pass(worker, band(shot, 0, 1, width), 11).then(function (all) {
        if (!live()) return null;
        nameFrom(all);
        got.bottom = all.slice();
        var box = textBox(all);
        return settled().then(function (done) {
          if (done || !box || !live()) return null;
          var x = box.x - box.w * 0.06, w = box.w * 1.12;
          return numberFrom(function (how, part) {
            return crop(shot, x + w * part[0], box.y + box.h * 0.84, w * (part[1] - part[0]), box.h * 0.22, 2000, how);
          });
        });
      });
    }
    getReader().then(function (w) {
      worker = w;
      if (!live()) return null;
      if (mode !== "frame") return whole(2000);
      // In the frame: the name's band at the top, then the number's strip at
      // the very bottom; the whole card when neither gave anything (a card
      // held small, or off to one side).
      // The name: words anywhere in the band first; a block read, bigger,
      // when that finds none (in tests the two together read 19 names of 21).
      return pass(worker, band(shot, 0, 0.24, 1200), 11).then(function (top) {
        if (!live()) return null;
        nameFrom(top);
        if (state.names.length) return null;
        return pass(worker, band(shot, 0, 0.24, 1800), 6).then(function (again) {
          if (live()) nameFrom(again);
        });
      }).then(function () {
        if (!live()) return null;
        return numberFrom(function (how, part) {
          return crop(shot, shot.width * part[0], shot.height * 0.88, shot.width * (part[1] - part[0]), shot.height * 0.12, 1800, how);
        }).then(function () {
          if (!live() || state.names.length || Core.readNumbers(got.bottom).length) return null;
          got.bottom = [];
          return whole(1600);
        });
      });
    }).then(function () {
      if (!live()) return null;
      state.lines = got; // what was read, for tests (PullfolioScan.lastRead)
      return groups.then(function (g) {
        if (live()) showFound(state.names.length ? state.names[0].name : "", Core.pickNumber(g, Core.readNumbers(got.bottom)));
      });
    }).catch(function () {
      if (live()) noCamera("scan.readerFailed");
    });
  }

  function showFound(name, number) {
    if (!parts.list.options.length) {
      parts.list.innerHTML = hooks.species().map(function (item) { return '<option value="' + esc(item.name) + '"></option>'; }).join("");
    }
    state.readAs = name;
    parts.name.value = name;
    parts.number.value = number;
    showStep("found");
    status(name || number ? null : "scan.nothing");
    lookUp();
    // Straight to whatever is missing.
    var gap = !name ? parts.name : !number ? parts.number : null;
    if (gap) gap.focus({ preventScroll: true });
  }

  // The Pokémon to look in: the ones the reading found while the name is
  // as it was read, else the one typed.
  function pickSpecies() {
    var typed = parts.name.value;
    var f = Core.fold(typed);
    if (!f) return [];
    if (typed === state.readAs && state.names.length) return state.names;
    var species = hooks.species();
    var same = species.filter(function (item) { return Core.fold(item.name) === f; });
    if (same.length) return same;
    var near = f.length >= 3 ? Core.suggest(species, typed, 1) : [];
    return near.length && Core.fold(near[0].name).indexOf(f) === 0 ? near : [];
  }

  function lookUp() {
    var look = ++state.look;
    var number = parts.number.value.trim();
    var typed = parts.name.value.trim();
    var picks = pickSpecies();
    state.found = [];
    drawMatches();
    if (!picks.length) { note(typed ? "scan.noName" : "scan.needName", { q: typed }); return; }
    if (!/\d/.test(number)) { note("scan.needNumber"); return; }
    note("scan.looking");
    loadGroups(picks).then(function (groups) {
      if (look !== state.look) return;
      if (!groups.length) { note("scan.loadFailed"); return; }
      state.found = Core.matchCards(groups, number, { lang: state.latin ? "ENG" : "" });
      if (!state.found.length) note("scan.none", { name: picks[0].name, number: number });
      else if (state.found[0].rank >= 2) note("scan.near");
      else note(state.found.length === 1 ? "scan.one" : "scan.many", { n: state.found.length });
      drawMatches();
    });
  }

  function drawMatches() {
    parts.matches.innerHTML = state.found.map(function (m, i) {
      var c = m.card;
      var have = hooks.owned(c);
      var lang = t("cardlang." + c.lang);
      var variant = hooks.variant(c);
      return '<li><button type="button" class="scan-card' + (have ? " is-owned" : "") + '" data-i="' + i + '">' +
        '<span class="scan-card-art">' + (c.image ? '<img src="' + esc(c.image) + '" alt="" width="63" height="88" loading="lazy" decoding="async">' : "") + "</span>" +
        '<span class="scan-card-text"><span class="scan-card-name" lang="en">' + esc(c.name || "") + "</span>" +
          '<span class="scan-card-set" lang="en">' + esc([hooks.setName(c), c.cardNumber].filter(Boolean).join(" · ")) + "</span>" +
          '<span class="scan-card-tags"><span>' + esc(lang === "cardlang." + c.lang ? c.lang : lang) + "</span>" +
            (variant ? '<span lang="en">' + esc(variant) + "</span>" : "") + "</span></span>" +
        '<span class="scan-card-add">' + esc(have ? t("scan.have", { n: have }) : t("scan.add")) + "</span>" +
        "</button></li>";
    }).join("");
  }

  function addFound(i, btn) {
    var m = state.found[i];
    if (!m) return;
    var refocus = document.activeElement === btn;
    if (!hooks.add(m.card, m.key, state.files[m.key])) return;
    drawMatches();
    var again = parts.matches.querySelector('.scan-card[data-i="' + i + '"]');
    if (!again) return;
    again.classList.add("is-added");
    if (refocus) again.focus({ preventScroll: true });
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest && ev.target.closest("[data-open-scan]");
    if (!btn || !hooks) return;
    ev.preventDefault();
    open(btn);
  });

  root.PullfolioScan = {
    // h: { species() → [{ key, name, number }], load(key) → a Promise of a
    // Pokémon's file, add(card, key, file) → the new copy or null (it shows
    // its own "Undo"), owned(card) → how many you have, setName(card),
    // variant(card), onChange(fn) when the binder changes }.
    attach: function (h) {
      hooks = h;
      document.documentElement.classList.add("can-scan");
    },
    open: open,
    close: close,
    lastRead: function () {
      var got = state.lines;
      return got ? { top: got.top.map(function (l) { return l.text; }), bottom: got.bottom.map(function (l) { return l.text; }) } : null;
    }
  };
})(window);
