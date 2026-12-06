import 'package:citypulse_mobile/features/auth/data/otp_api.dart';
import 'package:citypulse_mobile/features/auth/domain/account_rules.dart';
import 'package:citypulse_mobile/features/auth/domain/digits.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';
import 'package:citypulse_mobile/features/auth/presentation/controllers/otp_flow_support.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'reset_flow_controller.g.dart';

/// "Forgot password" (P2-04 R2): phone → `otp/request` (RESET) → code →
/// new password → `POST /auth/password-reset` → 204.
///
/// Kept alive across the three screens; [start] clears it. The flow never
/// says whether the number has an account (the server answers 202 either way).
/// Each action returns the step the UI should show next (`null` = stay).
@Riverpod(keepAlive: true)
class ResetFlowController extends _$ResetFlowController {
  @override
  OtpFlowState build() => const OtpFlowState();

  /// Forget everything (entering the flow, or after success).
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

  /// "Resend code" on the OTP screen.
  Future<void> resend() async {
    final phone = state.phone;
    if (phone == null || state.busy) return;
    await _request(phone);
  }

  /// Sixth digit typed: keep the code, go on to the new password.
  OtpFlowStep codeEntered(String raw) {
    final code = OtpFlowSupport.completeCode(raw);
    if (code == null || !state.hasChallenge) return state.hasChallenge ? OtpFlowStep.otp : OtpFlowStep.phone;
    state = state.copyWith(code: code, clearFailure: true);
    return OtpFlowStep.details;
  }

  /// `POST /auth/password-reset`. [OtpFlowStep.done] on 204 (the screen then
  /// goes to `/login` with a toast).
  Future<OtpFlowStep?> submitNewPassword(String password) async {
    if (state.busy) return null;
    if (!state.hasChallenge) return OtpFlowStep.phone;
    if (!AccountRules.isCompleteOtp(state.code)) return OtpFlowStep.otp;
    state = state.copyWith(password: password);
    if (!AccountRules.isValidPassword(password)) {
      state = state.copyWith(failure: const OtpFailure(OtpFailureKind.weakPassword));
      return null;
    }
    state = state.copyWith(busy: true, clearFailure: true);
    try {
      await ref.read(otpApiProvider).resetPassword(otpId: state.challenge!.otpId, code: state.code, newPassword: password);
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
      final challenge = await ref.read(otpApiProvider).requestCode(phone, OtpPurpose.reset);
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
