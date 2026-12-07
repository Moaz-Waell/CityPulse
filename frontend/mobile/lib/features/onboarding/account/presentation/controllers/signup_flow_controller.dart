import 'package:citypulse_mobile/features/auth/data/otp_api.dart';
import 'package:citypulse_mobile/features/auth/domain/account_rules.dart';
import 'package:citypulse_mobile/features/auth/domain/digits.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';
import 'package:citypulse_mobile/features/auth/presentation/controllers/otp_flow_support.dart';
import 'package:citypulse_mobile/features/onboarding/account/data/signup_repository.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'signup_flow_controller.g.dart';

/// Sign-up (P2-04 R1): phone → `otp/request` (SIGNUP) → six digits →
/// name + password → `POST /signup` → `adoptSession` (the router then lands
/// on `/onboarding`).
///
/// There is no "check code" endpoint: the code is verified by `/signup`, so
/// `OTP_INVALID` / `OTP_EXPIRED` / `OTP_ATTEMPTS_EXCEEDED` come back from the
/// details screen and send the user back to the OTP screen with the boxes
/// cleared; name and password are kept. Kept alive across the screens;
/// [start] clears it. Each action returns the next step (`null` = stay).
@Riverpod(keepAlive: true)
class SignupFlowController extends _$SignupFlowController {
  @override
  OtpFlowState build() => const OtpFlowState();

  void start() => state = const OtpFlowState();

  Future<OtpFlowStep?> requestCode(String rawPhone) async {
    if (state.busy) return null;
    final phone = PhoneNumber.tryParse(toAsciiDigits(rawPhone));
    if (phone == null) {
      state = state.copyWith(failure: const OtpFailure(OtpFailureKind.invalidPhone));
      return null;
    }
    return await _request(phone);
  }

  Future<void> resend() async {
    final phone = state.phone;
    if (phone == null || state.busy) return;
    await _request(phone);
  }

  OtpFlowStep codeEntered(String raw) {
    final code = OtpFlowSupport.completeCode(raw);
    if (code == null || !state.hasChallenge) return state.hasChallenge ? OtpFlowStep.otp : OtpFlowStep.phone;
    state = state.copyWith(code: code, clearFailure: true);
    return OtpFlowStep.details;
  }

  Future<OtpFlowStep?> submitDetails({required String fullName, required String password}) async {
    if (state.busy) return null;
    if (!state.hasChallenge) return OtpFlowStep.phone;
    if (!AccountRules.isCompleteOtp(state.code)) return OtpFlowStep.otp;
    state = state.copyWith(fullName: fullName, password: password);
    if (!AccountRules.isValidFullName(fullName)) {
      state = state.copyWith(failure: const OtpFailure(OtpFailureKind.invalidName));
      return null;
    }
    if (!AccountRules.isValidPassword(password)) {
      state = state.copyWith(failure: const OtpFailure(OtpFailureKind.weakPassword));
      return null;
    }
    state = state.copyWith(busy: true, clearFailure: true);
    try {
      await ref
          .read(signupRepositoryProvider)
          .signUp(challenge: state.challenge!, phone: state.phone!, code: state.code, fullName: fullName, password: password);
    } on OtpFailure catch (f) {
      if (!ref.mounted) return null;
      state = OtpFlowSupport.withFailure(state, f);
      return OtpFlowSupport.stepAfterFinalFailure(f);
    } on Object catch (e) {
      if (!ref.mounted) return null;
      state = OtpFlowSupport.withFailure(state, OtpFailure(OtpFailureKind.unexpected, cause: e));
      return null;
    }
    if (ref.mounted) state = const OtpFlowState.completed();
    return OtpFlowStep.done;
  }

  Future<OtpFlowStep?> _request(PhoneNumber phone) async {
    state = state.copyWith(busy: true, clearFailure: true);
    try {
      final challenge = await ref.read(otpApiProvider).requestCode(phone, OtpPurpose.signup);
      if (!ref.mounted) return null;
      state = OtpFlowSupport.withChallenge(state, phone, challenge);
      return OtpFlowStep.otp;
    } on OtpFailure catch (f) {
      if (ref.mounted) state = OtpFlowSupport.withFailure(state, f);
      return null;
    } on Object catch (e) {
      if (ref.mounted) state = OtpFlowSupport.withFailure(state, OtpFailure(OtpFailureKind.unexpected, cause: e));
      return null;
    }
  }
}
