import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../helpers/fake_http.dart';
import '../../helpers/fake_session.dart';

const _path = '/api/civic/tickets/mine';

void main() {
  late FakeIdentity identity;
  late SessionHarness h;

  /// Access tokens the fake API treats as expired.
  late Set<String> expired;

  /// Fake API: 200 for a known, unexpired token; 401 TOKEN_EXPIRED otherwise.
  FakeReply api(RequestOptions r) {
    final auth = r.headers['Authorization'] as String?;
    if (auth == null) return FakeReply.problem(401, ProblemCodes.authRequired);
    final token = auth.substring('Bearer '.length);
    if (expired.contains(token) || !identity.issued.contains(token)) return FakeReply.problem(401, ProblemCodes.tokenExpired);
    return FakeReply.json(200, {'serial': identity.issued.indexOf(token)});
  }

  Future<void> signIn({FakeHandler? apiHandler}) async {
    h = SessionHarness(identity: identity.handle, api: apiHandler ?? api);
    await h.restore();
    await h.session.login(testPhone, testPassword);
    expect(h.state.loggedIn, isTrue);
  }

  String? bearerOf(RequestOptions r) => r.headers['Authorization'] as String?;

  setUp(() {
    identity = FakeIdentity();
    expired = {};
  });

  test('401 TOKEN_EXPIRED → one refresh → original request retried once with the new token', () async {
    await signIn();
    expired.add(identity.issued.single);

    final body = await h.client.get(_path);

    expect(body, {'serial': 1});
    expect(identity.refreshCalls, 1);
    expect(h.api.requests.map(bearerOf), ['Bearer ${identity.issued[0]}', 'Bearer ${identity.issued[1]}']);
    // The NEW refresh token was stored the moment /auth/refresh returned.
    expect(h.store.refreshToken, 'rt-1');
    expect(h.session.accessToken, identity.issued[1]);
  });

  test('401 TOKEN_INVALID also refreshes once', () async {
    await signIn(
      apiHandler: (r) => bearerOf(r) == 'Bearer ${identity.issued.last}' && identity.issued.length > 1
          ? FakeReply.json(200, {})
          : FakeReply.problem(401, ProblemCodes.tokenInvalid),
    );
    await h.client.get(_path);
    expect(identity.refreshCalls, 1);
  });

  test('two parallel 401s share exactly one refresh call (single-flight)', () async {
    await signIn();
    expired.add(identity.issued.single);
    identity.refreshDelay = const Duration(milliseconds: 50);

    final results = await Future.wait([h.client.get(_path), h.client.get('$_path?page=2'), h.client.get(_path)]);

    expect(identity.refreshCalls, 1);
    expect(results, everyElement({'serial': 1}));
    expect(h.store.savedRefreshTokens, ['rt-login', 'rt-1']);
  });

  for (final (status, code) in [
    (401, ProblemCodes.tokenRevoked),
    (401, ProblemCodes.tokenExpired),
    (401, ProblemCodes.tokenInvalid),
    (403, ProblemCodes.accountDisabled),
  ]) {
    test('refresh fails with $status $code → logout: store cleared, signed out, no retry loop', () async {
      await signIn();
      expired.add(identity.issued.single);
      identity.refreshReply = FakeReply.problem(status, code);

      await expectLater(h.client.get(_path), throwsA(isA<Problem>().having((p) => p.code, 'code', ProblemCodes.tokenExpired)));

      expect(identity.refreshCalls, 1);
      expect(h.state, const SessionState.signedOut());
      expect(h.store.refreshToken, isNull);
      expect(h.store.clears, 1);
      expect(h.session.accessToken, isNull);
    });
  }

  for (final (label, reply) in [
    ('offline', const FakeReply.offline()),
    ('503', FakeReply.problem(503, ProblemCodes.serviceUnavailable, retryable: true)),
    ('timeout-ish 504 HTML', const FakeReply.html(504)),
  ]) {
    test('refresh fails $label → session kept (amendment 1)', () async {
      await signIn();
      expired.add(identity.issued.single);
      identity.refreshReply = reply;

      await expectLater(h.client.get(_path), throwsA(isA<Problem>()));

      expect(h.state.loggedIn, isTrue);
      expect(h.store.refreshToken, 'rt-login');
      expect(h.store.clears, 0);
    });
  }

  for (final (status, code) in [
    (401, ProblemCodes.authRequired),
    (503, ProblemCodes.serviceUnavailable),
    (403, ProblemCodes.authRoleForbidden),
  ]) {
    test('$status $code passes through: no refresh, no retry (amendment 2)', () async {
      await signIn(apiHandler: (_) => FakeReply.problem(status, code, retryable: status == 503));

      await expectLater(h.client.get(_path), throwsA(isA<Problem>().having((p) => p.code, 'code', code)));

      expect(identity.refreshCalls, 0);
      expect(h.api.requests, hasLength(1));
      expect(h.state.loggedIn, isTrue);
    });
  }

  test('a retried request that gets 401 again is not refreshed a second time', () async {
    await signIn(apiHandler: (_) => FakeReply.problem(401, ProblemCodes.tokenExpired));

    await expectLater(h.client.get(_path), throwsA(isA<Problem>()));

    expect(identity.refreshCalls, 1);
    expect(h.api.requests, hasLength(2));
  });

  test('login and refresh never go through the refresh interceptor', () async {
    await signIn();
    expired.add(identity.issued.single);
    await h.client.get(_path);

    expect(h.api.requests.where((r) => r.path.contains('/auth/')), isEmpty);
    final login = h.identity.requests.firstWhere((r) => r.path == '/api/identity/auth/login');
    final refresh = h.identity.requests.firstWhere((r) => r.path == '/api/identity/auth/refresh');
    expect(bearerOf(login), isNull);
    expect(bearerOf(refresh), isNull);
  });

  group('after an offline restore (amendments 1 + 2)', () {
    Future<void> restoreOffline() async {
      h = SessionHarness(
        identity: identity.handle,
        api: api,
        store: MemorySessionStore(
          refreshToken: 'rt-stored',
          user: const SessionUser(id: 'u-9', fullName: 'Nour', role: UserRole.citizen, kycStatus: KycStatus.verified),
        ),
      );
      identity.refreshReply = const FakeReply.offline();
      await h.restore();
      expect(h.state.loggedIn, isTrue);
      expect(h.session.accessToken, isNull);
    }

    test('back online: the first API call refreshes first, then succeeds', () async {
      await restoreOffline();
      identity.refreshReply = null;

      final body = await h.client.get(_path);

      expect(body, {'serial': 0});
      expect(identity.refreshCalls, 2); // restore (offline) + pre-emptive
      expect(h.api.requests.single.headers['Authorization'], 'Bearer ${identity.issued.single}');
      expect(h.store.refreshToken, 'rt-2');
    });

    test('back online but the refresh token was revoked → signed out (→ /login)', () async {
      await restoreOffline();
      identity.refreshReply = FakeReply.problem(401, ProblemCodes.tokenRevoked);

      await expectLater(h.client.get(_path), throwsA(isA<Problem>()));

      expect(h.state, const SessionState.signedOut());
      expect(h.store.refreshToken, isNull);
    });
  });
}
