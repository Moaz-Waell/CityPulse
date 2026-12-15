// Shared code for the live-stack integration tests (P7-05 R1, R2).
//
// They run against `docker compose up` on the laptop, reached from the
// emulator through `make android-ports` (adb reverse 8080 + 9000), with
// `--dart-define-from-file=env/local.json`. Never point them at the demo
// stack (P7-08): they sign in with the seeded accounts.

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:citypulse_mobile/app/app.dart';
import 'package:citypulse_mobile/app/env/env.dart';
import 'package:citypulse_mobile/core/auth/session_store.dart';
import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/location/location_permission.dart';
import 'package:citypulse_mobile/core/location/location_service.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../test/helpers/fake_session.dart' show MemorySessionStore;
import 'report_photo_fixture.dart';

/// Seeded accounts (`infra/seed/seed_manifest.json`). The numbers are the
/// manifest's `+2010000000NN` placeholders, never real numbers. Typed in the
/// local format, as a citizen would.
abstract final class SeedAccounts {
  static const sara = '01000000009';
  static const ali = '01000000010';
  static const dina = '01000000002';

  /// `SEED_USER_PASSWORD`: the local default from `compose.yaml` unless a
  /// private one is passed with `--dart-define=SEED_USER_PASSWORD=…`.
  static const password = String.fromEnvironment('SEED_USER_PASSWORD', defaultValue: 'CityPulse-dev-2026');
}

/// One line per measurement, collected from the `flutter test` output into
/// `docs/m3/qa/mobile-e2e/` (no ids, no tokens, no phone numbers).
void reportTiming(String flow, String name, num value, String unit) {
  // The log line is the evidence channel: `flutter test` keeps no report data.
  // ignore: avoid_print
  print('P7-05 TIMING flow=$flow $name=$value unit=$unit');
}

/// Starts the real app (same widget tree as `main.dart`, no push) with
/// [overrides]. The session store is in memory so every run starts signed out.
Future<void> startApp(WidgetTester tester, {List<Override> overrides = const []}) async {
  await tester.pumpWidget(
    ProviderScope(overrides: [sessionStoreProvider.overrideWithValue(MemorySessionStore()), ...overrides], child: const CityPulseApp()),
  );
}

/// Pumps until [finder] matches or [timeout] passes (real time: network,
/// platform views and the worker run on their own clocks).
Future<void> pumpUntil(WidgetTester tester, Finder finder, {Duration timeout = const Duration(seconds: 20), String? what}) async {
  final end = DateTime.now().add(timeout);
  while (DateTime.now().isBefore(end)) {
    await tester.pump(const Duration(milliseconds: 100));
    if (finder.evaluate().isNotEmpty) return;
  }
  // What was on screen instead (labels only; these flows show no secrets).
  final texts = find.byType(Text).evaluate().map((e) => (e.widget as Text).data).whereType<String>().take(25).join(' | ');
  fail('timed out after ${timeout.inSeconds} s waiting for ${what ?? '$finder'}; on screen: $texts');
}

/// Login screen → phone + password → submit.
Future<void> signIn(WidgetTester tester, String phone) async {
  await pumpUntil(tester, find.byKey(const Key('login.phone')), what: 'the login screen');
  await tester.enterText(find.byKey(const Key('login.phone')), phone);
  await tester.enterText(find.byKey(const Key('login.password')), SeedAccounts.password);
  await tester.testTextInput.receiveAction(TextInputAction.done);
  await tester.pump();
  final submit = find.byKey(const Key('login.submit'));
  if (submit.evaluate().isNotEmpty) {
    await tester.ensureVisible(submit);
    await tester.tap(submit);
  }
}

/// The API through the gateway, for set-up only (free point, old alerts).
class LiveApi {
  new() : _dio = Dio(BaseOptions(baseUrl: Env.apiBaseUrl, validateStatus: (_) => true, connectTimeout: const Duration(seconds: 5)));

  final Dio _dio;
  final _tokens = <String, String>{};

  Future<String> token(String phone) async {
    final cached = _tokens[phone];
    if (cached != null) return cached;
    for (var attempt = 0; attempt < 4; attempt++) {
      final reply = await _dio.post<Map<String, dynamic>>(
        '/api/identity/auth/login',
        data: {'phone_number': '+20${phone.substring(1)}', 'password': SeedAccounts.password},
      );
      if (reply.statusCode == 429) {
        await Future<void>.delayed(Duration(seconds: int.tryParse(reply.headers.value('retry-after') ?? '') ?? 7));
        continue;
      }
      if (reply.statusCode != 200) {
        fail('set-up login -> ${reply.statusCode} ${reply.data?['code']} (stack up? make android-ports? SEED_USER_PASSWORD?)');
      }
      return _tokens[phone] = reply.data!['access_token'] as String;
    }
    fail('set-up login kept answering 429');
  }

  Future<Response<Map<String, dynamic>>> call(String phone, String method, String path, {Object? data, Map<String, Object>? query}) async =>
      await _dio.request<Map<String, dynamic>>(
        path,
        data: data,
        queryParameters: query,
        options: Options(method: method, headers: {'Authorization': 'Bearer ${await token(phone)}'}),
      );

  /// Category id whose name is [name] (`GET /api/civic/categories`).
  Future<int> categoryId(String phone, String name) async {
    final reply = await _dio.get<List<dynamic>>(
      '/api/civic/categories',
      options: Options(headers: {'Authorization': 'Bearer ${await token(phone)}'}),
    );
    final item = (reply.data ?? const []).cast<Map<String, dynamic>>().where((c) => c['name'] == name).firstOrNull;
    if (item == null) fail('category "$name" not found (seeded stack?)');
    return item['id'] as int;
  }

  /// A point in the seeded Downtown zone with no open ticket of [categoryId]
  /// within 30 m, so the report becomes a new ticket (`ACCEPTED`, not merged).
  /// Same method as `backend/tests/e2e/client.py free_point`.
  Future<GeoPoint> freePoint(String phone, int categoryId) async {
    final rnd = Random.secure();
    // Downtown bbox (lat 30.04–30.06, lng 31.235–31.255) minus a 200 m margin.
    for (var i = 0; i < 100; i++) {
      final lat = 30.042 + rnd.nextDouble() * 0.016;
      final lng = 31.237 + rnd.nextDouble() * 0.016;
      final reply = await call(phone, 'GET', '/api/civic/tickets/nearby', query: {'lat': lat, 'lng': lng, 'category_id': categoryId});
      if (reply.statusCode == 200 && reply.data!['match'] == null) {
        return GeoPoint(lat: lat, lng: lng, accuracyM: 5, capturedAt: DateTime.now().toUtc());
      }
    }
    fail('no free point left in Downtown (run make reset)');
  }

  /// One active alert per citizen: end a leftover so the next SOS is a new
  /// `201`, not a `200` re-attach (as `clear_active_alert` in the backend e2e).
  Future<void> clearActiveAlert(String citizen, String dispatcher) async {
    final active = await call(citizen, 'GET', '/api/emergency/mine/active');
    if (active.statusCode == 204) return;
    if (active.statusCode != 200) fail('GET /mine/active -> ${active.statusCode}');
    final alert = active.data!['alert'] as Map<String, dynamic>;
    final id = alert['id'] as String;
    final status = alert['status'] as String;
    if (status == 'RECEIVED' || status == 'ACKNOWLEDGED') {
      await call(citizen, 'POST', '/api/emergency/$id/cancel', data: {'reason': 'P7-05 set-up'});
      return;
    }
    for (final action in status == 'DISPATCHED' ? const ['on-scene', 'close'] : const ['close']) {
      await call(dispatcher, 'POST', '/api/emergency/$id/$action', data: <String, Object>{});
    }
  }
}

/// A location service with one fixed, granted fix (the civic pin starts
/// there). Replaces `locationServiceProvider`, an existing provider seam.
class FixedLocationService extends LocationService {
  new(this.fix);

  final GeoPoint fix;

  @override
  Future<LocationAccess> checkAccess() async => LocationAccess.granted;

  @override
  Future<LocationAccess> ensureAccess({
    required Future<bool> Function() explain,
    required Future<bool> Function(LocationAccess reason) offerSettings,
  }) async => LocationAccess.granted;

  @override
  Future<GeoPoint> currentPosition({bool allowMocked = false}) async => fix;

  @override
  Stream<GeoPoint> positionStream({Duration interval = LocationService.defaultInterval, bool allowMocked = false}) =>
      Stream.periodic(interval, (_) => fix);
}

/// A camera whose stills are the synthetic road picture
/// ([reportPhotoJpeg]), written to a new temp file per shot. Replaces
/// `captureCameraFactoryProvider`, an existing provider seam; the
/// production camera code is not involved.
class FixturePhotoCamera implements CaptureCamera {
  new(this.facing);

  @override
  final CameraFacing facing;
  var _shots = 0;

  @override
  Future<void> initialize() async {}

  @override
  Widget buildPreview() => const ColoredBox(key: Key('fixture-preview'), color: Colors.black);

  @override
  Future<void> startFrames(
    FutureOr<void> Function(CameraFrame frame) onFrame, {
    Duration minInterval = Duration.zero,
    void Function()? onRawFrame,
  }) async {}

  @override
  Future<void> stopFrames() async {}

  @override
  Future<String> takePicture() async {
    final file = File('${Directory.systemTemp.path}/p7-05-fixture-${DateTime.now().microsecondsSinceEpoch}-${_shots++}.jpg');
    await file.writeAsBytes(reportPhotoJpeg, flush: true);
    return file.path;
  }

  @override
  Future<void> dispose() async {}
}

/// Takes a screenshot and prints it to the test log as numbered base64
/// chunks (`flutter test` uninstalls the app afterwards, so nothing can be
/// pulled from the device). `support/extract_screenshots.py` rebuilds the
/// PNG from a saved log. On Android the Flutter surface becomes an image
/// until the test ends (the SDK reverts it at tear-down), so call this once
/// per test, after the map.
Future<void> screenshot(IntegrationTestWidgetsFlutterBinding binding, WidgetTester tester, String name) async {
  await binding.convertFlutterSurfaceToImage();
  await tester.pump(const Duration(milliseconds: 300));
  final b64 = base64Encode(await binding.takeScreenshot(name));
  const size = 800;
  final parts = (b64.length + size - 1) ~/ size;
  for (var i = 0; i < parts; i++) {
    final chunk = b64.substring(i * size, min(b64.length, (i + 1) * size));
    // The log is the only way off the device (see above).
    // ignore: avoid_print
    print('P7-05 SHOT $name ${i + 1}/$parts $chunk');
  }
}
