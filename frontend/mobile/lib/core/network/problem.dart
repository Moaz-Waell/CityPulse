import 'package:meta/meta.dart';

/// Problem `code` values the app reacts to (SAD Tables 4.10–4.11, D-M3-14, D-M3-18).
///
/// [networkUnavailable] and [httpError] are **client-side only**: they are
/// synthesised when the server gave no problem+json body and are never sent
/// to a server.
abstract final class ProblemCodes {
  // Auth guard + session (D-M3-18, P1-03).
  static const authRequired = 'AUTH_REQUIRED';
  static const tokenInvalid = 'TOKEN_INVALID';
  static const tokenExpired = 'TOKEN_EXPIRED';
  static const tokenRevoked = 'TOKEN_REVOKED';
  static const authRoleForbidden = 'AUTH_ROLE_FORBIDDEN';
  static const kycRequired = 'KYC_REQUIRED';
  static const invalidCredentials = 'INVALID_CREDENTIALS';
  static const accountDisabled = 'ACCOUNT_DISABLED';

  // Shared (D-M3-14, SAD Table 4.10).
  static const validationFailed = 'VALIDATION_FAILED';
  static const notFound = 'NOT_FOUND';
  static const rateLimited = 'RATE_LIMITED';
  static const internalError = 'INTERNAL_ERROR';
  static const serviceUnavailable = 'SERVICE_UNAVAILABLE';

  // Client-side only.
  static const networkUnavailable = 'NETWORK_UNAVAILABLE';
  static const httpError = 'HTTP_ERROR';
}

/// One entry of `errors[]` on 422 `VALIDATION_FAILED` (SAD §4.7).
@immutable
class ProblemFieldError {
  const new({required this.field, required this.code, required this.message});

  final String field;
  final String code;

  /// English, for logs; the UI shows its own text keyed on [code].
  final String message;

  @override
  bool operator ==(Object other) => other is ProblemFieldError && other.field == field && other.code == code && other.message == message;

  @override
  int get hashCode => Object.hash(field, code, message);
}

/// RFC 9457 problem details + CityPulse fields `code`, `trace_id`,
/// `retryable` (SAD §4.7). Every non-2xx response becomes one of these.
///
/// Members the RFC does not define (e.g. `distance_m`, `current_status`) are
/// kept in [extra]. `toString` never includes [detail] or [extra].
@immutable
class Problem implements Exception {
  const new({
    required this.code,
    required this.title,
    this.status,
    this.type = 'about:blank',
    this.detail,
    this.instance,
    this.traceId,
    this.retryable = false,
    this.extra = const {},
    this.errors = const [],
    this.retryAfter,
  });

  /// No response reached the app (offline, DNS, timeout, connection reset).
  const new network() : this(code: ProblemCodes.networkUnavailable, title: 'Network unavailable', retryable: true);

  /// The server answered with a body that is not problem+json (e.g. a 502 HTML page).
  const new http(int status, {int? retryAfter})
    : this(code: ProblemCodes.httpError, title: 'Unexpected response', status: status, retryable: status >= 500, retryAfter: retryAfter);

  /// Parses a problem+json body. Missing `code` → [ProblemCodes.httpError].
  /// [retryAfter] comes from the `Retry-After` header (see `ProblemMapper`).
  factory fromJson(Map<String, dynamic> json, {int? fallbackStatus, int? retryAfter}) {
    const known = {'type', 'title', 'status', 'detail', 'instance', 'code', 'trace_id', 'retryable', 'errors'};
    final status = json['status'] is int ? json['status'] as int : fallbackStatus;
    final rawErrors = json['errors'];
    return Problem(
      type: json['type'] is String ? json['type'] as String : 'about:blank',
      title: json['title'] is String ? json['title'] as String : 'Error',
      status: status,
      detail: json['detail'] is String ? json['detail'] as String : null,
      instance: json['instance'] is String ? json['instance'] as String : null,
      code: json['code'] is String ? json['code'] as String : ProblemCodes.httpError,
      traceId: json['trace_id'] is String ? json['trace_id'] as String : null,
      retryable: json['retryable'] is bool ? json['retryable'] as bool : (status != null && status >= 500),
      extra: Map.unmodifiable({
        for (final e in json.entries)
          if (!known.contains(e.key)) e.key: e.value,
      }),
      errors: List.unmodifiable([
        if (rawErrors is List)
          for (final e in rawErrors.whereType<Map<String, dynamic>>())
            ProblemFieldError(
              field: e['field']?.toString() ?? '',
              code: e['code']?.toString() ?? '',
              message: e['message']?.toString() ?? '',
            ),
      ]),
      retryAfter: retryAfter,
    );
  }

  /// `true` when [json] looks like problem+json (has a string `code` or `type` + `title`).
  static bool looksLikeProblem(Object? json) =>
      json is Map<String, dynamic> && (json['code'] is String || (json['type'] is String && json['title'] is String));

  final String type;
  final String title;

  /// HTTP status; `null` for [Problem.network].
  final int? status;
  final String? detail;
  final String? instance;
  final String code;
  final String? traceId;
  final bool retryable;
  final Map<String, dynamic> extra;
  final List<ProblemFieldError> errors;

  /// Seconds from the `Retry-After` header of a 429 / 503 answer (e.g.
  /// `OTP_LIMIT`, `GEOCODING_UNAVAILABLE`); `null` when absent or not a number.
  final int? retryAfter;

  bool get isNetwork => code == ProblemCodes.networkUnavailable;

  @override
  bool operator ==(Object other) =>
      other is Problem && other.code == code && other.status == status && other.title == title && other.traceId == traceId;

  @override
  int get hashCode => Object.hash(code, status, title, traceId);

  @override
  String toString() => 'Problem($status $code${traceId == null ? '' : ' trace=$traceId'})';
}
