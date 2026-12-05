/// Route paths. Keep in sync with `app_router.dart` and `role_guard.dart`.
abstract final class Routes {
  static const login = '/login';
  static const onboarding = '/onboarding';
  static const home = '/home';

  /// Always reachable for a signed-in citizen, whatever the KYC status (D6-3).
  static const sos = '/sos';
  static const crew = '/crew';
  static const staffUseWeb = '/staff-use-web';

  /// Debug builds only.
  static const devKit = '/dev/kit';
}
