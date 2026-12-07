import 'package:citypulse_mobile/app/router/role_guard.dart';
import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:flutter_test/flutter_test.dart';

String? guard(SessionState s, String location, {bool devKit = false}) => roleRedirect(s, location, devKitEnabled: devKit);

const List<String> _allRoutes = [
  Routes.splash,
  Routes.login,
  Routes.onboarding,
  Routes.home,
  Routes.sos,
  Routes.crew,
  Routes.staffUseWeb,
  Routes.devKit,
  // P2-04
  Routes.signup,
  Routes.signupOtp,
  Routes.signupDetails,
  Routes.resetPhone,
  Routes.resetOtp,
  Routes.resetPassword,
  Routes.onboardingAddress,
  Routes.onboardingKyc,
];

const List<String> _publicRoutes = [
  Routes.login,
  Routes.signup,
  Routes.signupOtp,
  Routes.signupDetails,
  Routes.resetPhone,
  Routes.resetOtp,
  Routes.resetPassword,
];

void main() {
  const signedOut = SessionState.signedOut();
  const citizenUnverified = SessionState.signedIn(role: UserRole.citizen);
  const citizenVerified = SessionState.signedIn(role: UserRole.citizen, kycStatus: KycStatus.verified);
  const worker = SessionState.signedIn(role: UserRole.worker, kycStatus: KycStatus.verified);
  const dispatcher = SessionState.signedIn(role: UserRole.dispatcher, kycStatus: KycStatus.verified);
  const manager = SessionState.signedIn(role: UserRole.manager, kycStatus: KycStatus.verified);

  group('no session → /login', () {
    for (final route in _allRoutes.where((r) => !_publicRoutes.contains(r))) {
      test('$route redirects to /login', () => expect(guard(signedOut, route), Routes.login));
    }
    test('/login stays', () => expect(guard(signedOut, Routes.login), isNull));
    test('/sos still needs a session (SOS works for any *signed-in* citizen)', () {
      expect(guard(signedOut, Routes.sos), Routes.login);
    });
    test('loggedIn without role is treated as signed out', () {
      expect(guard(const SessionState(loggedIn: true), Routes.home), Routes.login);
    });
  });

  group('P2-04 public flows (sign-up, reset)', () {
    for (final route in _publicRoutes) {
      test('signed out can open $route', () => expect(guard(signedOut, route), isNull));
      test('unverified citizen at $route → /onboarding', () => expect(guard(citizenUnverified, route), Routes.onboarding));
      test('verified citizen at $route → /home', () => expect(guard(citizenVerified, route), Routes.home));
      test('worker at $route → /crew', () => expect(guard(worker, route), Routes.crew));
    }
    test('isPublicRoute is segment-aware', () {
      expect(isPublicRoute('/signupx'), isFalse);
      expect(isPublicRoute('/resetting'), isFalse);
      expect(guard(signedOut, '/signupx'), Routes.login);
    });
    test('onboarding sub-routes: unverified stays, verified → /home', () {
      for (final r in [Routes.onboardingAddress, Routes.onboardingKyc]) {
        expect(guard(citizenUnverified, r), isNull);
        expect(guard(const SessionState.signedIn(role: UserRole.citizen, kycStatus: KycStatus.pending), r), isNull);
        expect(guard(citizenVerified, r), Routes.home);
      }
    });
    test('/sos still reachable for an unverified citizen', () => expect(guard(citizenUnverified, Routes.sos), isNull));
    test('signed out cannot open /onboarding/address', () => expect(guard(signedOut, Routes.onboardingAddress), Routes.login));
  });

  group('WORKER → /crew', () {
    for (final route in _allRoutes.where((r) => r != Routes.crew)) {
      test('$route redirects to /crew', () => expect(guard(worker, route), Routes.crew));
    }
    test('/crew stays', () => expect(guard(worker, Routes.crew), isNull));
    test('/crew sub-routes stay', () => expect(guard(worker, '${Routes.crew}/orders/42'), isNull));
  });

  group('DISPATCHER / MANAGER → /staff-use-web', () {
    for (final staff in [dispatcher, manager]) {
      for (final route in _allRoutes.where((r) => r != Routes.staffUseWeb)) {
        test('${staff.role!.wire} at $route redirects', () => expect(guard(staff, route), Routes.staffUseWeb));
      }
      test('${staff.role!.wire} stays on /staff-use-web', () => expect(guard(staff, Routes.staffUseWeb), isNull));
    }
  });

  group('CITIZEN not VERIFIED → /onboarding, but /sos allowed (D6-3)', () {
    for (final kyc in [KycStatus.unverified, KycStatus.pending, KycStatus.rejected, null]) {
      final s = SessionState(loggedIn: true, role: UserRole.citizen, kycStatus: kyc);
      test('kyc=${kyc?.wire}: /sos is allowed', () => expect(guard(s, Routes.sos), isNull));
      test('kyc=${kyc?.wire}: /home → /onboarding', () => expect(guard(s, Routes.home), Routes.onboarding));
      test('kyc=${kyc?.wire}: /login → /onboarding', () => expect(guard(s, Routes.login), Routes.onboarding));
      test('kyc=${kyc?.wire}: /crew → /onboarding', () => expect(guard(s, Routes.crew), Routes.onboarding));
      test('kyc=${kyc?.wire}: /staff-use-web → /onboarding', () => expect(guard(s, Routes.staffUseWeb), Routes.onboarding));
      test('kyc=${kyc?.wire}: /onboarding stays', () => expect(guard(s, Routes.onboarding), isNull));
    }
    test('/onboarding sub-routes stay', () => expect(guard(citizenUnverified, '${Routes.onboarding}/otp'), isNull));
    test('/sos sub-routes stay', () => expect(guard(citizenUnverified, '${Routes.sos}/abc/track'), isNull));
  });

  group('CITIZEN VERIFIED → /home', () {
    test('/home stays', () => expect(guard(citizenVerified, Routes.home), isNull));
    test('/sos is allowed', () => expect(guard(citizenVerified, Routes.sos), isNull));
    for (final route in [Routes.login, Routes.onboarding, Routes.crew, Routes.staffUseWeb, Routes.devKit]) {
      test('$route redirects to /home', () => expect(guard(citizenVerified, route), Routes.home));
    }
  });

  group('P3-03 civic routes', () {
    final civic = [Routes.report, Routes.receipt('8ef9f280-0000-4000-8000-0000000000c1'), Routes.tickets, Routes.ticket('t-1')];
    for (final route in civic) {
      test('verified citizen can open $route', () => expect(guard(citizenVerified, route), isNull));
      test('unverified citizen at $route → /onboarding', () => expect(guard(citizenUnverified, route), Routes.onboarding));
      test('worker at $route → /crew', () => expect(guard(worker, route), Routes.crew));
      test('signed out at $route → /login', () => expect(guard(signedOut, route), Routes.login));
    }
    test('/sos stays reachable for an unverified citizen', () => expect(guard(citizenUnverified, Routes.sos), isNull));
    test('segment-aware: /reports and /ticketsx are not civic routes', () {
      expect(guard(citizenVerified, '/reports'), Routes.home);
      expect(guard(citizenVerified, '/ticketsx'), Routes.home);
    });
  });

  group('/dev/kit (debug builds only)', () {
    for (final s in [signedOut, citizenUnverified, citizenVerified, worker, dispatcher]) {
      test('open in debug for $s', () => expect(guard(s, Routes.devKit, devKit: true), isNull));
    }
    test('closed in release: signed out → /login', () => expect(guard(signedOut, Routes.devKit), Routes.login));
    test('closed in release: worker → /crew', () => expect(guard(worker, Routes.devKit), Routes.crew));
  });

  group('restoring (start-up) → /splash, then the normal rules', () {
    const restoring = SessionState.restoring();
    for (final route in _allRoutes.where((r) => r != Routes.splash && r != Routes.devKit)) {
      test('$route waits on /splash', () => expect(guard(restoring, route), Routes.splash));
    }
    test('/sos also waits on /splash (role not known yet)', () => expect(guard(restoring, '${Routes.sos}/abc'), Routes.splash));
    test('/splash stays', () => expect(guard(restoring, Routes.splash), isNull));
    test('/dev/kit stays open in debug', () => expect(guard(restoring, Routes.devKit, devKit: true), isNull));
    test('restore done, signed out: /splash → /login', () => expect(guard(signedOut, Routes.splash), Routes.login));
    test('restore done, worker: /splash → /crew', () => expect(guard(worker, Routes.splash), Routes.crew));
    test('restore done, unverified citizen: /splash → /onboarding', () {
      expect(guard(citizenUnverified, Routes.splash), Routes.onboarding);
    });
  });

  test('real SessionState fields (userId, fullName) do not change the rules', () {
    const s = SessionState.signedIn(role: UserRole.citizen, kycStatus: KycStatus.verified, userId: 'u-1', fullName: 'Nour');
    expect(guard(s, Routes.login), Routes.home);
    expect(SessionState.fromUser(const SessionUser(id: 'u-1', fullName: 'Nour', role: UserRole.citizen, kycStatus: KycStatus.verified)), s);
  });

  test('path prefix match is segment-aware (/homework is not /home)', () {
    expect(guard(citizenVerified, '/homework'), Routes.home);
    expect(guard(citizenUnverified, '/sosx'), Routes.onboarding);
  });
}
