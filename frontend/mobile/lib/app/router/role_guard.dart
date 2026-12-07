import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';

/// Pure redirect rules for `go_router` (CLAUDE.md §7.2, Kickoff Plan §2.2).
///
/// Returns the path to redirect to, or `null` to stay on [location].
///
/// 1. `/dev/kit` is open in debug builds ([devKitEnabled]); otherwise it is
///    treated like any unknown path.
/// 2. Session being restored at start-up → `/splash` (and `/splash` is left
///    as soon as the session is known).
/// 3. No session → `/login`, except the public flows `/signup/**` and
///    `/reset/**` (P2-04 R6).
/// 4. Signed in: the public flows are no longer reachable (rules below send
///    the user to their role's place).
/// 5. `WORKER` → `/crew`.
/// 6. `DISPATCHER` / `MANAGER` → `/staff-use-web`.
/// 7. `CITIZEN`: `/sos` is **always** allowed (D6-3, SAD: "SOS works for any
///    signed-in citizen"). Not `VERIFIED` → `/onboarding/**`. `VERIFIED` →
///    `/home`, `/report/**`, `/tickets/**` (P3-03); anything else → `/home`
///    (and `/onboarding` is no longer reachable).
String? roleRedirect(SessionState session, String location, {required bool devKitEnabled}) {
  if (devKitEnabled && _isUnder(location, Routes.devKit)) return null;

  if (session.restoring) return location == Routes.splash ? null : Routes.splash;

  if (!session.loggedIn || session.role == null) {
    return isPublicRoute(location) ? null : Routes.login;
  }

  final String target;
  switch (session.role!) {
    case UserRole.worker:
      target = Routes.crew;
    case UserRole.dispatcher:
    case UserRole.manager:
      target = Routes.staffUseWeb;
    case UserRole.citizen:
      if (_isUnder(location, Routes.sos)) return null;
      if (session.kycStatus == KycStatus.verified) {
        return Routes.verifiedCitizenRoots.any((root) => _isUnder(location, root)) ? null : Routes.home;
      }
      target = Routes.onboarding;
  }
  return _isUnder(location, target) ? null : target;
}

/// `/login`, `/signup/**`, `/reset/**`: open without a session.
bool isPublicRoute(String location) => Routes.publicRoots.any((root) => _isUnder(location, root));

bool _isUnder(String location, String base) => location == base || location.startsWith('$base/');
