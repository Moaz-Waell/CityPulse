import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/trace_interceptor.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../helpers/fake_http.dart';

final _uuidV4 = RegExp(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$');

void main() {
  test('uuidV4 has the RFC 9562 version and variant bits', () {
    for (var i = 0; i < 200; i++) {
      expect(uuidV4(), matches(_uuidV4));
    }
  });

  test('every request carries a fresh X-Request-ID', () async {
    final adapter = FakeAdapter((_) => FakeReply.json(200, {}));
    final dio = Dio(apiBaseOptions(baseUrl: 'http://gateway.test'))
      ..httpClientAdapter = adapter
      ..interceptors.add(TraceInterceptor(log: (_) {}));
    await dio.get<Object?>('/a');
    await dio.get<Object?>('/b');
    final ids = adapter.requests.map((r) => r.headers[requestIdHeader] as String).toList();
    expect(ids, everyElement(matches(_uuidV4)));
    expect(ids.toSet(), hasLength(2));
  });

  test('logs method, path and status only: no body, token, phone or query (AC5)', () async {
    final logs = <String>[];
    final adapter = FakeAdapter(
      (r) => r.path.endsWith('login') ? FakeReply.problem(401, 'INVALID_CREDENTIALS') : FakeReply.json(200, {'access_token': 'tok-xyz'}),
    );
    final client = ApiClient(
      Dio(apiBaseOptions(baseUrl: 'http://gateway.test'))
        ..httpClientAdapter = adapter
        ..interceptors.add(TraceInterceptor(log: logs.add)),
    );

    await client.get('/api/identity/me', query: {'phone': '+201000000009'}, headers: {'Authorization': 'Bearer tok-secret'});
    await expectLater(
      client.post('/api/identity/auth/login', body: {'phone_number': '01000000009', 'password': 'CityPulse-dev-2026'}),
      throwsA(isA<Problem>()),
    );

    expect(logs, ['HTTP GET /api/identity/me → 200', 'HTTP POST /api/identity/auth/login → 401']);
    final all = logs.join('\n');
    for (final secret in ['tok-', '+20', '01000000009', 'CityPulse-dev-2026', 'phone', 'Bearer']) {
      expect(all, isNot(contains(secret)));
    }
  });

  test('P3-03: the nearby URL logs its path only, never the coordinates (AC3)', () async {
    final logs = <String>[];
    final client = ApiClient(
      Dio(apiBaseOptions(baseUrl: 'http://gateway.test'))
        ..httpClientAdapter = FakeAdapter((_) => FakeReply.json(200, {'match': null}))
        ..interceptors.add(TraceInterceptor(log: logs.add)),
    );
    await client.get('/api/civic/tickets/nearby', query: {'lat': 30.0444, 'lng': 31.2357, 'category_id': 1});
    expect(logs, ['HTTP GET /api/civic/tickets/nearby → 200']);
    for (final secret in ['30.0444', '31.2357', 'lat', 'lng', 'category_id', '?']) {
      expect(logs.single, isNot(contains(secret)));
    }
  });

  test('P3-03: ids in the path become {id} (receipts, tickets); the route template stays readable', () {
    String t(String path) => TraceInterceptor.pathTemplate(path);
    expect(t('/api/civic/receipts/8ef9f280-1c2d-4e5f-8a9b-0c1d2e3f4a5b'), '/api/civic/receipts/{id}');
    expect(t('/api/civic/tickets/7b1cdeaf-0000-4000-8000-0000000000a1'), '/api/civic/tickets/{id}');
    expect(t('/api/civic/tickets/mine'), '/api/civic/tickets/mine');
    expect(t('/api/civic/media/upload-urls'), '/api/civic/media/upload-urls');
    expect(t('/api/identity/.well-known/jwks.json'), '/api/identity/.well-known/jwks.json');
    expect(t('/api/emergency/42/call'), '/api/emergency/{id}/call');
    expect(t('/api/civic/tickets/nearby?lat=30.0444&lng=31.2357'), '/api/civic/tickets/nearby');
  });
}
