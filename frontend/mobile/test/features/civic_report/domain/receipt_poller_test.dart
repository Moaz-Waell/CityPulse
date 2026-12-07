// Scripted replies are typed `Object` (a receipt or a Problem) and rethrown as given.
// ignore_for_file: only_throw_errors

import 'dart:async';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/receipt_poller.dart';
import 'package:flutter_test/flutter_test.dart';

/// A timer the test fires by hand; [delay] is what the poller asked for.
class ManualTimer implements Timer {
  new(this.delay, this.callback);

  final Duration delay;
  final void Function() callback;
  bool cancelled = false;

  @override
  void cancel() => cancelled = true;

  @override
  bool get isActive => !cancelled;

  @override
  int get tick => 0;
}

void main() {
  test('policy: 2 s for the first 20 s, then 5 s, stop at 2 min', () {
    const p = ReceiptPollPolicy();
    expect(p.nextDelay(Duration.zero), const Duration(seconds: 2));
    expect(p.nextDelay(const Duration(seconds: 19)), const Duration(seconds: 2));
    expect(p.nextDelay(const Duration(seconds: 20)), const Duration(seconds: 5));
    expect(p.nextDelay(const Duration(seconds: 118)), const Duration(seconds: 2), reason: 'never past the limit');
    expect(p.nextDelay(const Duration(minutes: 2)), isNull);
  });

  group('ReceiptPoller (fake clock)', () {
    late List<ManualTimer> timers;
    late Duration now;
    late List<ReceiptPollEvent> events;
    late List<Object> replies;
    late int fetches;

    ReceiptPoller poller() => ReceiptPoller(
      fetch: () async {
        fetches++;
        final r = replies.isEmpty ? const IntakeReceipt(receiptId: 'r', status: ReceiptStatus.queued) : replies.removeAt(0);
        if (r is IntakeReceipt) return r;
        throw r;
      },
      onEvent: events.add,
      timer: (d, cb) {
        final t = ManualTimer(d, cb);
        timers.add(t);
        return t;
      },
      elapsed: () => now,
    );

    /// Advance the fake clock by the pending timer's delay and fire it.
    Future<void> fire() async {
      final t = timers.lastWhere((t) => !t.cancelled);
      now += t.delay;
      t.cancelled = true;
      t.callback();
      await pumpEventQueue();
    }

    setUp(() {
      timers = [];
      now = Duration.zero;
      events = [];
      replies = [];
      fetches = 0;
    });

    test('schedule: polls at once, every 2 s up to 20 s, then every 5 s, gives up at 2 min', () async {
      poller().start();
      await pumpEventQueue();
      while (timers.any((t) => !t.cancelled)) {
        await fire();
      }
      final delays = timers.map((t) => t.delay.inSeconds).toList();
      expect(delays.take(10), everyElement(2));
      expect(delays.skip(10), everyElement(5));
      expect(delays.fold<int>(0, (a, b) => a + b), 120);
      expect(events.last, isA<ReceiptPollTimedOut>());
      expect(fetches, 1 + 10 + 20);
    });

    for (final status in [ReceiptStatus.accepted, ReceiptStatus.merged, ReceiptStatus.failed]) {
      test('stops on the final state ${status.wire}', () async {
        replies.addAll([
          const IntakeReceipt(receiptId: 'r', status: ReceiptStatus.queued),
          IntakeReceipt(
            receiptId: 'r',
            status: status,
            ticketId: 't',
            failureCode: status == ReceiptStatus.failed ? 'MEDIA_MISSING' : null,
          ),
        ]);
        poller().start();
        await pumpEventQueue();
        await fire();
        expect(events.whereType<ReceiptPolled>().last.receipt.status, status);
        expect(timers.where((t) => !t.cancelled), isEmpty);
        expect(fetches, 2);
      });
    }

    test('404 RECEIPT_NOT_FOUND → gone, no more polls; other errors keep polling', () async {
      replies.addAll([const Problem.network(), const Problem(code: 'RECEIPT_NOT_FOUND', title: 'x', status: 404)]);
      poller().start();
      await pumpEventQueue();
      expect(events.single, isA<ReceiptPollError>());
      await fire();
      expect(events.last, isA<ReceiptGone>());
      expect(timers.where((t) => !t.cancelled), isEmpty);
    });

    test('cancel (screen left) stops for good; pollNow skips the wait', () async {
      final p = poller()..start();
      await pumpEventQueue();
      expect(fetches, 1);
      p.pollNow();
      await pumpEventQueue();
      expect(fetches, 2, reason: 'a REPORT_* push polls at once');
      expect(timers.where((t) => t.cancelled), hasLength(1), reason: 'the old wait was cancelled');
      p.cancel();
      expect(timers.every((t) => t.cancelled), isTrue);
      p.pollNow();
      await pumpEventQueue();
      expect(fetches, 2);
    });
  });
}
