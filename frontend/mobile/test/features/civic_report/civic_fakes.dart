import 'dart:async';
import 'dart:typed_data';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_store.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_address_pin_picker.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/location/location_service.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/media/image_compressor.dart';
import 'package:citypulse_mobile/core/media/presigned_uploader.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/trace_interceptor.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/receipt_screen.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/report_screen.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/widgets/report_pin_map.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/screens/my_tickets_screen.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/screens/ticket_detail_screen.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:geolocator/geolocator.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../helpers/fake_http.dart';
import '../../helpers/fake_session.dart';
import '../onboarding/kyc/kyc_fakes.dart';
import '../onboarding/onboarding_test_app.dart' show settle;

/// The signed-in citizen of these tests (`sub` of [fakeJwt]).
const citizenSub = '7c1a0000-0000-4000-8000-000000000009';
const ticketA = '7b1cdeaf-0000-4000-8000-0000000000a1';
const ticketB = '8c2d0000-0000-4000-8000-0000000000b2';
const receiptA = '8ef9f280-0000-4000-8000-0000000000c1';

/// Fake of the P3-01 civic endpoints + MinIO, answering with the **exact**
/// JSON shapes of the P3-01 report §10 (architecture.md §17). Script the
/// next answers with the `*Replies` lists; everything is recorded.
///
/// ```dart
/// final api = FakeCivicApi()..submitReplies.add(FakeCivicApi.intakeUnavailable());
/// ```
class FakeCivicApi {
  /// `GET /categories` (seed order, infra/seed).
  List<Map<String, Object?>> categories = [
    {'id': 1, 'code': 'ROADS_PAVEMENT', 'name': 'Roads & Pavement', 'department_id': 1, 'sla_hours': 72},
    {'id': 2, 'code': 'STREET_LIGHTING', 'name': 'Street Lighting', 'department_id': 2, 'sla_hours': 48},
    {'id': 3, 'code': 'WATER_SEWAGE', 'name': 'Water & Sewage', 'department_id': 3, 'sla_hours': 24},
    {'id': 4, 'code': 'WASTE_MANAGEMENT', 'name': 'Waste Management', 'department_id': 4, 'sla_hours': 48},
    {'id': 5, 'code': 'PARKS_PUBLIC', 'name': 'Parks & Public Property', 'department_id': 5, 'sla_hours': 96},
  ];

  final List<FakeReply> categoriesReplies = [];
  final List<FakeReply> uploadUrlReplies = [];
  final List<FakeReply> submitReplies = [];
  final List<FakeReply> receiptReplies = [];
  final List<FakeReply> nearbyReplies = [];
  final List<FakeReply> storageReplies = [];
  final List<FakeReply> mineReplies = [];
  final List<FakeReply> detailReplies = [];

  /// `GET /tickets/nearby` default answer (`null` = `{"match": null}`).
  Map<String, Object?>? nearbyMatch;

  /// Default receipt answer once [receiptReplies] is empty.
  String receiptStatus = 'ACCEPTED';
  String receiptTicketId = ticketA;

  // --- records ---
  final List<RequestOptions> requests = [];
  final List<Map<String, dynamic>> submitBodies = [];
  final List<String> submitKeys = [];
  final List<int> uploadUrlCounts = [];
  final List<String> storagePuts = [];
  int receiptCalls = 0;
  int nearbyCalls = 0;
  int mineCalls = 0;
  int detailCalls = 0;
  final List<String?> mineCursors = [];
  int _keys = 0;

  static FakeReply intakeUnavailable() =>
      FakeReply.problem(503, 'INTAKE_UNAVAILABLE', retryable: true, headers: const {'Retry-After': '5'});

  static Map<String, Object?> receiptJson(String status, {String id = receiptA, String? ticketId, String? failureCode}) => {
    'receipt_id': id,
    'status': status,
    'ticket_id': ticketId,
    'failure_code': failureCode,
  };

  static Map<String, Object?> mineItem(
    String id, {
    String status = 'SUBMITTED',
    String source = 'REPORTER',
    DateTime? createdAt,
    int upvotes = 0,
  }) {
    final at = (createdAt ?? DateTime.utc(2026, 12, 1, 8)).toIso8601String();
    return {
      'id': id,
      'category_id': 1,
      'status': status,
      'location': {'lat': 30.0444, 'lng': 31.2357},
      'landmark_text': 'By the kiosk',
      'upvote_count': upvotes,
      'source': source,
      'created_at': at,
      'updated_at': at,
    };
  }

  static Map<String, Object?> detailJson(String id, {int photos = 2}) => {
    ...mineItem(id),
    'severity': 'MEDIUM',
    'landmark_text': null,
    'upvote_count': 1,
    'zone_id': 1,
    'resolved_at': null,
    'closed_at': null,
    'history': [
      {'from_status': null, 'to_status': 'SUBMITTED', 'actor_role': 'CITIZEN', 'reason': null, 'changed_at': '2026-12-01T08:00:00Z'},
    ],
    'photos': [
      for (var i = 0; i < photos; i++)
        {
          'id': 'p$i',
          'media_type': 'INITIAL',
          'url': 'http://localhost:9000/media/civic-media/uploads/$citizenSub/photo$i.jpg?X-Amz-Signature=sig',
          'expires_at': '2026-12-07T11:45:00Z',
          'captured_at': null,
          'created_at': '2026-12-01T08:00:00Z',
        },
    ],
  };

  FakeReply? _next(List<FakeReply> replies) => replies.isEmpty ? null : replies.removeAt(0);

  FakeReply handle(RequestOptions r) {
    requests.add(r);
    final path = r.path;
    if (path == '/api/civic/categories') return _next(categoriesReplies) ?? FakeReply.json(200, categories);
    if (path == '/api/civic/media/upload-urls') {
      final count = (r.data as Map<String, dynamic>)['count'] as int;
      uploadUrlCounts.add(count);
      return _next(uploadUrlReplies) ??
          FakeReply.json(200, {
            'items': [
              for (var i = 0; i < count; i++)
                {
                  'key': 'uploads/$citizenSub/${(++_keys).toString().padLeft(8, '0')}-0000-4000-8000-000000000000.jpg',
                  'url': 'http://localhost:9000/media/civic-media/uploads/$citizenSub/$_keys.jpg?X-Amz-Signature=sig$_keys',
                  'method': 'PUT',
                  'headers': {'Content-Type': 'image/jpeg'},
                  'max_bytes': 1048576,
                  'expires_at': '2026-12-07T11:45:00Z',
                },
            ],
          });
    }
    // Specific /tickets paths before /tickets/{id}.
    if (path == '/api/civic/tickets/nearby') {
      nearbyCalls++;
      return _next(nearbyReplies) ?? FakeReply.json(200, {'match': nearbyMatch});
    }
    if (path == '/api/civic/tickets/mine') {
      mineCalls++;
      mineCursors.add(r.queryParameters['cursor'] as String?);
      return _next(mineReplies) ?? FakeReply.json(200, {'items': <Object>[], 'next_cursor': null});
    }
    if (path == '/api/civic/tickets' && r.method == 'POST') {
      submitBodies.add(Map<String, dynamic>.of(r.data as Map<String, dynamic>));
      final key = r.headers.entries.firstWhere((e) => e.key.toLowerCase() == 'idempotency-key').value as String;
      submitKeys.add(key);
      return _next(submitReplies) ??
          FakeReply.json(202, {'receipt_id': receiptA, 'status': 'QUEUED', 'poll': '/api/civic/receipts/$receiptA'});
    }
    if (path.startsWith('/api/civic/receipts/')) {
      receiptCalls++;
      return _next(receiptReplies) ??
          FakeReply.json(
            200,
            receiptJson(receiptStatus, id: path.split('/').last, ticketId: receiptStatus == 'FAILED' ? null : receiptTicketId),
          );
    }
    if (path.startsWith('/api/civic/tickets/')) {
      detailCalls++;
      return _next(detailReplies) ?? FakeReply.json(200, detailJson(path.split('/').last));
    }
    return FakeReply.problem(404, 'NOT_FOUND');
  }

  /// MinIO: presigned `PUT`s.
  FakeReply storage(RequestOptions r) {
    storagePuts.add(r.uri.path);
    return _next(storageReplies) ?? const FakeReply(200, '', contentType: 'text/plain');
  }
}

/// Fake geolocator (same idea as the address screen test).
class FakeGeo extends GeolocatorPlatform {
  bool serviceEnabled = true;
  LocationPermission permission = LocationPermission.whileInUse;
  Position? fix;

  @override
  Future<bool> isLocationServiceEnabled() async => serviceEnabled;

  @override
  Future<LocationPermission> checkPermission() async => permission;

  @override
  Future<LocationPermission> requestPermission() async => permission;

  @override
  Future<Position> getCurrentPosition({LocationSettings? locationSettings}) async =>
      fix ?? (throw const LocationServiceDisabledException());

  @override
  Future<bool> openAppSettings() async => true;

  @override
  Future<bool> openLocationSettings() async => true;
}

Position position(double lat, double lng, {bool mocked = false}) => Position(
  latitude: lat,
  longitude: lng,
  timestamp: DateTime.utc(2026, 12, 7, 10),
  accuracy: 8,
  altitude: 0,
  altitudeAccuracy: 0,
  heading: 0,
  headingAccuracy: 0,
  speed: 0,
  speedAccuracy: 0,
  isMocked: mocked,
);

/// Map without a platform view: a move reports camera idle at once.
class FakePinMap implements PinMapController {
  ValueChanged<PinLatLng>? onIdle;
  final List<PinLatLng> moves = [];

  @override
  Future<void> moveTo(PinLatLng point) async {
    moves.add(point);
    onIdle?.call(point);
  }
}

/// Raw photo files in memory.
class MemoryPhotoFiles extends ReportPhotoFiles {
  final List<String> deleted = [];
  int reads = 0;

  @override
  Future<Uint8List> read(String path) async {
    reads++;
    return Fixtures.jpeg();
  }

  @override
  Future<void> delete(String path) async => deleted.add(path);
}

/// Everything a civic screen test needs, wired like the app.
class CivicHarness {
  new({FakeCivicApi? api, FakeGeo? geo}) : api = api ?? FakeCivicApi(), geo = geo ?? FakeGeo();

  final FakeCivicApi api;
  final FakeGeo geo;
  final map = FakePinMap();
  final files = MemoryPhotoFiles();
  final pushes = StreamController<PushEvent>.broadcast();
  final List<Duration> sleeps = [];

  /// Runs inside the n-th submit sleep (1-based); return a pending future to hold it.
  Future<void> Function(int n)? onSleep;
  final List<String> httpLogs = [];
  final List<FakeCaptureCamera> cameras = [];
  String? galleryPath = 'cache/gallery1.jpg';

  /// Output size of the fake compressor by JPEG quality (default: small).
  Map<int, int> compressedSize = const {};
  final List<int> qualities = [];
  late ProviderContainer container;
  late GoRouter router;

  ImageCompressor compressor() => ImageCompressor(
    compress:
        (
          path, {
          required minWidth,
          required minHeight,
          required quality,
          required format,
          required keepExif,
          required autoCorrectionAngle,
        }) async {
          qualities.add(quality);
          final size = compressedSize[quality];
          return size == null ? Fixtures.png : Uint8List(size);
        },
  );

  List<Override> overrides() {
    final apiDio = Dio(apiBaseOptions(baseUrl: testBaseUrl))
      ..httpClientAdapter = FakeAdapter(api.handle)
      ..interceptors.add(TraceInterceptor(log: httpLogs.add));
    final identity = FakeIdentity();
    final authDio = Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(identity.handle);
    final storageDio = Dio()..httpClientAdapter = FakeAdapter(api.storage);
    return [
      sessionStoreProvider.overrideWithValue(MemorySessionStore(refreshToken: 'rt-stored')),
      authDioProvider.overrideWithValue(authDio),
      apiClientProvider.overrideWithValue(ApiClient(apiDio)),
      presignedUploaderProvider.overrideWithValue(PresignedUploader(dio: storageDio, sleep: (_) async {})),
      locationServiceProvider.overrideWithValue(LocationService(platform: geo, targetPlatform: TargetPlatform.android)),
      captureCameraFactoryProvider.overrideWithValue((facing) {
        final cam = FakeCaptureCamera(facing);
        cameras.add(cam);
        return cam;
      }),
      imageCompressorProvider.overrideWithValue(compressor()),
      reportPhotoFilesProvider.overrideWithValue(files),
      photoSizeReaderProvider.overrideWithValue((bytes) async => (width: 4000, height: 3000)),
      galleryPickerProvider.overrideWithValue(() async => galleryPath),
      reportSubmitSleepProvider.overrideWithValue((d) async {
        sleeps.add(d);
        await onSleep?.call(sleeps.length);
      }),
      pushEventsProvider.overrideWith((ref) => pushes.stream),
      reportPinMapBuilderProvider.overrideWithValue((context, initial, onReady, onIdle) {
        map.onIdle = onIdle;
        onReady(map);
        return const SizedBox.expand(key: Key('fake.map'));
      }),
      ticketMapBuilderProvider.overrideWithValue((context, location) => const SizedBox.expand(key: Key('fake.ticketMap'))),
      ticketsClockProvider.overrideWithValue(() => DateTime.utc(2026, 12, 7, 12)),
    ];
  }

  /// Pumps the civic routes (+ stubs for home, onboarding, SOS) at [initial].
  Future<void> pump(
    WidgetTester tester, {
    String initial = Routes.report,
    Locale locale = const Locale('en'),
    Size size = const Size(1080, 2400),
    List<Override> extra = const [],
  }) async {
    tester.view
      ..physicalSize = size
      ..devicePixelRatio = 2.5;
    addTearDown(tester.view.reset);
    // Tear-downs run last-in first-out: the container (the stream's listener)
    // must be disposed before the broadcast stream's close() can complete.
    addTearDown(pushes.close);
    container = ProviderContainer(overrides: [...overrides(), ...extra]);
    addTearDown(container.dispose);
    router = GoRouter(
      initialLocation: initial,
      routes: [
        GoRoute(
          path: Routes.home,
          builder: (context, state) => const Scaffold(body: Text('HOME')),
        ),
        GoRoute(
          path: Routes.onboarding,
          builder: (context, state) => const Scaffold(body: Text('ONBOARDING')),
        ),
        GoRoute(
          path: Routes.sos,
          builder: (context, state) => const Scaffold(body: Text('SOS')),
        ),
        GoRoute(path: Routes.report, builder: (context, state) => const ReportScreen()),
        GoRoute(
          path: Routes.receiptPattern,
          builder: (context, state) => ReceiptScreen(receiptId: state.pathParameters['receiptId']!),
        ),
        GoRoute(
          path: Routes.tickets,
          builder: (context, state) => const MyTicketsScreen(),
          routes: [
            GoRoute(
              path: ':ticketId',
              builder: (context, state) => TicketDetailScreen(ticketId: state.pathParameters['ticketId']!),
            ),
          ],
        ),
      ],
    );
    addTearDown(router.dispose);
    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp.router(
          routerConfig: router,
          theme: CpTheme.light(arabic: locale.languageCode == 'ar'),
          locale: locale,
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: const [AppLocalizations.delegate, ...GlobalMaterialLocalizations.delegates],
        ),
      ),
    );
    await settle(tester);
  }

  /// The top-most route (pushed routes included).
  String get location => router.state.uri.toString();
}

/// Lets requests finish and timers below [step] run.
Future<void> settleFor(WidgetTester tester, Duration total, {Duration step = const Duration(milliseconds: 200)}) async {
  var left = total;
  while (left > Duration.zero) {
    await tester.pump(step);
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 5)));
    left -= step;
  }
  await settle(tester);
}

/// The default category list as domain objects.
const roads = CivicCategory(id: 1, code: 'ROADS_PAVEMENT', name: 'Roads & Pavement');
