// SPARKBENCH web app, served by the Pico (no internet needed). Garage flows for the service person:
// pickup coil (wire, bend, signal) and DC-CDI + ignition coil spark test. Engineer mode adds raw numbers
// and manual controls. API: docs/architecture.md (/api/v1). Verdicts: logic.js.
(function () {
  'use strict';
  const L = window.Logic;
  const $main = document.getElementById('main');
  const $conn = document.getElementById('conn');
  const $back = document.getElementById('back');
  const $live = document.getElementById('live');

  // ---------------------------------------------------------------- storage (phone only)
  function load(key, dflt) { try { const s = localStorage.getItem('sb.' + key); return s ? JSON.parse(s) : dflt; } catch (e) { return dflt; } }
  function save(key, val) { try { localStorage.setItem('sb.' + key, JSON.stringify(val)); } catch (e) { /* private mode */ } }
  const prefs = { engineer: load('engineer', false) };
  const refs = load('refs', {});            // {pickup: {name, ohms, first, peak}}

  // ---------------------------------------------------------------- tiny DOM helper
  function h(tag, attrs) {
    const el = document.createElement(tag);
    for (const k in attrs || {}) {
      const val = attrs[k];
      if (val == null || val === false) continue;
      if (k.startsWith('on')) el.addEventListener(k.slice(2), val);
      else if (k === 'class') el.className = val;
      else if (k === 'html') el.innerHTML = val;
      else el.setAttribute(k, val === true ? '' : val);
    }
    for (let i = 2; i < arguments.length; i++) add(el, arguments[i]);
    return el;
  }
  function add(el, c) {
    if (c == null || c === false) return;
    if (Array.isArray(c)) c.forEach(x => add(el, x));
    else el.appendChild(typeof c === 'string' || typeof c === 'number' ? document.createTextNode(String(c)) : c);
  }
  function render() {
    $main.textContent = '';
    for (let i = 0; i < arguments.length; i++) add($main, arguments[i]);
    window.scrollTo(0, 0);
  }
  const sock = name => h('span', { class: 'sock' }, name);
  const btn = (text, onclick, cls, disabled) => h('button', { class: 'btn ' + (cls || ''), onclick, disabled }, text);
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  function verdictCard(v, raw) {
    return h('div', { class: 'verdict ' + v.level },
      h('div', { class: 'big' }, (v.level === 'good' ? '✔ ' : v.level === 'bad' ? '✖ ' : '! ') + v.title),
      v.detail ? h('p', null, v.detail) : null,
      prefs.engineer && raw ? h('details', { class: 'raw' }, h('summary', null, 'Technical details'),
        h('pre', null, JSON.stringify(raw, null, 1))) : null);
  }
  function errorBox(e) {
    const msg = e && e.message ? e.message : String(e);
    return h('div', { class: 'error' }, L.plainError(msg), prefs.engineer ? h('pre', { class: 'muted' }, msg) : null);
  }
  function busyCard(text, countdownS) {
    const cnt = countdownS ? h('div', { class: 'count' }, String(countdownS)) : null;
    const card = h('div', { class: 'card' }, h('div', { class: 'busy' }, h('div', { class: 'spin' }), h('div', { class: 'instr' }, text)), cnt);
    if (countdownS) {
      let n = countdownS;
      const t = setInterval(() => { n--; if (!cnt.isConnected || n < 0) { clearInterval(t); return; } cnt.textContent = String(n); }, 1000);
    }
    return card;
  }

  // ---------------------------------------------------------------- API
  let longBusy = 0;        // long requests in flight (a capture holds the tester): skip the connection check
  async function api(method, path, timeoutMs) {
    const long = (timeoutMs || 0) > 9000;
    if (long) longBusy++;
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), timeoutMs || 8000);
    let r;
    try {
      r = await fetch(path, { method, signal: ctl.signal, cache: 'no-store' });
    } catch (e) {
      throw new Error(e.name === 'AbortError' ? 'timeout' : 'network: ' + e.message);
    } finally { clearTimeout(t); if (long) longBusy--; }
    const j = await r.json().catch(() => ({ ok: false, error: 'bad reply ' + r.status }));
    if (!r.ok || j.ok === false) throw new Error(j.error || ('error ' + r.status));
    return j;
  }

  // ---------------------------------------------------------------- connection + CDI dead-man poll
  let info = null;
  let cdi = { armed: false };
  async function checkConn() {
    try {
      info = await api('GET', '/api/v1/info', 4000);
      $conn.textContent = 'Connected'; $conn.className = 'pill ok';
    } catch (e) {
      $conn.textContent = 'No contact'; $conn.className = 'pill off';
    }
  }
  setInterval(() => { if (!cdi.armed && !longBusy) checkConn(); }, 10000);

  let pollTimer = null;
  function setArmed(st) {
    cdi = st;
    $live.hidden = !st.armed;
    if (st.armed && !pollTimer) pollTimer = setInterval(pollCdi, 1000);   // the poll keeps the tester armed
    if (!st.armed && pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  }
  async function pollCdi() {
    try {
      const st = await api('GET', '/api/v1/cdi/status', 3000);
      setArmed(st);
      $conn.textContent = 'Connected'; $conn.className = 'pill ok';
      if (cdiWatch) cdiWatch(st);
    } catch (e) {
      $conn.textContent = 'No contact'; $conn.className = 'pill off';
    }
  }
  let cdiWatch = null;     // the CDI screen's listener for status updates
  async function disarm() {
    try { setArmed(await api('POST', '/api/v1/cdi/disarm', 6000)); } catch (e) { /* the dead-man disarms anyway */ }
  }
  document.getElementById('stopAll').addEventListener('click', async () => {
    await disarm();
    if (cdiWatch) cdiWatch(cdi, 'stopped');
  });

  // ---------------------------------------------------------------- navigation
  async function goHome() {
    if (cdi.armed) await disarm();
    cdiWatch = null;
    home();
  }
  $back.addEventListener('click', goHome);

  function home() {
    $back.hidden = true;
    const has = f => !info || (info.features || []).includes(f);
    render(
      h('h1', null, 'What do you want to test?'),
      tile('pickup', 'blue', 'Pickup coil', 'Wire, bend and signal test', () => pickupFlow(), !has('pickup')),
      tile('cdi', 'amber', 'DC-CDI + ignition coil', 'Spark test at several speeds', () => cdiFlow(), !has('cdi')),
      tile('ac', 'grey', 'AC-CDI', 'Coming later', null, true),
      tile('reports', '', 'Saved results', load('reports', []).length + ' saved on this phone', reports),
      tile('settings', 'grey', 'Settings', 'Known-good pickup, engineer mode', settings),
      info ? h('p', { class: 'muted center' }, 'Tester firmware ' + info.fw_version) : null);
  }

  function tile(icon, color, title, sub, go, disabled) {
    return h('button', { class: 'tile', onclick: go, disabled },
      h('div', { class: 'ico ' + color, html: Illus.ICONS[icon] }),
      h('div', { class: 'grow' }, h('div', { class: 't' }, title), h('div', { class: 's' }, sub)),
      disabled ? null : h('span', { class: 'chev' }, '›'));
  }

  function page(stepText, title) {
    $back.hidden = false;
    return [stepText ? h('div', { class: 'steps' }, stepText) : null, title ? h('h1', null, title) : null];
  }

  // ---------------------------------------------------------------- reports
  function saveReport(kind, name, level, items) {
    const list = load('reports', []);
    list.unshift({ t: new Date().toISOString(), kind, name: name || '', level,
      items: items.map(x => ({ title: x.v.title, level: x.v.level, detail: x.v.detail, step: x.step })) });
    save('reports', list.slice(0, 200));
  }
  function reportText(r) {
    const d = new Date(r.t);
    return d.toLocaleString() + ' · ' + r.kind + (r.name ? ' · ' + r.name : '') + ' · ' + r.level.toUpperCase() + '\n' +
      r.items.map(i => '  ' + i.step + ': ' + i.title + (i.detail ? ' (' + i.detail + ')' : '')).join('\n');
  }
  function reports() {
    const list = load('reports', []);
    const out = h('textarea', { class: 'export', readonly: true, hidden: true });
    render(...page(null, 'Saved results'),
      list.length ? null : h('p', { class: 'muted' }, 'Nothing saved yet.'),
      list.map(r => h('div', { class: 'card report ' + r.level },
        h('h2', null, (r.level === 'good' ? '✔ GOOD' : r.level === 'bad' ? '✖ BAD' : '! CHECK') + ' · ' + r.kind),
        h('p', { class: 'muted' }, new Date(r.t).toLocaleString() + (r.name ? ' · ' + r.name : '')),
        r.items.map(i => h('p', null, i.step + ': ' + i.title)))),
      list.length ? btn('Show as text (to copy)', () => { out.hidden = false; out.value = list.map(reportText).join('\n\n'); out.focus(); out.select(); }, 'secondary') : null,
      out,
      list.length ? h('button', { class: 'link', onclick: () => { if (confirm('Delete all saved results on this phone?')) { save('reports', []); reports(); } } }, 'Delete all') : null);
  }

  // ---------------------------------------------------------------- settings
  function settings() {
    const eng = h('input', { type: 'checkbox', checked: prefs.engineer,
      onchange: e => { prefs.engineer = e.target.checked; save('engineer', prefs.engineer); } });
    const ref = refs.pickup;
    render(...page(null, 'Settings'),
      h('div', { class: 'card' }, h('label', { class: 'switch' },
        h('span', null, h('b', null, 'Engineer mode'), h('br'), h('span', { class: 'muted' }, 'Show technical numbers and manual controls')), eng)),
      h('div', { class: 'card' }, h('h2', null, 'Known-good pickup'),
        ref ? h('p', null, (ref.name || 'unnamed') + ': ' + L.ohms(ref.ohms) + (ref.first ? ', pulse starts ' + (ref.first === 'pos' ? 'positive' : 'negative') : '') +
          (ref.area_vms ? ', strength ' + ref.area_vms.toFixed(2) + ' V·ms' : ''))
          : h('p', { class: 'muted' }, 'None saved. After testing a good pickup, press "Save as known-good" on the result.'),
        ref ? btn('Forget it', () => { delete refs.pickup; save('refs', refs); settings(); }, 'secondary') : null),
      prefs.engineer ? h('div', { class: 'card' }, h('h2', null, 'Clip zero (J6)'),
        h('p', { class: 'muted' }, 'Short the two J6 clips together, then press.'),
        btn('Zero the clips', async e => {
          const b = e.target; b.disabled = true;
          try { const r = await api('POST', '/api/v1/calibrate/zero', 10000); b.textContent = 'Stored: ' + r.lead_ohms + ' Ω'; }
          catch (err) { b.textContent = L.plainError(err.message); }
        }, 'secondary')) : null,
      prefs.engineer ? h('div', { class: 'card' }, h('h2', null, 'J7 signal log'),
        h('p', { class: 'muted' }, 'Records every pulse on J7 for 30 s (peaks, lengths, times), e.g. a spinning pickup rig.'),
        btn('Open', () => j7Log(), 'secondary')) : null,
      h('div', { class: 'card' }, h('h2', null, 'Tester'),
        info ? h('p', { class: 'muted' }, 'Firmware ' + info.fw_version + ' · ' + info.ip + ' · up ' + info.uptime_s + ' s')
          : h('p', { class: 'muted' }, 'Not connected')));
  }

  // ---------------------------------------------------------------- pickup coil: one hub, three tests in any order
  // The CH-PU self-test needs J7 empty. The firmware runs it at power-up; the app repeats it quietly when the hub
  // opens if it has not passed, so the user only hears about it when it fails.
  let puReady = null;             // true / false / null (not known)
  let puCheck = null;             // the self-test in flight
  function checkPickupInput(force) {
    if (puCheck) return puCheck;
    if (puReady === true && !force) return Promise.resolve(true);
    puCheck = api('POST', '/api/v1/pickup/selftest', 15000)
      .then(s => { puReady = L.selfTestVerdict(s).level === 'good'; return puReady; })
      .catch(() => { puReady = false; return false; })
      .finally(() => { puCheck = null; });
    return puCheck;
  }
  const chip = v => h('span', { class: 'chip ' + (v ? v.level : '') }, v ? (v.level === 'good' ? 'GOOD' : v.level === 'bad' ? 'BAD' : 'CHECK') : 'NOT DONE');
  const illus = svg => h('div', { class: 'illus', html: svg });

  function pickupFlow() {
    const st = { name: '', res: null, flex: null, signal: null, cap: null, rawRes: null, rawFlex: null, caps: [], sum: null };

    function hub() {
      const name = h('input', { class: 'name', placeholder: 'Bike / pickup name (optional)', value: st.name,
        oninput: e => { st.name = e.target.value.trim(); } });
      const tests = [
        { jack: 'J6', title: 'Wire check', sub: 'Coil resistance: open, short or wrong', v: st.res, go: () => stepRes() },
        { jack: 'J6', title: 'Bend test', sub: '30 s: finds a broken wire or loose plug', v: st.flex, go: () => stepFlex() },
        { jack: 'J7', title: 'Signal test', sub: '5 swipes: strength and polarity', v: st.signal, go: () => stepSignal() },
      ];
      const ready = h('div');
      render(...page(null, 'Pickup coil'),
        illus(Illus.pickup({ rotor: true, scope: true })),
        name,
        h('p', { class: 'muted' }, 'Unplug the pickup from the bike and clean its plug. Then pick a test, in any order:'),
        tests.map(t => h('button', { class: 'tile', onclick: t.go },
          h('span', { class: 'jack' }, t.jack),
          h('div', { class: 'grow' }, h('div', { class: 't' }, t.title), h('div', { class: 's' }, t.sub)),
          chip(t.v))),
        ready,
        btn('See the result', result, '', !tests.some(t => t.v)),
        h('button', { class: 'link', onclick: goHome }, 'Home'));
      const showReady = () => {
        ready.textContent = '';
        if (puReady === false) add(ready, h('div', { class: 'note warn' },
          h('span', { class: 'grow' }, 'Signal input not ready: unplug everything from ', sock('J7'), ', then check again.'),
          h('button', { class: 'chip', onclick: () => { ready.textContent = ''; add(ready, h('p', { class: 'muted' }, 'Checking the signal input…')); checkPickupInput(true).then(showReady); } }, 'CHECK')));
      };
      showReady();
      (info ? Promise.resolve() : checkConn()).then(() => {   // the tester runs the self-test at power-up: use that first
        if (puReady == null && info && info.pickup_ready != null) puReady = info.pickup_ready;
        return puReady === true ? true : checkPickupInput();
      }).then(() => { if (ready.isConnected) showReady(); });
    }
    const back = () => h('button', { class: 'link', onclick: hub }, '‹ All pickup tests');
    const done = () => btn('Done', hub);

    // J6: resistance
    function stepRes(result, err) {
      render(...page('J6 · Wire check', 'Clip the pickup to J6'),
        illus(Illus.pickup({ dest: 'J6' })),
        h('p', { class: 'muted' }, 'The two pickup wires to the ', sock('J6'), ' clips, either way round.'),
        err ? errorBox(err) : null,
        result ? verdictCard(st.res, st.rawRes) : null,
        result ? done() : null,
        btn(result ? 'Measure again' : 'Measure', measureRes, result ? 'secondary' : ''),
        back());
    }
    async function measureRes() {
      render(...page('J6 · Wire check', 'Measuring…'), busyCard('Reading the coil…'));
      try {
        if (puCheck) await puCheck;                      // the quiet J7 self-check holds the tester for 2 s
        const r = await api('GET', '/api/v1/resistance?range=auto', 10000);
        st.rawRes = r;
        st.res = L.resistanceVerdict(r, refs.pickup);
        stepRes(true);
      } catch (e) { stepRes(false, e); }
    }

    // J6: bend while reading
    function stepFlex(result, err) {
      const secs = 30;
      render(...page('J6 · Bend test', 'Bend the wire for 30 s'),
        illus(Illus.pickup({ dest: 'J6', bend: true })),
        h('p', { class: 'muted' }, 'Keep the pickup on ', sock('J6'), '. Press Start, then bend the wire where it leaves the coil, along the wire and at the plug.'),
        err ? errorBox(err) : null,
        result ? verdictCard(st.flex, st.rawFlex) : null,
        result ? done() : null,
        btn(result ? 'Bend test again' : 'Start', async () => {
          if (puCheck) await puCheck;
          render(...page('J6 · Bend test', 'Bend the wire now'), illus(Illus.pickup({ dest: 'J6', bend: true })), busyCard('Keep bending…', secs));
          try {
            const f = await api('POST', '/api/v1/resistance/flex?seconds=' + secs, (secs + 15) * 1000);
            st.rawFlex = f;
            st.flex = L.flexVerdict(f);
            stepFlex(true);
          } catch (e) { stepFlex(false, e); }
        }, result ? 'secondary' : ''),
        back());
    }

    // J7: signal. The self-test must have passed first (J7 empty); it normally already has.
    async function stepSignal(result, err) {
      if (puReady == null && info && info.pickup_ready != null) puReady = info.pickup_ready;
      if (!result && !err && puReady !== true) {
        render(...page('J7 · Signal test', 'One moment'), busyCard('Checking the signal input…'));
        if (!(await checkPickupInput())) return stepSelfTest();
      }
      const range = h('select', null, ['auto', '5', '20', '100'].map(r => h('option', { value: r }, r === 'auto' ? 'Range: auto' : 'Range: ±' + r + ' V')));
      const load = h('select', null, [['none', 'No load'], ['10k', 'Load 10 kΩ'], ['1k', 'Load 1 kΩ']].map(x => h('option', { value: x[0] }, x[1])));
      const canvas = result && st.cap && st.cap.status === 'ok' ? h('canvas', { class: 'wave' }) : null;
      render(...page('J7 · Signal test', result ? 'Signal' : 'Plug the pickup into J7'),
        result ? null : illus(Illus.pickup({ dest: 'J7', rotor: true, scope: true })),
        result ? null : h('p', { class: 'muted' }, 'Press Start, then swipe a screwdriver tip or a magnet past the face, touching it lightly: ' +
          L.SWIPES + ' swipes, always the same direction.'),
        prefs.engineer ? h('div', { class: 'grid2' }, range, load) : null,
        err ? errorBox(err) : null,
        result ? verdictCard(st.signal, st.caps && st.caps.length ? { swipes: st.caps.map(c => ({ range: c.range, pos_peak: c.pos_peak, neg_peak: c.neg_peak,
          first: c.first, area_pos_vms: c.area_pos_vms, area_neg_vms: c.area_neg_vms, complete: c.complete })),
          summary: st.sum && Object.assign({}, st.sum, { typical: undefined }) } : st.cap) : null,
        canvas,
        result ? done() : null,
        btn(result ? 'Swipe again' : 'Start', () => capture(prefs.engineer ? range.value : 'auto', prefs.engineer ? load.value : 'none'), result ? 'secondary' : ''),
        back());
      if (canvas) drawWave(canvas, st.cap);
    }
    function stepSelfTest(err) {
      render(...page('J7 · Signal test', 'Unplug J7 for a moment'),
        h('div', { class: 'card' }, h('p', { class: 'instr' }, 'Unplug everything from ', sock('J7'), ', then press Check.'),
          h('p', { class: 'muted' }, 'The tester checks its signal input (2 seconds). Then plug the pickup in.')),
        err ? errorBox(err) : null,
        btn('Check', async () => {
          render(...page('J7 · Signal test', 'Checking'), busyCard('Checking the signal input…'));
          if (await checkPickupInput(true)) stepSignal();
          else stepSelfTest(new Error(L.selfTestVerdict(null).detail));
        }),
        back());
    }
    // L.SWIPES captures on one range; the range settles on the first swipe (auto), a clipped swipe moves it up
    async function capture(rangeSel, load) {
      const timeoutS = 15;
      let range = rangeSel === 'auto' ? '5' : rangeSel;
      const tried = [range];
      const caps = [];
      let last = null;
      try {
        for (let tries = 0; caps.length < L.SWIPES && tries < 2 * L.SWIPES + 3; tries++) {
          render(...page('J7 · Signal test', 'Swipe ' + (caps.length + 1) + ' of ' + L.SWIPES),
            illus(Illus.pickup({ dest: 'J7', rotor: true, scope: true })),
            busyCard('Swipe past the pickup now', timeoutS),
            h('div', { class: 'dots' }, '●'.repeat(caps.length) + '○'.repeat(L.SWIPES - caps.length)),
            h('p', { class: 'muted center' }, 'Same direction every time, touching the face lightly.'));
          const c = await api('POST', '/api/v1/pickup/capture?range=' + range + '&load=' + load + '&timeout_s=' + timeoutS, (timeoutS + 10) * 1000);
          last = c;
          if (c.status !== 'ok') break;                     // no swipe in time: judge what there is
          const next = rangeSel === 'auto' ? L.nextRange(c, tried) : null;
          if (next && (c.clipped || !caps.length)) { tried.push(next); range = next; continue; }
          if (!c.clipped) caps.push(c);
        }
        st.caps = caps;
        st.sum = L.swipeSummary(caps);
        st.cap = st.sum ? st.sum.typical : last;
        st.signal = L.swipesVerdict(st.sum, refs.pickup);
        stepSignal(true);
      } catch (e) { stepSignal(false, e); }
    }

    function result() {
      const items = [
        st.res && { step: 'Wire check', v: st.res },
        st.flex && { step: 'Bend test', v: st.flex },
        st.signal && { step: 'Signal test', v: st.signal },
      ].filter(Boolean);
      const level = L.overall(items.map(x => x.v));
      const canRef = level === 'good' && st.rawRes && st.rawRes.status === 'ok';
      render(...page(null, 'Pickup coil result'),
        st.name ? h('p', { class: 'muted' }, st.name) : null,
        h('div', { class: 'result-banner ' + level }, level === 'good' ? 'GOOD' : level === 'bad' ? 'BAD' : 'CHECK'),
        items.map(x => h('div', null, h('div', { class: 'steps' }, x.step), verdictCard(x.v))),
        items.length < 3 ? h('p', { class: 'muted' }, 'Not done: ' + ['Wire check', 'Bend test', 'Signal test'].filter(n => !items.some(x => x.step === n)).join(', ') + '.') : null,
        btn('Save result', e => { saveReport('Pickup coil', st.name, level, items); e.target.disabled = true; e.target.textContent = 'Saved ✔'; }, 'good'),
        canRef ? btn('Save as known-good pickup', e => {
          const sm = st.sum;                               // the strength is kept only from a clean set of swipes
          refs.pickup = { name: st.name, ohms: st.rawRes.ohms, first: sm ? sm.first : null,
            area_vms: sm && sm.n >= L.SWIPES_MIN && sm.spread_pct <= L.AREA_SPREAD_MAX ? sm.area_vms : null };
          save('refs', refs);
          e.target.disabled = true; e.target.textContent = 'Saved as the reference ✔';
        }, 'secondary') : null,
        btn('Test another pickup', pickupFlow, 'secondary'),
        h('button', { class: 'link', onclick: hub }, '‹ Back to the tests'));
    }

    hub();
  }

  function drawWave(canvas, c) {
    const t = (c.wave || {}).t_us || [], v = (c.wave || {}).v || [];
    const dpr = window.devicePixelRatio || 1;
    const W = canvas.clientWidth, H = canvas.clientHeight;
    canvas.width = W * dpr; canvas.height = H * dpr;
    const g = canvas.getContext && canvas.getContext('2d');
    if (!g) return;
    g.scale(dpr, dpr);
    const css = getComputedStyle(document.documentElement);
    const ink = css.getPropertyValue('--muted').trim(), line = css.getPropertyValue('--line').trim(), acc = css.getPropertyValue('--accent').trim();
    if (t.length < 2) return;
    const span = Math.max(...v.map(Math.abs)) * 1.15 || 1;
    const left = 44, bottom = 18, top = 6, w = W - left - 6, hh = H - top - bottom;
    const X = x => left + (x - t[0]) / ((t[t.length - 1] - t[0]) || 1) * w;
    const Y = y => top + (span - y) / (2 * span) * hh;
    g.strokeStyle = line; g.lineWidth = 1;
    g.strokeRect(left, top, w, hh);
    g.beginPath(); g.moveTo(left, Y(0)); g.lineTo(left + w, Y(0)); g.stroke();
    g.fillStyle = ink; g.font = '11px sans-serif';
    g.fillText('+' + span.toFixed(1) + ' V', 2, top + 10);
    g.fillText('0', left - 12, Y(0) + 4);
    g.fillText('−' + span.toFixed(1) + ' V', 2, top + hh);
    g.fillText(((t[t.length - 1] - t[0]) / 1000).toFixed(1) + ' ms', left + w - 44, H - 4);
    g.strokeStyle = acc; g.lineWidth = 2;
    g.beginPath(); g.moveTo(X(t[0]), Y(v[0]));
    for (let i = 1; i < t.length; i++) g.lineTo(X(t[i]), Y(v[i]));
    g.stroke();
  }

  // engineer: every lobe on J7 for 30 s, as text to copy (CDI trigger threshold with a pickup rig)
  function j7Log(res, err, rng) {
    rng = rng || '20';
    const sel = h('select', null, ...[['5', '±5 V'], ['20', '±20 V'], ['100', '±100 V']].map(([k, l]) =>
      h('option', { value: k, selected: k === rng }, l)));
    const parts = [...page('ENGINEER', 'J7 signal log'),
      h('div', { class: 'card' }, h('ol', { class: 'do' },
        h('li', null, 'Only the pickup on J7: nothing else connected to it.'),
        h('li', null, 'Press Start, then spin: start slow and speed up evenly over the 30 s.'))),
      h('label', { class: 'field' }, h('span', null, 'Range'), sel),
      err ? errorBox(err) : null];
    let canvas = null, lobes = [];
    if (res) {
      lobes = (res.csv || '').split('\n').slice(1).filter(Boolean).map(l => l.split(',').map(Number));
      const pos = lobes.filter(x => x[2] > 0).map(x => x[2]), neg = lobes.filter(x => x[2] < 0).map(x => x[2]);
      const text = '# J7 log fw ' + (info ? info.fw_version : '?') + ' range ' + res.range + ' thr ' + res.thr_v + ' V, ' + res.rate_hz +
        ' samples/s, clipped ' + res.clipped + ', dropped ' + res.dropped + '\n' + res.csv;
      const out = h('textarea', { class: 'export', readonly: true });
      out.value = text;
      canvas = h('canvas', { class: 'wave' });
      parts.push(h('div', { class: 'card' },
        h('p', null, lobes.length + ' half-pulses · max +' + (pos.length ? Math.max(...pos).toFixed(2) : '0') + ' V · max −' +
          (neg.length ? Math.abs(Math.min(...neg)).toFixed(2) : '0') + ' V' + (res.clipped ? ' · CLIPPED: use a higher range' : '')),
        canvas, h('p', { class: 'muted' }, 'Copy all the text below and send it to the engineer.'), out,
        btn('Select all text', () => { out.focus(); out.select(); out.setSelectionRange(0, out.value.length); }, 'secondary')));
    }
    parts.push(btn(res ? 'Log again' : 'Start (30 s)', async () => {
      const r = sel.value;
      render(...page('ENGINEER', 'J7 signal log'), busyCard('Recording J7… spin the rig now', 30));
      try { j7Log(await api('POST', '/api/v1/pickup/log?range=' + r + '&seconds=30&thr_v=0.3', 60000), null, r); }
      catch (e) { j7Log(null, e, r); }
    }), h('button', { class: 'link', onclick: settings }, 'Back to settings'));
    render(...parts);
    if (canvas) {                                  // one stem per half-pulse: peak against time
      const t = [], v = [];
      for (const x of lobes) { const tu = x[3] * 1000; t.push(tu, tu, tu); v.push(0, x[2], 0); }
      if (t.length) drawWave(canvas, { wave: { t_us: t, v } });
    }
  }

  // ---------------------------------------------------------------- DC-CDI + coil spark test
  const SAFETY_VALID_MS = 12 * 3600 * 1000;     // the safety checklist is asked again after this
  function cdiFlow() {
    const st = { name: '', plan: L.sparkStart(), stopped: false };

    // one screen: wiring picture, name, and the safety checklist (asked once a day, then shown as done)
    function start() {
      const fresh = Date.now() - load('safetyAt', 0) < SAFETY_VALID_MS;
      const name = h('input', { class: 'name', placeholder: 'Bike / CDI name (optional)', value: st.name,
        oninput: e => { st.name = e.target.value.trim(); } });
      const items = [
        'Spark plug inside a closed, non-metal box, at least 30 cm from the tester and the phone.',
        '12 V supply current limit 1–2 A (or a battery with a 5 A fuse).',
        'Tester powered from a power bank or charger, NOT a laptop USB.',
        'ARM switch OFF while connecting wires.',
        'Nobody touches the CDI, coil or plug wires while testing.',
      ];
      const boxes = items.map(() => h('input', { type: 'checkbox', onchange: upd }));
      const go = btn('Next: switch on', () => { if (!fresh) save('safetyAt', Date.now()); armStep(); }, '', !fresh);
      function upd() { go.disabled = !boxes.every(x => x.checked); }
      const at = new Date(load('safetyAt', 0));
      render(...page(null, 'DC-CDI spark test'),
        illus(Illus.cdi()),
        name,
        h('details', { class: 'how', open: !fresh },
          h('summary', null, 'How to connect (everything OFF)'),
          h('ol', { class: 'do' },
            h('li', null, 'CDI ', h('b', null, '+12 V'), ' → ', sock('J3 +'), ', CDI ', h('b', null, 'ground'), ' → ', sock('J3 −'), '.'),
            h('li', null, 'CDI ', h('b', null, 'pickup input'), ' → ', sock('J5.1'), '. ', sock('J5.3'), ' → CDI ground only if the CDI has a second pickup pin.'),
            h('li', null, sock('J5.2'), ' only if the CDI has a kill wire.'),
            h('li', null, 'CDI output → coil. Coil and plug ground → CDI ground. Plug in the closed box.'),
            h('li', null, '12 V supply → ', sock('J1'), '.'))),
        fresh
          ? h('div', { class: 'note' }, h('span', { class: 'grow' }, '✔ Safety checklist done today at ' +
              at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })),
            h('button', { class: 'chip', onclick: () => { save('safetyAt', 0); start(); } }, 'REVIEW'))
          : h('div', { class: 'card' }, h('h2', null, 'Safety first'), items.map((t, i) => h('label', { class: 'tick' }, boxes[i], h('span', null, t)))),
        go,
        h('button', { class: 'link', onclick: goHome }, 'Home'));
    }

    function armStep(err) {
      render(...page(st.name || null, 'Switch on'),
        h('div', { class: 'card' }, h('ol', { class: 'do' },
          h('li', null, 'Turn the 12 V supply ON.'),
          h('li', null, 'Turn the ', h('b', null, 'ARM switch ON'), '.'),
          h('li', null, 'Keep your hands away, then press the button below.'))),
        err ? errorBox(err) : null,
        btn('Switch on the CDI power', async () => {
          render(...page(st.name || null, 'Switch on'), busyCard('Safety check and switching on…'));
          try {
            setArmed(await api('POST', '/api/v1/cdi/arm', 20000));
            cdiWatch = watch;
            st.plan = L.sparkStart();
            prefs.engineer ? manual() : nextRun();
          } catch (e) { armStep(e); }
        }, 'danger'),
        h('button', { class: 'link', onclick: start }, '‹ Wiring and safety'));
    }

    // status updates while armed: the rail dropped or STOP was pressed
    function watch(s, why) {
      if (why === 'stopped' || !s.armed) {
        cdiWatch = null;
        stoppedScreen(why === 'stopped' ? null : s.last_disarm);
      }
    }
    function stoppedScreen(reason) {
      render(...page(null, 'Stopped'),
        h('div', { class: 'verdict check' }, h('div', { class: 'big' }, 'CDI power is OFF'),
          h('p', null, reason ? 'Reason: ' + plainDisarm(reason) : 'You pressed STOP.')),
        discharge(),
        btn('Start again', () => armStep(), 'secondary'),
        st.plan.answers.length ? btn('See the result', result) : null,
        h('button', { class: 'link', onclick: goHome }, 'Home'));
    }
    function plainDisarm(r) {
      if (r.startsWith('rail dropped')) return 'the ARM switch was turned off or the E-STOP was pressed.';
      if (r.startsWith('app lost')) return 'the phone lost contact with the tester (screen locked or too far away).';
      if (r.startsWith('idle')) return 'nothing happened for 2 minutes.';
      return r;
    }
    function discharge() {
      return h('div', { class: 'card' }, h('b', null, 'Before touching any wire: '),
        'wait 30 seconds, then touch the CDI output to ground through the 10 kΩ / 5 W resistor.');
    }

    async function runOnce(p) {
      const s = await api('POST', '/api/v1/cdi/run?rpm=' + p.rpm + '&pos_us=' + p.pos_us + '&gap_us=' + p.gap_us + '&neg_us=' + p.neg_us +
        '&v_pos=' + p.v_pos + '&v_neg=' + p.v_neg + '&source=' + (p.source || '470') + '&order=' + (p.order || 'pos') + '&seconds=' + p.seconds +
        (p.pattern ? '&pattern=' + p.pattern.split(/[\s,]+/).filter(Boolean).join(',') : ''), 6000);
      for (;;) {                                   // the 1 s dead-man poll also refreshes cdi
        await sleep(700);
        if (!cdi.armed) throw new Error('stopped');
        if (cdi.last_run && cdi.last_run.id === s.run_id) return cdi.last_run;
      }
    }

    async function nextRun(err) {
      const p = L.sparkStep(st.plan);
      if (!p) return result();
      const n = st.plan.answers.length + 1;
      const what = p.rpm + ' RPM' + (p.name === 'gentle' ? '' : ', ' + p.name + ' trigger');
      render(...page('Test ' + n, 'Watch the spark plug'),
        illus(Illus.cdi()),
        err ? errorBox(err) : null,
        busyCard('Running ' + what + '…', p.seconds));
      try {
        const r = await runOnce(p);
        if (r.status === 'disarmed') return;           // watch() shows the stop screen
        ask(p, what, r);
      } catch (e) {
        if (e.message !== 'stopped' && cdi.armed) nextRunError(e);
      }
    }
    function nextRunError(e) {
      render(...page(null, 'Spark test'), errorBox(e), btn('Try again', () => nextRun()), btn('Stop', goHome, 'danger'));
    }
    function ask(p, what, r) {
      render(...page('Test ' + (st.plan.answers.length + 1), 'Did you see sparks?'),
        h('p', { class: 'muted' }, what + (prefs.engineer ? ' · ' + r.events + ' pulses, ' + r.status : '')),
        btn('Yes, steady sparks', () => answer('yes'), 'good'),
        btn('Some sparks missing', () => answer('some'), 'warn'),
        btn('No spark', () => answer('no'), 'danger'),
        h('button', { class: 'link', onclick: () => nextRun() }, 'Run this speed again'));
    }
    function answer(a) {
      st.plan = L.sparkAnswer(st.plan, a);
      nextRun();
    }

    async function result() {
      cdiWatch = null;
      await disarm();
      const v = L.sparkVerdict(st.plan);
      const items = [{ step: 'Spark test', v }];
      render(...page(null, 'CDI + coil result'),
        st.name ? h('p', { class: 'muted' }, st.name) : null,
        h('div', { class: 'result-banner ' + v.level }, v.level === 'good' ? 'GOOD' : v.level === 'bad' ? 'BAD' : 'CHECK'),
        verdictCard(v, st.plan.answers),
        h('div', { class: 'card' }, h('p', { class: 'muted' }, 'A suspect CDI: compare with a good CDI on the same coil. ' +
          'A suspect coil: try it on a good CDI. The part that changes the result is the faulty one.')),
        discharge(),
        btn('Save result', e => { saveReport('DC-CDI + coil', st.name, v.level, items); e.target.disabled = true; e.target.textContent = 'Saved ✔'; }, 'good'),
        btn('Test again (same CDI)', () => { st.plan = L.sparkStart(); armStep(); }, 'secondary'),
        btn('Test another CDI', cdiFlow, 'secondary'),
        h('button', { class: 'link', onclick: goHome }, 'Home'));
    }

    // engineer: manual runs with every parameter, readbacks
    function manual(err, last) {
      const f = (label, key, val) => h('label', { class: 'field' }, h('span', null, label), h('input', { name: key, value: val, inputmode: 'decimal' }));
      const prev = st.manual || { rpm: 600, pos_us: 500, gap_us: 200, neg_us: 300, v_pos: 2, v_neg: 1, source: '470', order: 'pos', seconds: 8 };
      const form = h('div', { class: 'grid2' },
        f('RPM', 'rpm', prev.rpm), f('Seconds (1–30)', 'seconds', prev.seconds),
        f('+ pulse µs', 'pos_us', prev.pos_us), f('gap µs', 'gap_us', prev.gap_us),
        f('− pulse µs', 'neg_us', prev.neg_us), f('Source Ω (100/470/2k2)', 'source', prev.source),
        f('+ amplitude V (0–8)', 'v_pos', prev.v_pos), f('− amplitude V (0–3.3)', 'v_neg', prev.v_neg), f('First pulse (pos/neg)', 'order', prev.order || 'pos'));
      const pat = h('label', { class: 'field' }, h('span', null, 'Pattern (optional, replaces the pulse fields): p = +, n = −, g = 0 V, µs'),
        h('input', { name: 'pattern', value: prev.pattern || '', placeholder: 'p3500 g500 n3500 g500 p3500 g13000 n3500' }));
      const rb = h('pre', { class: 'muted' }, cdi.readback ? JSON.stringify(cdi.readback) : '');
      render(...page('ENGINEER', 'Manual trigger'),
        err ? errorBox(err) : null,
        last ? h('div', { class: 'card' }, h('pre', null, JSON.stringify(last))) : null,
        form, pat,
        btn('Run', async () => {
          const p = {};
          form.querySelectorAll('input').forEach(i => { p[i.name] = i.value.trim(); });
          p.pattern = pat.querySelector('input').value.trim();
          st.manual = p;
          render(...page('ENGINEER', 'Manual trigger'), busyCard('Running ' + p.rpm + ' RPM…', +p.seconds));
          try { manual(null, await runOnce(p)); } catch (e) { if (e.message !== 'stopped' && cdi.armed) manual(e); }
        }, 'danger'),
        btn('Guided spark test', () => { st.plan = L.sparkStart(); nextRun(); }, 'secondary'),
        h('p', { class: 'muted' }, 'Readback (between runs):'), rb);
    }

    start();
  }

  // ---------------------------------------------------------------- start
  window.addEventListener('pagehide', () => { if (cdi.armed && navigator.sendBeacon) navigator.sendBeacon('/api/v1/cdi/disarm'); });
  home();
  checkConn().then(() => { if ($back.hidden) home(); });
  api('GET', '/api/v1/cdi/status', 4000).then(s => { if (s.armed) { setArmed(s); cdiWatch = (x, why) => { if (!x.armed || why) { cdiWatch = null; home(); } }; } }).catch(() => {});
})();
