import 'dart:math';

/// Exponential reconnect back-off with jitter: 1 s, 2 s, 4 s … capped at
/// 30 s (P1-05 R7). Each delay is the base step plus up to [jitter] of it,
/// never below [initial] or above [max].
class Backoff {
  new({this.initial = const Duration(seconds: 1), this.max = const Duration(seconds: 30), this.jitter = 0.2, Random? random})
    : _random = random ?? Random();

  final Duration initial;
  final Duration max;

  /// Fraction of the base step added at random (0.2 = up to +20 %).
  final double jitter;
  final Random _random;

  int _attempt = 0;

  /// Attempts since the last [reset].
  int get attempt => _attempt;

  Duration next() {
    final baseMs = min(max.inMilliseconds, initial.inMilliseconds * pow(2, min(_attempt, 20)).toInt());
    _attempt++;
    final withJitter = baseMs + (baseMs * jitter * _random.nextDouble()).round();
    return Duration(milliseconds: withJitter.clamp(initial.inMilliseconds, max.inMilliseconds));
  }

  void reset() => _attempt = 0;
}
