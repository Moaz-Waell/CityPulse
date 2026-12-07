import 'dart:typed_data';

import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:dio/dio.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'presigned_uploader.g.dart';

/// A presigned storage request as the services return it (`url`, `method`,
/// `headers`; P2-02 §10, later P3-01/P4-01). [toString] hides the URL.
@immutable
class PresignedTarget {
  const new({required this.url, required this.headers, this.method = 'PUT'});

  final String url;
  final String method;
  final Map<String, String> headers;

  @override
  String toString() => 'PresignedTarget($method, <redacted>)';
}

/// Storage answered 403: the URL expired (or the signature no longer
/// matches). Ask the service for a new URL (SAD Table 4.12).
class PresignedUrlExpired implements Exception {
  const new();

  @override
  String toString() => 'PresignedUrlExpired';
}

/// Any other failure after the retries. [statusCode] is `null` for network errors.
class PresignedUploadFailed implements Exception {
  const new({this.statusCode});

  final int? statusCode;

  @override
  String toString() => 'PresignedUploadFailed(${statusCode ?? 'network'})';
}

/// Direct-to-storage upload (ADR-005, CLAUDE.md §12).
///
/// - Its own plain [Dio]: **no interceptors**, so no `Authorization`, no
///   `X-Request-ID`, nothing but the [PresignedTarget.headers] (+ the
///   `Content-Length` Dio adds for a byte body).
/// - Network errors are retried [retries] times (1 s, 2 s); HTTP errors are not.
/// - Never logs the URL, the key, or the bytes.
class PresignedUploader {
  new({Dio? dio, this.retries = 2, Future<void> Function(Duration)? sleep}) : _dio = dio ?? Dio(_options), _sleep = sleep ?? _delay;

  static final _options = BaseOptions(
    connectTimeout: const Duration(seconds: 10),
    sendTimeout: const Duration(seconds: 60),
    receiveTimeout: const Duration(seconds: 30),
  );

  static Future<void> _delay(Duration d) => Future<void>.delayed(d);

  final Dio _dio;
  final int retries;
  final Future<void> Function(Duration) _sleep;

  Dio get dio => _dio;

  Future<void> upload(PresignedTarget target, Uint8List bytes, {void Function(double fraction)? onProgress}) async {
    for (var attempt = 0; ; attempt++) {
      try {
        await _dio.request<void>(
          target.url,
          data: bytes,
          options: Options(
            method: target.method,
            headers: Map<String, String>.of(target.headers),
            responseType: ResponseType.plain,
            validateStatus: (s) => s != null && s >= 200 && s < 300,
          ),
          onSendProgress: onProgress == null ? null : (sent, total) => onProgress(total <= 0 ? 0 : sent / total),
        );
        return;
      } on DioException catch (e) {
        final status = e.response?.statusCode;
        if (status == 403) {
          AppLog.info('upload: storage 403 (url expired)');
          throw const PresignedUrlExpired();
        }
        if (status != null) {
          AppLog.warn('upload: storage answered $status');
          throw PresignedUploadFailed(statusCode: status);
        }
        if (attempt >= retries) {
          AppLog.warn('upload: network error (${e.type.name}) after ${attempt + 1} tries');
          throw const PresignedUploadFailed();
        }
        await _sleep(Duration(seconds: 1 << attempt));
      }
    }
  }
}

@Riverpod(keepAlive: true)
PresignedUploader presignedUploader(Ref ref) {
  final uploader = PresignedUploader();
  ref.onDispose(uploader.dio.close);
  return uploader;
}
