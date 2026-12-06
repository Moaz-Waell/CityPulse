import 'package:citypulse_mobile/features/auth/domain/digits.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';

/// State transitions shared by the sign-up and password-reset notifiers.
abstract final class OtpFlowSupport {
  /// A new code was sent: store it, clear the boxes, restart the resend countdown.
  static OtpFlowState withChallenge(OtpFlowState s, PhoneNumber phone, OtpChallenge challenge) => s.copyWith(
    phone: phone,
    challenge: challenge,
    code: '',
    busy: false,
    clearFailure: true,
    cooldown: challenge.resendAfter,
    cooldownEpoch: s.cooldownEpoch + 1,
    clearEpoch: s.clearEpoch + 1,
  );

  /// A step failed. A wrong / expired code clears the boxes; `Retry-After`
  /// restarts the countdown with the server's wait.
  static OtpFlowState withFailure(OtpFlowState s, OtpFailure f) {
    final clearCode = f.kind == OtpFailureKind.otpInvalid || f.kind == OtpFailureKind.otpExpired || f.kind == OtpFailureKind.tooManyTries;
    final wait = f.retryAfter;
    return s.copyWith(
      busy: false,
      failure: f,
      code: clearCode ? '' : null,
      clearEpoch: clearCode ? s.clearEpoch + 1 : null,
      // Expired: a new code may be requested right away.
      cooldown: wait ?? (f.kind == OtpFailureKind.otpExpired ? 0 : null),
      cooldownEpoch: (wait != null || f.kind == OtpFailureKind.otpExpired) ? s.cooldownEpoch + 1 : null,
    );
  }

  /// Where the final request (`/signup`, `/auth/password-reset`) sends the
  /// user after a failure: code problems go back to the OTP screen, the rest
  /// stay on the details screen.
  static OtpFlowStep? stepAfterFinalFailure(OtpFailure f) => switch (f.kind) {
    OtpFailureKind.otpInvalid || OtpFailureKind.otpExpired || OtpFailureKind.tooManyTries => OtpFlowStep.otp,
    _ => null,
  };

  /// ASCII digits of [raw], or `null` unless exactly six.
  static String? completeCode(String raw) {
    final code = toAsciiDigits(raw).trim();
    return RegExp(r'^\d{6}$').hasMatch(code) ? code : null;
  }
}
