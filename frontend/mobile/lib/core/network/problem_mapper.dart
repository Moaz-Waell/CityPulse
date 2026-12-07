import 'dart:convert';

import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:dio/dio.dart';

/// Turns transport errors into [Problem]s and [Problem]s into plain-language
/// text (SAD §4.7: "apps show their own Arabic or English text keyed on code";
/// Table 4.9 for the fallback by status).
abstract final class ProblemMapper {
  /// Every non-2xx / failed request → [Problem].
  ///
  /// - problem+json body → parsed as is;
  /// - no response (offline, timeout, connection refused) → [ProblemCodes.networkUnavailable];
  /// - any other body (e.g. a 502 HTML page) → [ProblemCodes.httpError] with the status.
  static Problem fromDioException(DioException e) {
    if (e.error is Problem) return e.error! as Problem;
    final response = e.response;
    if (response == null) {
      return switch (e.type) {
        DioExceptionType.badResponse ||
        DioExceptionType.badCertificate => const Problem(code: ProblemCodes.httpError, title: 'Unexpected response'),
        DioExceptionType.cancel => const Problem(code: ProblemCodes.httpError, title: 'Request cancelled'),
        _ => const Problem.network(),
      };
    }
    final status = response.statusCode ?? 0;
    final retryAfter = (status == 429 || status == 503) ? parseRetryAfter(response.headers.value('retry-after')) : null;
    var data = response.data;
    if (data is String && data.trimLeft().startsWith('{')) {
      try {
        data = jsonDecode(data);
      } on FormatException {
        // Not JSON after all; handled below.
      }
    }
    if (Problem.looksLikeProblem(data)) {
      return Problem.fromJson(data! as Map<String, dynamic>, fallbackStatus: status, retryAfter: retryAfter);
    }
    return Problem.http(status, retryAfter: retryAfter);
  }

  /// `Retry-After` as delta-seconds (the form CityPulse services send).
  /// The HTTP-date form, negative or non-numeric values → `null`.
  static int? parseRetryAfter(String? value) {
    if (value == null) return null;
    final seconds = int.tryParse(value.trim());
    return seconds == null || seconds < 0 ? null : seconds;
  }

  /// Plain-language message for [p], by `code` first, then by status.
  static String message(AppLocalizations l10n, Problem p) {
    switch (p.code) {
      case ProblemCodes.networkUnavailable:
        return l10n.errorOffline;
      case ProblemCodes.invalidCredentials:
        return l10n.errorInvalidCredentials;
      case ProblemCodes.accountDisabled:
        return l10n.errorAccountDisabled;
      case ProblemCodes.authRequired:
      case ProblemCodes.tokenInvalid:
      case ProblemCodes.tokenExpired:
      case ProblemCodes.tokenRevoked:
        return l10n.errorSessionEnded;
      case ProblemCodes.authRoleForbidden:
        return l10n.errorRoleForbidden;
      case ProblemCodes.kycRequired:
        return l10n.errorKycRequired;
      case ProblemCodes.validationFailed:
        return l10n.errorValidation;
      case ProblemCodes.rateLimited:
        return l10n.errorRateLimited;
      case ProblemCodes.serviceUnavailable:
        return l10n.errorServiceUnavailable;
    }
    return byStatus(l10n, p.status);
  }

  /// Fallback text by HTTP status (SAD Table 4.9).
  static String byStatus(AppLocalizations l10n, int? status) => switch (status) {
    401 => l10n.errorSessionEnded,
    403 => l10n.errorRoleForbidden,
    404 => l10n.errorNotFound,
    409 => l10n.errorConflict,
    422 => l10n.errorValidation,
    429 => l10n.errorRateLimited,
    503 || 504 => l10n.errorServiceUnavailable,
    final int s when s >= 500 => l10n.errorServer,
    _ => l10n.errorUnexpected,
  };
}
