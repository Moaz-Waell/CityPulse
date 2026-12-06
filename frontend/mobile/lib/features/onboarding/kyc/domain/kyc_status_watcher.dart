import 'dart:async';

import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/status_poll_policy.dart';

/// Polls `GET /kyc/status` on [policy]'s cadence until the status is final
/// (`VERIFIED`/`REJECTED`) or [stop] is called. [poke] (a KYC push arrived)
/// cuts the current wait short and polls at once (P2-05 R6).
///
/// Errors of one poll are reported through [onError] and polling goes on.
class KycStatusWatcher {
  new({
    required this.fetch,
    required this.onResult,
    this.onError,
    this.policy = const StatusPollPolicy(),
    this.delay = _delay,
    this.now = _now,
  });

  final Future<KycStatusResult> Function() fetch;
  final void Function(KycStatusResult result) onResult;
  final void Function(Object error)? onError;
  final StatusPollPolicy policy;
  final Future<void> Function(Duration) delay;
  final DateTime Function() now;
  DateTime? _startedAt;

  static DateTime _now() => DateTime.now().toUtc();
  static Future<void> _delay(Duration d) => Future<void>.delayed(d);

  bool _running = false;
  Completer<void>? _wake;
  bool _pokePending = false;

  bool get running => _running;

  static bool isFinal(KycStatus s) => s == KycStatus.verified || s == KycStatus.rejected;

  /// Starts the loop (no-op if running). Completes when it stops.
  Future<void> start() async {
    if (_running) return;
    _running = true;
    _startedAt = now();
    _pokePending = false;
    while (_running) {
      try {
        final result = await fetch();
        if (!_running) break;
        onResult(result);
        if (isFinal(result.status)) break;
      } on Object catch (e) {
        if (!_running) break;
        onError?.call(e);
      }
      if (_pokePending) {
        _pokePending = false;
        continue;
      }
      final wake = _wake = Completer<void>();
      await Future.any([delay(policy.nextDelay(now().difference(_startedAt!))), wake.future]);
      _wake = null;
      _pokePending = false;
    }
    _running = false;
  }

  /// Poll now (a push arrived).
  void poke() {
    final w = _wake;
    if (w != null && !w.isCompleted) {
      w.complete();
    } else {
      _pokePending = true; // arrived during a fetch: poll again right after it
    }
  }

  void stop() {
    _running = false;
    poke();
  }
}
