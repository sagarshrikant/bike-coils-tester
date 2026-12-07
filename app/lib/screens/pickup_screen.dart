import 'dart:async';

import 'package:flutter/material.dart';

import '../api/tester_api.dart';
import '../logic/pickup_range.dart';
import '../models/pickup_result.dart';
import '../models/resistance_result.dart';
import 'waveform_chart.dart';

/// Pickup coil tests: CH-PU self-test, waveform capture with auto-range (P4, P6 with a load), and the
/// P2 flex test on CH-R2. One job at a time: the tester answers "busy" otherwise.
class PickupScreen extends StatefulWidget {
  final TesterApi api;
  final DeviceInfo info;
  const PickupScreen({super.key, required this.api, required this.info});

  @override
  State<PickupScreen> createState() => _PickupScreenState();
}

class _PickupScreenState extends State<PickupScreen> {
  static const _captureS = 15;
  bool _busy = false;
  String? _prompt; // what the user must do right now
  int _countdown = 0;
  Timer? _timer;

  PickupSelfTest? _selfTest;
  String _range = 'auto';
  String _load = 'none';
  PickupCapture? _capture;
  int _flexSeconds = 40;
  FlexResult? _flex;

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  void _startCountdown(int seconds) {
    _timer?.cancel();
    setState(() => _countdown = seconds);
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (!mounted || _countdown <= 1) {
        t.cancel();
        if (mounted) setState(() => _countdown = 0);
        return;
      }
      setState(() => _countdown--);
    });
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() => _busy = true);
    try {
      await action();
    } on TesterApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      _timer?.cancel();
      if (mounted) {
        setState(() {
          _busy = false;
          _prompt = null;
          _countdown = 0;
        });
      }
    }
  }

  Future<void> _runSelfTest() => _run(() async {
        setState(() => _prompt = 'Self-test running: keep J7 open …');
        final r = await widget.api.pickupSelfTest();
        if (mounted) setState(() => _selfTest = r);
      });

  Future<void> _runCapture() => _run(() async {
        var range = _range == 'auto' ? pickupRanges.first : _range;
        final tried = <String>[];
        PickupCapture? best;
        while (true) {
          tried.add(range);
          setState(() => _prompt = tried.length == 1
              ? 'Flick the pickup now (range ±$range V)'
              : 'Flick again (range ±$range V)');
          _startCountdown(_captureS);
          final c = await widget.api.pickupCapture(range: range, load: _load, timeoutS: _captureS);
          if (!mounted) return;
          if (c.hasPulse && !c.clipped) best = c;
          setState(() => _capture = c.clipped && best != null ? best : c);
          final next = _range == 'auto' ? nextPickupRange(c, tried: tried) : null;
          if (next == null) break;
          range = next;
        }
      });

  Future<void> _runFlex() => _run(() async {
        setState(() => _prompt = 'Bend and wiggle the lead and the connector now (coil on J6)');
        _startCountdown(_flexSeconds);
        final r = await widget.api.flexTest(seconds: _flexSeconds);
        if (mounted) setState(() => _flex = r);
      });

  Widget _chip(String text, bool good) => Chip(
        label: Text(text, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
        backgroundColor: good ? Colors.green.shade600 : Colors.red.shade600,
      );

  String _v(double? x) => x == null ? '—' : '${x >= 0 ? '+' : ''}${x.toStringAsFixed(x.abs() < 10 ? 3 : 1)} V';
  String _ms(int? us) => us == null ? '—' : '${(us / 1000).toStringAsFixed(2)} ms';
  String _ohm(double? o) => o == null ? '—' : '${o.toStringAsFixed(2)} Ω';

  Widget _selfTestCard(TextTheme t) => Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('1. Input self-test', style: t.titleMedium),
            const Text('Disconnect the pickup from J7 first. Calibrates the three ranges.'),
            const SizedBox(height: 8),
            Row(children: [
              FilledButton.tonal(onPressed: _busy ? null : _runSelfTest, child: const Text('Run self-test')),
              const SizedBox(width: 12),
              if (_selfTest != null) _chip(_selfTest!.pass ? 'READY' : 'FAULT', _selfTest!.pass),
            ]),
            if (_selfTest != null)
              Text(
                  'V_bias ${_selfTest!.vBias.toStringAsFixed(3)} V · '
                  '${[for (final r in pickupRanges) '±$r V ${_selfTest!.errorPct[r]?.toStringAsFixed(1) ?? '—'} %${_selfTest!.rangePass[r] == true ? '' : ' ✗'}'].join(' · ')}',
                  style: t.bodySmall),
          ]),
        ),
      );

  Widget _captureCard(TextTheme t) {
    final c = _capture;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('2. Waveform (P4) / under load (P6)', style: t.titleMedium),
          const Text('Pickup on J7. Press Capture, then pass a steel tab or a magnet quickly past the pickup tip.'),
          const SizedBox(height: 8),
          Wrap(spacing: 12, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
            DropdownButton<String>(
              value: _range,
              items: [
                const DropdownMenuItem(value: 'auto', child: Text('Range: auto')),
                for (final r in pickupRanges) DropdownMenuItem(value: r, child: Text('Range: ±$r V')),
              ],
              onChanged: _busy ? null : (v) => setState(() => _range = v!),
            ),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'none', label: Text('No load')),
                ButtonSegment(value: '10k', label: Text('10 kΩ')),
                ButtonSegment(value: '1k', label: Text('1 kΩ')),
              ],
              selected: {_load},
              onSelectionChanged: _busy ? null : (s) => setState(() => _load = s.first),
            ),
            FilledButton.icon(
                onPressed: _busy ? null : _runCapture, icon: const Icon(Icons.show_chart), label: const Text('Capture')),
          ]),
          if (_selfTest == null || c?.selfTested == false)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text('Run the self-test first: without it the volts are not calibrated.',
                  style: t.bodySmall?.copyWith(color: Theme.of(context).colorScheme.error)),
            ),
          if (c != null) ...[
            const SizedBox(height: 12),
            if (!c.hasPulse)
              Text('No pulse within $_captureS s on ±${c.range} V. Flick harder or closer, then capture again.',
                  style: t.bodyMedium)
            else ...[
              WaveformChart(tUs: c.tUs, v: c.v, posPeak: c.posPeak, negPeak: c.negPeak),
              const SizedBox(height: 8),
              Text('+peak ${_v(c.posPeak)}   −peak ${_v(c.negPeak)}', style: t.titleMedium),
              Text(
                  '${c.first == 'pos' ? 'positive' : 'negative'} first · peak gap ${_ms(c.peakGapUs)} · '
                  'width ${_ms(c.widthUs)} · range ±${c.range} V · load ${c.load}'
                  '${c.rateHz != null ? ' · ${(c.rateHz! / 1000).toStringAsFixed(0)} kS/s' : ''}',
                  style: t.bodySmall),
              if (c.advice != null) Text(c.advice!, style: t.bodySmall?.copyWith(fontWeight: FontWeight.bold)),
            ],
          ],
        ]),
      ),
    );
  }

  Widget _flexCard(TextTheme t) {
    final f = _flex;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('3. Flex test (P2): open / short / intermittent', style: t.titleMedium),
          const Text('Coil on J6 (resistance clips). Start, then bend the lead where it leaves the coil, '
              'along the wire and at the connector until the time is up.'),
          const SizedBox(height: 8),
          Row(children: [
            DropdownButton<int>(
              value: _flexSeconds,
              items: [for (final s in [20, 40, 60]) DropdownMenuItem(value: s, child: Text('$s s'))],
              onChanged: _busy ? null : (v) => setState(() => _flexSeconds = v!),
            ),
            const SizedBox(width: 12),
            FilledButton.icon(
                onPressed: _busy ? null : _runFlex, icon: const Icon(Icons.gesture), label: const Text('Start flex test')),
          ]),
          if (f != null) ...[
            const SizedBox(height: 8),
            Row(children: [
              _chip(f.isPass ? 'PASS' : 'FAIL', f.isPass),
              const SizedBox(width: 12),
              Expanded(child: Text('spread ${f.spreadPct?.toStringAsFixed(2) ?? '—'} % (limit 2 %)', style: t.titleSmall)),
            ]),
            Text(
                '${f.count} readings, ${f.events.length} events · mean ${_ohm(f.meanOhms)} · '
                'min ${_ohm(f.minOhms)} · max ${_ohm(f.maxOhms)} · largest jump ${f.maxJumpPct?.toStringAsFixed(2) ?? '—'} %',
                style: t.bodySmall),
            for (final e in f.events.take(10))
              Text('  at ${(e.tMs / 1000).toStringAsFixed(1)} s: ${e.status}${e.ohms != null ? ' ${_ohm(e.ohms)}' : ''}',
                  style: t.bodySmall),
          ],
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Pickup coil tests')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            color: cs.errorContainer,
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Text('J7 is for pickup coils only. Never connect a CDI output or an ignition coil to it.',
                  style: TextStyle(color: cs.onErrorContainer, fontWeight: FontWeight.bold)),
            ),
          ),
          if (_busy)
            Card(
              child: ListTile(
                leading: const CircularProgressIndicator(),
                title: Text(_prompt ?? 'Working …'),
                subtitle: _countdown > 0 ? Text('$_countdown s left') : null,
              ),
            ),
          if (widget.info.has('pickup')) ...[_selfTestCard(t), _captureCard(t)],
          if (widget.info.has('flex')) _flexCard(t),
          if (!widget.info.has('pickup') && !widget.info.has('flex'))
            const Padding(
              padding: EdgeInsets.all(16),
              child: Text('This tester firmware has no pickup tests. Update it to 0.2.0 or later.'),
            ),
        ],
      ),
    );
  }
}
