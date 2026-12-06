import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:dio/dio.dart';

/// What the [AuthInterceptor] needs from the session (implemented by
/// `SessionController`). Keeps `core/network` free of Riverpod.
abstract interface class AccessTokenSource {
  /// The in-memory access token, or `null` (signed out, or restored offline).
  String? get accessToken;

  /// `true` while a refresh token is stored (signed in, maybe offline).
  bool get canRefresh;

  /// `true` when [accessToken] is missing or expires within [margin].
  bool accessTokenExpiresWithin(Duration margin);

  /// **Single-flight** refresh: concurrent callers share one `/auth/refresh`
  /// call. Returns the new access token, or `null` if the refresh failed (the
  /// session was ended on `TOKEN_*`/`ACCOUNT_DISABLED`, or kept when offline).
  Future<String?> refreshAccessToken();
}

/// `RequestOptions.extra` keys.
abstract final class AuthExtra {
  /// Set on requests that must not carry or refresh a token (login, refresh).
  static const skipAuth = 'cp_skip_auth';

  /// Set on the single retry after a refresh, so it is never retried again.
  static const retried = 'cp_auth_retried';
}

/// Adds `Authorization: Bearer …`, and on **401 `TOKEN_EXPIRED` /
/// `TOKEN_INVALID`** refreshes once (single-flight via [AccessTokenSource])
/// and retries the original request once (SAD Table 4.9, ADR-008, D6-2).
///
/// Everything else passes through untouched: 401 `AUTH_REQUIRED`,
/// 403 `AUTH_ROLE_FORBIDDEN` (shown, never retried), 503 `SERVICE_UNAVAILABLE`.
///
/// A plain [Interceptor] (not `QueuedInterceptor`): the retry goes back
/// through the same [Dio], which would dead-lock inside a queued `onError`.
class AuthInterceptor extends Interceptor {
  new({required this._tokens, required this._dio});

  final AccessTokenSource _tokens;
  final Dio _dio;

  /// Refresh before sending when the token is missing or about to expire.
  static const preemptiveMargin = Duration(seconds: 30);

  static const Set<String> _refreshCodes = {ProblemCodes.tokenExpired, ProblemCodes.tokenInvalid};

  @override
  Future<void> onRequest(RequestOptions options, RequestInterceptorHandler handler) async {
    if (options.extra[AuthExtra.skipAuth] == true) return handler.next(options);
    // Restored offline (no access token yet) or about to expire: refresh first,
    // otherwise the server answers 401 AUTH_REQUIRED, which is never refreshed.
    if (_tokens.canRefresh && _tokens.accessTokenExpiresWithin(preemptiveMargin)) {
      await _tokens.refreshAccessToken();
    }
    final token = _tokens.accessToken;
    if (token != null) options.headers['Authorization'] = 'Bearer $token';
    handler.next(options);
  }

  @override
  Future<void> onError(DioException err, ErrorInterceptorHandler handler) async {
    final options = err.requestOptions;
    if (!_shouldRefresh(err)) return handler.next(err);

    // Another request may already have refreshed: retry with the current
    // token instead of rotating again.
    final sent = options.headers['Authorization'];
    final current = _tokens.accessToken;
    final token = (current != null && sent != 'Bearer $current') ? current : await _tokens.refreshAccessToken();
    if (token == null) return handler.next(err);

    final retry = options.copyWith(
      headers: {...options.headers, 'Authorization': 'Bearer $token'},
      extra: {...options.extra, AuthExtra.retried: true},
    );
    try {
      handler.resolve(await _dio.fetch<dynamic>(retry));
    } on DioException catch (e) {
      handler.next(e);
    }
  }

  bool _shouldRefresh(DioException err) {
    final options = err.requestOptions;
    if (options.extra[AuthExtra.skipAuth] == true || options.extra[AuthExtra.retried] == true) return false;
    final response = err.response;
    if (response?.statusCode != 401) return false;
    final data = response!.data;
    return data is Map && _refreshCodes.contains(data['code']);
  }
}
