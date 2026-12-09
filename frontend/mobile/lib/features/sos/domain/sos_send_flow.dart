import 'dart:async';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/realtime/backoff.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_catalog.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_ports.dart';

/// What [SosSendFlow] reports while it runs (the screen maps them).
sealed class SosSendEvent {
  const new();
}

/// Looking for a GPS fix (≤ 2 s).
final class SosLocating extends SosSendEvent {
  const new();
}

/// No fix at all: show the direct-dial panel; the SOS goes out with the first fix.
final class SosWaitingForFix extends SosSendEvent {
  const new();
}

/// `POST /sos` attempt [attempt] (1-based) is on its way.
final class SosSending extends SosSendEvent {
  const new(this.attempt);

  final int attempt;
}

/// No answer within 3 s, or a `503`/`504`/network error: show the
/// direct-dial panel **now**; the flow keeps trying. Sent once per run.
final class SosSlow extends SosSendEvent {
  const new();
}

/// Waiting [delay] before resending the same body with the same key.
final class SosRetrying extends SosSendEvent {
  const new(this.delay, this.problem);

  final Duration delay;
  final Problem problem;
}

/// `201` / `200`. [elapsed] = request → response of the successful POST (QA 5.1).
final class SosDelivered extends SosSendEvent {
  const new(this.receipt, this.elapsed);

  final SosReceipt receipt;
  final Duration elapsed;
}

/// A refusal that retrying will not fix (e.g. `403`, `422` validation). The
/// screen keeps the direct-dial panel and shows [problem].
final class SosRejected extends SosSendEvent {
  const new(this.problem);

  final Problem problem;
}

/// One SOS attempt (P4-05 R2/R3, architecture.md §19.11):
///
/// 1. **Location:** the last known fix if ≤ [maxFixAge] old, else a fresh fix
///    within [freshFixCap], else the last known fix whatever its age. No fix
///    at all → [SosWaitingForFix] and try again every [fixRetryEvery] until one
///    arrives (never a made-up location). Mock fixes are sent (logged only).
/// 2. **Body + key:** built once ([SosRequest] + one new `Idempotency-Key`)
///    and resent unchanged on every retry.
/// 3. **3 s:** no answer within [slowAfter] → [SosSlow]; the request in
///    flight is **not** aborted.
/// 4. **Transient** (network, `429`, `5xx`): [SosSlow] at once, wait
///    `max(back-off, Retry-After)` capped at [maxWait] (10 s: an SOS retries
///    sooner than other clients, which cap at 30 s — P4-06), resend — no limit.
/// 5. `413` → [SosRequest.shrunk] once, same key (413 is checked before the
///    idempotency step, so the key was never stored).
/// 6. `422 IDEMPOTENCY_KEY_REUSED` → a new key, once.
/// 7. Anything else → [SosRejected].
class SosSendFlow {
  new({
    required this.repository,
    required this.fixes,
    required this.newKey,
    DateTime Function()? now,
    Future<void> Function(Duration)? sleep,
    Timer Function(Duration, void Function())? startTimer,
    Backoff? backoff,
    this.log,
    this.slowAfter = const Duration(seconds: 3),
    this.freshFixCap = const Duration(seconds: 2),
    this.maxFixAge = const Duration(seconds: 10),
    this.fixRetryEvery = const Duration(seconds: 2),
    this.maxWait = sosMaxWait,
  }) : _now = now ?? DateTime.now,
       _sleep = sleep ?? Future<void>.delayed,
       _startTimer = startTimer ?? Timer.new,
       _backoff = backoff ?? Backoff();

  final SosRepository repository;
  final SosFixSource fixes;

  /// A new `Idempotency-Key` (UUID v4).
  final String Function() newKey;
  final void Function(String message)? log;
  final Duration slowAfter;
  final Duration freshFixCap;
  final Duration maxFixAge;
  final Duration fixRetryEvery;
  final Duration maxWait;

  final DateTime Function() _now;
  final Future<void> Function(Duration) _sleep;
  final Timer Function(Duration, void Function()) _startTimer;
  final Backoff _backoff;

  /// The SOS retry-wait cap (architecture §19.12); every other client keeps 30 s.
  static const sosMaxWait = Duration(seconds: 10);

  /// `accuracy_m` the server accepts (0..10 000, `LocationIn`).
  static const maxAccuracyM = 10000.0;

  /// No response, rate limit or a server-side failure: keep trying.
  static bool isTransient(Problem p) => p.isNetwork || p.status == 429 || (p.status != null && p.status! >= 500);

  /// Runs until the SOS is delivered ([SosReceipt]), refused (`null` after
  /// [SosRejected]) or [cancelled] returns `true` (`null`).
  Future<SosReceipt?> run(
    SosBranch branch,
    SosSubType? subType, {
    required void Function(SosSendEvent event) onEvent,
    bool Function()? cancelled,
  }) async {
    bool stop() => cancelled?.call() ?? false;
    var slowShown = false;
    void slow() {
      if (slowShown || stop()) return;
      slowShown = true;
      onEvent(const SosSlow());
    }

    onEvent(const SosLocating());
    final location = await _locate(onEvent, stop);
    if (location == null) return null;

    // Built once: every retry resends exactly these bytes under this key.
    var request = SosRequest(branch: branch, subType: subType, location: location, clientTime: _now().toUtc());
    var key = newKey();
    var shrunk = false;
    var keyRenewed = false;
    var attempt = 0;
    _backoff.reset();

    while (!stop()) {
      attempt++;
      onEvent(SosSending(attempt));
      final timer = _startTimer(slowAfter, slow);
      final started = _now();
      try {
        final receipt = await repository.send(request, idempotencyKey: key);
        timer.cancel();
        if (stop()) return null;
        onEvent(SosDelivered(receipt, _now().difference(started)));
        return receipt;
      } on Problem catch (p) {
        timer.cancel();
        if (stop()) return null;
        if (p.status == 413 && !shrunk) {
          shrunk = true;
          request = request.shrunk();
          continue;
        }
        if (p.code == SosProblemCodes.idempotencyKeyReused && !keyRenewed) {
          keyRenewed = true;
          key = newKey();
          continue;
        }
        if (isTransient(p)) {
          slow();
          final delay = _delay(p.retryAfter);
          onEvent(SosRetrying(delay, p));
          await _sleep(delay);
          continue;
        }
        slow();
        onEvent(SosRejected(p));
        return null;
      }
    }
    return null;
  }

  Duration _delay(int? retryAfterSeconds) {
    final step = _backoff.next();
    final after = retryAfterSeconds == null ? Duration.zero : Duration(seconds: retryAfterSeconds);
    final d = after > step ? after : step;
    return d > maxWait ? maxWait : d;
  }

  Future<SosLocation?> _locate(void Function(SosSendEvent) onEvent, bool Function() stop) async {
    final last = toLocation(await fixes.lastKnown());
    if (last != null && _now().toUtc().difference(last.$2.capturedAt).abs() <= maxFixAge) return _use(last);
    final fresh = toLocation(await fixes.fresh(freshFixCap));
    if (fresh != null) return _use(fresh);
    if (last != null) return _use(last);

    onEvent(const SosWaitingForFix());
    while (!stop()) {
      await _sleep(fixRetryEvery);
      if (stop()) return null;
      final fix = toLocation(await fixes.fresh(freshFixCap)) ?? toLocation(await fixes.lastKnown());
      if (fix != null) return _use(fix);
    }
    return null;
  }

  SosLocation _use((SosLocation, GeoPoint) fix) {
    if (fix.$2.isMocked) log?.call('sos: mock location reported (sent anyway, R-11)');
    return fix.$1;
  }

  /// A usable SOS location, or `null` for a missing / impossible fix.
  /// `accuracy_m` is clamped into what the server accepts.
  static (SosLocation, GeoPoint)? toLocation(GeoPoint? p) {
    if (p == null) return null;
    if (!p.lat.isFinite || !p.lng.isFinite || p.lat.abs() > 90 || p.lng.abs() > 180) return null;
    final acc = p.accuracyM.isFinite ? p.accuracyM.clamp(0, maxAccuracyM).toDouble() : maxAccuracyM;
    return (SosLocation(lat: p.lat, lng: p.lng, accuracyM: acc), p);
  }
}
