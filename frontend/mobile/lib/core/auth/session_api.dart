import 'dart:async';

import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/auth_interceptor.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:dio/dio.dart';
import 'package:freezed_annotation/freezed_annotation.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'session_api.freezed.dart';
part 'session_api.g.dart';

// DTOs: field names identical to docs/api/openapi-identity.json (SAD Table 4.3).

@freezed
abstract class LoginRequest with _$LoginRequest {
  const factory({@JsonKey(name: 'phone_number') required String phoneNumber, required String password}) = _LoginRequest;

  factory fromJson(Map<String, dynamic> json) => _$LoginRequestFromJson(json);
}

@freezed
abstract class UserSummary with _$UserSummary {
  const factory({
    required String id,
    @JsonKey(name: 'full_name') required String fullName,
    required String role,
    @JsonKey(name: 'kyc_status') required String kycStatus,
  }) = _UserSummary;

  factory fromJson(Map<String, dynamic> json) => _$UserSummaryFromJson(json);
}

@freezed
abstract class LoginResponse with _$LoginResponse {
  const factory({
    @JsonKey(name: 'access_token') required String accessToken,
    @JsonKey(name: 'refresh_token') required String refreshToken,
    @JsonKey(name: 'expires_in') required int expiresIn,
    required UserSummary user,
  }) = _LoginResponse;

  factory fromJson(Map<String, dynamic> json) => _$LoginResponseFromJson(json);
}

@freezed
abstract class RefreshRequest with _$RefreshRequest {
  const factory({@JsonKey(name: 'refresh_token') required String refreshToken}) = _RefreshRequest;

  factory fromJson(Map<String, dynamic> json) => _$RefreshRequestFromJson(json);
}

@freezed
abstract class TokenPairResponse with _$TokenPairResponse {
  const factory({
    @JsonKey(name: 'access_token') required String accessToken,
    @JsonKey(name: 'refresh_token') required String refreshToken,
  }) = _TokenPairResponse;

  factory fromJson(Map<String, dynamic> json) => _$TokenPairResponseFromJson(json);
}

@freezed
abstract class LogoutRequest with _$LogoutRequest {
  const factory({@JsonKey(name: 'refresh_token') required String refreshToken}) = _LogoutRequest;

  factory fromJson(Map<String, dynamic> json) => _$LogoutRequestFromJson(json);
}

@freezed
abstract class MeResponse with _$MeResponse {
  const factory({
    required String id,
    @JsonKey(name: 'full_name') required String fullName,
    required String role,
    @JsonKey(name: 'kyc_status') required String kycStatus,
    Map<String, dynamic>? address,
  }) = _MeResponse;

  factory fromJson(Map<String, dynamic> json) => _$MeResponseFromJson(json);
}

/// Identity `Session` + `GET /me` calls on [authDio] (no auth interceptor):
/// login and refresh can never trigger a refresh. Every method throws a
/// [Problem] on failure.
class SessionApi {
  new(this._dio);

  final Dio _dio;

  static const loginPath = '/api/identity/auth/login';
  static const refreshPath = '/api/identity/auth/refresh';
  static const logoutPath = '/api/identity/auth/logout';
  static const mePath = '/api/identity/me';

  /// Logout is best effort: short timeout so signing out offline never hangs.
  static const logoutTimeout = Duration(seconds: 3);

  static Options _opts({String? bearer, Duration? timeout}) => Options(
    headers: {if (bearer != null) 'Authorization': 'Bearer $bearer'},
    extra: {AuthExtra.skipAuth: true},
    sendTimeout: timeout,
    receiveTimeout: timeout,
  );

  Future<LoginResponse> login(LoginRequest request) async =>
      LoginResponse.fromJson((await _post(loginPath, request.toJson(), _opts()))! as Map<String, dynamic>);

  Future<TokenPairResponse> refresh(RefreshRequest request) async =>
      TokenPairResponse.fromJson((await _post(refreshPath, request.toJson(), _opts()))! as Map<String, dynamic>);

  /// `POST /auth/logout` needs the Bearer access token (any signed-in role).
  Future<void> logout(LogoutRequest request, {required String accessToken}) async {
    await _post(logoutPath, request.toJson(), _opts(bearer: accessToken, timeout: logoutTimeout)).timeout(logoutTimeout);
  }

  Future<MeResponse> me({required String accessToken}) async {
    try {
      final r = await _dio.get<Object?>(mePath, options: _opts(bearer: accessToken));
      return MeResponse.fromJson(r.data! as Map<String, dynamic>);
    } on DioException catch (e) {
      throw ProblemMapper.fromDioException(e);
    }
  }

  Future<Object?> _post(String path, Map<String, dynamic> body, Options options) async {
    try {
      return (await _dio.post<Object?>(path, data: body, options: options)).data;
    } on DioException catch (e) {
      throw ProblemMapper.fromDioException(e);
    } on TimeoutException {
      throw const Problem.network();
    }
  }
}

@Riverpod(keepAlive: true)
SessionApi sessionApi(Ref ref) => SessionApi(ref.watch(authDioProvider));
