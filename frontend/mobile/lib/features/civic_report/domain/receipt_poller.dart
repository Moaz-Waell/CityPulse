import 'dart:async';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:meta/meta.dart';

/// `GET /receipts/{id}` cadence on the receipt screen (P3-03 R6): every
/// [fastInterval] for the first [fastPhase], then every [slowInterval] until
/// [giveUpAfter].
@immutable
class ReceiptPollPolicy {
  const new({
    this.fastInterval = const Duration(seconds: 2),
    this.fastPhase = const Duration(seconds: 20),
    this.slowInterval = const Duration(seconds: 5),
    this.giveUpAfter = const Duration(minutes: 2),
  });

  final Duration fastInterval;
  final Duration fastPhase;
  final Duration slowInterval;
  final Duration giveUpAfter;

  /// Delay before the next poll, [elapsed] after polling started; `null`
  /// when polling should stop.
  Duration? nextDelay(Duration elapsed) {
    if (elapsed >= giveUpAfter) return null;
    final next = elapsed < fastPhase ? fastInterval : slowInterval;
    final left = giveUpAfter - elapsed;
    return next < left ? next : left;
  }
}

/// What the receipt screen hears from [ReceiptPoller].
sealed class ReceiptPollEvent {
  const new();
}

/// A fresh answer.
final class ReceiptPolled extends ReceiptPollEvent {
  const new(this.receipt);

  final IntakeReceipt receipt;
}

/// `404 RECEIPT_NOT_FOUND` (older than 24 h, or not the caller's): stop and
/// point to My reports.
final class ReceiptGone extends ReceiptPollEvent {
  const new();
}

/// One poll failed (offline, 5xx); polling goes on.
final class ReceiptPollError extends ReceiptPollEvent {
  const new(this.problem);

  final Problem problem;
}

/// Still `QUEUED` after [ReceiptPollPolicy.giveUpAfter]: stop polling.
final class ReceiptPollTimedOut extends ReceiptPollEvent {
  const new();
}

/// Creates a cancellable one-shot timer (tests pass a fake).
typedef PollTimerFactory = Timer Function(Duration delay, void Function() callback);

/// Polls one receipt until a final state, a `404`, the time limit, or
/// [cancel] (the screen was left). [pollNow] skips the current wait (a
/// `REPORT_*` push arrived).
class ReceiptPoller {
  new({
    required this.fetch,
    required this.onEvent,
    this.policy = const ReceiptPollPolicy(),
    PollTimerFactory? timer,
    Duration Function()? elapsed,
  }) : _timer = timer ?? Timer.new,
       _clock = elapsed;

  final Future<IntakeReceipt> Function() fetch;
  final void Function(ReceiptPollEvent event) onEvent;
  final ReceiptPollPolicy policy;
  final PollTimerFactory _timer;
  final Duration Function()? _clock;
  Duration Function() _elapsed = _zero;

  static Duration _zero() => Duration.zero;

  bool _cancelled = false;
  bool _running = false;
  bool _done = false;
  bool _inFlight = false;
  bool _pollAgain = false;
  Timer? _wait;

  bool get isActive => _running && !_done && !_cancelled;

  /// Polls at once, then per [policy].
  void start() {
    if (_running) return;
    _running = true;
    final clock = _clock;
    if (clock != null) {
      _elapsed = clock;
    } else {
      final watch = Stopwatch()..start();
      _elapsed = () => watch.elapsed;
    }
    unawaited(_poll());
  }

  /// Polls now instead of at the end of the current wait.
  void pollNow() {
    if (!isActive) return;
    if (_inFlight) {
      _pollAgain = true;
      return;
    }
    _wait?.cancel();
    _wait = null;
    unawaited(_poll());
  }

  /// Stops for good; no request starts after this.
  void cancel() {
    _cancelled = true;
    _wait?.cancel();
    _wait = null;
  }

  Future<void> _poll() async {
    if (!isActive) return;
    _inFlight = true;
    try {
      final receipt = await fetch();
      if (_cancelled) return;
      onEvent(ReceiptPolled(receipt));
      if (receipt.status.isFinal) {
        _done = true;
        return;
      }
    } on Problem catch (p) {
      if (_cancelled) return;
      if (p.code == CivicProblemCodes.receiptNotFound) {
        _done = true;
        onEvent(const ReceiptGone());
        return;
      }
      onEvent(ReceiptPollError(p));
    } finally {
      _inFlight = false;
    }
    if (!isActive) return;
    if (_pollAgain) {
      _pollAgain = false;
      unawaited(_poll());
      return;
    }
    final delay = policy.nextDelay(_elapsed());
    if (delay == null) {
      _done = true;
      onEvent(const ReceiptPollTimedOut());
      return;
    }
    _wait = _timer(delay, () {
      _wait = null;
      unawaited(_poll());
    });
  }
}
