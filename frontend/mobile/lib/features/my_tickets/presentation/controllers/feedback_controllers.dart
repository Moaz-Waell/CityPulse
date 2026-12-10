import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:citypulse_mobile/core/media/image_compressor.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/civic_report/data/civic_intake_api.dart';
import 'package:citypulse_mobile/features/civic_report/domain/photo_budget.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:citypulse_mobile/features/my_tickets/data/feedback_api.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/feedback_flows.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/controllers/my_tickets_controller.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'feedback_controllers.g.dart';

/// §18 waits; tests override it (no real delays).
@riverpod
Sleep feedbackSleep(Ref ref) => Future<void>.delayed;

/// `403 NOT_TICKET_REPORTER` seen for this ticket: the actions stay hidden.
@riverpod
class FeedbackBlocked extends _$FeedbackBlocked {
  @override
  bool build(String ticketId) => false;

  void block() => state = true;
}

/// After a confirm or dispute: reload what changed (R4).
void applyFeedbackOutcome(Ref ref, String ticketId, FeedbackOutcome outcome) {
  switch (outcome) {
    case FeedbackNotReporter():
      ref.read(feedbackBlockedProvider(ticketId).notifier).block();
    case FeedbackDone() || FeedbackConflict() || FeedbackDisputeExists():
      ref
        ..invalidate(ticketDetailProvider(ticketId))
        ..invalidate(myTicketsControllerProvider);
    case FeedbackFailed():
      break;
  }
}

/// Waits [seconds] (a final `Retry-After`) with "Wait N s" shown, then clears it.
Future<void> _cooldown(Ref ref, int? seconds, void Function(Duration? waiting) set) async {
  if (seconds == null || seconds <= 0) return;
  final wait = Duration(seconds: seconds > 30 ? 30 : seconds);
  set(wait);
  await ref.read(feedbackSleepProvider)(wait);
  if (ref.mounted) set(null);
}

// ------------------------------------------------------------------ confirm

@immutable
class ConfirmState {
  const new({this.draft = const RatingDraft(), this.showErrors = false, this.sending = false, this.waiting, this.failure});

  final RatingDraft draft;

  /// "Send" was pressed with a missing rating (both required).
  final bool showErrors;
  final bool sending;

  /// §18 wait before a resend ("Wait N s"); "Send" stays disabled.
  final Duration? waiting;
  final FeedbackFailed? failure;

  bool get canSend => !sending && waiting == null;

  ConfirmState copyWith({RatingDraft? draft, bool? showErrors, bool? sending, FeedbackFailed? failure, bool clearFailure = false}) =>
      ConfirmState(
        draft: draft ?? this.draft,
        showErrors: showErrors ?? this.showErrors,
        sending: sending ?? this.sending,
        waiting: waiting,
        failure: clearFailure ? null : (failure ?? this.failure),
      );

  ConfirmState withWaiting(Duration? w) =>
      ConfirmState(draft: draft, showErrors: showErrors, sending: sending, waiting: w, failure: failure);
}

/// The Confirm & rate sheet (R2): both ratings required, optional comment,
/// one request at a time (double tap protection).
@riverpod
class ConfirmController extends _$ConfirmController {
  bool _busy = false;
  ConfirmFlow? _flow;
  String? _flowBody;

  @override
  ConfirmState build(String ticketId) => const ConfirmState();

  void setSpeed(int v) => state = state.copyWith(
    draft: RatingDraft(speed: v, quality: state.draft.quality, comment: state.draft.comment),
  );

  void setQuality(int v) => state = state.copyWith(
    draft: RatingDraft(speed: state.draft.speed, quality: v, comment: state.draft.comment),
  );

  void setComment(String v) => state = state.copyWith(
    draft: RatingDraft(speed: state.draft.speed, quality: state.draft.quality, comment: v),
  );

  /// Sends the rating. Returns the outcome for the sheet (close + toast), or
  /// `null` when nothing was sent (incomplete, or a send already running).
  Future<FeedbackOutcome?> submit() async {
    if (_busy || state.waiting != null) return null;
    final request = state.draft.toRequest();
    if (request == null) {
      state = state.copyWith(showErrors: true);
      return null;
    }
    _busy = true;
    try {
      // Same body → same flow, so a resend after a lost response is recognised.
      final body = jsonEncode(request.toJson());
      if (_flow == null || _flowBody != body) {
        _flow = ConfirmFlow(
          repo: ref.read(feedbackRepositoryProvider),
          ticketId: ticketId,
          request: request,
          sleep: ref.read(feedbackSleepProvider),
        );
        _flowBody = body;
      }
      state = state.copyWith(sending: true, clearFailure: true);
      final outcome = await _flow!.run(
        onProgress: (p) {
          if (!ref.mounted) return;
          state = state.withWaiting(p is FeedbackWaiting ? p.delay : null);
        },
      );
      if (!ref.mounted) return outcome;
      state = state.copyWith(sending: false, failure: outcome is FeedbackFailed ? outcome : null).withWaiting(null);
      applyFeedbackOutcome(ref, ticketId, outcome);
      if (outcome is FeedbackFailed) unawaited(_cooldown(ref, outcome.problem?.retryAfter, (w) => state = state.withWaiting(w)));
      return outcome;
    } finally {
      _busy = false;
    }
  }
}

// ------------------------------------------------------------------ dispute

enum DisputeStep {
  /// Typing the reason.
  reason,

  /// In-app camera open (no gallery).
  camera,

  /// The shot, with Retake / Send.
  review,

  /// Uploading + sending (or waiting to resend).
  sending,

  /// Sent; the screen goes back to the ticket.
  done,
}

@immutable
class DisputeState {
  const new({
    this.step = DisputeStep.reason,
    this.reason = '',
    this.showErrors = false,
    this.photo,
    this.progress,
    this.waiting,
    this.failure,
    this.shooting = false,
  });

  final DisputeStep step;
  final String reason;
  final bool showErrors;

  /// Compressed JPEG to send.
  final Uint8List? photo;

  /// Upload fraction 0–1, `null` once sending the dispute.
  final double? progress;
  final Duration? waiting;

  /// Last failure (shown on the review step with "Try again").
  final FeedbackFailed? failure;
  final bool shooting;

  bool get reasonValid => validDisputeReason(reason) != null;

  bool get reasonTooLong => reason.trim().length > maxFeedbackText;

  DisputeState copyWith({
    DisputeStep? step,
    String? reason,
    bool? showErrors,
    Uint8List? photo,
    double? progress,
    FeedbackFailed? failure,
    bool? shooting,
    bool clearPhoto = false,
    bool clearFailure = false,
    bool clearProgress = false,
  }) => DisputeState(
    step: step ?? this.step,
    reason: reason ?? this.reason,
    showErrors: showErrors ?? this.showErrors,
    photo: clearPhoto ? null : (photo ?? this.photo),
    progress: clearProgress ? null : (progress ?? this.progress),
    waiting: waiting,
    failure: clearFailure ? null : (failure ?? this.failure),
    shooting: shooting ?? this.shooting,
  );

  DisputeState withWaiting(Duration? w) => DisputeState(
    step: step,
    reason: reason,
    showErrors: showErrors,
    photo: photo,
    progress: progress,
    waiting: w,
    failure: failure,
    shooting: shooting,
  );
}

/// The dispute flow (R3): reason → in-app camera → review (retake) →
/// compress → upload (`DISPUTE`) → `POST /disputes`. The screen owns the
/// camera lease and passes `takePicture`.
@riverpod
class DisputeController extends _$DisputeController {
  bool _busy = false;
  DisputeFlow? _flow;

  @override
  DisputeState build(String ticketId) => const DisputeState();

  void setReason(String v) => state = state.copyWith(reason: v);

  /// Reason → camera (the reason is required, 1–500).
  void next() {
    if (!state.reasonValid) {
      state = state.copyWith(showErrors: true);
      return;
    }
    state = state.copyWith(step: DisputeStep.camera, showErrors: false);
  }

  void backToReason() {
    if (state.step == DisputeStep.camera) state = state.copyWith(step: DisputeStep.reason);
  }

  /// Shutter: takes the picture and compresses it (max 1920×1080, ≤ 1 MiB).
  Future<void> shoot(Future<String> Function() takePicture) async {
    if (_busy || state.step != DisputeStep.camera) return;
    _busy = true;
    state = state.copyWith(shooting: true);
    final files = ref.read(reportPhotoFilesProvider);
    String? path;
    try {
      path = await takePicture();
      final raw = await files.read(path);
      final size = await ref.read(photoSizeReaderProvider)(raw);
      final compressor = ref.read(imageCompressorProvider);
      final bytes = await const PhotoBudget().fit(
        (q) => compressor.compressFile(path!, width: size.width, height: size.height, jpegQuality: q),
      );
      if (!ref.mounted) return;
      _flow = null;
      state = state.copyWith(step: DisputeStep.review, photo: bytes, shooting: false, clearFailure: true, clearProgress: true);
    } on Object catch (e) {
      // Class name only: never a path or a URL (CLAUDE.md §1.5).
      AppLog.warn('dispute: photo failed (${e.runtimeType})');
      if (ref.mounted) state = state.copyWith(shooting: false);
    } finally {
      _busy = false;
      if (path != null) unawaited(files.delete(path).then((_) {}, onError: (Object _) {}));
    }
  }

  /// Review → camera: drops the shot (a new photo means a new upload).
  void retake() {
    if (_busy || state.step == DisputeStep.sending) return;
    _flow = null;
    state = state.copyWith(step: DisputeStep.camera, clearPhoto: true, clearFailure: true, clearProgress: true);
  }

  /// Uploads and sends; "Try again" calls it again (same upload, same body).
  Future<FeedbackOutcome?> send() async {
    final photo = state.photo;
    final reason = validDisputeReason(state.reason);
    if (_busy || photo == null || reason == null || state.waiting != null) return null;
    _busy = true;
    try {
      _flow ??= DisputeFlow(
        repo: ref.read(feedbackRepositoryProvider),
        uploader: ref.read(civicMediaUploaderProvider),
        ticketId: ticketId,
        reason: reason,
        bytes: photo,
        sleep: ref.read(feedbackSleepProvider),
      );
      state = state.copyWith(step: DisputeStep.sending, progress: 0, clearFailure: true);
      final outcome = await _flow!.run(
        onProgress: (p) {
          if (!ref.mounted) return;
          state = switch (p) {
            FeedbackUploading(:final fraction) => state.copyWith(progress: fraction).withWaiting(null),
            FeedbackSending() => state.copyWith(clearProgress: true).withWaiting(null),
            FeedbackWaiting(:final delay) => state.withWaiting(delay),
          };
        },
      );
      if (!ref.mounted) return outcome;
      if (outcome is FeedbackFailed) {
        state = state.copyWith(step: DisputeStep.review, failure: outcome, clearProgress: true).withWaiting(null);
        unawaited(_cooldown(ref, outcome.problem?.retryAfter, (w) => state = state.withWaiting(w)));
      } else {
        state = state.copyWith(step: DisputeStep.done, clearProgress: true).withWaiting(null);
      }
      applyFeedbackOutcome(ref, ticketId, outcome);
      return outcome;
    } finally {
      _busy = false;
    }
  }
}
