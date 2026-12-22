// Tests for the web app's verdict logic (firmware/src/www/logic.js). Run: node firmware/tests/www_logic.test.js
const assert = require('assert');
const L = require('../src/www/logic.js');

const tests = {
  'resistance: open, short, normal, unusual'() {
    assert.equal(L.resistanceVerdict({ ok: true, status: 'open', ohms: null }).level, 'bad');
    assert.equal(L.resistanceVerdict({ ok: true, status: 'over_range', ohms: null }).title, 'Wire is broken');
    assert.equal(L.resistanceVerdict({ ok: true, status: 'short', ohms: 0.4 }).title, 'Coil is shorted');
    assert.equal(L.resistanceVerdict({ ok: true, status: 'ok', ohms: 497.6 }).level, 'good');
    assert.equal(L.resistanceVerdict({ ok: true, status: 'ok', ohms: 2400 }).level, 'check');
    assert.equal(L.resistanceVerdict(null).level, 'bad');
  },
  'resistance: compared with the saved good one'() {
    const ref = { ohms: 500 };
    assert.equal(L.resistanceVerdict({ ok: true, status: 'ok', ohms: 540 }, ref).level, 'good');   // +8 %
    assert.equal(L.resistanceVerdict({ ok: true, status: 'ok', ohms: 600 }, ref).level, 'check');  // +20 %
    assert.equal(L.resistanceVerdict({ ok: true, status: 'ok', ohms: 700 }, ref).level, 'bad');    // +40 %
    assert.match(L.resistanceVerdict({ ok: true, status: 'ok', ohms: 600 }, ref).detail, /\+20 %/);
  },
  'flex: pass, breaks, jumps'() {
    assert.equal(L.flexVerdict({ ok: true, verdict: 'pass', events: [] }).level, 'good');
    const br = L.flexVerdict({ ok: true, verdict: 'fail', events: [{ status: 'open' }, { status: 'ok', ohms: 520 }] });
    assert.equal(br.title, 'Wire breaks when bent');
    assert.match(br.detail, /1 time/);
    assert.equal(L.flexVerdict({ ok: true, verdict: 'fail', spread_pct: 4.5, events: [{ status: 'ok' }] }).title, 'Reading jumps when bent');
  },
  'signal: none, weak, reversed, good'() {
    assert.equal(L.signalVerdict({ ok: true, status: 'no_signal' }).title, 'No signal');
    assert.equal(L.signalVerdict({ ok: true, status: 'ok', pos_peak: 0.2, neg_peak: -0.1 }).level, 'check');
    const c = { ok: true, status: 'ok', pos_peak: 1.37, neg_peak: -0.285, first: 'pos' };
    assert.equal(L.signalVerdict(c).level, 'good');
    assert.equal(L.signalVerdict(c, { first: 'neg' }).title, 'Signal is reversed');
    assert.equal(L.signalVerdict(c, { first: 'pos' }).level, 'good');
  },
  'swipes: the area summary ignores the speed'() {
    const cap = (peak, area, first = 'pos') => ({ status: 'ok', clipped: false, pos_peak: peak, neg_peak: -peak / 4, first, area_pos_vms: area, area_neg_vms: area * 0.97 });
    const caps = [cap(0.9, 3.8), cap(2.4, 3.9), cap(1.5, 3.7), cap(1.1, 3.85), cap(2.0, 3.75)];
    const sm = L.swipeSummary(caps.concat([{ status: 'ok', clipped: true }, { status: 'no_signal' }]));
    assert.equal(sm.n, 5);
    assert.equal(sm.area_vms, 3.8);
    assert.ok(sm.spread_pct < 6);
    assert.equal(sm.first, 'pos');
    assert.equal(L.swipeArea(sm.typical), 3.8);
    assert.equal(L.swipesVerdict(sm).level, 'good');
    assert.equal(L.swipesVerdict(sm, { first: 'pos', area_vms: 3.9 }).level, 'good');
    assert.equal(L.swipesVerdict(sm, { first: 'pos', area_vms: 5.5 }).title, 'Signal a bit weak');
    assert.equal(L.swipesVerdict(sm, { first: 'pos', area_vms: 8 }).level, 'bad');
    assert.equal(L.swipesVerdict(sm, { first: 'pos', area_vms: 2.5 }).level, 'check');
    assert.equal(L.swipesVerdict(sm, { first: 'neg' }).title, 'Signal is reversed');
  },
  'swipes: none, weak, mixed direction, too few, too different'() {
    const cap = (peak, area, first = 'pos') => ({ status: 'ok', pos_peak: peak, neg_peak: -0.1, first, area_pos_vms: area });
    assert.equal(L.swipeSummary([{ status: 'no_signal' }]), null);
    assert.equal(L.swipesVerdict(null).title, 'No signal');
    assert.equal(L.swipesVerdict(L.swipeSummary([cap(0.2, 1), cap(0.25, 1), cap(0.2, 1)])).title, 'Weak signal');
    assert.equal(L.swipesVerdict(L.swipeSummary([cap(1, 3), cap(1, 3, 'neg'), cap(1, 3)])).title, 'Swipes went both ways');
    assert.equal(L.swipesVerdict(L.swipeSummary([cap(1, 3), cap(1, 3)])).title, 'Too few swipes');
    assert.equal(L.swipesVerdict(L.swipeSummary([cap(1, 2), cap(1, 3), cap(1, 4)])).title, 'Swipes too different');
  },
  'auto-range follows the advice and does not bounce'() {
    const cap = (range, advice) => ({ status: 'ok', range, advice });
    assert.equal(L.nextRange(cap('5', 'clipped: use a higher range'), ['5']), '20');
    assert.equal(L.nextRange(cap('20', 'small: use a more sensitive range'), ['5', '20']), null);
    assert.equal(L.nextRange(cap('100', 'small: use a more sensitive range'), ['100']), '20');
    assert.equal(L.nextRange(cap('5', null), ['5']), null);
    assert.equal(L.nextRange({ status: 'no_signal', range: '5' }, ['5']), null);
  },
  'overall verdict'() {
    const g = { level: 'good' }, c = { level: 'check' }, b = { level: 'bad' };
    assert.equal(L.overall([g, g]), 'good');
    assert.equal(L.overall([g, c]), 'check');
    assert.equal(L.overall([c, b, g]), 'bad');
    assert.equal(L.overall([null]), 'check');
  },
  'spark plan: sparks at once, then all speeds'() {
    let s = L.sparkStart();
    assert.equal(L.sparkStep(s).rpm, 600);
    assert.equal(L.sparkStep(s).v_pos, 2);
    s = L.sparkAnswer(s, 'yes');
    assert.deepEqual([1500, 3000, 6000].map(() => { const r = L.sparkStep(s).rpm; s = L.sparkAnswer(s, 'yes'); return r; }), [1500, 3000, 6000]);
    assert.equal(L.sparkStep(s), null);
    assert.equal(L.sparkVerdict(s).level, 'good');
  },
  'spark plan: needs a stronger trigger, drops out at 6000'() {
    let s = L.sparkStart();
    s = L.sparkAnswer(s, 'no');                       // gentle
    s = L.sparkAnswer(s, 'no');                       // digital
    assert.equal(L.sparkStep(s).v_pos, 3.5);
    s = L.sparkAnswer(s, 'yes');                      // medium sparks
    assert.equal(L.sparkStep(s).rpm, 1500);
    assert.equal(L.sparkStep(s).v_pos, 3.5);          // the speeds use the level that worked
    s = L.sparkAnswer(s, 'yes');
    s = L.sparkAnswer(s, 'yes');
    s = L.sparkAnswer(s, 'some');                     // 6000
    const v = L.sparkVerdict(s);
    assert.equal(v.level, 'bad');
    assert.match(v.title, /6000/);
  },
  'spark plan: medium level at all speeds is a check'() {
    let s = L.sparkAnswer(L.sparkAnswer(L.sparkStart(), 'no'), 'no');   // gentle, digital
    for (let i = 0; i < 4; i++) s = L.sparkAnswer(s, 'yes');
    assert.equal(L.sparkStep(s), null);
    assert.equal(L.sparkVerdict(s).level, 'check');
  },
  'spark plan: no spark at any level'() {
    let s = L.sparkStart();
    for (let i = 0; i < L.SPARK_LEVELS.length; i++) s = L.sparkAnswer(s, 'no');
    assert.equal(L.sparkStep(s), null);
    assert.equal(L.sparkVerdict(s).title, 'No spark');
    assert.ok(L.SPARK_LEVELS.some(l => l.name === 'reversed' && l.pos_us === 0));   // a negative-only try
  },
  'spark plan: fires only on the flipped (negative-first) pulse'() {
    let s = L.sparkStart();
    for (let i = 0; i < 5; i++) s = L.sparkAnswer(s, 'no');   // gentle, digital, medium, strong, reversed
    const st = L.sparkStep(s);
    assert.equal(st.name, 'flipped');
    assert.equal(st.order, 'neg');
    assert.equal(L.sparkStep(L.sparkStart()).order, 'pos');
    s = L.sparkAnswer(s, 'yes');
    assert.equal(L.sparkStep(s).order, 'neg');                 // the speeds keep the order that worked
    for (let i = 0; i < 3; i++) s = L.sparkAnswer(s, 'yes');
    const v = L.sparkVerdict(s);
    assert.equal(v.level, 'check');
    assert.match(v.detail, /negative first/);
  },
  'spark plan: digital CDI fires on the pickup shape, scaled with speed'() {
    let s = L.sparkAnswer(L.sparkStart(), 'no');             // gentle: nothing
    let st = L.sparkStep(s);
    assert.equal(st.name, 'digital');
    assert.equal(st.pattern.split(',')[0], 'p' + Math.round(3500 * 460 / 600));
    s = L.sparkAnswer(s, 'yes');
    st = L.sparkStep(s);
    assert.equal(st.rpm, 1500);
    assert.equal(st.pattern, L.scalePattern('p3500 g500 n3500 g500 p3500 g13000 n3500', 460 / 1500));
    for (let i = 0; i < 3; i++) s = L.sparkAnswer(s, 'yes');
    const v = L.sparkVerdict(s);
    assert.equal(v.level, 'good');
    assert.match(v.detail, /Digital CDI/);
  },
  'digital pattern fits every speed (tgmath: steps >= 50 us, at most 80 % of the period)'() {
    const lv = L.SPARK_LEVELS.find(l => l.pattern);
    for (const rpm of [L.SPARK_START_RPM, ...L.SPARK_SPEEDS]) {
      const steps = L.scalePattern(lv.pattern, lv.base_rpm / rpm).split(',');
      assert.ok(steps.length <= 16);
      const total = steps.reduce((a, t) => a + +t.slice(1), 0);
      assert.ok(total <= 0.8 * 60e6 / rpm, rpm + ' rpm: ' + total);
      for (const t of steps) assert.ok(/^[png]\d+$/.test(t) && (t[0] === 'g' || +t.slice(1) >= 50), t);
    }
  },
  'spark levels stay inside the firmware limits (tgmath)'() {
    for (const lv of L.SPARK_LEVELS) {
      assert.ok(lv.v_pos >= 0 && lv.v_pos <= 8.0 && lv.v_neg >= 0 && lv.v_neg <= 3.3, lv.name);
      for (const w of [lv.pos_us, lv.neg_us]) assert.ok(w === 0 || w >= 50, lv.name);
      assert.ok([undefined, 'pos', 'neg'].includes(lv.order) && [undefined, '100', '470', '2k2'].includes(lv.source), lv.name);
      const period = 60e6 / L.SPARK_SPEEDS[L.SPARK_SPEEDS.length - 1];
      assert.ok(lv.pos_us + lv.gap_us + lv.neg_us <= 0.8 * period, lv.name);
    }
  },
  'plain errors'() {
    assert.match(L.plainError('arm failed: armed but the sense lines do not read live: {}'), /ARM switch ON/);
    assert.match(L.plainError('arm failed: 12V_ARMED still charged before arming (CDI capacitors): wait 10 s and try again'), /Wait 10 seconds/);
    assert.match(L.plainError('arm failed: weld check: ARM_SENSE live with K1 open (K1 welded?)'), /Do not continue/);
    assert.match(L.plainError('arm failed: I2C error while arming (MID_SENSE): [Errno 5] EIO'), /safety lines/);
    assert.match(L.plainError('arm failed: weld check: MID_SENSE stayed dead with Q2 on (Q2, U103 or R114?)'), /ARM switch ON/);
    assert.match(L.plainError('Load failed'), /CoilTester Wi-Fi/);
    assert.equal(L.ohms(497.63), '497.6 Ω');
    assert.equal(L.ohms(10168), '10.17 kΩ');
  },
};

let failed = 0;
for (const [name, fn] of Object.entries(tests)) {
  try { fn(); console.log('PASS', name); } catch (e) { failed++; console.log('FAIL', name, '\n ', e.message); }
}
console.log(`\n${Object.keys(tests).length - failed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
