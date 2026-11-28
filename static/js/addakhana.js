/* আড্ডাখানা — small progressive enhancements. Every feature also works without JavaScript. */
(function () {
  'use strict';

  var BN = '০১২৩৪৫৬৭৮৯';
  function bn(n) { return String(n).replace(/[0-9]/g, function (d) { return BN[d]; }); }

  function csrf() {
    var input = document.querySelector('input[name=csrfmiddlewaretoken]');
    return input ? input.value : '';
  }

  function post(url, data) {
    var body = new FormData();
    Object.keys(data || {}).forEach(function (k) { body.append(k, data[k]); });
    return fetch(url, {
      method: 'POST',
      body: body,
      credentials: 'same-origin',
      headers: { 'X-CSRFToken': csrf(), 'X-Requested-With': 'fetch' }
    }).then(function (r) {
      if (!r.ok) { throw new Error('HTTP ' + r.status); }
      return r.json();
    });
  }

  /* --- check-in: mark attended without reloading ------------------------- */
  function updateCount(present) {
    var count = document.getElementById('present-count');
    var bar = document.getElementById('present-bar');
    if (count) { count.textContent = bn(present); }
    if (bar) {
      var total = parseInt(bar.getAttribute('data-total'), 10) || 0;
      bar.setAttribute('aria-valuenow', present);
      var fill = bar.querySelector('span');
      if (fill && total) { fill.style.width = Math.round(present * 100 / total) + '%'; }
    }
  }

  document.querySelectorAll('form.js-toggle').forEach(function (form) {
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      var button = form.querySelector('button');
      button.disabled = true;
      post(form.action, {}).then(function (data) {
        if (data.attended) {
          button.className = 'cdx-button';
          button.style.borderColor = 'var(--color-success)';
          button.style.color = 'var(--color-success)';
          button.setAttribute('aria-pressed', 'true');
          button.textContent = '✓ ' + data.time;
        } else {
          button.className = 'cdx-button cdx-button--action-progressive';
          button.style.borderColor = '';
          button.style.color = '';
          button.setAttribute('aria-pressed', 'false');
          button.textContent = 'এসেছেন';
        }
        updateCount(data.present);
      }).catch(function () { form.submit(); }).finally(function () { button.disabled = false; });
    });
  });

  /* --- check-in: scan the QR code on the invitation card ---------------------- */
  var scanBox = document.getElementById('scanner');
  if (scanBox) {
    var scanButton = scanBox.querySelector('.js-scan');
    var video = document.getElementById('scan-video');
    var result = document.getElementById('scan-result');
    var stream = null;
    var busy = false;

    function stop() {
      if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); }
      stream = null;
      video.classList.add('ak-hidden');
    }

    scanButton.addEventListener('click', function () {
      if (stream) { stop(); return; }
      if (!('BarcodeDetector' in window) || !navigator.mediaDevices) {
        result.textContent = 'এই ব্রাউজারে QR স্ক্যান হয় না। নিচে টিকিট কোড লিখুন।';
        return;
      }
      var detector = new window.BarcodeDetector({ formats: ['qr_code'] });
      navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } }).then(function (s) {
        stream = s;
        video.srcObject = s;
        video.classList.remove('ak-hidden');
        video.play();
        result.textContent = 'ক্যামেরা নিমন্ত্রণপত্রের QR কোডের দিকে ধরুন…';
        (function loop() {
          if (!stream) { return; }
          detector.detect(video).then(function (codes) {
            if (codes.length && !busy) {
              busy = true;
              post(scanBox.getAttribute('data-url'), { code: codes[0].rawValue }).then(function (data) {
                if (data.ok) {
                  result.textContent = '✓ ' + data.name + ': এসেছেন' + (data.consent === 'no' ? ' · ছবি তোলা যাবে না' : '');
                } else {
                  result.textContent = 'এই আয়োজনের নিমন্ত্রণপত্র নয়।';
                }
              }).catch(function () {
                result.textContent = 'যাচাই করা যায়নি; আবার চেষ্টা করুন।';
              }).finally(function () { setTimeout(function () { busy = false; }, 1500); });
            }
          }).catch(function () {}).finally(function () { setTimeout(loop, 300); });
        })();
      }).catch(function () {
        result.textContent = 'ক্যামেরা চালু করা যায়নি। নিচে টিকিট কোড লিখুন।';
      });
    });
  }

  /* --- registrations: reveal a phone number (audited) -------------------------- */
  document.querySelectorAll('.js-reveal').forEach(function (button) {
    button.addEventListener('click', function () {
      post(button.getAttribute('data-url'), {}).then(function (data) {
        var span = button.previousElementSibling;
        if (span) { span.textContent = data.phone; }
        button.remove();
      });
    });
  });
})();

/* --- light / dark switch (the choice is remembered on this device) ------------------ */
(function () {
  'use strict';
  var root = document.documentElement;
  function current() {
    var t = root.getAttribute('data-theme');
    if (t) { return t; }
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  document.querySelectorAll('[data-theme-toggle]').forEach(function (button) {
    function sync() {
      var dark = current() === 'dark';
      var label = dark ? 'হালকা রঙে দেখুন' : 'গাঢ় রঙে দেখুন';
      button.setAttribute('aria-pressed', dark ? 'true' : 'false');
      button.setAttribute('aria-label', label);
      button.setAttribute('title', label);
    }
    sync();
    button.addEventListener('click', function () {
      var next = current() === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('ak-theme', next); } catch (e) { /* not saved, still switches */ }
      sync();
    });
  });
  function ready(fn) {
    if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', fn); } else { fn(); }
  }

  /* --- profile photo: drag and zoom to frame the face ---------------------- */
  ready(function () {
    var form = document.querySelector('[data-avatar-editor]');
    if (!form) { return; }
    var stage = form.querySelector('[data-avatar-stage]');
    var img = form.querySelector('[data-avatar-img]');
    var empty = form.querySelector('[data-avatar-empty]');
    var source = form.querySelector('[data-avatar-source]');
    var loadBtn = form.querySelector('[data-avatar-load]');
    var errorBox = form.querySelector('[data-avatar-error]');
    var credit = form.querySelector('[data-avatar-credit]');
    var pageLink = form.querySelector('[data-avatar-page]');
    var xIn = form.querySelector('[data-avatar-x]');
    var yIn = form.querySelector('[data-avatar-y]');
    var zIn = form.querySelector('[data-avatar-zoom]');
    var ratio = parseFloat(stage.getAttribute('data-ratio')) || 1;
    var state = { x: +xIn.value || 50, y: +yIn.value || 50, z: +zIn.value || 100 };
    loadBtn.hidden = false;

    function clamp(v, lo, hi) { return Math.min(Math.max(v, lo), hi); }
    function size() {
      var z = state.z / 100;
      return { w: z * Math.max(1, ratio), h: z * Math.max(1, 1 / ratio) };
    }
    // Keep the chosen centre where the frame is fully covered, so dragging never feels stuck.
    function settle() {
      var s = size();
      state.x = clamp(state.x, 50 / s.w, 100 - 50 / s.w);
      state.y = clamp(state.y, 50 / s.h, 100 - 50 / s.h);
    }
    function draw() {
      settle();
      var s = size();
      var left = clamp(0.5 - (state.x / 100) * s.w, 1 - s.w, 0);
      var top = clamp(0.5 - (state.y / 100) * s.h, 1 - s.h, 0);
      img.style.width = (s.w * 100) + '%';
      img.style.height = (s.h * 100) + '%';
      img.style.left = (left * 100) + '%';
      img.style.top = (top * 100) + '%';
      xIn.value = Math.round(state.x);
      yIn.value = Math.round(state.y);
      zIn.value = Math.round(state.z);
    }

    var drag = null;
    stage.addEventListener('pointerdown', function (e) {
      if (img.hidden) { return; }
      drag = { px: e.clientX, py: e.clientY, x: state.x, y: state.y };
      stage.setPointerCapture(e.pointerId);
      stage.classList.add('is-dragging');
    });
    stage.addEventListener('pointermove', function (e) {
      if (!drag) { return; }
      var s = size(), box = stage.clientWidth || 200;
      // The photo follows the pointer: moving right shows more of its left side.
      state.x = drag.x - (e.clientX - drag.px) / (s.w * box) * 100;
      state.y = drag.y - (e.clientY - drag.py) / (s.h * box) * 100;
      draw();
    });
    function stop() { drag = null; stage.classList.remove('is-dragging'); }
    stage.addEventListener('pointerup', stop);
    stage.addEventListener('pointercancel', stop);
    stage.addEventListener('wheel', function (e) {
      if (img.hidden) { return; }
      e.preventDefault();
      state.z = clamp(state.z - Math.sign(e.deltaY) * 10, 100, 300);
      draw();
    }, { passive: false });
    stage.addEventListener('keydown', function (e) {
      var step = { ArrowLeft: [-2, 0], ArrowRight: [2, 0], ArrowUp: [0, -2], ArrowDown: [0, 2] }[e.key];
      if (!step || img.hidden) { return; }
      e.preventDefault();
      state.x += step[0]; state.y += step[1];
      draw();
    });
    [xIn, yIn, zIn].forEach(function (input) {
      input.addEventListener('input', function () {
        state = { x: +xIn.value, y: +yIn.value, z: +zIn.value };
        draw();
      });
    });

    function showError(message) {
      errorBox.textContent = message || '';
      errorBox.hidden = !message;
    }
    var lastLoaded = source.value.trim();
    function load() {
      var value = source.value.trim();
      if (!value || value === lastLoaded) { return; }
      lastLoaded = value;
      loadBtn.disabled = true;
      fetch(form.getAttribute('data-preview-url') + '?source=' + encodeURIComponent(value), { credentials: 'same-origin' })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (!data.ok) { showError(data.error); return; }
          showError('');
          ratio = data.ratio || 1;
          state = { x: 50, y: ratio < 1 ? 35 : 50, z: 100 };
          img.onload = function () { img.hidden = false; empty.hidden = true; };
          img.src = data.thumb;
          pageLink.href = data.page;
          pageLink.textContent = data.title;
          credit.hidden = false;
          draw();
        })
        .catch(function () { showError('এই মুহূর্তে ছবিটা আনা যাচ্ছে না। একটু পরে আবার চেষ্টা করুন।'); lastLoaded = ''; })
        .then(function () { loadBtn.disabled = false; });
    }
    loadBtn.addEventListener('click', load);
    source.addEventListener('change', load);
    source.addEventListener('paste', function () { setTimeout(load, 0); });
    source.addEventListener('keydown', function (e) { if (e.key === 'Enter' && source.value.trim() !== lastLoaded) { e.preventDefault(); load(); } });
    if (!img.hidden) { draw(); }
  });

  /* --- avatars: fall back to initials if a Commons photo is gone ------------ */
  ready(function () {
    document.querySelectorAll('.ak-avatar--photo img').forEach(function (photo) {
      function fallback() {
        var box = photo.parentNode;
        box.classList.remove('ak-avatar--photo');
        box.textContent = box.getAttribute('data-initials') || '?';
      }
      if (photo.complete && photo.naturalWidth === 0) { fallback(); } else { photo.addEventListener('error', fallback); }
    });
  });
})();
