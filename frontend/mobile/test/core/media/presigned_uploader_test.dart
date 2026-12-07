import 'dart:async';
import 'dart:typed_data';

import 'package:citypulse_mobile/core/media/presigned_uploader.dart';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';

/// Adapter that records the exact request (headers + body bytes) storage sees.
class _StorageAdapter implements HttpClientAdapter {
  new(this.replies);

  /// Status per call; `0` = network error.
  final List<int> replies;
  final List<RequestOptions> requests = [];
  final List<Uint8List> bodies = [];

  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<Uint8List>? requestStream, Future<void>? cancelFuture) async {
    requests.add(options);
    final builder = BytesBuilder();
    if (requestStream != null) await requestStream.forEach(builder.add);
    bodies.add(builder.takeBytes());
    final status = replies.isEmpty ? 200 : replies.removeAt(0);
    if (status == 0) throw DioException.connectionError(requestOptions: options, reason: 'offline (fake)');
    return ResponseBody.fromString(status == 403 ? '<Error><Code>AccessDenied</Code></Error>' : '', status);
  }

  @override
  void close({bool force = false}) {}
}

const _url = 'http://localhost:9000/kyc-private/u1/r1/id_front.jpg?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Signature=abc';
const _target = PresignedTarget(url: _url, headers: {'Content-Type': 'image/jpeg'});

void main() {
  late List<String> logs;
  late DebugPrintCallback originalDebugPrint;

  setUp(() {
    logs = [];
    originalDebugPrint = debugPrint;
    debugPrint = (message, {wrapWidth}) => logs.add(message ?? '');
  });
  tearDown(() => debugPrint = originalDebugPrint);

  (PresignedUploader, _StorageAdapter, List<Duration>) make(List<int> replies) {
    final adapter = _StorageAdapter(replies);
    final dio = Dio()..httpClientAdapter = adapter;
    final sleeps = <Duration>[];
    return (PresignedUploader(dio: dio, sleep: (d) async => sleeps.add(d)), adapter, sleeps);
  }

  test('PUTs the bytes to the URL with exactly the given headers and NO Authorization', () async {
    final (uploader, adapter, _) = make([200]);
    final bytes = Uint8List.fromList(List.generate(3000, (i) => i % 251));
    final progress = <double>[];
    await uploader.upload(_target, bytes, onProgress: progress.add);

    final r = adapter.requests.single;
    expect(r.method, 'PUT');
    expect(r.uri.toString(), _url);
    final names = r.headers.keys.map((k) => k.toLowerCase()).toSet();
    expect(names, isNot(contains('authorization')));
    expect(names, isNot(contains('x-request-id')));
    expect(names.difference({'content-type', 'content-length'}), isEmpty, reason: 'only the presigned headers (+ length)');
    expect(r.headers.entries.firstWhere((e) => e.key.toLowerCase() == 'content-type').value, 'image/jpeg');
    expect(adapter.bodies.single, bytes);
    expect(progress.last, 1.0);
  });

  test('the default uploader adds no interceptor (only the built-in content-type one of Dio)', () {
    final added = PresignedUploader().dio.interceptors.where((i) => i.runtimeType.toString() != 'ImplyContentTypeInterceptor');
    expect(added, isEmpty);
  });

  test('network error → 2 retries (1 s, 2 s), then success', () async {
    final (uploader, adapter, sleeps) = make([0, 0, 200]);
    await uploader.upload(_target, Uint8List(10));
    expect(adapter.requests, hasLength(3));
    expect(sleeps, [const Duration(seconds: 1), const Duration(seconds: 2)]);
  });

  test('network error 3 times → PresignedUploadFailed(network)', () async {
    final (uploader, adapter, _) = make([0, 0, 0]);
    await expectLater(
      uploader.upload(_target, Uint8List(10)),
      throwsA(isA<PresignedUploadFailed>().having((e) => e.statusCode, 'status', isNull)),
    );
    expect(adapter.requests, hasLength(3));
  });

  test('storage 403 → PresignedUrlExpired at once (no retry)', () async {
    final (uploader, adapter, _) = make([403]);
    await expectLater(uploader.upload(_target, Uint8List(10)), throwsA(isA<PresignedUrlExpired>()));
    expect(adapter.requests, hasLength(1));
  });

  test('other HTTP error → PresignedUploadFailed(status), no retry', () async {
    final (uploader, adapter, _) = make([500]);
    await expectLater(
      uploader.upload(_target, Uint8List(10)),
      throwsA(isA<PresignedUploadFailed>().having((e) => e.statusCode, 'status', 500)),
    );
    expect(adapter.requests, hasLength(1));
  });

  test('never logs the URL, the key or the signature', () async {
    final (uploader, _, _) = make([0, 0, 0]);
    await expectLater(uploader.upload(_target, Uint8List(10)), throwsA(anything));
    final (uploader2, _, _) = make([403]);
    await expectLater(uploader2.upload(_target, Uint8List(10)), throwsA(anything));
    expect(logs, isNotEmpty);
    for (final line in logs) {
      expect(line, isNot(contains('localhost')));
      expect(line, isNot(contains('kyc-private')));
      expect(line, isNot(contains('Signature')));
    }
    expect('$_target', isNot(contains('localhost')));
  });
}
