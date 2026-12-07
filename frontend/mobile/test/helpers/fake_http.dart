import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';

/// What the fake server answers for one request.
class FakeReply {
  const new(
    this.status,
    this.text, {
    this.contentType = 'application/json',
    this.networkError = false,
    this.delay = Duration.zero,
    this.headers = const {},
  });

  new json(int status, Object? body, {Duration delay = Duration.zero}) : this(status, jsonEncode(body), delay: delay);

  /// problem+json body (RFC 9457 + `code`, `trace_id`, `retryable`).
  /// [headers] e.g. `{'Retry-After': '42'}`.
  new problem(
    int status,
    String code, {
    bool retryable = false,
    Map<String, Object?> extra = const {},
    Duration delay = Duration.zero,
    Map<String, String> headers = const {},
  }) : this(
         status,
         jsonEncode({
           'type': 'https://citypulse.local/problems/${code.toLowerCase().replaceAll('_', '-')}',
           'title': code,
           'status': status,
           'code': code,
           'trace_id': 'trace-$status',
           'retryable': retryable,
           ...extra,
         }),
         contentType: 'application/problem+json',
         delay: delay,
         headers: headers,
       );

  const new noContent() : this(204, '');

  /// Gateway HTML page (e.g. Nginx 502 before the problem+json error pages).
  const new html(int status) : this(status, '<html><body>Bad Gateway</body></html>', contentType: 'text/html');

  /// No response at all (offline).
  const new offline() : this(0, '', networkError: true);

  final int status;
  final String text;
  final String contentType;
  final bool networkError;
  final Duration delay;

  /// Extra response headers.
  final Map<String, String> headers;
}

typedef FakeHandler = FutureOr<FakeReply> Function(RequestOptions request);

/// [HttpClientAdapter] that answers from [handler] and records every request.
class FakeAdapter implements HttpClientAdapter {
  new(this.handler);

  FakeHandler handler;
  final List<RequestOptions> requests = [];

  int count(String path) => requests.where((r) => r.path == path).length;

  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<Uint8List>? requestStream, Future<void>? cancelFuture) async {
    requests.add(options);
    final reply = await handler(options);
    if (reply.delay > Duration.zero) await Future<void>.delayed(reply.delay);
    if (reply.networkError) {
      throw DioException.connectionError(requestOptions: options, reason: 'offline (fake)');
    }
    return ResponseBody.fromString(
      reply.text,
      reply.status,
      headers: {
        Headers.contentTypeHeader: [reply.contentType],
        for (final h in reply.headers.entries) h.key.toLowerCase(): [h.value],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}
