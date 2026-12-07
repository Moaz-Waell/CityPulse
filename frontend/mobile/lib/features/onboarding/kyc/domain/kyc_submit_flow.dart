import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_repository.dart';
import 'package:meta/meta.dart';

/// Result of one "Upload and submit" run (P2-05 R4).
sealed class KycSubmitOutcome {
  const new();
}

/// 202 `PENDING`: go to the status screen.
final class KycSubmitted extends KycSubmitOutcome {
  const new();
}

/// 409 `KYC_IN_PROGRESS`: an attempt is already under review → status screen.
final class KycAlreadyInProgress extends KycSubmitOutcome {
  const new();
}

/// 409 `KYC_ALREADY_VERIFIED`: refresh the session and go home.
final class KycAlreadyVerified extends KycSubmitOutcome {
  const new();
}

/// The blink is too old to be accepted (architecture.md §15: 10 min): retake the selfie.
final class KycSelfieTooOld extends KycSubmitOutcome {
  const new();
}

/// Anything else. [problem] for API failures, [upload] for storage failures.
final class KycSubmitFailed extends KycSubmitOutcome {
  const new({this.problem, this.upload});

  final Problem? problem;
  final KycUploadFailed? upload;

  /// Worth offering "Try again" on the review screen.
  bool get retryable => upload != null || (problem?.retryable ?? false);
}

/// Progress of one file: [document] is at [fraction] (0–1).
typedef KycUploadProgress = void Function(KycDocument document, double fraction);

/// Upload URLs → three direct `PUT`s → `POST /kyc` (P2-05 R4, P2-02 §10).
///
/// - Storage 403 (URL expired) → new URLs **once**, re-upload all three.
/// - `403 KYC_KEY_NOT_OWNED` or `422 kyc_record_id ALREADY_USED` → new URLs
///   and re-upload, **once**.
/// - `503` → retry `POST /kyc` with the **same** `kyc_record_id`, at most
///   [maxSubmitRetries] times with back-off (`Retry-After` when given).
/// - Blink older than [maxBlinkAge] at submit → [KycSelfieTooOld] (the server
///   allows 10 min; 8 leaves room for clock skew and the uploads).
@immutable
class KycSubmitFlow {
  const new({
    required this.repository,
    required this.uploader,
    required this.readImage,
    this.now = _utcNow,
    this.sleep = _sleep,
    this.retryAfterOf = _noRetryAfter,
    this.maxBlinkAge = const Duration(minutes: 8),
    this.maxSubmitRetries = 3,
  });

  final KycRepository repository;
  final KycFileUploader uploader;
  final KycImageReader readImage;
  final DateTime Function() now;
  final Future<void> Function(Duration) sleep;

  /// Seconds from a problem's `Retry-After` header, if the app parses it.
  final int? Function(Problem problem) retryAfterOf;
  final Duration maxBlinkAge;
  final int maxSubmitRetries;

  static DateTime _utcNow() => DateTime.now().toUtc();
  static Future<void> _sleep(Duration d) => Future<void>.delayed(d);
  static int? _noRetryAfter(Problem _) => null;

  /// Back-off before submit retry [attempt] (1-based): `Retry-After` or 1 s, 2 s, 4 s.
  Duration retryDelay(Problem problem, int attempt) {
    final seconds = retryAfterOf(problem);
    if (seconds != null && seconds > 0) return Duration(seconds: seconds.clamp(1, 30));
    return Duration(seconds: 1 << (attempt - 1));
  }

  bool blinkTooOld(DateTime blinkCompletedAt) => now().difference(blinkCompletedAt.toUtc()) > maxBlinkAge;

  Future<KycSubmitOutcome> run({required DateTime blinkCompletedAt, KycUploadProgress? onProgress}) async {
    if (blinkTooOld(blinkCompletedAt)) return const KycSelfieTooOld();
    final liveness = BlinkLiveness(blinkCompletedAt);
    var urlsRenewedForExpiry = false;
    var restartedForRecord = false;
    var submitRetries = 0;

    KycUploadSession? session;
    var uploaded = false;
    while (true) {
      try {
        if (session == null) {
          session = await repository.requestUploadUrls();
          uploaded = false;
        }
        if (!uploaded) {
          await _uploadAll(session, onProgress);
          uploaded = true;
        }
        if (blinkTooOld(blinkCompletedAt)) return const KycSelfieTooOld();
        await repository.submit(session.kycRecordId, liveness);
        return const KycSubmitted();
      } on KycUploadExpired {
        if (urlsRenewedForExpiry) return const KycSubmitFailed(upload: KycUploadFailed(statusCode: 403));
        urlsRenewedForExpiry = true;
        session = null;
      } on KycUploadFailed catch (e) {
        return KycSubmitFailed(upload: e);
      } on Problem catch (p) {
        switch (p.code) {
          case KycProblemCodes.inProgress:
            return const KycAlreadyInProgress();
          case KycProblemCodes.alreadyVerified:
            return const KycAlreadyVerified();
          case KycProblemCodes.keyNotOwned:
          case ProblemCodes.validationFailed when _recordAlreadyUsed(p):
            if (restartedForRecord) return KycSubmitFailed(problem: p);
            restartedForRecord = true;
            session = null;
          case ProblemCodes.serviceUnavailable when uploaded && session != null:
            if (submitRetries >= maxSubmitRetries) return KycSubmitFailed(problem: p);
            submitRetries++;
            await sleep(retryDelay(p, submitRetries));
          default:
            return KycSubmitFailed(problem: p);
        }
      }
    }
  }

  static bool _recordAlreadyUsed(Problem p) =>
      p.errors.any((e) => e.field == KycProblemCodes.recordIdField && e.code == KycProblemCodes.alreadyUsed);

  Future<void> _uploadAll(KycUploadSession session, KycUploadProgress? onProgress) async {
    for (final doc in KycDocument.values) {
      final target = session.uploads[doc];
      if (target == null) throw const KycUploadFailed();
      onProgress?.call(doc, 0);
      await uploader.upload(target, await readImage(doc), onProgress: (f) => onProgress?.call(doc, f));
      onProgress?.call(doc, 1);
    }
  }
}
