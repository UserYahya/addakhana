/* Runs in <head> before the page paints, so a saved light/dark choice never flashes. */
(function () {
  try {
    var t = localStorage.getItem('ak-theme');
    if (t === 'light' || t === 'dark') { document.documentElement.setAttribute('data-theme', t); }
  } catch (e) { /* storage blocked: follow the system setting */ }
})();
