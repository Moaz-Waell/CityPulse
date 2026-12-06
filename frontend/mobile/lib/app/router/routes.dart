/// Route paths. Keep in sync with `app_router.dart` and `role_guard.dart`.
abstract final class Routes {
  /// Start-up while the stored session is checked (no flash of `/login`).
  static const splash = '/splash';
  static const login = '/login';

  // Sign-up (P2-04 R1) — reachable without a session only.
  static const signup = '/signup';
  static const signupOtp = '/signup/otp';
  static const signupDetails = '/signup/details';

  // Forgot password (P2-04 R2) — reachable without a session only.
  static const resetPhone = '/reset';
  static const resetOtp = '/reset/otp';
  static const resetPassword = '/reset/password';

  /// Onboarding hub (CITIZEN not VERIFIED).
  static const onboarding = '/onboarding';
  static const onboardingAddress = '/onboarding/address';

  /// Identity check (P2-05 replaces the placeholder builder).
  static const onboardingKyc = '/onboarding/kyc';
  static const home = '/home';

  /// Always reachable for a signed-in citizen, whatever the KYC status (D6-3).
  static const sos = '/sos';
  static const crew = '/crew';
  static const staffUseWeb = '/staff-use-web';

  /// Debug builds only.
  static const devKit = '/dev/kit';

  /// Paths a signed-out user may open: `/login` and the sign-up / reset flows.
  static const List<String> publicRoots = [login, signup, resetPhone];
}
