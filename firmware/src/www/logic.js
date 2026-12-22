// SPARKBENCH web app: verdicts in plain words (pure functions, tested with node: firmware/tests/www_logic.test.js).
// Each verdict is {level: 'good' | 'check' | 'bad', title, detail}. Limits: docs/test-plan.md and the garage test card.
(function (root) {
  const L = {};

  L.RES_MIN = 50;        // ohms: below this a pickup is suspicious (shorted turns)
  L.RES_MAX = 1000;      // ohms: above this it is suspicious (a joint about to open)
  L.REF_TOL = 0.15;      // a part within 15 % of the saved good one matches
  L.SIGNAL_MIN_V = 0.3;  // a hand swipe below this is too weak to judge

  function v(level, title, detail) { return { level, title, detail: detail || '' }; }

  L.ohms = function (x) {
    if (x == null) return '—';
    return x >= 1000 ? (x / 1000).toFixed(2) + ' kΩ' : x.toFixed(x < 10 ? 2 : 1) + ' Ω';
  };

  // CH-R2 reading of a pickup coil; ref = {ohms} of a known good one of the same model, or null
  L.resistanceVerdict = function (r, ref) {
    if (!r || !r.ok) return v('bad', 'No reading', 'The tester did not answer. Try again.');
    if (r.status === 'open' || r.status === 'over_range')
      return v('bad', 'Wire is broken', 'No connection through the coil (open circuit). Check the clips first, then the wire and the plug.');
    if (r.status === 'short' || r.ohms < 5)
      return v('bad', 'Coil is shorted', 'Almost zero resistance: the coil wire is shorted.');
    if (ref && ref.ohms) {
      const dev = (r.ohms - ref.ohms) / ref.ohms;
      const pct = Math.round(dev * 100);
      if (Math.abs(dev) <= L.REF_TOL)
        return v('good', 'Coil wire is good', L.ohms(r.ohms) + ', matches the good one (' + L.ohms(ref.ohms) + ').');
      return v(Math.abs(dev) > 2 * L.REF_TOL ? 'bad' : 'check', 'Different from the good one',
        L.ohms(r.ohms) + ' is ' + (pct > 0 ? '+' : '') + pct + ' % from the good one (' + L.ohms(ref.ohms) + ').');
    }
    if (r.ohms < L.RES_MIN || r.ohms > L.RES_MAX)
      return v('check', 'Unusual value', L.ohms(r.ohms) + ' is outside the usual ' + L.RES_MIN + '–' + L.RES_MAX +
        ' Ω. Compare with a good pickup of the same model.');
    return v('good', 'Coil wire is good', L.ohms(r.ohms) + ', in the normal range.');
  };

  // P2 flex result
  L.flexVerdict = function (f) {
    if (!f || !f.ok) return v('bad', 'No reading', 'The tester did not answer. Try again.');
    if (f.verdict === 'pass') return v('good', 'Wire stays solid when bent', 'No break or jump while bending.');
    if (f.verdict === 'no data') return v('bad', 'No reading', 'Check that the coil is clipped on.');
    const breaks = (f.events || []).filter(e => e.status !== 'ok').length;
    if (breaks) return v('bad', 'Wire breaks when bent', 'The connection was lost ' + breaks + ' time(s) while bending. Broken wire or loose plug.');
    return v('bad', 'Reading jumps when bent', 'The value moved ' + (f.spread_pct || 0).toFixed(1) + ' % (limit 2 %). Loose strand or connector.');
  };

  // CH-PU self-test
  L.selfTestVerdict = function (s) {
    if (s && s.ok && s.pass) return v('good', 'Tester ready', '');
    return v('bad', 'Tester not ready', 'Unplug everything from J7 and try again. If it stays: clean the board around J7 (flux).');
  };

  // one capture; ref = {first} of a good one, or null
  L.signalVerdict = function (c, ref) {
    if (!c || !c.ok) return v('bad', 'No reading', 'The tester did not answer. Try again.');
    if (c.status !== 'ok') return v('bad', 'No signal', 'Nothing came out of the pickup. Swipe the steel closer and faster, then try again. Still nothing: the pickup is faulty.');
    const peak = Math.max(Math.abs(c.pos_peak || 0), Math.abs(c.neg_peak || 0));
    if (peak < L.SIGNAL_MIN_V) return v('check', 'Weak signal', 'Only ' + peak.toFixed(2) + ' V. Swipe faster and closer, then try again.');
    if (ref && ref.first && c.first && ref.first !== c.first)
      return v('check', 'Signal is reversed', 'The pulse starts the other way round than on the good one: the two wires are swapped, or a different model.');
    return v('good', 'Pickup gives a good signal', '+' + (c.pos_peak || 0).toFixed(2) + ' V / ' + (c.neg_peak || 0).toFixed(2) + ' V.');
  };

  // ---- several swipes (P-a / P-b): the pulse area (V·ms) does not depend on the swipe speed, the peak does
  L.SWIPES = 5;
  L.SWIPES_MIN = 3;            // fewer good swipes than this: no strength judgement
  L.AREA_SPREAD_MAX = 40;      // % between the swipes; above it the swipes were too different (distance, direction)
  L.AREA_LOW_BAD = 0.6;        // area against the known-good one
  L.AREA_LOW_CHECK = 0.8;
  L.AREA_HIGH_CHECK = 1.4;

  const median = a => { const b = a.slice().sort((x, y) => x - y); const m = b.length >> 1; return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; };
  L.swipeArea = c => Math.max(c.area_pos_vms || 0, c.area_neg_vms || 0);   // the larger lobe: robust to a cut-off tail

  // caps: good captures (status ok, not clipped). Returns null when there are none.
  L.swipeSummary = function (caps) {
    const ok = (caps || []).filter(c => c && c.status === 'ok' && !c.clipped);
    if (!ok.length) return null;
    const areas = ok.map(L.swipeArea), peaks = ok.map(c => Math.max(Math.abs(c.pos_peak || 0), Math.abs(c.neg_peak || 0)));
    const area = median(areas);
    const firsts = ok.map(c => c.first).filter(Boolean);
    const first = firsts.length && firsts.every(x => x === firsts[0]) ? firsts[0] : null;
    const pick = ok.reduce((b, c) => Math.abs(L.swipeArea(c) - area) < Math.abs(L.swipeArea(b) - area) ? c : b);
    return { n: ok.length, area_vms: area, spread_pct: area ? (Math.max(...areas) - Math.min(...areas)) / area * 100 : 0,
      peak_max: Math.max(...peaks), first, mixed: firsts.length > 1 && !first, typical: pick };
  };

  // ref = known-good pickup {first, area_vms} or null
  L.swipesVerdict = function (sm, ref) {
    if (!sm) return v('bad', 'No signal', 'Nothing came out of the pickup. Swipe the steel closer and faster, then try again. Still nothing: the pickup is faulty.');
    if (sm.peak_max < L.SIGNAL_MIN_V) return v('check', 'Weak signal', 'Only ' + sm.peak_max.toFixed(2) + ' V. Swipe closer (touch the face lightly), then try again.');
    if (sm.mixed) return v('check', 'Swipes went both ways', 'Swipe in the same direction every time, then try again.');
    if (ref && ref.first && sm.first && ref.first !== sm.first)
      return v('check', 'Signal is reversed', 'The pulse starts the other way round than on the good one: the two wires are swapped, a different model, or you swiped the other way.');
    const strength = 'Strength ' + sm.area_vms.toFixed(2) + ' V·ms (' + sm.n + ' swipes)';
    if (sm.n < L.SWIPES_MIN) return v('check', 'Too few swipes', strength + '. Do at least ' + L.SWIPES_MIN + ' swipes to judge the strength.');
    if (sm.spread_pct > L.AREA_SPREAD_MAX)
      return v('check', 'Swipes too different', strength + ', but they differ by ' + Math.round(sm.spread_pct) + ' %. Swipe at the same distance each time (touching the face lightly) and try again.');
    if (ref && ref.area_vms) {
      const r = sm.area_vms / ref.area_vms, pct = Math.round(r * 100) + ' % of the good one';
      if (r < L.AREA_LOW_BAD) return v('bad', 'Signal too weak', strength + ': ' + pct + '. Weak magnet, damaged pickup face or shorted turns.');
      if (r < L.AREA_LOW_CHECK) return v('check', 'Signal a bit weak', strength + ': ' + pct + '. Check the pickup face for damage or dirt.');
      if (r > L.AREA_HIGH_CHECK) return v('check', 'Signal stronger than the good one', strength + ': ' + pct + '. Probably a different model.');
      return v('good', 'Pickup gives a good signal', strength + ': ' + pct + '.');
    }
    return v('good', 'Pickup gives a signal', strength + '. Save a known-good pickup to compare the strength.');
  };

  // auto-range: start on ±5 V (most hand swipes are 0.5–3 V); next range or null when done
  L.RANGES = ['100', '20', '5'];   // least sensitive first
  L.nextRange = function (c, tried) {
    const i = L.RANGES.indexOf(c.range);
    if (i < 0 || c.status !== 'ok') return null;
    const advice = c.advice || '';
    let next = null;
    if (advice.startsWith('small') && i < L.RANGES.length - 1) next = L.RANGES[i + 1];
    if (advice.startsWith('clipped') && i > 0) next = L.RANGES[i - 1];
    return next && !(tried || []).includes(next) ? next : null;
  };

  L.overall = function (verdicts) {
    const levels = verdicts.filter(Boolean).map(x => x.level);
    if (!levels.length) return 'check';
    if (levels.includes('bad')) return 'bad';
    return levels.includes('check') ? 'check' : 'good';
  };

  // ---- CDI spark test plan (Stage 7). Amplitude ladder first at a low speed, then the speed steps.
  L.SPARK_LEVELS = [
    { name: 'gentle', pos_us: 500, gap_us: 200, neg_us: 300, v_pos: 2, v_neg: 1 },
    // a real pickup shape (the service rig on J7, 2026-12-20): digital DC-CDIs (Hero Splendor type) fire only on this.
    // Steps are scaled with the speed like a real rotor: the widths below are at base_rpm.
    { name: 'digital', pattern: 'p3500 g500 n3500 g500 p3500 g13000 n3500', base_rpm: 460, pos_us: 0, gap_us: 0, neg_us: 0, v_pos: 4, v_neg: 3.3 },
    { name: 'medium', pos_us: 500, gap_us: 200, neg_us: 300, v_pos: 3.5, v_neg: 1.5 },
    { name: 'strong', pos_us: 500, gap_us: 200, neg_us: 300, v_pos: 6, v_neg: 2.5 },
    { name: 'reversed', pos_us: 0, gap_us: 0, neg_us: 600, v_pos: 0, v_neg: 3.3 },
    // pickup wired the other way round: negative half first (single-wire trigger CDIs, 2026-12-20)
    { name: 'flipped', order: 'neg', pos_us: 500, gap_us: 200, neg_us: 300, v_pos: 6, v_neg: 3.3 },
    { name: 'maximum', order: 'neg', pos_us: 1000, gap_us: 200, neg_us: 600, v_pos: 8, v_neg: 3.3, source: '100' },
  ];
  L.SPARK_START_RPM = 600;
  L.SPARK_SPEEDS = [1500, 3000, 6000];
  L.SPARK_SECONDS = 8;

  // state: {level, phase: 'find' | 'speeds' | 'done', speedIndex, answers: [{rpm, level, answer}]}
  L.sparkStart = function () { return { level: 0, phase: 'find', speedIndex: -1, answers: [] }; };

  // the run to do next for this state, or null when finished
  L.sparkStep = function (st) {
    if (st.phase === 'done') return null;
    const lv = L.SPARK_LEVELS[st.level];
    const rpm = st.phase === 'find' ? L.SPARK_START_RPM : L.SPARK_SPEEDS[st.speedIndex];
    const step = Object.assign({ rpm, seconds: L.SPARK_SECONDS, source: '470', order: 'pos' }, lv);
    if (lv.pattern) step.pattern = L.scalePattern(lv.pattern, lv.base_rpm / rpm);
    return step;
  };

  // "p3500 g500 n3500" times k (pulses at least 60 us, gaps at least 1 us), comma separated for the URL
  L.scalePattern = function (text, k) {
    return text.split(/[\s,]+/).filter(Boolean).map(t => {
      const us = Math.round(+t.slice(1) * k);
      return t[0] + Math.max(t[0] === 'g' ? 1 : 60, us);
    }).join(',');
  };

  // answer: 'yes' (steady sparks), 'some' (some missing), 'no'
  L.sparkAnswer = function (st, answer) {
    const step = L.sparkStep(st);
    const s = { level: st.level, phase: st.phase, speedIndex: st.speedIndex,
      answers: st.answers.concat([{ rpm: step.rpm, level: L.SPARK_LEVELS[st.level].name, answer }]) };
    if (s.phase === 'find') {
      if (answer === 'no') {
        if (s.level < L.SPARK_LEVELS.length - 1) s.level++; else s.phase = 'done';
      } else { s.phase = 'speeds'; s.speedIndex = 0; }
    } else if (answer !== 'yes' || s.speedIndex >= L.SPARK_SPEEDS.length - 1) {
      s.phase = 'done';
    } else {
      s.speedIndex++;
    }
    return s;
  };

  L.sparkVerdict = function (st) {
    const a = st.answers;
    if (!a.length) return v('check', 'Not tested', '');
    if (!a.some(x => x.answer !== 'no'))
      return v('bad', 'No spark', 'No spark even with the strongest trigger. The CDI is faulty, or the coil: try the coil on a good CDI.');
    const lastBad = a.filter(x => x.answer !== 'yes' && x.rpm !== L.SPARK_START_RPM).pop();
    if (lastBad)
      return v('bad', 'Spark drops out at ' + lastBad.rpm + ' RPM', 'The spark is ' + (lastBad.answer === 'no' ? 'gone' : 'missing now and then') + ' at higher speed.');
    const first = a.find(x => x.answer !== 'no');
    const lv = L.SPARK_LEVELS.find(x => x.name === first.level) || {};
    if (first.level === 'digital')
      return v('good', 'Steady spark at all speeds', 'Sparks from ' + L.SPARK_START_RPM + ' to ' + L.SPARK_SPEEDS[L.SPARK_SPEEDS.length - 1] +
        ' RPM. Digital CDI: it fires on the pickup-shaped trigger (normal for this type).');
    const note = first.level === 'gentle' ? '' : lv.order === 'neg'
      ? ' Fires on the reversed pulse (negative first, ' + first.level + ' trigger): note this for this CDI model.'
      : ' Needed a ' + first.level + ' trigger to start: the CDI input is less sensitive than usual.';
    return v(first.level === 'gentle' ? 'good' : 'check', 'Steady spark at all speeds', 'Sparks from ' + L.SPARK_START_RPM + ' to ' +
      L.SPARK_SPEEDS[L.SPARK_SPEEDS.length - 1] + ' RPM.' + note);
  };

  // plain words for errors from the tester
  L.plainError = function (msg) {
    msg = msg || '';
    if (msg.includes('arm failed') && msg.includes('sense lines do not read live'))
      return 'The 12 V did not switch on. Is the 12 V supply on and the ARM switch ON?';
    if (msg.includes('I2C error while arming'))
      return 'The tester could not read its safety lines. Press Switch on again; if it keeps happening, tell the engineer.';
    if (msg.includes('MID_SENSE stayed dead'))      // Q2 did not switch: no 12 V or the ARM switch is off (or Q2 failed)
      return 'The 12 V did not switch on. Is the 12 V supply on and the ARM switch ON? If both are on, tell the engineer.';
    if (msg.includes('weld check'))
      return 'Safety check failed (relay or switch fault). Do not continue; tell the engineer: ' + msg;
    if (msg.includes('still charged'))
      return 'The CDI is still charged from the last test. Wait 10 seconds and press Switch on again.';
    if (msg.includes('live before arming')) return 'Safety check failed: 12 V is on before arming. Do not continue; tell the engineer.';
    if (msg.includes('disarm first')) return 'The spark test is still switched on. Stop it first.';
    if (msg.includes('busy')) return 'The tester is busy with another test. Wait a moment.';
    if (msg.includes('timeout') || msg.includes('network') || msg.includes('Failed to fetch') || msg.includes('Load failed'))
      return 'No contact with the tester. Is the phone on the CoilTester Wi-Fi, close to the box?';
    return msg;
  };

  if (typeof module !== 'undefined') module.exports = L;
  else root.Logic = L;
})(this);
