// The version list: press V on the title screen (or click "V: VERSIONS" there) to play another version.
// build_site.py puts this in every version's page (old ones too) with the site's versions filled in,
// so even an old version's title screen can take you back to any other one.
(function () {
  var VERSIONS = __VERSIONS__;      // [{tag, date, note}], newest first
  var DEV = __DEV__;                // {label, date, same}: the development build
  var CURRENT = __CURRENT__;        // the version this page is ('dev' for the development build)
  var box = null, rows = [], sel = 0;
  function el(tag, css, text) {
    var e = document.createElement(tag); if (css) e.style.cssText = css; if (text) e.textContent = text; return e;
  }
  function go(where) { location.href = '../' + where + '/'; }
  function mark() {
    rows.forEach(function (r, i) {
      r.el.style.background = i === sel ? '#1c3c7a' : 'rgba(4,12,34,.72)';
      r.el.style.borderColor = i === sel ? '#ffd27a' : '#4a6ab0';
    });
    if (rows[sel]) rows[sel].el.scrollIntoView({block: 'nearest'});
  }
  function row(where, name, badge, date, note) {
    var r = el('div', 'border:2px solid #4a6ab0;border-radius:8px;padding:8px 10px;margin:6px 0;cursor:pointer');
    var top = el('div', 'font-weight:bold;color:#fff');
    top.appendChild(document.createTextNode(name));
    if (badge) top.appendChild(el('span', 'margin-left:8px;font-size:11px;padding:1px 6px;border-radius:4px;' +
                                         'background:#ffd27a;color:#000', badge));
    if (where === CURRENT) top.appendChild(el('span', 'margin-left:8px;font-size:11px;color:#8fe38f', 'PLAYING NOW'));
    r.appendChild(top);
    if (date) r.appendChild(el('div', 'color:#9fb3e0;font-size:12px', date));
    if (note) r.appendChild(el('div', 'color:#cfd8f5;font-size:12px;margin-top:2px', note));
    var i = rows.length;
    r.onclick = function () { sel = i; go(where); };
    r.onmouseenter = function () { sel = i; mark(); };
    rows.push({el: r, where: where});
    return r;
  }
  function open() {
    if (box) { box.style.display = 'block'; mark(); return; }
    box = el('div', 'position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);width:min(480px,92vw);' +
                    'max-height:90vh;overflow:auto;z-index:99999;background:rgba(6,16,44,.97);color:#e8eeff;' +
                    'border:3px solid #ffd27a;border-radius:10px;padding:14px 16px;' +
                    'font:14px ui-monospace,Menlo,Consolas,monospace;box-shadow:0 8px 40px #000');
    box.appendChild(el('div', 'font:bold 18px ui-monospace,Menlo,monospace;color:#ffd27a', 'VERSIONS'));
    box.appendChild(el('div', 'color:#9fb3e0;font-size:12px;margin:2px 0 6px',
                       'Pick one to play it. Each version keeps its own saved game. ' +
                       '(Arrows and Enter, or click. Esc closes.)'));
    if (VERSIONS.length) {
      var v = VERSIONS[0];
      box.appendChild(row(v.tag, v.tag, 'LATEST', v.date, v.note));
    }
    box.appendChild(row('dev', 'Development build', 'DEV', '',
                        DEV && DEV.same ? 'The same as ' + DEV.same + ' right now' :
                        'The newest changes' + (DEV && DEV.date ? ', ' + DEV.date : '') + ' (may be unfinished)'));
    for (var i = 1; i < VERSIONS.length; i++) {
      var w = VERSIONS[i];
      box.appendChild(row(w.tag, w.tag, '', w.date, w.note));
    }
    var shut = el('div', 'text-align:center;margin-top:8px;color:#9fb3e0;cursor:pointer', 'CLOSE');
    shut.onclick = close;
    box.appendChild(shut);
    document.body.appendChild(box);
    sel = 0;
    rows.forEach(function (r, i) { if (r.where === CURRENT) sel = i; });
    mark();
  }
  function close() { if (box) box.style.display = 'none'; }
  function isOpen() { return box && box.style.display !== 'none'; }
  window.octoVersions = {open: open, close: close, isOpen: isOpen};
  // keys: V opens the list on the title screen; while it's open, its keys are its own
  window.addEventListener('keydown', function (e) {
    if (isOpen()) {
      var k = e.key;
      if (k === 'ArrowDown' || k === 's' || k === 'S') { sel = Math.min(rows.length - 1, sel + 1); mark(); }
      else if (k === 'ArrowUp' || k === 'w' || k === 'W') { sel = Math.max(0, sel - 1); mark(); }
      else if (k === 'Enter' || k === 'z' || k === 'Z' || k === ' ') { go(rows[sel].where); }
      else if (k === 'Escape' || k === 'v' || k === 'V') { close(); }
      e.preventDefault(); e.stopImmediatePropagation();
      return;
    }
    if ((e.key === 'v' || e.key === 'V') && !e.ctrlKey && !e.metaKey && !e.altKey &&
        String(window.octo_state || '') === 'title') {
      e.preventDefault(); e.stopImmediatePropagation();
      open();
    }
  }, true);
  window.addEventListener('keyup', function (e) {
    if (isOpen()) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
})();
