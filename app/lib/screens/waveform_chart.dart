import 'dart:math' as math;

import 'package:flutter/material.dart';

/// Pickup waveform: volts at the J7 terminals (relative to rest) against time in ms. No chart package: a
/// CustomPainter keeps the app free of extra dependencies.
class WaveformChart extends StatelessWidget {
  final List<double> tUs;
  final List<double> v;
  final double? posPeak;
  final double? negPeak;
  const WaveformChart({super.key, required this.tUs, required this.v, this.posPeak, this.negPeak});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return AspectRatio(
      aspectRatio: 16 / 9,
      child: CustomPaint(
        painter: _WavePainter(tUs, v, posPeak, negPeak, cs.primary, cs.onSurfaceVariant, cs.outlineVariant,
            Theme.of(context).textTheme.bodySmall ?? const TextStyle(fontSize: 11)),
      ),
    );
  }
}

class _WavePainter extends CustomPainter {
  final List<double> t, v;
  final double? pos, neg;
  final Color line, text, grid;
  final TextStyle style;
  _WavePainter(this.t, this.v, this.pos, this.neg, this.line, this.text, this.grid, this.style);

  void _label(Canvas c, String s, Offset at, {bool right = false}) {
    final tp = TextPainter(text: TextSpan(text: s, style: style.copyWith(color: text)), textDirection: TextDirection.ltr)
      ..layout();
    tp.paint(c, right ? at - Offset(tp.width, 0) : at);
  }

  @override
  void paint(Canvas canvas, Size size) {
    const left = 44.0, bottom = 20.0, top = 6.0, right = 6.0;
    final w = size.width - left - right, h = size.height - top - bottom;
    final gridPaint = Paint()
      ..color = grid
      ..strokeWidth = 1;
    if (t.length < 2 || v.length != t.length) {
      _label(canvas, 'no waveform', Offset(left + 8, top + h / 2 - 8));
      return;
    }
    var vMax = v.reduce(math.max), vMin = v.reduce(math.min);
    final span = math.max(vMax.abs(), vMin.abs());
    vMax = span == 0 ? 1 : span * 1.1; // symmetric around 0 V, so the polarity is easy to read
    vMin = -vMax;
    final t0 = t.first, t1 = t.last == t.first ? t.first + 1 : t.last;
    Offset p(double ti, double vi) =>
        Offset(left + (ti - t0) / (t1 - t0) * w, top + (vMax - vi) / (vMax - vMin) * h);

    // frame, zero line, value labels
    canvas.drawRect(Rect.fromLTWH(left, top, w, h), gridPaint..style = PaintingStyle.stroke);
    canvas.drawLine(p(t0, 0), p(t1, 0), gridPaint);
    _label(canvas, '${vMax.toStringAsFixed(vMax < 10 ? 2 : 1)} V', Offset(left - 4, top), right: true);
    _label(canvas, '0', Offset(left - 4, p(t0, 0).dy - 7), right: true);
    _label(canvas, '${vMin.toStringAsFixed(vMax < 10 ? 2 : 1)} V', Offset(left - 4, top + h - 14), right: true);
    _label(canvas, '0 ms', Offset(left, top + h + 3));
    _label(canvas, '${((t1 - t0) / 1000).toStringAsFixed(1)} ms', Offset(left + w, top + h + 3), right: true);

    // peaks as dashed guide lines
    for (final pk in [pos, neg]) {
      if (pk == null || pk == 0) continue;
      final y = p(t0, pk).dy;
      for (var x = left; x < left + w; x += 8) {
        canvas.drawLine(Offset(x, y), Offset(math.min(x + 4, left + w), y), gridPaint);
      }
    }

    final path = Path()..moveTo(p(t[0], v[0]).dx, p(t[0], v[0]).dy);
    for (var i = 1; i < t.length; i++) {
      final q = p(t[i], v[i]);
      path.lineTo(q.dx, q.dy);
    }
    canvas.drawPath(
        path,
        Paint()
          ..color = line
          ..strokeWidth = 1.6
          ..style = PaintingStyle.stroke);
  }

  @override
  bool shouldRepaint(_WavePainter old) => old.t != t || old.v != v || old.line != line;
}
