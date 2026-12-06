import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/screens/kyc_id_capture_screen.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/screens/kyc_review_screen.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/screens/kyc_selfie_screen.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/screens/kyc_status_screen.dart';
import 'package:go_router/go_router.dart';

/// e-KYC paths (P2-05 R1). `/onboarding/kyc` itself is P2-04's route; its
/// builder becomes `KycIntroScreen` and [kycChildRoutes] are its children.
abstract final class KycRoutes {
  static const intro = '/onboarding/kyc';
  static const idFront = '/onboarding/kyc/id-front';
  static const idBack = '/onboarding/kyc/id-back';
  static const selfie = '/onboarding/kyc/selfie';
  static const review = '/onboarding/kyc/review';
  static const status = '/onboarding/kyc/status';

  /// Query flag: the capture screen was opened from the review screen's
  /// "Retake" and returns there.
  static const retakeParam = 'retake';

  static String capture(KycDocument document, {bool retake = false}) {
    final path = switch (document) {
      KycDocument.idFront => idFront,
      KycDocument.idBack => idBack,
      KycDocument.selfie => selfie,
    };
    return retake ? '$path?$retakeParam=1' : path;
  }
}

String _child(String fullPath) => fullPath.substring(fullPath.lastIndexOf('/') + 1);

bool _retake(GoRouterState state) => state.uri.queryParameters[KycRoutes.retakeParam] == '1';

/// Children of the `/onboarding/kyc` route.
final List<RouteBase> kycChildRoutes = [
  GoRoute(
    path: _child(KycRoutes.idFront),
    builder: (context, state) => KycIdCaptureScreen(document: KycDocument.idFront, returnToReview: _retake(state)),
  ),
  GoRoute(
    path: _child(KycRoutes.idBack),
    builder: (context, state) => KycIdCaptureScreen(document: KycDocument.idBack, returnToReview: _retake(state)),
  ),
  GoRoute(
    path: _child(KycRoutes.selfie),
    builder: (context, state) => KycSelfieScreen(returnToReview: _retake(state)),
  ),
  GoRoute(path: _child(KycRoutes.review), builder: (context, state) => const KycReviewScreen()),
  GoRoute(path: _child(KycRoutes.status), builder: (context, state) => const KycStatusScreen()),
];
