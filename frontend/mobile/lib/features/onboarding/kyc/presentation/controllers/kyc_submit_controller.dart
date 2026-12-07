import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/kyc_api_repository.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_submit_flow.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_capture_controller.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'kyc_submit_controller.g.dart';

/// Clock + back-off sleep of the submit flow (overridden in tests).
@riverpod
KycFlowTiming kycFlowTiming(Ref ref) => const KycFlowTiming();

@immutable
class KycFlowTiming {
  const new({this.now = _now, this.sleep = _sleep});

  final DateTime Function() now;
  final Future<void> Function(Duration) sleep;

  static DateTime _now() => DateTime.now().toUtc();
  static Future<void> _sleep(Duration d) => Future<void>.delayed(d);
}

enum KycSubmitPhase { idle, uploading, submitting, done }

@immutable
class KycSubmitState {
  const new({this.phase = KycSubmitPhase.idle, this.progress = 0, this.outcome});

  final KycSubmitPhase phase;

  /// Overall upload progress 0–1 (three files).
  final double progress;
  final KycSubmitOutcome? outcome;

  bool get busy => phase == KycSubmitPhase.uploading || phase == KycSubmitPhase.submitting;
}

/// Review screen's "Upload and submit" (P2-05 R4).
///
/// After 202 the session token is refreshed once, so the onboarding hub
/// (which reads `kyc_status` from the session) shows "Waiting for review";
/// after `KYC_ALREADY_VERIFIED` it is refreshed so the router opens home (D7-2).
@riverpod
class KycSubmitController extends _$KycSubmitController {
  @override
  KycSubmitState build() => const KycSubmitState();

  Future<KycSubmitOutcome> submit() async {
    if (state.busy) return state.outcome ?? const KycSubmitFailed();
    final capture = ref.read(kycCaptureControllerProvider);
    final blinkAt = capture.blinkCompletedAt;
    if (!capture.complete || blinkAt == null) return _finish(const KycSelfieTooOld());

    final captureController = ref.read(kycCaptureControllerProvider.notifier);
    final timing = ref.read(kycFlowTimingProvider);
    final flow = KycSubmitFlow(
      repository: ref.read(kycRepositoryProvider),
      uploader: ref.read(kycFileUploaderProvider),
      readImage: captureController.read,
      now: timing.now,
      sleep: timing.sleep,
      // 503: wait what the server says (Retry-After), else 1/2/4 s.
      retryAfterOf: (p) => p.retryAfter,
    );
    state = const KycSubmitState(phase: KycSubmitPhase.uploading);
    final outcome = await flow.run(
      blinkCompletedAt: blinkAt,
      onProgress: (doc, fraction) {
        if (!ref.mounted) return;
        final overall = (doc.index + fraction) / KycDocument.values.length;
        state = KycSubmitState(phase: overall >= 1 ? KycSubmitPhase.submitting : KycSubmitPhase.uploading, progress: overall.clamp(0, 1));
      },
    );

    final session = ref.read(sessionControllerProvider.notifier);
    switch (outcome) {
      case KycSubmitted():
        await captureController.clear();
        await session.refresh();
      case KycAlreadyInProgress():
        await captureController.clear();
      case KycAlreadyVerified():
        await captureController.clear();
        await session.refresh();
      case KycSelfieTooOld():
        captureController.retake(KycDocument.selfie);
      case KycSubmitFailed():
        break;
    }
    return _finish(outcome);
  }

  KycSubmitOutcome _finish(KycSubmitOutcome outcome) {
    if (ref.mounted) state = KycSubmitState(phase: KycSubmitPhase.done, progress: 1, outcome: outcome);
    return outcome;
  }
}
