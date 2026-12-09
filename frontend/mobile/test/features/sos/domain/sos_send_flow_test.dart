import 'dart:async';
import 'dart:math';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/realtime/backoff.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_catalog.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_send_flow.dart';
import 'package:flutter_test/flutter_test.dart';

import '../sos_fakes.dart';

class _NoJitter implements Random {
  @override
  double nextDouble() => 0;

  @override
  int nextInt(int max) => 0;

  @override
  bool nextBool() => false;
}

void main() {
  late FakeSosRepository repo;
  late FakeFixSource fixes;
  late FakeTimers timers;
  late FakeSleep sleep;
  late List<SosSendEvent> events;
  late List<String> logs;
  var keys = 0;
  var now = t0;

  SosSendFlow flow() => SosSendFlow(
    repository: repo,
    fixes: fixes,
    newKey: () => 'key-${++keys}',
    now: () => now,
    sleep: sleep.call,
    startTimer: timers.start,
    backoff: Backoff(random: _NoJitter()),
    log: logs.add,
  );

  setUp(() {
    repo = FakeSosRepository();
    fixes = FakeFixSource(last: fix(at: t0.subtract(const Duration(seconds: 3))));
    timers = FakeTimers();
    sleep = FakeSleep();
    events = [];
    logs = [];
    keys = 0;
    now = t0;
  });

  Future<SosReceipt?> run({SosBranch branch = SosBranch.unclassified, SosSubType? sub}) => flow().run(branch, sub, onEvent: events.add);

  group('location (R2)', () {
    test('last known fix ≤ 10 s old is used without asking for a fresh one', () async {
      await run();
      expect(fixes.freshCalls, 0);
      expect(repo.sentRequests.single.location.lat, 30.0444);
    });

    test('older last fix → fresh fix (2 s cap)', () async {
      fixes
        ..last = fix(lat: 1, at: t0.subtract(const Duration(seconds: 30)))
        ..freshFix = fix(lat: 2);
      await run();
      expect(repo.sentRequests.single.location.lat, 2);
    });

    test('no fresh fix → the old last fix, whatever its age', () async {
      fixes.last = fix(lat: 1, at: t0.subtract(const Duration(hours: 2)));
      await run();
      expect(repo.sentRequests.single.location.lat, 1);
    });

    test('no fix at all (e.g. permission denied) → direct dial at once, sends with the first fix', () async {
      fixes
        ..last = null
        ..laterFixes.addAll([null, null, fix(lat: 3)]);
      final r = await run();
      expect(r, isNotNull);
      expect(events.whereType<SosWaitingForFix>(), hasLength(1));
      expect(events.indexWhere((e) => e is SosWaitingForFix), lessThan(events.indexWhere((e) => e is SosSending)));
      expect(repo.sentRequests.single.location.lat, 3);
      expect(sleep.waits, [const Duration(seconds: 2), const Duration(seconds: 2), const Duration(seconds: 2)]);
    });

    test('never a made-up location: cancelled while waiting → nothing sent', () async {
      fixes.last = null;
      var calls = 0;
      final r = await flow().run(SosBranch.unclassified, null, onEvent: events.add, cancelled: () => ++calls > 3);
      expect(r, isNull);
      expect(repo.sentRequests, isEmpty);
    });

    test('mock location never blocks an SOS (logged only, R-11)', () async {
      fixes.last = fix(mocked: true);
      final r = await run();
      expect(r, isNotNull);
      expect(repo.sentRequests, hasLength(1));
      expect(logs.single, contains('mock location'));
      expect(logs.single, isNot(contains('30.04')));
    });

    test('accuracy above 10 000 m is clamped (LocationIn accepts 0..10 000)', () async {
      fixes.last = fix(acc: 25000);
      await run();
      expect(repo.sentRequests.single.location.accuracyM, 10000);
    });
  });

  group('send (R3)', () {
    test('201 → delivered with the request time', () async {
      final r = await run(branch: SosBranch.police, sub: SosSubType.violentCrime);
      expect(r!.emergencyId, alertId);
      expect(events.last, isA<SosDelivered>());
      expect(repo.sentRequests.single.subType, SosSubType.violentCrime);
      expect(events.whereType<SosSlow>(), isEmpty);
    });

    test('a new key per attempt', () async {
      await run();
      await run();
      expect(repo.sentKeys, ['key-1', 'key-2']);
    });

    test('no answer within 3 s → direct dial shown, the same request still lands', () async {
      final pending = Completer<SosReceipt>();
      repo.sendReplies.add(pending);
      final result = run();
      await pumpEventQueue();
      timers.fire(const Duration(seconds: 3));
      expect(events.last, isA<SosSlow>());
      pending.complete(receipt());
      expect(await result, isNotNull);
      expect(repo.sentRequests, hasLength(1), reason: 'the request in flight is not aborted');
      expect(events.last, isA<SosDelivered>());
    });

    test('503 / network / 504 → direct dial, then retries with the same key and the same bytes', () async {
      repo.sendReplies.addAll([
        problem(503, SosProblemCodes.unavailable, retryAfter: 5),
        const Problem.network(),
        problem(504, ProblemCodes.httpError),
      ]);
      now = t0;
      final r = await run();
      expect(r, isNotNull);
      expect(repo.sentKeys.toSet(), {'key-1'});
      expect(repo.sentBodies.toSet(), hasLength(1), reason: 'the body is frozen: same idempotency hash');
      expect(events.whereType<SosSlow>(), hasLength(1));
      // max(back-off, Retry-After): 5 s (Retry-After) > 1 s; then 2 s; then 4 s.
      expect(sleep.waits, [const Duration(seconds: 5), const Duration(seconds: 2), const Duration(seconds: 4)]);
    });

    test('retries never stop and every wait is capped at 10 s (P4-06 R4)', () async {
      for (var i = 0; i < 12; i++) {
        repo.sendReplies.add(problem(503, SosProblemCodes.unavailable, retryAfter: 120));
      }
      final r = await run();
      expect(r, isNotNull);
      expect(repo.sentRequests, hasLength(13));
      expect(sleep.waits, List.filled(12, const Duration(seconds: 10)));
    });

    test('SOS wait = min(max(back-off, Retry-After), 10 s) on the fake clock (P4-06 R4)', () async {
      repo.sendReplies.addAll([
        problem(503, SosProblemCodes.unavailable, retryAfter: 25), // Retry-After above the cap
        problem(429, ProblemCodes.httpError, retryAfter: 3), // back-off 2 s < Retry-After 3 s
        const Problem.network(), // back-off 4 s
        const Problem.network(), // back-off 8 s
        const Problem.network(), // back-off 16 s → 10 s
        problem(503, SosProblemCodes.unavailable, retryAfter: 9), // back-off 30 s → 10 s
      ]);
      final r = await run();
      expect(r, isNotNull);
      expect(sleep.waits, const [
        Duration(seconds: 10),
        Duration(seconds: 3),
        Duration(seconds: 4),
        Duration(seconds: 8),
        Duration(seconds: 10),
        Duration(seconds: 10),
      ]);
      expect(events.whereType<SosRetrying>().map((e) => e.delay), sleep.waits);
    });

    test('413 → drop optional fields and resend once with the same key', () async {
      repo.sendReplies.add(problem(413, SosProblemCodes.payloadTooLarge));
      fixes.last = fix(acc: 8.4);
      final r = await run(branch: SosBranch.fire, sub: SosSubType.gasLeak);
      expect(r, isNotNull);
      expect(repo.sentKeys, ['key-1', 'key-1']);
      expect(repo.sentRequests.last.subType, isNull);
      expect(repo.sentRequests.last.location.accuracyM, 8);
      expect(repo.sentRequests.last.branch, SosBranch.fire);
    });

    test('a second 413 is a refusal', () async {
      repo.sendReplies.addAll([problem(413, SosProblemCodes.payloadTooLarge), problem(413, SosProblemCodes.payloadTooLarge)]);
      expect(await run(), isNull);
      expect(events.last, isA<SosRejected>());
      expect(events.whereType<SosSlow>(), hasLength(1), reason: 'direct dial stays available');
    });

    test('422 IDEMPOTENCY_KEY_REUSED → a new key and one resend', () async {
      repo.sendReplies.add(problem(422, SosProblemCodes.idempotencyKeyReused));
      expect(await run(), isNotNull);
      expect(repo.sentKeys, ['key-1', 'key-2']);
    });

    test('other 4xx → rejected, direct dial shown, no retry', () async {
      repo.sendReplies.add(problem(403, ProblemCodes.authRoleForbidden));
      expect(await run(), isNull);
      expect(repo.sentRequests, hasLength(1));
      expect(events.whereType<SosSlow>(), hasLength(1));
      expect(events.last, isA<SosRejected>());
    });

    test('200 re-attach is delivered like 201', () async {
      repo.sendReplies.add(receipt('ACKNOWLEDGED'));
      final r = await run();
      expect(r!.status, AlertStatus.acknowledged);
    });
  });
}
