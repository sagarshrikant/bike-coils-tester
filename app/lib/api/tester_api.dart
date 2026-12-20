import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/pickup_result.dart';
import '../models/resistance_result.dart';

class TesterApiException implements Exception {
  final String message;
  TesterApiException(this.message);
  @override
  String toString() => message;
}

/// HTTP client for the Pico W tester (API: docs/architecture.md, /api/v1).
class TesterApi {
  final Uri base;
  final http.Client _client;
  static const timeout = Duration(seconds: 6);

  TesterApi(String host, {http.Client? client})
      : base = Uri.parse(host.contains('://') ? host : 'http://$host'),
        _client = client ?? http.Client();

  Future<Map<String, dynamic>> _call(String method, String path,
      [Map<String, String>? query, Duration? wait]) async {
    final uri = base.replace(path: path, queryParameters: query);
    final http.Response res;
    try {
      res = await (method == 'POST' ? _client.post(uri) : _client.get(uri))
          .timeout(wait ?? timeout);
    } catch (e) {
      throw TesterApiException('Cannot reach tester at ${base.host}: $e');
    }
    final Map<String, dynamic> body;
    try {
      body = jsonDecode(res.body) as Map<String, dynamic>;
    } on FormatException {
      throw TesterApiException('Bad response (${res.statusCode})');
    }
    if (res.statusCode != 200 || body['ok'] != true) {
      throw TesterApiException(body['error']?.toString() ?? 'HTTP ${res.statusCode}');
    }
    return body;
  }

  Future<DeviceInfo> info() async =>
      DeviceInfo.fromJson(await _call('GET', '/api/v1/info'));

  Future<ResistanceResult> measureResistance({String range = 'auto'}) async =>
      ResistanceResult.fromJson(
          await _call('GET', '/api/v1/resistance', {'range': range}));

  Future<double> calibrateZero() async =>
      ((await _call('POST', '/api/v1/calibrate/zero'))['lead_ohms'] as num)
          .toDouble();

  /// CH-PU self-test; J7 must be open. Takes a few seconds.
  Future<PickupSelfTest> pickupSelfTest() async => PickupSelfTest.fromJson(
      await _call('POST', '/api/v1/pickup/selftest', null, const Duration(seconds: 20)));

  /// Waits up to [timeoutS] for one pulse on J7 (the user flicks the pickup), then returns it.
  Future<PickupCapture> pickupCapture({String range = '100', String load = 'none', int timeoutS = 15}) async =>
      PickupCapture.fromJson(await _call('POST', '/api/v1/pickup/capture',
          {'range': range, 'load': load, 'timeout_s': '$timeoutS'}, Duration(seconds: timeoutS + 10)));

  /// P2: the tester reads the coil on J6 for [seconds] while the user flexes the lead; returns the summary.
  Future<FlexResult> flexTest({int seconds = 40}) async => FlexResult.fromJson(await _call(
      'POST', '/api/v1/resistance/flex', {'seconds': '$seconds'}, Duration(seconds: seconds + 15)));

  /// CDI spark-test session (fw 0.3.1). The garage UI is the Pico-served web app; these calls are for
  /// engineering use. While armed, poll [cdiStatus] at least every 5 s or the tester disarms (dead-man).
  Future<Map<String, dynamic>> cdiStatus() => _call('GET', '/api/v1/cdi/status');

  Future<Map<String, dynamic>> cdiArm() => _call('POST', '/api/v1/cdi/arm', null, const Duration(seconds: 10));

  Future<Map<String, dynamic>> cdiRun({int rpm = 600, int posUs = 500, int gapUs = 200, int negUs = 300,
          double vPos = 2, double vNeg = 1, String source = '470', String order = 'pos', int seconds = 10}) =>
      _call('POST', '/api/v1/cdi/run', {
        'rpm': '$rpm', 'pos_us': '$posUs', 'gap_us': '$gapUs', 'neg_us': '$negUs',
        'v_pos': '$vPos', 'v_neg': '$vNeg', 'source': source, 'order': order, 'seconds': '$seconds',
      });

  Future<Map<String, dynamic>> cdiStop() => _call('POST', '/api/v1/cdi/stop');

  Future<Map<String, dynamic>> cdiDisarm() => _call('POST', '/api/v1/cdi/disarm', null, const Duration(seconds: 10));

  void close() => _client.close();
}
