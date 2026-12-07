/// CH-PU auto-range in the app: start on the least sensitive range and follow the firmware's advice
/// (ch-pu-pickup.md, "Auto-range procedure"). Each step needs a new flick, so the screen asks for one.
import '../models/pickup_result.dart';

const pickupRanges = ['100', '20', '5']; // least sensitive first

/// The range for the next capture, or null when this capture is the answer: good, no signal, no better
/// range, or the next range was already tried (small on one range, clipped on the next: keep the unclipped one).
String? nextPickupRange(PickupCapture c, {List<String> tried = const []}) {
  final i = pickupRanges.indexOf(c.range);
  if (i < 0 || !c.hasPulse) return null;
  final advice = c.advice ?? '';
  String? next;
  if (advice.startsWith('small') && i < pickupRanges.length - 1) next = pickupRanges[i + 1];
  if (advice.startsWith('clipped') && i > 0) next = pickupRanges[i - 1];
  if (next == null || tried.contains(next)) return null;
  return next;
}
