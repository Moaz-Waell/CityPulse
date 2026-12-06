import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';

/// Plain-language text for an OTP-flow failure (DESIGN_SYSTEM §8).
String otpFailureMessage(AppLocalizations l10n, OtpFailure f) => switch (f.kind) {
  OtpFailureKind.invalidPhone => l10n.loginPhoneInvalid,
  OtpFailureKind.phoneTaken => l10n.signupPhoneTaken,
  OtpFailureKind.otpInvalid => l10n.otpInvalid,
  OtpFailureKind.otpExpired => l10n.otpExpired,
  OtpFailureKind.tooManyTries => f.retryAfter != null ? l10n.otpTooManyWait(f.retryAfter!) : l10n.otpTooManyNewCode,
  OtpFailureKind.invalidName => l10n.signupNameInvalid,
  OtpFailureKind.weakPassword => l10n.signupPasswordWeak,
  OtpFailureKind.offline => l10n.errorOffline,
  OtpFailureKind.unexpected => f.cause is Problem ? ProblemMapper.message(l10n, f.cause! as Problem) : l10n.errorUnexpected,
};
