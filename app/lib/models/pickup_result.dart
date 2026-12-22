/// CH-PU and P2 results, as returned by the /api/v1 pickup and flex routes (docs/architecture.md).

double? _d(dynamic v) => (v as num?)?.toDouble();

/// One pulse captured on J7 (POST /api/v1/pickup/capture).
class PickupCapture {
  final String status; // ok | no_signal
  final String range; // "100" | "20" | "5" (full scale in volts)
  final double? fullScaleV;
  final String load; // none | 10k | 1k
  final bool? selfTested;
  final double? posPeak;
  final double? negPeak;
  final String? first; // pos | neg
  final int? peakGapUs;
  final int? widthUs;
  final double? areaPosVms; // lobe areas in V·ms (fw 0.3.8): independent of the swipe speed
  final double? areaNegVms;
  final bool? complete; // the pulse was not cut off by the capture window
  final bool clipped;
  final String? advice;
  final int? rateHz;
  final List<double> tUs;
  final List<double> v;
  final DateTime receivedAt;

  PickupCapture({
    required this.status,
    required this.range,
    this.fullScaleV,
    this.load = 'none',
    this.selfTested,
    this.posPeak,
    this.negPeak,
    this.first,
    this.peakGapUs,
    this.widthUs,
    this.areaPosVms,
    this.areaNegVms,
    this.complete,
    this.clipped = false,
    this.advice,
    this.rateHz,
    this.tUs = const [],
    this.v = const [],
    DateTime? receivedAt,
  }) : receivedAt = receivedAt ?? DateTime.now();

  bool get hasPulse => status == 'ok';

  factory PickupCapture.fromJson(Map<String, dynamic> j) {
    final wave = j['wave'] as Map<String, dynamic>? ?? const {};
    return PickupCapture(
      status: j['status'] as String,
      range: j['range'] as String,
      fullScaleV: _d(j['full_scale_v']),
      load: j['load'] as String? ?? 'none',
      selfTested: j['self_tested'] as bool?,
      posPeak: _d(j['pos_peak']),
      negPeak: _d(j['neg_peak']),
      first: j['first'] as String?,
      peakGapUs: (j['peak_gap_us'] as num?)?.toInt(),
      widthUs: (j['width_us'] as num?)?.toInt(),
      areaPosVms: _d(j['area_pos_vms']),
      areaNegVms: _d(j['area_neg_vms']),
      complete: j['complete'] as bool?,
      clipped: j['clipped'] as bool? ?? false,
      advice: j['advice'] as String?,
      rateHz: (j['rate_hz'] as num?)?.toInt(),
      tUs: [for (final x in (wave['t_us'] as List? ?? const [])) (x as num).toDouble()],
      v: [for (final x in (wave['v'] as List? ?? const [])) (x as num).toDouble()],
    );
  }
}

/// CH-PU self-test (POST /api/v1/pickup/selftest), J7 open.
class PickupSelfTest {
  final bool pass;
  final double vBias;
  final Map<String, double> errorPct; // per range
  final Map<String, bool> rangePass;

  PickupSelfTest({required this.pass, required this.vBias, required this.errorPct, required this.rangePass});

  factory PickupSelfTest.fromJson(Map<String, dynamic> j) {
    final res = j['results'] as Map<String, dynamic>? ?? const {};
    return PickupSelfTest(
      pass: j['pass'] as bool? ?? false,
      vBias: _d(j['v_bias']) ?? 0,
      errorPct: {for (final e in res.entries) e.key: _d((e.value as Map)['error_pct']) ?? 0},
      rangePass: {for (final e in res.entries) e.key: (e.value as Map)['pass'] as bool? ?? false},
    );
  }
}

/// One reading that was not ok or moved from the baseline during the flex test.
class FlexEvent {
  final int tMs;
  final String status;
  final double? ohms;
  FlexEvent(this.tMs, this.status, this.ohms);
}

/// P2 flex test (POST /api/v1/resistance/flex).
class FlexResult {
  final String verdict; // pass | fail | no data
  final int seconds;
  final int count;
  final int good;
  final double? baselineOhms;
  final double? minOhms;
  final double? maxOhms;
  final double? meanOhms;
  final double? spreadPct;
  final double? maxJumpPct;
  final List<FlexEvent> events;

  FlexResult({
    required this.verdict,
    required this.seconds,
    required this.count,
    required this.good,
    this.baselineOhms,
    this.minOhms,
    this.maxOhms,
    this.meanOhms,
    this.spreadPct,
    this.maxJumpPct,
    this.events = const [],
  });

  bool get isPass => verdict == 'pass';

  factory FlexResult.fromJson(Map<String, dynamic> j) => FlexResult(
        verdict: j['verdict'] as String? ?? 'no data',
        seconds: (j['seconds'] as num? ?? 0).toInt(),
        count: (j['count'] as num? ?? 0).toInt(),
        good: (j['good'] as num? ?? 0).toInt(),
        baselineOhms: _d(j['baseline_ohms']),
        minOhms: _d(j['min']),
        maxOhms: _d(j['max']),
        meanOhms: _d(j['mean']),
        spreadPct: _d(j['spread_pct']),
        maxJumpPct: _d(j['max_jump_pct']),
        events: [
          for (final e in (j['events'] as List? ?? const []))
            FlexEvent(((e as Map)['t_ms'] as num).toInt(), e['status'] as String, _d(e['ohms'])),
        ],
      );
}
