import 'dart:convert';

import 'package:coil_tester/api/tester_api.dart';
import 'package:coil_tester/logic/pickup_range.dart';
import 'package:coil_tester/models/pickup_result.dart';
import 'package:coil_tester/models/resistance_result.dart';
import 'package:coil_tester/screens/pickup_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

// Shapes as sent by firmware 0.2.0 (docs/architecture.md).
Map<String, dynamic> captureJson({String range = '5', String? advice, bool clipped = false, String status = 'ok'}) => {
      'ok': true,
      'status': status,
      'range': range,
      'full_scale_v': 5.05,
      'load': 'none',
      'self_tested': true,
      'pos_peak': 1.37,
      'neg_peak': -0.285,
      'first': 'pos',
      'peak_gap_us': 1080,
      'width_us': 18000,
      'clipped': clipped,
      'advice': advice,
      'rate_hz': 57000,
      'samples': 2050,
      'wave': {
        't_us': [0, 1000, 2000, 3000],
        'v': [0.0, 1.37, -0.285, 0.01]
      },
    };

PickupCapture cap(String range, {String? advice, bool clipped = false, String status = 'ok'}) =>
    PickupCapture.fromJson(captureJson(range: range, advice: advice, clipped: clipped, status: status));

void main() {
  test('parses a capture with its waveform', () {
    final c = cap('5');
    expect(c.hasPulse, isTrue);
    expect(c.posPeak, 1.37);
    expect(c.negPeak, -0.285);
    expect(c.first, 'pos');
    expect(c.tUs, [0, 1000, 2000, 3000]);
    expect(c.v.length, 4);
    expect(cap('100', status: 'no_signal').hasPulse, isFalse);
  });

  test('parses the flex result and its events', () {
    final f = FlexResult.fromJson({
      'ok': true, 'verdict': 'fail', 'seconds': 40, 'count': 300, 'good': 299, 'baseline_ohms': 497.6,
      'min': 497.5, 'max': 520.0, 'mean': 498.0, 'spread_pct': 4.5, 'max_jump_pct': 4.4,
      'events': [
        {'t_ms': 12000, 'status': 'open', 'ohms': null},
        {'t_ms': 12100, 'status': 'ok', 'ohms': 520.0},
      ],
    });
    expect(f.isPass, isFalse);
    expect(f.events.length, 2);
    expect(f.events.first.status, 'open');
    expect(f.events.first.ohms, isNull);
    expect(f.good, 299);
  });

  test('parses the self-test', () {
    final s = PickupSelfTest.fromJson({
      'ok': true, 'pass': true, 'v_bias': 1.6556,
      'results': {
        '100': {'error_pct': 6.5, 'pass': true},
        '20': {'error_pct': 1.4, 'pass': true},
        '5': {'error_pct': 0.55, 'pass': true},
      },
    });
    expect(s.pass, isTrue);
    expect(s.errorPct['20'], 1.4);
    expect(s.rangePass.values.every((p) => p), isTrue);
  });

  test('auto-range follows the advice and does not bounce', () {
    expect(nextPickupRange(cap('100', advice: 'small: use a more sensitive range and flick again')), '20');
    expect(nextPickupRange(cap('20', advice: 'small: use a more sensitive range and flick again')), '5');
    expect(nextPickupRange(cap('5', advice: null)), isNull);
    expect(nextPickupRange(cap('5', advice: 'clipped: use a higher range and flick again', clipped: true)), '20');
    expect(nextPickupRange(cap('5', advice: 'clipped: use a higher range and flick again', clipped: true),
        tried: ['100', '20', '5']), isNull);
    expect(nextPickupRange(cap('100', advice: 'clipped on the highest range: signal too large', clipped: true)),
        isNull);
    expect(nextPickupRange(cap('100', status: 'no_signal')), isNull);
  });

  test('device info lists the firmware features', () {
    final i = DeviceInfo.fromJson({'fw_version': '0.2.0', 'features': ['resistance', 'flex', 'pickup']});
    expect(i.has('pickup'), isTrue);
    expect(DeviceInfo.fromJson({'fw_version': '0.1.0'}).has('pickup'), isFalse);
  });

  testWidgets('capture on a fixed range shows the peaks', (tester) async {
    final calls = <Uri>[];
    final client = MockClient((req) async {
      calls.add(req.url);
      return http.Response(jsonEncode(captureJson()), 200);
    });
    final api = TesterApi('192.168.4.1', client: client);
    final info = DeviceInfo.fromJson({'fw_version': '0.2.0', 'features': ['resistance', 'flex', 'pickup']});
    await tester.pumpWidget(MaterialApp(home: PickupScreen(api: api, info: info)));

    await tester.ensureVisible(find.text('Range: auto'));
    await tester.tap(find.text('Range: auto'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Range: ±5 V').last);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Capture'));
    await tester.tap(find.text('Capture'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 100));

    expect(calls.single.path, '/api/v1/pickup/capture');
    expect(calls.single.queryParameters['range'], '5');
    expect(find.textContaining('+peak +1.370 V'), findsOneWidget);
    expect(find.textContaining('positive first'), findsOneWidget);
  });
}
