import 'dart:math';

import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:dio/dio.dart';

/// Header the gateway and services use as `trace_id` (SAD Table 4.1).
const requestIdHeader = 'X-Request-ID';

/// Random UUID v4 (RFC 9562), e.g. for `X-Request-ID` and `Idempotency-Key`.
String uuidV4([Random? random]) {
  final r = random ?? Random.secure();
  final b = List<int>.generate(16, (_) => r.nextInt(256));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  final h = b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();
  return '${h.substring(0, 8)}-${h.substring(8, 12)}-${h.substring(12, 16)}-${h.substring(16, 20)}-${h.substring(20)}';
}

/// Adds `X-Request-ID` to every request and logs **only** method, path and
/// status. Never logs bodies, headers, query strings, tokens or phone numbers
/// (CLAUDE.md §1 rule 5, SAD Table 4.1 "Personal data").
class TraceInterceptor extends Interceptor {
  new({void Function(String line)? log, this._random}) : _log = log ?? AppLog.info;

  final void Function(String line) _log;
  final Random? _random;

  @override
  void onRequest(RequestOptions options, RequestInterceptorHandler handler) {
    options.headers.putIfAbsent(requestIdHeader, () => uuidV4(_random));
    handler.next(options);
  }

  @override
  void onResponse(Response<dynamic> response, ResponseInterceptorHandler handler) {
    _log(describe(response.requestOptions, response.statusCode?.toString() ?? '-'));
    handler.next(response);
  }

  @override
  void onError(DioException err, ErrorInterceptorHandler handler) {
    _log(describe(err.requestOptions, err.response?.statusCode?.toString() ?? err.type.name));
    handler.next(err);
  }

  /// `HTTP GET /api/civic/receipts/{id} → 200`: the path **template** only.
  /// The query string is dropped (it can hold coordinates, e.g.
  /// `/tickets/nearby?lat&lng`), and every id-like path segment becomes
  /// `{id}` (P3-03, P2-05 §9).
  static String describe(RequestOptions options, String outcome) => 'HTTP ${options.method} ${pathTemplate(options.uri.path)} → $outcome';

  // UUIDs, numbers, long hex/base64-ish tokens: anything that identifies a record.
  static final _idSegment = RegExp(r'^(?:[0-9a-fA-F]{8}-[0-9a-fA-F-]{4,}|\d+|[0-9a-fA-F]{16,}|[A-Za-z0-9_\-]{24,})$');

  /// `/api/civic/tickets/7b1c…/` → `/api/civic/tickets/{id}/`. No query string.
  static String pathTemplate(String path) {
    final noQuery = path.split('?').first;
    return noQuery.split('/').map((s) => _idSegment.hasMatch(s) ? '{id}' : s).join('/');
  }
}
