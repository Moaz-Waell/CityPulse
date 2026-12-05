import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/auth/domain/login_failure.dart';
import 'package:citypulse_mobile/features/auth/presentation/controllers/login_controller.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_session.dart';

void main() {
  late FakeIdentity identity;
  late SessionHarness h;

  Future<LoginFailure?> submit({String phone = '010 0000 0009', String password = testPassword}) async {
    final sub = h.container.listen(loginControllerProvider, (_, _) {});
    addTearDown(sub.close);
    await h.container.read(loginControllerProvider.notifier).submit(phone: phone, password: password);
    final s = h.container.read(loginControllerProvider);
    return s.error as LoginFailure?;
  }

  setUp(() async {
    identity = FakeIdentity(role: UserRole.worker);
    h = SessionHarness(identity: identity.handle);
    await h.restore();
  });

  test('success: phone normalised to +20… before sending, session signed in', () async {
    expect(await submit(), isNull);
    expect(h.identity.requests.last.data, {'phone_number': '+201000000009', 'password': testPassword});
    expect(h.state.role, UserRole.worker);
  });

  for (final (reply, kind) in [
    (FakeReply.problem(401, ProblemCodes.invalidCredentials), LoginFailureKind.invalidCredentials),
    (FakeReply.problem(403, ProblemCodes.accountDisabled), LoginFailureKind.accountDisabled),
    (const FakeReply.offline(), LoginFailureKind.offline),
    (FakeReply.problem(429, ProblemCodes.rateLimited, retryable: true), LoginFailureKind.unexpected),
    (const FakeReply.html(502), LoginFailureKind.unexpected),
    (
      FakeReply.problem(
        422,
        ProblemCodes.validationFailed,
        extra: {
          'errors': [
            {'field': 'body.phone_number', 'code': 'value_error', 'message': 'bad'},
          ],
        },
      ),
      LoginFailureKind.invalidPhone,
    ),
  ]) {
    test('${reply.status == 0 ? 'offline' : reply.status} → ${kind.name}', () async {
      identity.loginReply = reply;
      final failure = await submit();
      expect(failure?.kind, kind);
      expect(h.state.loggedIn, isFalse);
    });
  }

  test('invalid phone is rejected before any request', () async {
    final before = h.identity.requests.length;
    expect((await submit(phone: '0131234'))?.kind, LoginFailureKind.invalidPhone);
    expect(h.identity.requests.length, before);
  });

  test('empty password is rejected before any request', () async {
    expect((await submit(password: ''))?.kind, LoginFailureKind.missingPassword);
    expect(h.identity.requests.where((r) => r.path.endsWith('/login')), isEmpty);
  });
}
