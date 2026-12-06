import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/image_quality.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/blink_detector.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';

/// Plain-language texts for KYC states (DESIGN_SYSTEM §8).
extension KycMessages on AppLocalizations {
  String kycRejection(KycRejectionCode? code) => switch (code) {
    KycRejectionCode.idUnreadable => kycRejectIdUnreadable,
    KycRejectionCode.faceMismatch => kycRejectFaceMismatch,
    KycRejectionCode.livenessFailed => kycRejectLivenessFailed,
    KycRejectionCode.uploadMissing => kycRejectUploadMissing,
    KycRejectionCode.duplicateIdentity => kycRejectDuplicateIdentity,
    KycRejectionCode.unknown || null => kycRejectUnknown,
  };

  /// Live hint under the frame.
  String kycFrameHint(QualityIssue? issue) => switch (issue) {
    QualityIssue.tooDark => kycHintTooDark,
    QualityIssue.tooBlurry => kycHintTooBlurry,
    QualityIssue.notSteady => kycHintHoldSteady,
    QualityIssue.tooSmall => kycHintAlign,
    null => kycHintReady,
  };

  /// Why a still must be retaken (R3).
  String kycRetakeReason(QualityIssue issue) => switch (issue) {
    QualityIssue.tooSmall => kycRetakeTooSmall,
    QualityIssue.tooDark => kycRetakeTooDark,
    QualityIssue.tooBlurry || QualityIssue.notSteady => kycRetakeTooBlurry,
  };

  String kycBlinkHint(BlinkHint hint) => switch (hint) {
    BlinkHint.blinkSlowly => kycHintBlink,
    BlinkHint.noFace || BlinkHint.multipleFaces => kycHintNoFace,
    BlinkHint.holdStill => kycHintHoldStill,
  };

  String kycDocumentTitle(KycDocument document) => switch (document) {
    KycDocument.idFront => kycStepFront,
    KycDocument.idBack => kycStepBack,
    KycDocument.selfie => kycStepSelfie,
  };
}
