import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_repository.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_draft.dart';
import 'package:meta/meta.dart';

/// One submission of a draft (P3-03 R5): the `Idempotency-Key` created when
/// Submit was first tapped and the media keys once the photos are uploaded.
/// The flow controller keeps it between "Try again" taps.
@immutable
class SubmitSession {
  const new({required this.idempotencyKey, this.mediaKeys, this.keySent = false});

  final String idempotencyKey;

  /// `null` until the photos are uploaded (`[]` for an upvote without photos).
  final List<String>? mediaKeys;

  /// A `POST /tickets` with [idempotencyKey] was sent (it may have reached the
  /// server). New media keys then need a new idempotency key (a different body).
  final bool keySent;

  SubmitSession copyWith({String? idempotencyKey, List<String>? mediaKeys, bool clearMediaKeys = false, bool? keySent}) => SubmitSession(
    idempotencyKey: idempotencyKey ?? this.idempotencyKey,
    mediaKeys: clearMediaKeys ? null : (mediaKeys ?? this.mediaKeys),
    keySent: keySent ?? this.keySent,
  );

  /// No key, no storage key (both identify the user's request).
  @override
  String toString() => 'SubmitSession(uploaded: ${mediaKeys != null}, sent: $keySent)';
}

/// How one run of [ReportSubmitFlow] ended.
sealed class SubmitOutcome {
  const new();
}

/// `202`: poll [receipt].
final class SubmitAccepted extends SubmitOutcome {
  const new(this.receipt);

  final IntakeReceipt receipt;
}

/// `403 KYC_REQUIRED`: send the citizen to onboarding.
final class SubmitKycRequired extends SubmitOutcome {
  const new();
}

/// `422` other than `IDEMPOTENCY_KEY_REUSED`: show the field errors.
final class SubmitInvalid extends SubmitOutcome {
  const new(this.problem);

  final Problem problem;

  List<ProblemFieldError> get errors => problem.errors;
}

/// Anything else. "Try again" (same session) is offered when [retryable].
final class SubmitFailed extends SubmitOutcome {
  const new({this.problem, this.upload, this.uploadExpired = false});

  final Problem? problem;
  final MediaUploadFailed? upload;

  /// The storage URLs expired twice in a row.
  final bool uploadExpired;

  bool get retryable => upload != null || uploadExpired || (problem?.retryable ?? false) || (problem?.isNetwork ?? false);

  /// Seconds to wait before "Try again" (`Retry-After` of a 429 / 503).
  int? get retryAfter => problem?.retryAfter;
}

/// Progress callbacks for the review screen.
sealed class SubmitProgress {
  const new();
}

/// Photos are uploading; [fraction] of all bytes (0–1).
final class SubmitUploading extends SubmitProgress {
  const new(this.fraction);

  final double fraction;
}

/// `POST /tickets` is on its way.
final class SubmitSending extends SubmitProgress {
  const new();
}

/// Waiting [delay] before resending the same body with the same key
/// (attempt [attempt] of the back-off, or a `429`).
final class SubmitWaiting extends SubmitProgress {
  const new(this.delay, {required this.attempt, this.rateLimited = false});

  final Duration delay;
  final int attempt;
  final bool rateLimited;
}

/// Upload URLs → direct `PUT`s → `POST /api/civic/tickets` (P3-03 R5,
/// SAD Table 4.9, architecture.md §17). The rules, in the order the code
/// applies them:
///
/// 1. Upvote with 0 photos → no `upload-urls` call (`media_keys: []`).
/// 2. Storage 403 (`MediaUploadExpired`) → new URLs **once**, then [SubmitFailed].
/// 3. `503` / network error on `POST /tickets` → back-off [backoff]
///    (2 s, 4 s, 8 s; a longer `Retry-After` wins) with the **same key** and
///    the **same body**, then [SubmitFailed] (retryable: "Try again" with the
///    same session, so the same key).
/// 4. `429` → wait `Problem.retryAfter` (default [defaultRateLimitWait]) and
///    resend, at most [maxRateLimitWaits] times.
/// 5. `403 KYC_REQUIRED` → [SubmitKycRequired] (onboarding).
/// 6. `403 MEDIA_KEY_NOT_OWNED` → new URLs + upload again with a **new key**
///    (the body changes), once.
/// 7. `422 IDEMPOTENCY_KEY_REUSED` → **new key**, resend once.
/// 8. Other `422` → [SubmitInvalid] (field errors).
/// 9. A retry after 3 / 4 never uploads again: the media keys are kept in the
///    session, so one successful `202` never costs two uploads.
@immutable
class ReportSubmitFlow {
  const new({
    required this.repository,
    required this.uploader,
    required this.newKey,
    this.sleep = _sleep,
    this.backoff = const [Duration(seconds: 2), Duration(seconds: 4), Duration(seconds: 8)],
    this.maxRateLimitWaits = 2,
    this.defaultRateLimitWait = const Duration(seconds: 5),
    this.maxWait = const Duration(seconds: 30),
  });

  final CivicIntakeRepository repository;
  final MediaUploader uploader;

  /// Creates an `Idempotency-Key` (UUID v4 from `Random.secure()`).
  final String Function() newKey;
  final Future<void> Function(Duration) sleep;
  final List<Duration> backoff;
  final int maxRateLimitWaits;
  final Duration defaultRateLimitWait;

  /// Upper bound for any single wait (a huge `Retry-After` is clamped).
  final Duration maxWait;

  static Future<void> _sleep(Duration d) => Future<void>.delayed(d);

  /// `503` or no response at all: resend the same request later.
  static bool isTransient(Problem p) => p.isNetwork || p.status == 503;

  Duration _delay(Duration base, int? retryAfterSeconds) {
    final after = retryAfterSeconds == null ? Duration.zero : Duration(seconds: retryAfterSeconds);
    final d = after > base ? after : base;
    return d > maxWait ? maxWait : d;
  }

  /// Runs one submission of [draft]. [onSession] receives every change of the
  /// session (keep it for "Try again").
  Future<SubmitOutcome> run(
    ReportDraft draft,
    SubmitSession session, {
    required void Function(SubmitSession session) onSession,
    void Function(SubmitProgress progress)? onProgress,
  }) async {
    var s = session;
    void save(SubmitSession next) {
      s = next;
      onSession(next);
    }

    var urlsRenewed = false;
    var reuploadedForOwner = false;
    var keyRenewed = false;
    var transientRetries = 0;
    var rateLimitWaits = 0;

    while (true) {
      // Rules 1, 2, 9: upload only while the session has no media keys.
      if (s.mediaKeys == null) {
        final List<String> keys;
        if (draft.photos.isEmpty) {
          keys = const [];
        } else {
          try {
            keys = await _uploadAll(draft.photos, onProgress);
          } on MediaUploadExpired {
            if (urlsRenewed) return const SubmitFailed(uploadExpired: true);
            urlsRenewed = true;
            continue;
          } on MediaUploadFailed catch (e) {
            return SubmitFailed(upload: e);
          } on Problem catch (p) {
            if (p.code == ProblemCodes.kycRequired) return const SubmitKycRequired();
            return SubmitFailed(problem: p);
          }
        }
        // New media keys after a POST with this key → another body → another key.
        save(SubmitSession(idempotencyKey: s.keySent ? newKey() : s.idempotencyKey, mediaKeys: keys));
      }

      final body = draft.toBody(s.mediaKeys!);
      try {
        onProgress?.call(const SubmitSending());
        save(s.copyWith(keySent: true));
        return SubmitAccepted(await repository.submit(body, idempotencyKey: s.idempotencyKey));
      } on Problem catch (p) {
        // Rule 3: same key, same body, back-off.
        if (isTransient(p)) {
          if (transientRetries >= backoff.length) return SubmitFailed(problem: p);
          final delay = _delay(backoff[transientRetries], p.retryAfter);
          transientRetries++;
          onProgress?.call(SubmitWaiting(delay, attempt: transientRetries));
          await sleep(delay);
          continue;
        }
        // Rule 4.
        if (p.status == 429) {
          if (rateLimitWaits >= maxRateLimitWaits) return SubmitFailed(problem: p);
          rateLimitWaits++;
          final delay = _delay(Duration.zero, p.retryAfter ?? defaultRateLimitWait.inSeconds);
          onProgress?.call(SubmitWaiting(delay, attempt: rateLimitWaits, rateLimited: true));
          await sleep(delay);
          continue;
        }
        switch (p.code) {
          // Rule 5.
          case ProblemCodes.kycRequired:
            return const SubmitKycRequired();
          // Rule 6.
          case CivicProblemCodes.mediaKeyNotOwned:
            if (reuploadedForOwner) return SubmitFailed(problem: p);
            reuploadedForOwner = true;
            save(SubmitSession(idempotencyKey: newKey()));
          // Rule 7.
          case CivicProblemCodes.idempotencyKeyReused:
            if (keyRenewed) return SubmitFailed(problem: p);
            keyRenewed = true;
            save(s.copyWith(idempotencyKey: newKey(), keySent: false));
          // Rule 8.
          case _ when p.status == 422:
            return SubmitInvalid(p);
          default:
            return SubmitFailed(problem: p);
        }
      }
    }
  }

  Future<List<String>> _uploadAll(List<ReportPhoto> photos, void Function(SubmitProgress)? onProgress) async {
    final targets = await repository.initialUploadUrls(photos.length);
    if (targets.length != photos.length) throw const MediaUploadFailed();
    final total = photos.fold<int>(0, (sum, p) => sum + p.bytes.length);
    var done = 0;
    onProgress?.call(const SubmitUploading(0));
    for (var i = 0; i < photos.length; i++) {
      final bytes = photos[i].bytes;
      if (bytes.length > targets[i].maxBytes) throw const MediaUploadFailed(statusCode: 413);
      final before = done;
      await uploader.upload(
        targets[i],
        bytes,
        onProgress: (f) => onProgress?.call(SubmitUploading(total == 0 ? 1 : (before + bytes.length * f) / total)),
      );
      done += bytes.length;
      onProgress?.call(SubmitUploading(total == 0 ? 1 : done / total));
    }
    return [for (final t in targets) t.key];
  }
}
