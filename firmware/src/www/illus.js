// SPARKBENCH illustrations: inline SVG drawings (no files, no internet). Animations are CSS (app.css: .ill-*),
// so they stop for phones that ask for reduced motion. Each function returns an SVG string.
(function (root) {
  'use strict';

  const DEFS = '<defs>' +
    '<linearGradient id="gMetal" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e3e7ec"/><stop offset="1" stop-color="#8d97a2"/></linearGradient>' +
    '<linearGradient id="gBody" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4a5058"/><stop offset=".45" stop-color="#25292e"/><stop offset="1" stop-color="#121417"/></linearGradient>' +
    '<linearGradient id="gPole" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#f4f6f8"/><stop offset="1" stop-color="#9aa4ae"/></linearGradient>' +
    '<radialGradient id="gRotor" cx=".5" cy=".5" r=".5"><stop offset=".8" stop-color="#7c858f"/><stop offset=".96" stop-color="#c4cad1"/><stop offset="1" stop-color="#6b737c"/></radialGradient>' +
    '<linearGradient id="gCoil" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#2b3036"/><stop offset=".35" stop-color="#5b626b"/><stop offset="1" stop-color="#1b1e22"/></linearGradient>' +
    '<linearGradient id="gBoard" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#21524a"/><stop offset="1" stop-color="#143a34"/></linearGradient>' +
    '<radialGradient id="gGlow"><stop offset="0" stop-color="#ffd54a" stop-opacity=".95"/><stop offset="1" stop-color="#ffb020" stop-opacity="0"/></radialGradient>' +
    '</defs>';

  // a connector label like the ones printed on the board
  function jack(x, y, name) {
    const w = 12 + name.length * 8;
    return '<g transform="translate(' + x + ',' + y + ')"><rect x="0" y="0" width="' + w + '" height="22" rx="5" fill="#1d2733"/>' +
      '<text x="' + w / 2 + '" y="15.5" text-anchor="middle" font-size="13" font-weight="800" fill="#ffb020" font-family="system-ui,sans-serif">' + name + '</text></g>';
  }

  // pickup coil, side view. opts: rotor (flywheel tooth sweeping past), scope (pulse trace), dest ('J6' | 'J7'), bend (wire swings)
  function pickup(opts) {
    opts = opts || {};
    let s = '<svg viewBox="0 0 340 190" class="ill" role="img" aria-label="Pickup coil">' + DEFS;
    if (opts.rotor) {
      // flywheel rim (centre off the left edge) with one raised tooth (the reluctor) that passes the pole face
      s += '<g class="ill-rotor" style="transform-origin:-70px 110px">' +
        '<circle cx="-70" cy="110" r="140" fill="url(#gRotor)"/>' +
        '<circle cx="-70" cy="110" r="126" fill="none" stroke="#5f6770" stroke-width="2" stroke-dasharray="4 7" opacity=".6"/>' +
        '<rect x="66" y="96" width="14" height="28" rx="3" fill="#c9ced4" stroke="#6b737c"/>' +
        '</g>' +
        '<circle class="ill-flash" cx="84" cy="110" r="22" fill="url(#gGlow)"/>';
    }
    // mounting bracket with two holes
    s += '<path d="M120 150 h170 a10 10 0 0 1 10 10 v4 a10 10 0 0 1 -10 10 h-170 a10 10 0 0 1 -10 -10 v-4 a10 10 0 0 1 10 -10z" fill="url(#gMetal)" stroke="#7d868f"/>' +
      '<circle cx="138" cy="162" r="6" fill="#3b4148"/><circle cx="272" cy="162" r="6" fill="#3b4148"/>';
    // moulded body with a parting line and a pole piece facing the rotor
    s += '<rect x="112" y="80" width="150" height="72" rx="12" fill="url(#gBody)"/>' +
      '<rect x="112" y="80" width="150" height="10" rx="5" fill="#ffffff" opacity=".07"/>' +
      '<path d="M128 140 h118" stroke="#000" opacity=".35"/>' +
      '<rect x="86" y="96" width="32" height="28" rx="3" fill="url(#gPole)" stroke="#7d868f"/>' +
      '<rect x="86" y="96" width="5" height="28" fill="#c6ccd2"/>';
    // the lead: a black sleeve, then two wires (blue/yellow and green/white like most Indian bikes)
    const end = opts.dest ? { x: 300, y: 40 } : { x: 300, y: 34 };
    s += '<g class="' + (opts.bend ? 'ill-swing' : '') + '" style="transform-origin:262px 112px">' +
      '<path d="M262 112 C292 112 296 84 300 60" stroke="#15181b" stroke-width="11" fill="none" stroke-linecap="round"/>' +
      '<path d="M297 62 C300 52 296 ' + (end.y + 8) + ' ' + (end.x - 6) + ' ' + end.y + '" stroke="#2a6fd6" stroke-width="4" fill="none" stroke-linecap="round"/>' +
      '<path d="M297 62 C300 52 296 ' + (end.y + 8) + ' ' + (end.x - 6) + ' ' + end.y + '" stroke="#f2c230" stroke-width="4" stroke-dasharray="3 6" fill="none"/>' +
      '<path d="M303 62 C309 50 312 ' + (end.y + 8) + ' ' + (end.x + 8) + ' ' + end.y + '" stroke="#2e9b56" stroke-width="4" fill="none" stroke-linecap="round"/>';
    if (opts.dest) {
      s += '<circle cx="' + (end.x - 6) + '" cy="' + end.y + '" r="3.5" fill="#c0392b"/><circle cx="' + (end.x + 8) + '" cy="' + end.y + '" r="3.5" fill="#222"/>';
    } else {
      s += '<rect x="' + (end.x - 14) + '" y="' + (end.y - 22) + '" width="30" height="22" rx="4" fill="#eceae3" stroke="#a9a59a"/>' +
        '<rect x="' + (end.x - 8) + '" y="' + (end.y - 17) + '" width="6" height="10" rx="1" fill="#8b877d"/><rect x="' + (end.x + 3) + '" y="' + (end.y - 17) + '" width="6" height="10" rx="1" fill="#8b877d"/>';
    }
    s += '</g>';
    if (opts.dest) s += jack(end.x - 16, end.y - 34, opts.dest);
    if (opts.bend) s += '<text x="268" y="140" font-size="12" fill="currentColor" opacity=".7" font-family="system-ui,sans-serif">bend here</text>';
    if (opts.scope) {
      // small scope screen: the pulse appears as the tooth passes
      s += '<g transform="translate(120,8)"><rect width="116" height="56" rx="8" fill="#0f1720" stroke="#2c3743"/>' +
        '<path d="M8 28 H108" stroke="#2c3743"/>' +
        '<path class="ill-trace" d="M8 28 H44 C50 28 52 6 58 6 C64 6 64 28 68 28 C72 28 74 44 82 44 C90 44 92 28 98 28 H108" stroke="#4ade80" stroke-width="2.5" fill="none" pathLength="100"/>' +
        '</g>';
    }
    return s + '</svg>';
  }

  // DC-CDI test wiring: tester (J1, J3, J5) -> CDI -> ignition coil -> plug in a closed box
  function cdi() {
    const t = (x, y, txt, a, c) => '<text x="' + x + '" y="' + y + '" font-size="' + (c || 10.5) + '" ' + (a ? 'text-anchor="' + a + '" ' : '') +
      'fill="currentColor" font-family="system-ui,sans-serif">' + txt + '</text>';
    let s = '<svg viewBox="0 0 360 236" class="ill" role="img" aria-label="DC-CDI test wiring">' + DEFS;
    // tester board
    s += '<rect x="6" y="30" width="96" height="150" rx="10" fill="url(#gBoard)"/>' +
      '<text x="54" y="50" text-anchor="middle" font-size="10" font-weight="800" fill="#ffb020" letter-spacing=".08em" font-family="system-ui,sans-serif">SPARKBENCH</text>' +
      '<circle cx="20" cy="166" r="3" fill="#ffb020"/>';
    const term = (y, lbl) => '<rect x="88" y="' + (y - 7) + '" width="16" height="14" rx="3" fill="#d7dbe0" stroke="#7d868f"/>' +
      '<text x="82" y="' + (y + 3.5) + '" text-anchor="end" font-size="10" fill="#e8f2ef" font-family="system-ui,sans-serif">' + lbl + '</text>';
    s += term(70, 'J3 +') + term(88, 'J3 −') + term(122, 'J5.1') + term(140, 'J5.2') + term(158, 'J5.3');
    // 12 V supply into J1
    s += '<rect x="14" y="196" width="58" height="30" rx="5" fill="#2b3036"/><rect x="20" y="190" width="10" height="6" fill="#c0392b"/><rect x="56" y="190" width="10" height="6" fill="#444"/>' +
      '<text x="43" y="216" text-anchor="middle" font-size="11" font-weight="700" fill="#fff" font-family="system-ui,sans-serif">12 V</text>' +
      '<path d="M25 190 V176" stroke="#d63b2f" stroke-width="3"/><path d="M61 190 V176" stroke="#333" stroke-width="3"/>' + t(76, 194, 'J1');
    // CDI box
    s += '<rect x="150" y="52" width="76" height="120" rx="10" fill="url(#gBody)"/>' +
      '<text x="188" y="114" text-anchor="middle" font-size="13" font-weight="800" fill="#e6e8ea" font-family="system-ui,sans-serif">DC-CDI</text>';
    const pin = y => '<rect x="144" y="' + (y - 4) + '" width="8" height="8" rx="2" fill="#c9ced4"/>';
    s += pin(70) + pin(88) + pin(140) + pin(122) + '<rect x="224" y="96" width="8" height="8" rx="2" fill="#c9ced4"/>';
    // wires: +12 red, ground black, trigger yellow, kill and J5.3 dashed (only if needed)
    s += '<path d="M104 70 H144" stroke="#d63b2f" stroke-width="3.5"/>' + t(124, 64, '+12 V', 'middle', 9.5) +
      '<path d="M104 88 H144" stroke="#2f343a" stroke-width="3.5"/>' + t(124, 83, 'ground', 'middle', 9.5) +
      '<path d="M104 122 H144" stroke="#e0b020" stroke-width="3.5"/>' + t(124, 117, 'pickup in', 'middle', 9.5) +
      '<path d="M104 140 H144" stroke="#8b95a0" stroke-width="2.5" stroke-dasharray="4 4"/>' + t(124, 136, 'kill (if any)', 'middle', 8.5) +
      '<path d="M104 158 H120 V178 H188 V172" stroke="#8b95a0" stroke-width="2" stroke-dasharray="3 4" fill="none"/>' +
      t(196, 192, 'J5.3: only for a 2-pin pickup input', 'middle', 8.5);
    // ignition coil
    s += '<path d="M232 100 H252" stroke="#2e9b56" stroke-width="3.5"/>' +
      '<rect x="252" y="78" width="44" height="64" rx="8" fill="url(#gCoil)"/>' +
      '<rect x="252" y="90" width="44" height="4" fill="#000" opacity=".3"/><rect x="252" y="104" width="44" height="4" fill="#000" opacity=".3"/><rect x="252" y="118" width="44" height="4" fill="#000" opacity=".3"/>' +
      t(274, 158, 'coil', 'middle', 10.5) +
      '<path d="M274 142 V168 H188 V172" stroke="#2f343a" stroke-width="2.5" fill="none"/>' +
      // HV lead to the plug in its closed box
      '<path d="M296 86 C318 86 322 60 326 52" stroke="#c0392b" stroke-width="5" fill="none" stroke-linecap="round"/>' +
      '<rect x="306" y="12" width="48" height="112" rx="8" fill="none" stroke="currentColor" stroke-opacity=".45" stroke-dasharray="5 4"/>' +
      t(330, 138, 'closed box', 'middle', 9.5) +
      '<rect x="320" y="36" width="12" height="18" rx="3" fill="#2b3036"/>' +
      '<rect x="318" y="54" width="16" height="16" fill="#f1efe9" stroke="#b9b4a8"/>' +
      '<rect x="319" y="70" width="14" height="10" fill="#9aa4ae"/>' +
      '<path d="M326 80 V88" stroke="#6b737c" stroke-width="2.5"/><path d="M320 96 H330" stroke="#6b737c" stroke-width="2.5"/>' +
      '<polyline class="ill-spark" points="326,88 323,91 328,92 324,96" fill="none" stroke="#ffd54a" stroke-width="2.2" stroke-linejoin="round"/>' +
      '<circle class="ill-spark" cx="326" cy="92" r="7" fill="url(#gGlow)"/>';
    return s + '</svg>';
  }

  // small icons for the home tiles
  const ICONS = {
    pickup: '<svg viewBox="0 0 40 40"><rect x="9" y="15" width="20" height="12" rx="3" fill="currentColor"/><rect x="4" y="17" width="6" height="8" rx="1" fill="currentColor" opacity=".55"/>' +
      '<path d="M29 21 C35 21 35 12 36 8" stroke="currentColor" stroke-width="2.5" fill="none" stroke-linecap="round"/><rect x="8" y="29" width="22" height="4" rx="2" fill="currentColor" opacity=".55"/></svg>',
    cdi: '<svg viewBox="0 0 40 40"><rect x="5" y="9" width="17" height="22" rx="3" fill="currentColor"/><path d="M22 20 H28" stroke="currentColor" stroke-width="2.5"/>' +
      '<path d="M31 9 L26 21 H31 L28 31 L36 17 H31 L34 9Z" fill="currentColor"/></svg>',
    ac: '<svg viewBox="0 0 40 40"><path d="M4 20 C9 6 14 6 19 20 S29 34 36 20" stroke="currentColor" stroke-width="3" fill="none" stroke-linecap="round"/></svg>',
    reports: '<svg viewBox="0 0 40 40"><rect x="8" y="6" width="24" height="30" rx="4" fill="none" stroke="currentColor" stroke-width="2.6"/>' +
      '<path d="M14 15 H26 M14 21 H26 M14 27 H21" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>',
    settings: '<svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="6" fill="none" stroke="currentColor" stroke-width="2.6"/>' +
      '<path d="M20 4 V10 M20 30 V36 M4 20 H10 M30 20 H36 M8.7 8.7 L13 13 M27 27 L31.3 31.3 M8.7 31.3 L13 27 M27 13 L31.3 8.7" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>',
  };

  root.Illus = { pickup, cdi, ICONS };
})(typeof window !== 'undefined' ? window : globalThis);
