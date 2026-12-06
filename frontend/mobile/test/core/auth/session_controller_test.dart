import 'package:citypulse_mobile/core/auth/session_api.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../helpers/fake_http.dart';
import '../../helpers/fake_session.dart';

const _cached = SessionUser(
  id: '7c1a0000-0000-4000-8000-000000000004',
  fullName: 'Karim Crew',
  role: UserRole.worker,
  kycStatus: KycStatus.verified,
);

void main() {
  late FakeIdentity identity;

  setUp(() => identity = FakeIdentity());

  SessionHarness harness({String? storedRefresh, SessionUser? cachedUser}) => SessionHarness(
    identity: identity.handle,
    store: MemorySessionStore(refreshToken: storedRefresh, user: cachedUser),
  );

  group('restore()', () {
    test('starts as restoring (splash), not signed out', () {
      final h = harness();
      expect(h.state, const SessionState.restoring());
      expect(h.state.restoring, isTrue);
    });

    test('no stored refresh token → signed out, no network call', () async {
      final h = harness();
      await h.restore();
      expect(h.state, const SessionState.signedOut());
      expect(h.identity.requests, isEmpty);
    });

    test('stored refresh token → /auth/refresh → GET /me → signed in; new refresh token stored', () async {
      identity
        ..role = UserRole.worker
        ..kyc = KycStatus.verified;
      final h = harness(storedRefresh: 'rt-stored');
      await h.restore();

      expect(h.identity.requests.map((r) => r.path), ['/api/identity/auth/refresh', '/api/identity/me']);
      expect(h.identity.requests.first.data, {'refresh_token': 'rt-stored'});
      expect(h.identity.requests.last.headers['Authorization'], 'Bearer ${identity.issued.single}');
      expect(h.state.loggedIn, isTrue);
      expect(h.state.role, UserRole.worker);
      expect(h.state.fullName, 'Nour Citizen');
      expect(h.store.refreshToken, 'rt-1');
      expect(h.store.user?.role, UserRole.worker);
    });

    test('restore is idempotent (one refresh even if called twice)', () async {
      final h = harness(storedRefresh: 'rt-stored');
      await Future.wait([h.restore(), h.session.restore()]);
      expect(identity.refreshCalls, 1);
    });

    test('offline → signed in from the cached user JSON, no access token, store kept (amendment 1)', () async {
      identity.refreshReply = const FakeReply.offline();
      final h = harness(storedRefresh: 'rt-stored', cachedUser: _cached);
      await h.restore();

      expect(h.state, SessionState.fromUser(_cached));
      expect(h.session.accessToken, isNull);
      expect(h.session.canRefresh, isTrue);
      expect(h.store.refreshToken, 'rt-stored');
      expect(h.store.clears, 0);
    });

    test('5xx during restore keeps the session too', () async {
      identity.refreshReply = FakeReply.problem(503, ProblemCodes.serviceUnavailable, retryable: true);
      final h = harness(storedRefresh: 'rt-stored', cachedUser: _cached);
      await h.restore();
      expect(h.state.loggedIn, isTrue);
      expect(h.store.refreshToken, 'rt-stored');
    });

    test('offline without a cached user → login screen, refresh token kept for the next start', () async {
      identity.refreshReply = const FakeReply.offline();
      final h = harness(storedRefresh: 'rt-stored');
      await h.restore();
      expect(h.state, const SessionState.signedOut());
      expect(h.store.refreshToken, 'rt-stored');
    });

    for (final (status, code) in [
      (401, ProblemCodes.tokenRevoked),
      (401, ProblemCodes.tokenExpired),
      (401, ProblemCodes.tokenInvalid),
      (403, ProblemCodes.accountDisabled),
    ]) {
      test('$status $code → store cleared, signed out', () async {
        identity.refreshReply = FakeReply.problem(status, code);
        final h = harness(storedRefresh: 'rt-stored', cachedUser: _cached);
        await h.restore();
        expect(h.state, const SessionState.signedOut());
        expect(h.store.refreshToken, isNull);
        expect(h.store.user, isNull);
        expect(identity.refreshCalls, 1);
      });
    }

    test('GET /me fails → signed in from token claims + cached name', () async {
      identity
        ..role = UserRole.worker
        ..meReply = const FakeReply.offline();
      final h = harness(
        storedRefresh: 'rt-stored',
        cachedUser: _cached.copyWith(kycStatus: KycStatus.verified),
      );
      await h.restore();
      expect(h.state.loggedIn, isTrue);
      expect(h.state.role, UserRole.worker);
    });
  });

  group('adoptSession() (P2-04 sign-up)', () {
    const signupUser = UserSummary(id: 'u-new', fullName: 'Nour Citizen', role: 'CITIZEN', kycStatus: 'UNVERIFIED');

    test('stores the refresh token + user, keeps the access token in memory, signs in', () async {
      final h = harness();
      await h.restore();
      final access = fakeJwt(kyc: KycStatus.unverified);

      await h.session.adoptSession(accessToken: access, refreshToken: 'rt-signup', user: signupUser);

      expect(h.store.refreshToken, 'rt-signup');
      expect(
        h.store.user,
        const SessionUser(id: 'u-new', fullName: 'Nour Citizen', role: UserRole.citizen, kycStatus: KycStatus.unverified),
      );
      expect(h.state, const SessionState.signedIn(role: UserRole.citizen, userId: 'u-new', fullName: 'Nour Citizen'));
      expect(h.session.accessToken, access);
      expect(h.session.canRefresh, isTrue);
      expect(h.identity.requests, isEmpty, reason: 'no extra network call');
    });

    test('unknown role → Problem and stays signed out with the store cleared', () async {
      final h = harness();
      await h.restore();
      const odd = UserSummary(id: 'u', fullName: 'X', role: 'ALIEN', kycStatus: 'UNVERIFIED');
      await expectLater(h.session.adoptSession(accessToken: 'not-a-jwt', refreshToken: 'rt', user: odd), throwsA(isA<Problem>()));
      expect(h.state.loggedIn, isFalse);
      expect(h.store.refreshToken, isNull);
    });

    test('a later logout clears what adoptSession stored', () async {
      final h = harness();
      await h.restore();
      await h.session.adoptSession(
        accessToken: fakeJwt(kyc: KycStatus.unverified),
        refreshToken: 'rt-signup',
        user: signupUser,
      );
      await h.session.logout();
      expect(h.store.refreshToken, isNull);
      expect(h.state.loggedIn, isFalse);
    });
  });

  group('login()', () {
    test('stores the refresh token + user, keeps the access token in memory only', () async {
      identity.role = UserRole.manager;
      final h = harness();
      await h.restore();
      await h.session.login(testPhone, testPassword);

      expect(h.identity.requests.last.data, {'phone_number': testPhone, 'password': testPassword});
      expect(h.state.loggedIn, isTrue);
      expect(h.state.role, UserRole.manager);
      expect(h.state.userId, '7c1a0000-0000-4000-8000-000000000009');
      expect(h.store.refreshToken, 'rt-login');
      expect(h.store.user?.role, UserRole.manager);
      expect(h.session.accessToken, identity.issued.single);
      // Nothing token-like other than the refresh token is persisted.
      expect(h.store.savedRefreshTokens, ['rt-login']);
    });

    for (final (status, code) in [(401, ProblemCodes.invalidCredentials), (403, ProblemCodes.accountDisabled)]) {
      test('$status $code is thrown as a Problem and nothing is stored', () async {
        identity.loginReply = FakeReply.problem(status, code);
        final h = harness();
        await h.restore();
        await expectLater(h.session.login(testPhone, 'wrong'), throwsA(isA<Problem>().having((p) => p.code, 'code', code)));
        expect(h.state, const SessionState.signedOut());
        expect(h.store.refreshToken, isNull);
      });
    }

    test('no phone, password or token in the logs (AC5)', () async {
      final h = harness();
      await h.restore();
      await h.session.login(testPhone, testPassword);
      final all = h.logs.join('\n');
      expect(all, contains('POST /api/identity/auth/login → 200'));
      for (final secret in [testPhone, '01000000009', testPassword, 'rt-login', identity.issued.single]) {
        expect(all, isNot(contains(secret)));
      }
    });
  });

  group('logout() (amendment 3)', () {
    test('sends the refresh token with an explicit Bearer, then clears everything', () async {
      final h = harness();
      await h.restore();
      await h.session.login(testPhone, testPassword);
      final token = h.session.accessToken;

      await h.session.logout();

      final req = h.identity.requests.last;
      expect(req.path, '/api/identity/auth/logout');
      expect(req.headers['Authorization'], 'Bearer $token');
      expect(req.data, {'refresh_token': 'rt-login'});
      expect(h.state, const SessionState.signedOut());
      expect(h.store.refreshToken, isNull);
      expect(h.session.accessToken, isNull);
    });

    for (final (label, reply) in [('offline', const FakeReply.offline()), ('500', FakeReply.problem(500, ProblemCodes.internalError))]) {
      test('server logout fails ($label) → local session still cleared', () async {
        identity.logoutReply = reply;
        final h = harness();
        await h.restore();
        await h.session.login(testPhone, testPassword);
        await h.session.logout();
        expect(identity.logoutCalls, 1);
        expect(h.state, const SessionState.signedOut());
        expect(h.store.refreshToken, isNull);
      });
    }

    test('restored offline (no access token) → cleared locally, no network call', () async {
      identity.refreshReply = const FakeReply.offline();
      final h = harness(storedRefresh: 'rt-stored', cachedUser: _cached);
      await h.restore();
      await h.session.logout();
      expect(identity.logoutCalls, 0);
      expect(h.state, const SessionState.signedOut());
      expect(h.store.refreshToken, isNull);
    });

    test('signOut() (P0-05 name) is logout()', () async {
      final h = harness();
      await h.restore();
      await h.session.login(testPhone, testPassword);
      await h.session.signOut();
      expect(identity.logoutCalls, 1);
      expect(h.state.loggedIn, isFalse);
    });
  });

  group('refresh()', () {
    test('a new kyc_status claim moves the session on (e.g. after e-KYC)', () async {
      identity.kyc = KycStatus.unverified;
      final h = harness();
      await h.restore();
      await h.session.login(testPhone, testPassword);
      expect(h.state.kycStatus, KycStatus.unverified);

      identity.kyc = KycStatus.verified;
      await h.session.refresh();

      expect(h.state.kycStatus, KycStatus.verified);
      expect(h.store.user?.kycStatus, KycStatus.verified);
    });

    test('a refresh in flight during logout cannot store its token afterwards', () async {
      final h = harness();
      await h.restore();
      await h.session.login(testPhone, testPassword);
      identity.refreshDelay = const Duration(milliseconds: 50);

      final pending = h.session.refresh();
      await h.session.logout();
      expect(await pending, isNull);

      expect(h.store.refreshToken, isNull);
      expect(h.state.loggedIn, isFalse);
    });

    test('freshAccessToken refreshes only when the token expires within 60 s', () async {
      final h = harness();
      await h.restore();
      await h.session.login(testPhone, testPassword);
      expect(await h.session.freshAccessToken(), identity.issued.single);
      expect(identity.refreshCalls, 0);
    });
  });
}
