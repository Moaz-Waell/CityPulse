import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/location/foreground_tracking.dart';
import 'package:citypulse_mobile/core/realtime/backoff.dart';
import 'package:citypulse_mobile/core/realtime/ws_client.dart';
import 'package:citypulse_mobile/features/sos/data/call_peer_adapter.dart';
import 'package:citypulse_mobile/features/sos/data/sos_api.dart';
import 'package:citypulse_mobile/features/sos/data/sos_location.dart';
import 'package:citypulse_mobile/features/sos/data/tracking_channel.dart';
import 'package:citypulse_mobile/features/sos/data/voice_note_uploader.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_send_flow.dart';
import 'package:citypulse_mobile/features/sos/domain/tracking_session.dart';
import 'package:citypulse_mobile/features/sos/presentation/controllers/sos_alert_controller.dart';
import 'package:citypulse_mobile/features/sos/presentation/controllers/sos_send_controller.dart';
import 'package:citypulse_mobile/features/sos/presentation/screens/sos_screen.dart';
import 'package:citypulse_mobile/features/sos/presentation/screens/sos_status_screen.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'sos_fakes.dart';

/// Records the foreground-service calls. [notificationAnswer] never completes
/// unless the test completes it (proves the send does not wait on it).
class FakeForegroundPlatform implements ForegroundServicePlatform {
  bool running = false;
  bool location = true;
  final List<String> calls = [];
  final notificationAnswer = Completer<bool>();

  /// Text of the last start/update.
  String? lastText;

  @override
  Future<bool> isRunning() async => running;

  @override
  Future<bool> start({required String title, required String text}) async {
    calls.add('start');
    lastText = text;
    running = true;
    return true;
  }

  @override
  Future<bool> update({required String title, required String text}) async {
    calls.add('update');
    lastText = text;
    return true;
  }

  @override
  Future<bool> stop() async {
    calls.add('stop');
    running = false;
    return true;
  }

  @override
  Future<bool> requestNotificationPermission() {
    calls.add('notification');
    return notificationAnswer.future;
  }

  @override
  Future<bool> locationGranted() async => location;
}

/// Wires every SOS provider to a fake and pumps a router with `/home`,
/// `/sos` and `/sos/alert/:id`.
class SosHarness {
  final repo = FakeSosRepository();
  final fixes = FakeFixSource(last: fix(at: DateTime.now().toUtc()));
  final service = FakeForegroundPlatform();
  final gps = StreamController<TrackFix>.broadcast();
  final connections = <FakeConnection>[];
  final ringer = FakeRinger();
  final peers = <FakePeer>[];
  final recorder = FakeRecorder();
  final uploader = FakeVoiceUploader();
  final dialed = <String>[];
  bool locationPermission = true;
  bool mic = true;
  var _keys = 0;

  late ProviderContainer container;
  late GoRouter router;

  FakeConnection get socket => connections.last;

  /// Frames the app sent on the current socket.
  List<Map<String, dynamic>> get sent => socket.sent;

  List<Override> overrides() => [
    sosRepositoryProvider.overrideWithValue(repo),
    sosFixSourceProvider.overrideWithValue(fixes),
    sosSendFlowProvider.overrideWith(
      (ref) => SosSendFlow(repository: repo, fixes: fixes, newKey: () => 'key-${++_keys}', backoff: Backoff()),
    ),
    sosLocationPermissionProvider.overrideWithValue(() async => locationPermission),
    foregroundTrackingProvider.overrideWithValue(ForegroundTracking(service)),
    sosNotificationL10nProvider.overrideWithValue(lookupAppLocalizations(const Locale('en'))),
    dialerProvider.overrideWithValue((n) async {
      dialed.add(n);
      return true;
    }),
    trackFixStreamProvider.overrideWithValue(() => gps.stream),
    trackClientFactoryProvider.overrideWithValue(
      (path) => WsClient(
        url: Uri.parse('ws://gateway.test$path'),
        tokens: FakeTokens(),
        connector: (uri) {
          final c = FakeConnection(uri);
          connections.add(c);
          return c;
        },
        delay: (_) async {},
      ),
    ),
    callPeerFactoryProvider.overrideWithValue(() {
      final p = FakePeer();
      peers.add(p);
      return p;
    }),
    callRingerProvider.overrideWithValue(ringer),
    micPermissionProvider.overrideWithValue(() async => mic),
    voiceRecorderProvider.overrideWithValue(recorder),
    voiceUploaderProvider.overrideWithValue(uploader),
  ];

  Future<void> pump(WidgetTester tester, {String initial = Routes.sos, Locale locale = const Locale('en')}) async {
    tester.view
      ..physicalSize = const Size(1080, 2400)
      ..devicePixelRatio = 2.5;
    addTearDown(tester.view.reset);
    container = ProviderContainer(overrides: overrides());
    router = GoRouter(
      initialLocation: initial,
      routes: [
        GoRoute(
          path: Routes.home,
          builder: (context, state) => const Scaffold(body: Text('HOME')),
        ),
        GoRoute(path: Routes.sos, builder: (context, state) => const SosScreen()),
        GoRoute(
          path: Routes.sosAlertPattern,
          builder: (context, state) => SosStatusScreen(alertId: state.pathParameters['alertId']!),
        ),
      ],
    );
    // Same wiring as app.dart.
    container.listen(sosIncomingCallsProvider, (_, next) => openAlertOnIncomingCall(router, next));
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
    await tester.pump();
    await tester.pump();
  }

  String get location => router.state.uri.toString();

  /// Ends the test cleanly: unmounts and disposes every kept-alive controller
  /// (periodic timers), then lets the pending microtasks run.
  Future<void> finish(WidgetTester tester) async {
    await tester.pumpWidget(const SizedBox.shrink());
    container.dispose();
    await tester.pump(const Duration(seconds: 1));
    router.dispose();
    await gps.close();
  }

  /// The server accepts the socket: `ready {status, last_seq}`.
  Future<void> serverReady(WidgetTester tester, {String status = 'RECEIVED', int lastSeq = 0}) async {
    socket.serverSends({'type': 'ready', 'status': status, 'last_seq': lastSeq});
    await tester.pump();
  }

  Future<void> serverSends(WidgetTester tester, Map<String, dynamic> frame) async {
    socket.serverSends(frame);
    await tester.pump();
    await tester.pump();
  }

  /// The server closes the socket with [code]. `WsClient` awaits a
  /// subscription `cancel()`, whose future completes on the real (root zone)
  /// microtask queue, so real async runs once before pumping.
  Future<void> serverCloses(WidgetTester tester, int code) async {
    await socket.serverCloses(code);
    for (var i = 0; i < 3; i++) {
      await tester.runAsync(() => Future<void>.delayed(Duration.zero));
      await tester.pump();
    }
  }

  void emitFix([double lat = 30.0444]) => gps.add(TrackFix(fix(lat: lat, at: DateTime.now().toUtc())));
}

/// Holds the panic button for its full 1 s.
Future<void> holdPanic(WidgetTester tester) async {
  final gesture = await tester.startGesture(tester.getCenter(find.byKey(const ValueKey('cp-panic-circle'))));
  await tester.pump(); // first frame starts the hold animation
  await tester.pump(const Duration(milliseconds: 1010));
  await gesture.up();
  await tester.pump();
}
