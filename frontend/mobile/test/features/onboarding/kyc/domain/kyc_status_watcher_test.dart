import 'dart:async';

import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_status_watcher.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/status_poll_policy.dart';
import 'package:flutter_test/flutter_test.dart';

import '../kyc_fakes.dart';

/// A fake clock: each `delay` advances time and completes at once, unless
/// [hold] is set, in which case it waits for [release].
class _Clock {
  DateTime now = DateTime.utc(2026, 12, 6, 12);
  final List<Duration> delays = [];
  bool hold = false;
  Completer<void>? _held;

  Future<void> delay(Duration d) async {
    delays.add(d);
    if (hold) {
      _held = Completer<void>();
      await _held!.future;
    }
    now = now.add(d);
  }

  void release() => _held?.complete();
}

void main() {
  test('policy: 3 s for the first 30 s, then 10 s', () {
    const p = StatusPollPolicy();
    expect(p.nextDelay(Duration.zero), const Duration(seconds: 3));
    expect(p.nextDelay(const Duration(seconds: 29)), const Duration(seconds: 3));
    expect(p.nextDelay(const Duration(seconds: 30)), const Duration(seconds: 10));
  });

  test('polls every 3 s for 30 s, then every 10 s; stops at the final status', () async {
    final clock = _Clock();
    final repo = FakeKycRepository()
      ..statusReplies.addAll([
        for (var i = 0; i < 13; i++) const KycStatusResult(status: KycStatus.pending),
        const KycStatusResult(status: KycStatus.rejected, rejectionCode: KycRejectionCode.faceMismatch),
      ]);
    final results = <KycStatusResult>[];
    await KycStatusWatcher(fetch: repo.status, onResult: results.add, delay: clock.delay, now: () => clock.now).start();

    expect(repo.statusCalls, 14);
    expect(clock.delays.take(10), everyElement(const Duration(seconds: 3)));
    expect(clock.delays.skip(10), everyElement(const Duration(seconds: 10)));
    expect(clock.delays, hasLength(13));
    expect(results.last.rejectionCode, KycRejectionCode.faceMismatch);
  });

  test('a push (poke) cuts the wait short and polls at once', () async {
    final clock = _Clock()..hold = true;
    final repo = FakeKycRepository()
      ..statusReplies.addAll([const KycStatusResult(status: KycStatus.pending), const KycStatusResult(status: KycStatus.verified)]);
    final results = <KycStatusResult>[];
    final watcher = KycStatusWatcher(fetch: repo.status, onResult: results.add, delay: clock.delay, now: () => clock.now);
    final done = watcher.start();
    await pumpEventQueue();
    expect(repo.statusCalls, 1);
    expect(clock.delays, [const Duration(seconds: 3)]);

    watcher.poke();
    await done;
    expect(repo.statusCalls, 2, reason: 'polled without waiting for the 3 s delay');
    expect(results.last.status, KycStatus.verified);
    clock.release();
  });

  test('a poll error is reported and polling goes on', () async {
    final clock = _Clock();
    final repo = FakeKycRepository()..statusReplies.addAll([const Problem.network(), const KycStatusResult(status: KycStatus.verified)]);
    final errors = <Object>[];
    await KycStatusWatcher(fetch: repo.status, onResult: (_) {}, onError: errors.add, delay: clock.delay, now: () => clock.now).start();
    expect(errors.single, isA<Problem>());
    expect(repo.statusCalls, 2);
  });

  test('stop() ends the loop', () async {
    final clock = _Clock()..hold = true;
    final repo = FakeKycRepository();
    final watcher = KycStatusWatcher(fetch: repo.status, onResult: (_) {}, delay: clock.delay, now: () => clock.now);
    final done = watcher.start();
    await pumpEventQueue();
    watcher.stop();
    await done;
    expect(watcher.running, isFalse);
    expect(repo.statusCalls, 1);
  });
}
