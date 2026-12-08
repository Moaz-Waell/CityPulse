import 'dart:convert';
import 'dart:typed_data';

import 'package:citypulse_mobile/core/media/presigned_uploader.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/sos/data/sos_api.dart';
import 'package:citypulse_mobile/features/sos/data/voice_note_uploader.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_catalog.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_ports.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_session.dart';
import '../sos_fakes.dart';

void main() {
  late FakeAdapter adapter;
  late SosApi api;
  late FakeReply Function(RequestOptions r) reply;

  setUp(() {
    reply = (_) =>
        FakeReply.json(201, {'emergency_id': alertId, 'status': 'RECEIVED', 'priority': 'P1', 'track_url': '/ws/emergency/$alertId/track'});
    adapter = FakeAdapter((r) => reply(r));
    api = SosApi(ApiClient(Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = adapter));
  });

  final request = SosRequest(
    branch: SosBranch.police,
    subType: SosSubType.trafficAccident,
    location: const SosLocation(lat: 30.0444, lng: 31.2357, accuracyM: 8),
    clientTime: t0,
  );

  test('POST /sos: body, Idempotency-Key header, 201 receipt', () async {
    final r = await api.send(request, idempotencyKey: 'k-1');
    final sent = adapter.requests.single;
    expect(sent.path, '/api/emergency/sos');
    expect(sent.method, 'POST');
    expect(sent.headers['Idempotency-Key'], 'k-1');
    expect(sent.data, request.toBody());
    expect(r.emergencyId, alertId);
    expect(r.trackUrl, '/ws/emergency/$alertId/track');
    expect(r.priority, SosPriority.p1);
  });

  test('POST /sos: 503 SOS_UNAVAILABLE → Problem with Retry-After', () async {
    reply = (_) => FakeReply.problem(503, SosProblemCodes.unavailable, retryable: true, headers: {'Retry-After': '5'});
    await expectLater(
      api.send(request, idempotencyKey: 'k'),
      throwsA(isA<Problem>().having((p) => p.retryAfter, 'retryAfter', 5).having((p) => p.code, 'code', SosProblemCodes.unavailable)),
    );
  });

  test('GET /mine/active: 200 → alert + track_url; 204 → null', () async {
    reply = (_) => FakeReply.json(200, {'alert': alertJson(status: 'ACKNOWLEDGED'), 'track_url': '/ws/emergency/$alertId/track'});
    final a = await api.mineActive();
    expect(a!.alert.status, AlertStatus.acknowledged);
    expect(adapter.requests.last.path, '/api/emergency/mine/active');
    reply = (_) => const FakeReply.noContent();
    expect(await api.mineActive(), isNull);
  });

  test('cancel → AlertView; 409 → Problem', () async {
    reply = (_) => FakeReply.json(200, alertJson(status: 'CANCELLED'));
    expect((await api.cancel(alertId)).status, AlertStatus.cancelled);
    expect(adapter.requests.last.path, '/api/emergency/$alertId/cancel');
    reply = (_) => FakeReply.problem(409, SosProblemCodes.invalidTransition);
    await expectLater(api.cancel(alertId), throwsA(isA<Problem>().having((p) => p.status, 'status', 409)));
  });

  test('audio-url → ticket (URL hidden in toString); attach posts the key', () async {
    reply = (r) => r.path.endsWith('/audio-url')
        ? FakeReply.json(200, {
            'key': 'sos/$alertId/audio.m4a',
            'url': 'http://localhost:9000/media/x?X-Amz-Signature=abc',
            'method': 'PUT',
            'headers': {'Content-Type': 'audio/mp4'},
            'expires_at': '2026-12-08T10:15:00Z',
          })
        : const FakeReply.noContent();
    final t = await api.audioUploadUrl(alertId);
    expect(t.key, 'sos/$alertId/audio.m4a');
    expect(t.headers, {'Content-Type': 'audio/mp4'});
    expect(t.toString(), isNot(contains('http')));
    await api.attachAudio(alertId, t.key);
    expect(adapter.requests.last.path, '/api/emergency/$alertId/audio');
    expect(adapter.requests.last.data, {'key': 'sos/$alertId/audio.m4a'});
  });

  group('PresignedVoiceUploader', () {
    late FakeAdapter storage;
    late PresignedVoiceUploader uploader;
    const ticket = AudioUploadTicket(key: 'k', url: 'http://localhost:9000/media/k', headers: {'Content-Type': 'audio/mp4'});

    setUp(() {
      storage = FakeAdapter((_) => const FakeReply(200, ''));
      uploader = PresignedVoiceUploader(PresignedUploader(dio: Dio()..httpClientAdapter = storage, sleep: (_) async {}));
    });

    test('PUT with exactly the issued headers and no Authorization', () async {
      await uploader.put(ticket, Uint8List.fromList(utf8.encode('clip')));
      final r = storage.requests.single;
      expect(r.method, 'PUT');
      expect(r.headers['Content-Type'] ?? r.contentType, 'audio/mp4');
      expect(r.headers.containsKey('Authorization'), isFalse);
    });

    test('403 → expired; 500 → failed', () async {
      storage.handler = (_) => const FakeReply(403, '');
      await expectLater(uploader.put(ticket, Uint8List(1)), throwsA(isA<VoiceUploadFailed>().having((e) => e.expired, 'expired', isTrue)));
      storage.handler = (_) => const FakeReply(500, '');
      await expectLater(uploader.put(ticket, Uint8List(1)), throwsA(isA<VoiceUploadFailed>().having((e) => e.expired, 'expired', isFalse)));
    });
  });
}
