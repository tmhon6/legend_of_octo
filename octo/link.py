"""Playing on two computers (in the browser): Octo on this one, Pebble on another on the same Wi-Fi.

The two browsers connect straight to each other (WebRTC; no server, nothing sent anywhere else). This
computer sends the game's picture as a video, and the other one sends back Pebble's keys. To connect,
press O in the pause menu: a box (HTML, over the game) gives a link to open on the other computer, by
email or a message, and that computer gives back a reply code to paste into the box. (No STUN server
either, so the two computers have to be on the same network.)

LINK_JS runs in this page (the game puts it there the first time it's needed); the other computer
opens join.html, the page that build_site.py puts at the top of the website (from web/join.html)."""
import sys

WEB = sys.platform == 'emscripten'

LINK_JS = r"""
window.octoLink = (function () {
  var L = {state: 'off', input: '', pc: null, ch: null, box: null};
  function b64(bytes) {
    var s = ''; for (var i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
    return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }
  function unb64(code) {
    var s = code.replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '=';
    var bin = atob(s), out = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }
  async function pack(text) {                       // the description, squashed into a short-ish code
    var bytes = new TextEncoder().encode(text);
    if (window.CompressionStream) {
      var cs = new Blob([bytes]).stream().pipeThrough(new CompressionStream('deflate-raw'));
      return 'z' + b64(new Uint8Array(await new Response(cs).arrayBuffer()));
    }
    return 'p' + b64(bytes);
  }
  async function unpack(code) {
    code = (code || '').trim();
    if (code.indexOf('#') >= 0) code = code.slice(code.lastIndexOf('#') + 1);
    code = code.replace(/\s+/g, '');
    var kind = code[0], bytes = unb64(code.slice(1));
    if (kind === 'z') {
      var ds = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
      return await new Response(ds).text();
    }
    return new TextDecoder().decode(bytes);
  }
  function gathered(pc) {                           // every way to reach this computer is in the description
    return new Promise(function (ok) {
      if (pc.iceGatheringState === 'complete') return ok();
      var done = function () { if (pc.iceGatheringState === 'complete') ok(); };
      pc.addEventListener('icegatheringstatechange', done);
      setTimeout(ok, 4000);
    });
  }
  function joinPage() {                             // join.html sits at the top of the website
    var p = location.pathname.replace(/[^\/]*$/, '');
    var m = p.match(/^(.*\/)(v\d+(\.\d+)*|dev)\/$/);
    return location.origin + (m ? m[1] : p) + 'join.html';
  }
  function el(tag, css, text) {
    var e = document.createElement(tag); if (css) e.style.cssText = css; if (text) e.textContent = text; return e;
  }
  var BTN = 'font:bold 14px monospace;padding:8px 14px;margin:6px 6px 0 0;border-radius:6px;border:2px solid #9cc8ff;' +
            'background:#1c3c7a;color:#fff;cursor:pointer';
  var AREA = 'width:100%;box-sizing:border-box;height:64px;font:12px monospace;background:#081430;color:#cfe;' +
             'border:1px solid #4a6ab0;border-radius:4px;padding:6px;resize:none';
  function show() {
    if (L.box) { L.box.style.display = 'block'; return; }
    var b = el('div', 'position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);width:min(560px,92vw);' +
                     'max-height:92vh;overflow:auto;z-index:99999;background:rgba(6,16,44,.97);color:#e8eeff;' +
                     'border:3px solid #ffd27a;border-radius:10px;padding:16px 18px;font:14px monospace;' +
                     'box-shadow:0 8px 40px #000');
    b.appendChild(el('div', 'font:bold 18px monospace;color:#ffd27a;margin-bottom:8px', 'PEBBLE ON ANOTHER COMPUTER'));
    b.appendChild(el('div', 'margin:6px 0', '1. Send this link to the other computer (by email or a message) and ' +
                     'open it there. Both computers must be on the same Wi-Fi.'));
    L.linkArea = el('textarea', AREA); L.linkArea.readOnly = true; L.linkArea.value = 'Making the link...';
    b.appendChild(L.linkArea);
    var copy = el('button', BTN, 'COPY LINK');
    copy.onclick = function () {
      L.linkArea.select();
      (navigator.clipboard ? navigator.clipboard.writeText(L.linkArea.value) : Promise.reject())
        .catch(function () { document.execCommand('copy'); })
        .then(function () { copy.textContent = 'COPIED!'; setTimeout(function () { copy.textContent = 'COPY LINK'; }, 1500); });
    };
    b.appendChild(copy);
    b.appendChild(el('div', 'margin:14px 0 6px', '2. The other computer shows a reply code. Copy it, send it back, ' +
                     'and paste it here:'));
    L.replyArea = el('textarea', AREA); L.replyArea.placeholder = 'Paste the reply code here';
    b.appendChild(L.replyArea);
    var paste = el('button', BTN, 'PASTE');
    paste.onclick = function () {
      if (!navigator.clipboard || !navigator.clipboard.readText) { L.replyArea.focus(); return; }
      navigator.clipboard.readText().then(function (t) { L.replyArea.value = t; }).catch(function () { L.replyArea.focus(); });
    };
    var go = el('button', BTN + ';border-color:#ffd27a;background:#5a3c10', 'CONNECT');
    go.onclick = function () { L.accept(L.replyArea.value); };
    var shut = el('button', BTN + ';border-color:#888;background:#333', 'CLOSE');
    shut.onclick = function () { b.style.display = 'none'; };
    b.appendChild(paste); b.appendChild(go); b.appendChild(shut);
    L.status = el('div', 'margin-top:12px;color:#ffd27a;min-height:18px', '');
    b.appendChild(L.status);
    // keys typed in the box are for the box, not the game
    ['keydown', 'keyup', 'keypress'].forEach(function (t) {
      window.addEventListener(t, function (e) {
        if (L.box && L.box.style.display !== 'none' && L.box.contains(e.target)) e.stopImmediatePropagation();
      }, true);
    });
    document.body.appendChild(b);
    L.box = b;
  }
  function say(t) { if (L.status) L.status.textContent = t; }
  async function start() {
    if (L.pc) { try { L.pc.close(); } catch (e) {} }
    L.state = 'making'; L.input = '';
    var pc = L.pc = new RTCPeerConnection({iceServers: []});
    var canvas = document.getElementById('canvas') || document.querySelector('canvas');
    var stream = canvas.captureStream(30);
    stream.getVideoTracks().forEach(function (t) {
      try { t.contentHint = 'detail'; } catch (e) {}
      var tr = pc.addTransceiver(t, {direction: 'sendonly', streams: [stream]});
      try {                                           // just one picture format: a shorter code
        var caps = RTCRtpSender.getCapabilities('video').codecs;
        var vp8 = caps.filter(function (c) { return /VP8/i.test(c.mimeType); });
        if (vp8.length) tr.setCodecPreferences(vp8);
      } catch (e) {}
    });
    var ch = L.ch = pc.createDataChannel('pebble');
    ch.onmessage = function (e) { L.input = String(e.data); };
    ch.onopen = function () {
      L.state = 'connected'; say('CONNECTED! PEBBLE JOINS ON THE OTHER COMPUTER.');
      setTimeout(function () { if (L.box) L.box.style.display = 'none'; }, 1500);
    };
    ch.onclose = function () { if (L.state === 'connected') L.state = 'lost'; };
    pc.onconnectionstatechange = function () {
      var s = pc.connectionState;
      if ((s === 'failed' || s === 'closed' || s === 'disconnected') && L.state === 'connected') L.state = 'lost';
      if (s === 'failed' && L.state !== 'lost') say("COULDN'T CONNECT. ARE BOTH COMPUTERS ON THE SAME WI-FI? TRY AGAIN.");
    };
    await pc.setLocalDescription(await pc.createOffer());
    await gathered(pc);
    var code = await pack(pc.localDescription.sdp);
    L.link = joinPage() + '#' + code;
    if (L.linkArea) L.linkArea.value = L.link;
    L.state = 'waiting';
    say('WAITING FOR THE REPLY CODE...');
  }
  L.open = function () {
    show();
    if (L.state !== 'connected') {
      if (L.replyArea) L.replyArea.value = '';
      say('');
      start().catch(function (e) { L.state = 'off'; say('SORRY, THIS BROWSER CAN\'T DO THAT: ' + e); });
    } else {
      say('CONNECTED. (CLOSE THIS BOX TO PLAY ON.)');
    }
  };
  L.accept = async function (code) {
    try {
      var sdp = await unpack(code);
      await L.pc.setRemoteDescription({type: 'answer', sdp: sdp});
      say('CONNECTING...');
    } catch (e) {
      say("THAT DOESN'T LOOK LIKE THE REPLY CODE. COPY ALL OF IT AND TRY AGAIN.");
    }
  };
  L.close = function () {
    if (L.pc) { try { L.pc.close(); } catch (e) {} }
    L.pc = null; L.state = 'off'; L.input = '';
  };
  return L;
})();
"""


class Link:
    """The game's side (a mixin for Game): open the box, notice when the other computer joins or leaves,
    and turn its keys into Pebble's."""

    def _link(self):
        import platform
        w = platform.window
        if not getattr(self, '_link_made', False):
            w.eval(LINK_JS)
            self._link_made = True
        return w.octoLink

    def link_open(self):
        """The box with the link to open on the other computer (the browser only)."""
        if not WEB:
            self.toast = ("THAT WORKS IN THE BROWSER VERSION", 150)
            return
        try:
            self._link().open()
            self._link_on = True
        except Exception as e:
            print("link:", e)
            self.toast = ("THIS BROWSER CAN'T LINK UP", 150)

    def link_poll(self):
        """Every frame: has the other computer joined (or left)? And what is it pressing?"""
        if not getattr(self, '_link_on', False):
            return
        try:
            L = self._link()
            st, inp = str(L.state), str(L.input)
        except Exception:
            return
        if st == 'connected':
            if not getattr(self, '_link_joined', False):
                self._link_joined = True
                self._link_counts = (0, 0)
                if self.snail is None and self.player is not None:
                    self.coop_join(toast="PEBBLE JOINS FROM THE OTHER COMPUTER!")
                if self.state == 'pause':
                    self.state = 'play'
            self._link_read(inp)
        elif getattr(self, '_link_joined', False):
            self._link_joined = False
            self._link_vec = None
            if self.snail is not None:
                self.coop_leave()
            self.toast = ("THE OTHER COMPUTER LEFT", 150)

    def _link_read(self, inp):
        """'up,down,left,right,spits,spins' from the other computer: a direction for Pebble, and any new
        spits and spins."""
        try:
            u, d, l, r, spits, spins = (int(v) for v in inp.split(','))
        except ValueError:
            self._link_vec = None
            return
        x, y = r - l, d - u
        if x and y:
            self._link_vec = (x * 0.7071, y * 0.7071)
        else:
            self._link_vec = (float(x), float(y)) if (x or y) else None
        s0, p0 = getattr(self, '_link_counts', (0, 0))
        s = self.snail
        if s is not None and self.state == 'play':
            if spits > s0:
                s.spit(self)
            if spins > p0:
                s.spin(self)
        self._link_counts = (spits, spins)

    def link_vec(self):
        """Pebble's push from the other computer, or None."""
        return getattr(self, '_link_vec', None) if getattr(self, '_link_joined', False) else None
