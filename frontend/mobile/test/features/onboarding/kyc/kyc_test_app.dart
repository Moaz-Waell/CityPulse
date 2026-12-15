import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/media/image_compressor.dart';
import 'package:citypulse_mobile/core/notifications/push_bootstrap.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/face_analyzer.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/kyc_api_repository.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/kyc_temp_store.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_capture_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_status_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_submit_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/screens/kyc_intro_screen.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/fake_session.dart';
import 'kyc_fakes.dart';

/// The KYC screens inside a router shaped like P2-04's (`/onboarding` →
/// `kyc` → [kycChildRoutes]) with every device/server dependency faked.
class KycTestApp {
  new({KycStatus sessionKyc = KycStatus.unverified, this.decoder}) : identity = FakeIdentity(kyc: sessionKyc);

  final FakeIdentity identity;
  final repo = FakeKycRepository();
  final uploader = FakeKycUploader();
  final store = MemoryKycTempStore();
  final faces = FakeFaceAnalyzer();
  final List<FakeCaptureCamera> cameras = [];

  /// When set, the analyzer provider keeps its real auto-dispose life and
  /// every analyzer it builds lands in [analyzersBuilt].
  bool countAnalyzers = false;
  final List<FakeFaceAnalyzer> analyzersBuilt = [];

  /// Open/close steps of every camera, in order ("init back", "disposed back" …).
  final List<String> cameraEvents = [];
  final StillDecoder? decoder;

  /// Back-off sleeps the submit flow asked for.
  final List<Duration> sleeps = [];

  /// Poll timing for the status screen (default: polls never fire on their own).
  KycPollTiming pollTiming = const KycPollTiming(delay: _never);

  /// Every camera created from now on fails to open with this.
  Object? cameraInitError;

  /// Added after [overrides] (e.g. a scripted push stream).
  List<Override> extraOverrides = const [];
  late final SessionHarness harness;
  late final GoRouter router;

  FakeCaptureCamera get camera => cameras.last;

  /// Polls never fire on their own (tests poke or pump explicitly).
  static Future<void> _never(Duration _) => Completer<void>().future;

  List<Override> get overrides => [
    pushAvailableProvider.overrideWithValue(false),
    kycRepositoryProvider.overrideWithValue(repo),
    kycFileUploaderProvider.overrideWithValue(uploader),
    kycTempStoreProvider.overrideWithValue(store),
    if (countAnalyzers)
      faceAnalyzerProvider.overrideWith((ref) {
        final analyzer = FakeFaceAnalyzer();
        ref.onDispose(analyzer.close);
        analyzersBuilt.add(analyzer);
        return analyzer;
      })
    else
      faceAnalyzerProvider.overrideWithValue(faces),
    kycStillDecoderProvider.overrideWithValue(decoder ?? fakeStillDecoder()),
    imageCompressorProvider.overrideWithValue(fakeCompressor()),
    captureCameraFactoryProvider.overrideWithValue((facing) {
      final cam = FakeCaptureCamera(facing, events: cameraEvents)..initError = cameraInitError;
      cameras.add(cam);
      return cam;
    }),
    kycPollTimingProvider.overrideWithValue(pollTiming),
    kycFlowTimingProvider.overrideWithValue(KycFlowTiming(now: () => DateTime.now().toUtc(), sleep: (d) async => sleeps.add(d))),
  ];

  /// Signs in (runAsync: the session uses real futures) and pumps the app at [location].
  Future<void> pump(WidgetTester tester, String location, {Locale locale = const Locale('en')}) async {
    harness = SessionHarness(identity: identity.handle, overrides: [...overrides, ...extraOverrides]);
    await tester.runAsync(() async {
      await harness.restore();
      await harness.session.login(testPhone, testPassword);
    });
    router = GoRouter(
      initialLocation: location,
      routes: [
        GoRoute(
          path: Routes.onboarding,
          builder: (context, state) => const Text('hub'),
          routes: [GoRoute(path: 'kyc', builder: (context, state) => const KycIntroScreen(), routes: kycChildRoutes)],
        ),
        GoRoute(path: Routes.home, builder: (context, state) => const Text('home')),
        GoRoute(path: Routes.sos, builder: (context, state) => const Text('sos')),
      ],
    );
    addTearDown(router.dispose);
    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: harness.container,
        child: MaterialApp.router(
          theme: CpTheme.light(arabic: locale.languageCode == 'ar'),
          locale: locale,
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: const [AppLocalizations.delegate, ...GlobalMaterialLocalizations.delegates],
          routerConfig: router,
        ),
      ),
    );
    await tester.pump();
  }

  String get location => router.routerDelegate.currentConfiguration.uri.toString();

  /// Lets real async work (the session's refresh) finish, then pumps.
  Future<void> settle(WidgetTester tester) async {
    for (var i = 0; i < 10; i++) {
      await tester.runAsync(pumpEventQueue);
      await tester.pump(const Duration(milliseconds: 10));
    }
  }
}
