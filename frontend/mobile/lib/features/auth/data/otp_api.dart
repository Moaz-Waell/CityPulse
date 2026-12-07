import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'otp_api.g.dart';

/// Public identity endpoints shared by sign-up and "forgot password"
/// (SAD Table 4.3, P2-01 R1 + R3). Every method throws [OtpFailure].
///
/// Uses the app's [ApiClient]: these routes are public, and with no session
/// the auth interceptor adds no header. `Retry-After` arrives as
/// [Problem.retryAfter].
class OtpApi {
  new(this._client);

  final ApiClient _client;

  static const otpRequestPath = '/api/identity/otp/request';
  static const passwordResetPath = '/api/identity/auth/password-reset';

  /// `POST /otp/request` → 202 `{otp_id, expires_in, resend_after}`.
  /// A `RESET` for a number without an account answers the same 202.
  Future<OtpChallenge> requestCode(PhoneNumber phone, OtpPurpose purpose) async {
    try {
      final json = await _client.post(otpRequestPath, body: {'phone_number': phone.e164, 'purpose': purpose.wire});
      return parseChallenge(json);
    } on Problem catch (p) {
      throw mapOtpProblem(p);
    }
  }

  /// `POST /auth/password-reset {otp_id, code, new_password}` → 204.
  Future<void> resetPassword({required String otpId, required String code, required String newPassword}) async {
    try {
      await _client.post(passwordResetPath, body: {'otp_id': otpId, 'code': code, 'new_password': newPassword});
    } on Problem catch (p) {
      throw mapOtpProblem(p);
    }
  }

  static OtpChallenge parseChallenge(Object? json) {
    if (json is! Map<String, dynamic> || json['otp_id'] is! String) {
      throw const OtpFailure(OtpFailureKind.unexpected);
    }
    return OtpChallenge(
      otpId: json['otp_id'] as String,
      expiresIn: json['expires_in'] is int ? json['expires_in'] as int : 300,
      resendAfter: json['resend_after'] is int ? json['resend_after'] as int : 60,
    );
  }
}

/// Problem → [OtpFailure] for `/otp/request`, `/signup` and
/// `/auth/password-reset` (P2-01 §3.2; `errors[].field` holds bare names
/// such as `password`, `new_password`, `full_name`, `phone_number`).
OtpFailure mapOtpProblem(Problem p) {
  switch (p.code) {
    case OtpProblemCodes.phoneAlreadyRegistered:
      return OtpFailure(OtpFailureKind.phoneTaken, cause: p);
    case OtpProblemCodes.otpInvalid:
      return OtpFailure(OtpFailureKind.otpInvalid, cause: p);
    case OtpProblemCodes.otpExpired:
      return OtpFailure(OtpFailureKind.otpExpired, cause: p);
    case OtpProblemCodes.otpLimit:
    case OtpProblemCodes.otpAttemptsExceeded:
      return OtpFailure(OtpFailureKind.tooManyTries, retryAfter: p.retryAfter, cause: p, retryable: true);
    case ProblemCodes.networkUnavailable:
      return OtpFailure(OtpFailureKind.offline, cause: p, retryable: true);
    case ProblemCodes.validationFailed:
      bool has(String name) => p.errors.any((e) => e.field == name || e.field.endsWith('.$name'));
      if (has('password') || has('new_password')) return OtpFailure(OtpFailureKind.weakPassword, cause: p);
      if (has('full_name')) return OtpFailure(OtpFailureKind.invalidName, cause: p);
      if (has('phone_number')) return OtpFailure(OtpFailureKind.invalidPhone, cause: p);
  }
  return OtpFailure(OtpFailureKind.unexpected, cause: p, retryable: p.retryable);
}

@riverpod
OtpApi otpApi(Ref ref) => OtpApi(ref.watch(apiClientProvider));
