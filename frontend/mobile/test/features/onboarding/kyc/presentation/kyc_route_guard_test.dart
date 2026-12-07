import 'package:citypulse_mobile/app/router/role_guard.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:flutter_test/flutter_test.dart';

/// The e-KYC paths under the router's guard (P2-05 R8): an unverified,
/// pending or rejected citizen can open every KYC screen, also right after
/// the post-submit refresh turns the session PENDING; a VERIFIED citizen is
/// sent home.
void main() {
  const paths = [KycRoutes.intro, KycRoutes.idFront, KycRoutes.idBack, KycRoutes.selfie, KycRoutes.review, KycRoutes.status];

  SessionState citizen(KycStatus kyc) =>
      SessionState(loggedIn: true, role: UserRole.citizen, kycStatus: kyc, userId: 'u', fullName: 'Nour Citizen');

  for (final kyc in [KycStatus.unverified, KycStatus.pending, KycStatus.rejected]) {
    for (final path in paths) {
      test('${kyc.wire} citizen may open $path', () {
        expect(roleRedirect(citizen(kyc), path, devKitEnabled: false), isNull);
      });
    }
  }

  test('VERIFIED citizen on a KYC screen → /home', () {
    for (final path in paths) {
      expect(roleRedirect(citizen(KycStatus.verified), path, devKitEnabled: false), '/home');
    }
  });

  test('retake links keep their query and stay allowed', () {
    expect(roleRedirect(citizen(KycStatus.unverified), '${KycRoutes.idBack}?retake=1', devKitEnabled: false), isNull);
  });
}
