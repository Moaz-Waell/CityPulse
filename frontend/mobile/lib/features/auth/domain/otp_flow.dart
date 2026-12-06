import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';
import 'package:meta/meta.dart';

/// `purpose` of `POST /api/identity/otp/request` (SAD Table 4.3).
enum OtpPurpose {
  signup('SIGNUP'),
  reset('RESET');

  new(this.wire);

  final String wire;
}

/// 202 answer of `/otp/request`: `{otp_id, expires_in, resend_after}`.
@immutable
class OtpChallenge {
  const new({required this.otpId, required this.expiresIn, required this.resendAfter});

  final String otpId;

  /// Seconds the code stays valid (300).
  final int expiresIn;

  /// Seconds before "Resend code" may be used (60).
  final int resendAfter;

  @override
  String toString() => 'OtpChallenge(expires_in: $expiresIn, resend_after: $resendAfter)';
}

/// Which screen of an OTP flow (sign-up or password reset) should show.
enum OtpFlowStep {
  /// Phone number entry.
  phone,

  /// Six-digit code entry.
  otp,

  /// Sign-up: name + password. Reset: new password.
  details,

  /// Flow finished (sign-up: session started; reset: password changed).
  done,
}

/// Why a step of an OTP flow failed, in the terms the screens show.
enum OtpFailureKind {
  /// Not an Egyptian mobile number (client check or server `phone_number` field error).
  invalidPhone,

  /// 409 `PHONE_ALREADY_REGISTERED` (sign-up only).
  phoneTaken,

  /// 422 `OTP_INVALID`: wrong, used or unknown code (also a reset for a
  /// number without an account; the app never says which).
  otpInvalid,

  /// 410 `OTP_EXPIRED`: a new code is needed.
  otpExpired,

  /// 429 `OTP_LIMIT` / `OTP_ATTEMPTS_EXCEEDED`; [OtpFailure.retryAfter] seconds if known.
  tooManyTries,

  /// Full name outside 2–100 characters.
  invalidName,

  /// Password breaks the policy (client check or server `password` / `new_password` field error).
  weakPassword,

  /// No response from the server.
  offline,

  /// Anything else; [OtpFailure.cause] holds the server problem.
  unexpected,
}

/// A failed OTP-flow step. Never carries the phone number, code or password.
@immutable
final class OtpFailure implements Exception {
  const new(this.kind, {this.retryAfter, this.cause, this.retryable = false});

  final OtpFailureKind kind;

  /// Seconds to wait, from `Retry-After` (only for [OtpFailureKind.tooManyTries]).
  final int? retryAfter;
  final Object? cause;
  final bool retryable;

  @override
  String toString() => 'OtpFailure(${kind.name})';
}

/// Problem `code` values of the onboarding endpoints (SAD Tables 4.3, 4.11).
abstract final class OtpProblemCodes {
  static const phoneAlreadyRegistered = 'PHONE_ALREADY_REGISTERED';
  static const otpInvalid = 'OTP_INVALID';
  static const otpExpired = 'OTP_EXPIRED';
  static const otpAttemptsExceeded = 'OTP_ATTEMPTS_EXCEEDED';
  static const otpLimit = 'OTP_LIMIT';
}

/// State shared by the sign-up and reset flows. Kept in a Riverpod notifier,
/// never in the URL, so the phone number and the code stay out of routes and
/// logs. [toString] shows no personal data.
@immutable
class OtpFlowState {
  const new({
    this.phone,
    this.challenge,
    this.code = '',
    this.fullName = '',
    this.password = '',
    this.busy = false,
    this.failure,
    this.cooldown = 0,
    this.cooldownEpoch = 0,
    this.clearEpoch = 0,
    this.finished = false,
  });

  /// The flow ended successfully; secrets are already cleared. Screens still on
  /// the way out must not send the user back to the phone step.
  const new completed() : this(finished: true);

  final PhoneNumber? phone;
  final OtpChallenge? challenge;

  /// The six digits typed on the OTP screen (sent with the final request).
  final String code;

  /// Sign-up only; kept so the user need not retype after a wrong code.
  final String fullName;

  /// Sign-up password or reset `new_password`.
  final String password;
  final bool busy;
  final OtpFailure? failure;

  /// Seconds until "Resend code" is enabled, counted from [cooldownEpoch].
  final int cooldown;

  /// Bumped whenever [cooldown] restarts (new code, or `Retry-After`).
  final int cooldownEpoch;

  /// Bumped when the OTP boxes must be cleared (wrong / expired code).
  final int clearEpoch;

  final bool finished;

  bool get hasChallenge => challenge != null && phone != null;

  OtpFlowState copyWith({
    PhoneNumber? phone,
    OtpChallenge? challenge,
    String? code,
    String? fullName,
    String? password,
    bool? busy,
    OtpFailure? failure,
    bool clearFailure = false,
    int? cooldown,
    int? cooldownEpoch,
    int? clearEpoch,
  }) => OtpFlowState(
    phone: phone ?? this.phone,
    challenge: challenge ?? this.challenge,
    code: code ?? this.code,
    fullName: fullName ?? this.fullName,
    password: password ?? this.password,
    busy: busy ?? this.busy,
    failure: clearFailure ? null : (failure ?? this.failure),
    cooldown: cooldown ?? this.cooldown,
    cooldownEpoch: cooldownEpoch ?? this.cooldownEpoch,
    clearEpoch: clearEpoch ?? this.clearEpoch,
  );

  @override
  String toString() => 'OtpFlowState(challenge: ${challenge != null}, busy: $busy, failure: ${failure?.kind.name})';
}
