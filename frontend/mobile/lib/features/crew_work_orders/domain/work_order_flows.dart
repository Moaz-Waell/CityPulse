import 'dart:typed_data';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_orders_repository.dart';

typedef Sleep = Future<void> Function(Duration delay);

Future<void> _realSleep(Duration d) => Future<void>.delayed(d);

/// Back-off steps of the §18 wait rule.
const List<Duration> retryBackoff = [Duration(seconds: 2), Duration(seconds: 4), Duration(seconds: 8)];

/// Longest wait before a resend (§18).
const Duration maxRetryWait = Duration(seconds: 30);

/// `503`, `429` or no response: wait and resend the same body.
bool isWaitable(Problem p) => p.isNetwork || p.status == 503 || p.status == 429;

/// `max(back-off step, Retry-After)`, capped at [maxRetryWait] (§18).
Duration waitBeforeRetry(int attempt, Problem p) {
  final step = retryBackoff[attempt.clamp(0, retryBackoff.length - 1)];
  final after = p.retryAfter == null ? Duration.zero : Duration(seconds: p.retryAfter!);
  final wait = after > step ? after : step;
  return wait > maxRetryWait ? maxRetryWait : wait;
}

String? _currentStatus(Problem p) => p.extra['current_status'] is String ? p.extra['current_status'] as String : null;

// ---------------------------------------------------------------- status

sealed class StatusOutcome {
  const new();
}

/// The action went through. [order] is `null` when a resend after a lost
/// response found the ticket already in the target status: reload.
final class StatusChanged extends StatusOutcome {
  const new(this.order);

  final WorkOrder? order;
}

/// `409 TICKET_INVALID_TRANSITION`: reload ("This job changed").
final class StatusConflict extends StatusOutcome {
  const new(this.currentStatus);

  final String? currentStatus;
}

/// `403 NOT_ASSIGNED_CREW`.
final class StatusNotAssigned extends StatusOutcome {
  const new();
}

final class StatusFailed extends StatusOutcome {
  const new(this.problem);

  final Problem problem;

  bool get retryable => problem.retryable || isWaitable(problem);
}

/// Start travel / Start work with the §18 wait rule. A resend answered
/// `409` whose `current_status` is already the action's target means the
/// first try went through (its response was lost).
class StatusActionFlow {
  new(this._repo, {Sleep? sleep, this.onWait}) : _sleep = sleep ?? _realSleep;

  final WorkOrdersRepository _repo;
  final Sleep _sleep;
  final void Function(Duration delay)? onWait;

  Future<StatusOutcome> run(String workOrderId, WorkOrderStatusAction action) async {
    for (var attempt = 0; ; attempt++) {
      try {
        return StatusChanged(await _repo.changeStatus(workOrderId, action));
      } on Problem catch (p) {
        switch (p.code) {
          case CrewProblemCodes.ticketInvalidTransition:
            final current = _currentStatus(p);
            if (attempt > 0 && current == action.toStatus) return const StatusChanged(null);
            return StatusConflict(current);
          case CrewProblemCodes.notAssignedCrew:
            return const StatusNotAssigned();
        }
        if (!isWaitable(p) || attempt >= retryBackoff.length) return StatusFailed(p);
        final wait = waitBeforeRetry(attempt, p);
        onWait?.call(wait);
        await _sleep(wait);
      }
    }
  }
}

// ------------------------------------------------------------ completion

sealed class CompletionOutcome {
  const new();
}

/// `200`, ticket `RESOLVED`. [order] is `null` when a resend found the
/// ticket already `RESOLVED` (the first send went through).
final class CompletionDone extends CompletionOutcome {
  const new(this.order);

  final WorkOrder? order;
}

/// `422 OUTSIDE_GEOFENCE`; [distanceM] is the server's `distance_m`.
final class CompletionOutsideGeofence extends CompletionOutcome {
  const new(this.distanceM);

  final double? distanceM;
}

/// `422 PHOTO_TOO_OLD`.
final class CompletionPhotoTooOld extends CompletionOutcome {
  const new();
}

/// `409 TICKET_INVALID_TRANSITION`.
final class CompletionConflict extends CompletionOutcome {
  const new(this.currentStatus);

  final String? currentStatus;
}

/// `403 NOT_ASSIGNED_CREW`.
final class CompletionNotAssigned extends CompletionOutcome {
  const new();
}

/// Anything else; "Try again" runs the same flow (same upload, same body).
final class CompletionFailed extends CompletionOutcome {
  const new({this.problem, this.uploadFailed = false});

  final Problem? problem;
  final bool uploadFailed;

  bool get retryable => uploadFailed || (problem != null && (problem!.retryable || isWaitable(problem!)));

  int? get retryAfter => problem?.retryAfter;
}

sealed class CompletionProgress {
  const new();
}

final class CompletionUploading extends CompletionProgress {
  const new(this.fraction);

  final double fraction;
}

final class CompletionSending extends CompletionProgress {
  const new();
}

final class CompletionWaiting extends CompletionProgress {
  const new(this.delay);

  final Duration delay;
}

/// One completion photo (P5-03 R4): `upload-urls COMPLETION` → `PUT` →
/// `POST /work-orders/{id}/completion` with the shutter fix and time.
///
/// - Storage 403 (expired URL) → new URL **once**.
/// - `403 MEDIA_KEY_NOT_OWNED` → new URL + upload, resend **once**.
/// - `503` / `429` / no response → §18 wait, resend the **same body**.
/// - A resend (in this run or a later "Try again") answered `409` with
///   `current_status: RESOLVED` → done: the first send went through.
/// - "Try again" ([run] again) keeps the uploaded key: no new upload.
class CompletionFlow {
  new({
    required this.repo,
    required this.uploader,
    required this.workOrderId,
    required this.ticketId,
    required this.bytes,
    required this.fix,
    required this.capturedAt,
    Sleep? sleep,
  }) : _sleep = sleep ?? _realSleep;

  final WorkOrdersRepository repo;
  final CompletionUploader uploader;
  final Sleep _sleep;
  final String workOrderId;
  final String ticketId;
  final Uint8List bytes;
  final GeoPoint fix;
  final DateTime capturedAt;

  String? _mediaKey;
  bool _sent = false;
  bool _keyRenewed = false;

  Future<CompletionOutcome> run({void Function(CompletionProgress progress)? onProgress}) async {
    for (var attempt = 0; ; attempt++) {
      if (_mediaKey == null) {
        final failed = await _upload(onProgress);
        if (failed != null) return failed;
      }
      onProgress?.call(const CompletionSending());
      final proof = CompletionProof(mediaKey: _mediaKey!, fix: fix, capturedAt: capturedAt);
      final resend = _sent;
      _sent = true;
      try {
        return CompletionDone(await repo.complete(workOrderId, proof));
      } on Problem catch (p) {
        switch (p.code) {
          case CrewProblemCodes.ticketInvalidTransition:
            final current = _currentStatus(p);
            if (resend && current == 'RESOLVED') return const CompletionDone(null);
            return CompletionConflict(current);
          case CrewProblemCodes.outsideGeofence:
            final d = p.extra['distance_m'];
            return CompletionOutsideGeofence(d is num ? d.toDouble() : null);
          case CrewProblemCodes.photoTooOld:
            return const CompletionPhotoTooOld();
          case CrewProblemCodes.notAssignedCrew:
            return const CompletionNotAssigned();
          case CrewProblemCodes.mediaKeyNotOwned when !_keyRenewed:
            _keyRenewed = true;
            _mediaKey = null;
            _sent = false;
            continue;
        }
        if (!isWaitable(p) || attempt >= retryBackoff.length) return CompletionFailed(problem: p);
        final wait = waitBeforeRetry(attempt, p);
        onProgress?.call(CompletionWaiting(wait));
        await _sleep(wait);
      }
    }
  }

  Future<CompletionFailed?> _upload(void Function(CompletionProgress progress)? onProgress) async {
    for (var renewed = false; ; renewed = true) {
      final UploadSlot slot;
      try {
        onProgress?.call(const CompletionUploading(0));
        slot = await repo.completionUploadUrl(ticketId);
        await uploader.upload(slot, bytes, onProgress: (f) => onProgress?.call(CompletionUploading(f)));
      } on Problem catch (p) {
        return CompletionFailed(problem: p);
      } on UploadExpired {
        if (renewed) return const CompletionFailed(uploadFailed: true);
        continue;
      } on UploadFailed {
        return const CompletionFailed(uploadFailed: true);
      }
      _mediaKey = slot.key;
      return null;
    }
  }
}
