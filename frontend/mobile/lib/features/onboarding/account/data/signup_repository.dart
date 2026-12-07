import 'package:citypulse_mobile/core/auth/session_api.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/auth/data/otp_api.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';
import 'package:freezed_annotation/freezed_annotation.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'signup_repository.freezed.dart';
part 'signup_repository.g.dart';

/// 201 of `POST /api/identity/signup` (SAD Table 4.3, P2-01 R2). Unlike
/// login there is no `expires_in`.
@freezed
abstract class SignupResponse with _$SignupResponse {
  const factory({
    required UserSummary user,
    @JsonKey(name: 'access_token') required String accessToken,
    @JsonKey(name: 'refresh_token') required String refreshToken,
  }) = _SignupResponse;

  factory fromJson(Map<String, dynamic> json) => _$SignupResponseFromJson(json);
}

/// `POST /signup` then [SessionController.adoptSession]. Throws [OtpFailure].
class SignupRepository {
  new(this._client, this._session);

  final ApiClient _client;
  final SessionController _session;

  static const signupPath = '/api/identity/signup';

  Future<void> signUp({
    required OtpChallenge challenge,
    required PhoneNumber phone,
    required String code,
    required String fullName,
    required String password,
  }) async {
    final Object? json;
    try {
      json = await _client.post(
        signupPath,
        body: {'otp_id': challenge.otpId, 'code': code, 'full_name': fullName.trim(), 'phone_number': phone.e164, 'password': password},
      );
    } on Problem catch (p) {
      throw mapOtpProblem(p);
    }
    final SignupResponse response;
    try {
      response = SignupResponse.fromJson(json! as Map<String, dynamic>);
    } on Object {
      throw const OtpFailure(OtpFailureKind.unexpected);
    }
    try {
      await _session.adoptSession(accessToken: response.accessToken, refreshToken: response.refreshToken, user: response.user);
    } on Problem catch (p) {
      throw OtpFailure(OtpFailureKind.unexpected, cause: p);
    }
  }
}

@riverpod
SignupRepository signupRepository(Ref ref) => SignupRepository(ref.watch(apiClientProvider), ref.watch(sessionControllerProvider.notifier));
