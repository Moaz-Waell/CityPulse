import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/onboarding/account/presentation/controllers/signup_flow_controller.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_onboarding_api.dart';
import '../../../helpers/fake_session.dart';

void main() {
  late FakeOnboardingApi api;
  late SessionHarness h;

  setUp(() async {
    api = FakeOnboardingApi();
    h = SessionHarness(identity: FakeIdentity().handle, api: api.handle);
    addTearDown(h.container.dispose);
    await h.restore(); // signed out
    h.client; // point the app's ApiClient at the fake
  });

  SignupFlowController flow() => h.container.read(signupFlowControllerProvider.notifier);
  OtpFlowState state() => h.container.read(signupFlowControllerProvider);

  Future<void> reachDetails() async {
    expect(await flow().requestCode('010 1234 5678'), OtpFlowStep.otp);
    expect(flow().codeEntered('123456'), OtpFlowStep.details);
  }

  test('happy path: otp/request SIGNUP → code → details → /signup → adoptSession', () async {
    await reachDetails();
    expect(api.bodies.first, {'phone_number': '+201012345678', 'purpose': 'SIGNUP'});
    expect(state().challenge?.otpId, 'otp-1');
    expect(state().cooldown, 60);

    final step = await flow().submitDetails(fullName: ' Nour Citizen ', password: 'Live-pass-2026');
    expect(step, OtpFlowStep.done);
    expect(api.bodies.last, {
      'otp_id': 'otp-1',
      'code': '123456',
      'full_name': 'Nour Citizen',
      'phone_number': '+201012345678',
      'password': 'Live-pass-2026',
    });
    // Session started like a login: refresh token stored, state signed in, UNVERIFIED.
    expect(h.store.refreshToken, 'rt-signup');
    expect(h.state.loggedIn, isTrue);
    expect(h.state.role, UserRole.citizen);
    expect(h.state.kycStatus, KycStatus.unverified);
    expect(h.session.accessToken, isNotNull);
    // Secrets cleared from the flow.
    expect(state().password, isEmpty);
    expect(state().code, isEmpty);
    expect(state().finished, isTrue);
  });

  test('Arabic-Indic phone and code are sent as ASCII', () async {
    expect(await flow().requestCode('٠١٠١٢٣٤٥٦٧٨'), OtpFlowStep.otp);
    expect(api.bodies.first['phone_number'], '+201012345678');
    expect(flow().codeEntered('١٢٣٤٥٦'), OtpFlowStep.details);
    expect(state().code, '123456');
  });

  test('invalid phone: field error, nothing sent', () async {
    expect(await flow().requestCode('0131'), isNull);
    expect(state().failure?.kind, OtpFailureKind.invalidPhone);
    expect(api.otpCalls, 0);
  });

  test('409 PHONE_ALREADY_REGISTERED on otp/request stays on the phone screen', () async {
    api.otpReply = FakeReply.problem(409, 'PHONE_ALREADY_REGISTERED');
    expect(await flow().requestCode('01012345678'), isNull);
    expect(state().failure?.kind, OtpFailureKind.phoneTaken);
  });

  test('409 PHONE_ALREADY_REGISTERED on /signup (race) stays on details', () async {
    await reachDetails();
    api.signupReply = FakeReply.problem(409, 'PHONE_ALREADY_REGISTERED');
    expect(await flow().submitDetails(fullName: 'Nour', password: 'Live-pass-2026'), isNull);
    expect(state().failure?.kind, OtpFailureKind.phoneTaken);
    expect(h.state.loggedIn, isFalse);
  });

  test('422 OTP_INVALID → back to the OTP screen, code cleared, name + password kept', () async {
    await reachDetails();
    final clearBefore = state().clearEpoch;
    api.signupReply = FakeReply.problem(422, 'OTP_INVALID');
    expect(await flow().submitDetails(fullName: 'Nour Citizen', password: 'Live-pass-2026'), OtpFlowStep.otp);
    expect(state().failure?.kind, OtpFailureKind.otpInvalid);
    expect(state().code, isEmpty);
    expect(state().clearEpoch, clearBefore + 1);
    expect(state().fullName, 'Nour Citizen');
    expect(state().password, 'Live-pass-2026');
    expect(h.store.refreshToken, isNull);
  });

  test('410 OTP_EXPIRED → OTP screen, resend enabled at once; resend gets a new otp_id', () async {
    await reachDetails();
    api.signupReply = FakeReply.problem(410, 'OTP_EXPIRED');
    final epoch = state().cooldownEpoch;
    expect(await flow().submitDetails(fullName: 'Nour', password: 'Live-pass-2026'), OtpFlowStep.otp);
    expect(state().failure?.kind, OtpFailureKind.otpExpired);
    expect(state().cooldown, 0);
    expect(state().cooldownEpoch, epoch + 1);

    await flow().resend();
    expect(state().challenge?.otpId, 'otp-2');
    expect(state().failure, isNull);
    expect(state().cooldown, 60);
  });

  test('429 OTP_LIMIT with Retry-After: 42 → tooManyTries(42) and countdown 42', () async {
    await reachDetails();
    api.otpReply = FakeReply.problem(429, 'OTP_LIMIT', retryable: true, headers: {'Retry-After': '42'});
    await flow().resend();
    expect(state().failure?.kind, OtpFailureKind.tooManyTries);
    expect(state().failure?.retryAfter, 42);
    expect(state().cooldown, 42);
    expect(state().challenge?.otpId, 'otp-1');
  });

  test('429 OTP_ATTEMPTS_EXCEEDED (no Retry-After) → OTP screen, "ask for a new code"', () async {
    await reachDetails();
    api.signupReply = FakeReply.problem(429, 'OTP_ATTEMPTS_EXCEEDED');
    expect(await flow().submitDetails(fullName: 'Nour', password: 'Live-pass-2026'), OtpFlowStep.otp);
    expect(state().failure?.kind, OtpFailureKind.tooManyTries);
    expect(state().failure?.retryAfter, isNull);
  });

  test('422 VALIDATION_FAILED on password (bare field name) → password field error', () async {
    await reachDetails();
    api.signupReply = FakeReply.problem(
      422,
      'VALIDATION_FAILED',
      extra: {
        'errors': [
          {'field': 'password', 'code': 'weak_password', 'message': 'too weak'},
        ],
      },
    );
    expect(await flow().submitDetails(fullName: 'Nour', password: 'Live-pass-2026'), isNull);
    expect(state().failure?.kind, OtpFailureKind.weakPassword);
  });

  test('client checks: short name and weak password never reach the server', () async {
    await reachDetails();
    final sent = api.bodies.length;
    expect(await flow().submitDetails(fullName: 'N', password: 'Live-pass-2026'), isNull);
    expect(state().failure?.kind, OtpFailureKind.invalidName);
    expect(await flow().submitDetails(fullName: 'Nour', password: 'password'), isNull);
    expect(state().failure?.kind, OtpFailureKind.weakPassword);
    expect(api.bodies.length, sent);
  });

  test('offline → P1-05 offline failure', () async {
    api.otpReply = const FakeReply.offline();
    expect(await flow().requestCode('01012345678'), isNull);
    expect(state().failure?.kind, OtpFailureKind.offline);
  });

  test('details without a sent code → back to the phone step', () async {
    expect(await flow().submitDetails(fullName: 'Nour', password: 'Live-pass-2026'), OtpFlowStep.phone);
    expect(flow().codeEntered('123456'), OtpFlowStep.phone);
  });

  test('no phone number, code, password or token in any log line', () async {
    final printed = <String>[];
    final original = debugPrint;
    debugPrint = (message, {wrapWidth}) => printed.add(message ?? '');
    addTearDown(() => debugPrint = original);
    await reachDetails();
    api.signupReply = FakeReply.problem(422, 'OTP_INVALID');
    await flow().submitDetails(fullName: 'Nour', password: 'Live-pass-2026');
    flow().codeEntered('123456');
    api.signupReply = null;
    await flow().submitDetails(fullName: 'Nour', password: 'Live-pass-2026');
    expect(printed.where((l) => l.contains('/api/identity/signup')), isNotEmpty, reason: 'the API client logs through AppLog');
    final all = [...h.logs, ...printed, state().toString()].join('\n');
    for (final secret in ['01012345678', '+201012345678', '1012345678', '123456', 'Live-pass-2026', 'rt-signup']) {
      expect(all, isNot(contains(secret)), reason: secret);
    }
  });
}
