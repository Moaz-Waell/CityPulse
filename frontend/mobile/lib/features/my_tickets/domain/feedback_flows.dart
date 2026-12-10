import 'dart:typed_data';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_repository.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';

/// The Feedback + Media endpoints the citizen calls (SAD Table 4.4,
/// architecture.md §20.4). Failures are thrown as `Problem`s.
abstract interface class FeedbackRepository {
  /// `POST /tickets/{id}/confirmation` → `201` citizen ticket detail.
  Future<TicketDetail> confirm(String ticketId, ConfirmationRequest request);

  /// `POST /media/upload-urls {media_type: DISPUTE, count: 1, ticket_id}`.
  Future<MediaUploadTarget> disputeUploadUrl(String ticketId);

  /// `POST /tickets/{id}/disputes` → `201 DisputeOut`.
  Future<DisputeRecord> dispute(String ticketId, DisputeRequest request);
}

typedef Sleep = Future<void> Function(Duration delay);

Future<void> _realSleep(Duration d) => Future<void>.delayed(d);

/// Back-off steps of the §18 wait rule.
const List<Duration> feedbackBackoff = [Duration(seconds: 2), Duration(seconds: 4), Duration(seconds: 8)];

/// Longest wait before a resend (§18).
const Duration feedbackMaxWait = Duration(seconds: 30);

/// `503`, `429` or no response: wait and resend the same body.
bool isWaitable(Problem p) => p.isNetwork || p.status == 503 || p.status == 429;

/// `max(back-off step, Retry-After)`, capped at 30 s (§18).
Duration waitBeforeRetry(int attempt, Problem p) {
  final step = feedbackBackoff[attempt.clamp(0, feedbackBackoff.length - 1)];
  final after = p.retryAfter == null ? Duration.zero : Duration(seconds: p.retryAfter!);
  final wait = after > step ? after : step;
  return wait > feedbackMaxWait ? feedbackMaxWait : wait;
}

String? currentStatusOf(Problem p) => p.extra['current_status'] is String ? p.extra['current_status'] as String : null;

// ---------------------------------------------------------------- outcomes

/// What a confirm or dispute ended with.
sealed class FeedbackOutcome {
  const new();
}

/// Sent. [detail] (confirm) or [dispute] is `null` when a resend found the
/// ticket already in the target status (the first send went through): reload.
final class FeedbackDone extends FeedbackOutcome {
  const new({this.detail, this.dispute});

  final TicketDetail? detail;
  final DisputeRecord? dispute;
}

/// `403 NOT_TICKET_REPORTER`: hide the actions.
final class FeedbackNotReporter extends FeedbackOutcome {
  const new();
}

/// `409 TICKET_INVALID_TRANSITION`: reload ("This ticket was already updated").
final class FeedbackConflict extends FeedbackOutcome {
  const new(this.currentStatus);

  final String? currentStatus;
}

/// `409 DISPUTE_EXISTS`: reload ("You already disputed this repair").
final class FeedbackDisputeExists extends FeedbackOutcome {
  const new();
}

/// Anything else. [problem] carries `422` field errors; [uploadFailed] = the
/// photo never reached storage. "Try again" runs the same flow again.
final class FeedbackFailed extends FeedbackOutcome {
  const new({this.problem, this.uploadFailed = false});

  final Problem? problem;
  final bool uploadFailed;

  bool get retryable => uploadFailed || (problem != null && (problem!.retryable || isWaitable(problem!)));
}

/// Progress callbacks (the UI shows "Uploading…", "Sending…", "wait N s").
sealed class FeedbackProgress {
  const new();
}

final class FeedbackUploading extends FeedbackProgress {
  const new(this.fraction);

  final double fraction;
}

final class FeedbackSending extends FeedbackProgress {
  const new();
}

final class FeedbackWaiting extends FeedbackProgress {
  const new(this.delay);

  final Duration delay;
}

FeedbackOutcome? _common(Problem p) => switch (p.code) {
  FeedbackProblemCodes.notTicketReporter => const FeedbackNotReporter(),
  FeedbackProblemCodes.disputeExists => const FeedbackDisputeExists(),
  FeedbackProblemCodes.ticketInvalidTransition => FeedbackConflict(currentStatusOf(p)),
  _ => null,
};

// ------------------------------------------------------------------ confirm

/// Confirm & rate (FR-11). The endpoint has no `Idempotency-Key`, so:
/// - `503` / `429` / no response → §18 wait, resend the **same body**;
/// - a resend (in this run or a later "Try again") answered `409` with
///   `current_status: CLOSED_VERIFIED` → done: the first send went through.
class ConfirmFlow {
  new({required this.repo, required this.ticketId, required this.request, Sleep? sleep}) : _sleep = sleep ?? _realSleep;

  final FeedbackRepository repo;
  final String ticketId;
  final ConfirmationRequest request;
  final Sleep _sleep;
  bool _sent = false;

  Future<FeedbackOutcome> run({void Function(FeedbackProgress progress)? onProgress}) async {
    for (var attempt = 0; ; attempt++) {
      onProgress?.call(const FeedbackSending());
      final resend = _sent;
      _sent = true;
      try {
        return FeedbackDone(detail: await repo.confirm(ticketId, request));
      } on Problem catch (p) {
        if (resend && p.code == FeedbackProblemCodes.ticketInvalidTransition && currentStatusOf(p) == TicketStatuses.closedVerified) {
          return const FeedbackDone();
        }
        final known = _common(p);
        if (known != null) return known;
        if (!isWaitable(p) || attempt >= feedbackBackoff.length) return FeedbackFailed(problem: p);
        final wait = waitBeforeRetry(attempt, p);
        onProgress?.call(FeedbackWaiting(wait));
        await _sleep(wait);
      }
    }
  }
}

// ------------------------------------------------------------------ dispute

/// Dispute with one fresh photo (FR-12): `upload-urls DISPUTE` → `PUT` (no
/// auth header) → `POST /tickets/{id}/disputes {reason, media_key}`.
///
/// - Storage 403 (expired URL) → new URL **once**, then an error.
/// - `403 MEDIA_KEY_NOT_OWNED` → new URL + upload, resend **once**.
/// - `503` / `429` / no response → §18 wait, resend the **same body**.
/// - A resend answered `409 DISPUTE_EXISTS` (checked before the status, §20.4)
///   or `409 TICKET_INVALID_TRANSITION` with `current_status:
///   DISPUTED_ESCALATED` → done: the first send went through.
/// - "Try again" ([run] again) keeps the uploaded key: no new upload.
class DisputeFlow {
  new({required this.repo, required this.uploader, required this.ticketId, required this.reason, required this.bytes, Sleep? sleep})
    : _sleep = sleep ?? _realSleep;

  final FeedbackRepository repo;
  final MediaUploader uploader;
  final String ticketId;
  final String reason;
  final Uint8List bytes;
  final Sleep _sleep;

  String? _mediaKey;
  bool _sent = false;
  bool _keyRenewed = false;

  Future<FeedbackOutcome> run({void Function(FeedbackProgress progress)? onProgress}) async {
    for (var attempt = 0; ; attempt++) {
      if (_mediaKey == null) {
        final failed = await _upload(onProgress);
        if (failed != null) return failed;
      }
      onProgress?.call(const FeedbackSending());
      final resend = _sent;
      _sent = true;
      try {
        return FeedbackDone(
          dispute: await repo.dispute(ticketId, DisputeRequest(reason: reason, mediaKey: _mediaKey!)),
        );
      } on Problem catch (p) {
        if (resend &&
            (p.code == FeedbackProblemCodes.disputeExists ||
                (p.code == FeedbackProblemCodes.ticketInvalidTransition && currentStatusOf(p) == TicketStatuses.disputedEscalated))) {
          return const FeedbackDone();
        }
        if (p.code == FeedbackProblemCodes.mediaKeyNotOwned && !_keyRenewed) {
          _keyRenewed = true;
          _mediaKey = null;
          _sent = false;
          continue;
        }
        final known = _common(p);
        if (known != null) return known;
        if (!isWaitable(p) || attempt >= feedbackBackoff.length) return FeedbackFailed(problem: p);
        final wait = waitBeforeRetry(attempt, p);
        onProgress?.call(FeedbackWaiting(wait));
        await _sleep(wait);
      }
    }
  }

  Future<FeedbackOutcome?> _upload(void Function(FeedbackProgress progress)? onProgress) async {
    for (var attempt = 0, renewed = false; ; attempt++) {
      final MediaUploadTarget target;
      try {
        onProgress?.call(const FeedbackUploading(0));
        target = await repo.disputeUploadUrl(ticketId);
        await uploader.upload(target, bytes, onProgress: (f) => onProgress?.call(FeedbackUploading(f)));
      } on Problem catch (p) {
        final known = _common(p);
        if (known != null) return known;
        if (!isWaitable(p) || attempt >= feedbackBackoff.length) return FeedbackFailed(problem: p);
        final wait = waitBeforeRetry(attempt, p);
        onProgress?.call(FeedbackWaiting(wait));
        await _sleep(wait);
        continue;
      } on MediaUploadExpired {
        if (renewed) return const FeedbackFailed(uploadFailed: true);
        renewed = true;
        continue;
      } on MediaUploadFailed {
        return const FeedbackFailed(uploadFailed: true);
      }
      _mediaKey = target.key;
      return null;
    }
  }
}
