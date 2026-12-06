import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/presentation/controllers/reset_flow_controller.dart';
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
    await h.restore();
    h.client;
  });

  ResetFlowController flow() => h.container.read(resetFlowControllerProvider.notifier);
  OtpFlowState state() => h.container.read(resetFlowControllerProvider);

  test('happy path: RESET code → new password → 204 → done, secrets cleared', () async {
    expect(await flow().requestCode('01012345678'), OtpFlowStep.otp);
    expect(api.bodies.first, {'phone_number': '+201012345678', 'purpose': 'RESET'});
    expect(flow().codeEntered('654321'), OtpFlowStep.details);
    expect(await flow().submitNewPassword('Reset-pass-2026'), OtpFlowStep.done);
    expect(api.bodies.last, {'otp_id': 'otp-1', 'code': '654321', 'new_password': 'Reset-pass-2026'});
    expect(state().finished, isTrue);
    expect(state().password, isEmpty);
    // A reset never signs in.
    expect(h.state.loggedIn, isFalse);
  });

  test('410 OTP_EXPIRED → back to the OTP screen with resend enabled', () async {
    await flow().requestCode('01012345678');
    flow().codeEntered('654321');
    api.resetReply = FakeReply.problem(410, 'OTP_EXPIRED');
    expect(await flow().submitNewPassword('Reset-pass-2026'), OtpFlowStep.otp);
    expect(state().failure?.kind, OtpFailureKind.otpExpired);
    expect(state().cooldown, 0);
    expect(state().code, isEmpty);
    expect(state().password, 'Reset-pass-2026');
  });

  test('unknown number: same 202, later OTP_INVALID shows "wrong code" (no account hint)', () async {
    expect(await flow().requestCode('01599999999'), OtpFlowStep.otp);
    flow().codeEntered('000000');
    api.resetReply = FakeReply.problem(422, 'OTP_INVALID');
    expect(await flow().submitNewPassword('Reset-pass-2026'), OtpFlowStep.otp);
    expect(state().failure?.kind, OtpFailureKind.otpInvalid);
  });

  test('new_password field error → weak password', () async {
    await flow().requestCode('01012345678');
    flow().codeEntered('654321');
    api.resetReply = FakeReply.problem(
      422,
      'VALIDATION_FAILED',
      extra: {
        'errors': [
          {'field': 'new_password', 'code': 'weak_password', 'message': 'x'},
        ],
      },
    );
    expect(await flow().submitNewPassword('Reset-pass-2026'), isNull);
    expect(state().failure?.kind, OtpFailureKind.weakPassword);
  });

  test('start() clears a previous attempt', () async {
    await flow().requestCode('01012345678');
    flow().start();
    expect(state().hasChallenge, isFalse);
  });
}
