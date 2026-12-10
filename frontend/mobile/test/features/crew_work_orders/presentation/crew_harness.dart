import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/media/image_compressor.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/categories_controller.dart';
import 'package:citypulse_mobile/features/crew_work_orders/data/work_orders_api.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/crew_providers.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/completion_camera_screen.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/crew_home_screen.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/work_order_detail_screen.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../crew_fakes.dart';

Finder key(String k) => find.byKey(Key(k));

/// The crew routes exactly as `app_router.dart` nests them, on fakes.
class CrewHarness {
  final repo = FakeWorkOrdersRepository();
  final uploader = FakeUploader();
  final positions = FakePositions();
  final List<Uri> launched = [];
  bool launchResult = true;
  final List<FakeCamera> cameras = [];
  DateTime now = DateTime.utc(2026, 12, 9, 10);
  late GoRouter router;

  String get location => router.routerDelegate.currentConfiguration.uri.toString();

  Future<void> pump(WidgetTester tester, {String initial = Routes.crew, Locale locale = const Locale('en')}) async {
    router = GoRouter(
      initialLocation: initial,
      routes: [
        GoRoute(
          path: Routes.crew,
          builder: (context, state) => const CrewHomeScreen(),
          routes: [
            GoRoute(
              path: 'work-orders/:workOrderId',
              builder: (context, state) => WorkOrderDetailScreen(workOrderId: state.pathParameters['workOrderId']!),
              routes: [
                GoRoute(
                  path: 'complete',
                  builder: (context, state) => CompletionCameraScreen(workOrderId: state.pathParameters['workOrderId']!),
                ),
              ],
            ),
          ],
        ),
      ],
    );
    addTearDown(router.dispose);
    final arabic = locale.languageCode == 'ar';
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          workOrdersRepositoryProvider.overrideWithValue(repo),
          completionUploaderProvider.overrideWithValue(uploader),
          crewPositionsProvider.overrideWithValue(positions),
          crewClockProvider.overrideWithValue(() => now),
          crewSleepProvider.overrideWithValue((_) async {}),
          crewFixWaitProvider.overrideWithValue(const Duration(seconds: 5)),
          crewRefreshIntervalProvider.overrideWithValue(const Duration(seconds: 30)),
          completionPhotoFilesProvider.overrideWithValue(
            CompletionPhotoFiles(size: (path) async => (width: 4000, height: 3000), delete: (_) async {}),
          ),
          imageCompressorProvider.overrideWithValue(
            ImageCompressor(
              compress: (
                path, {
                required minWidth,
                required minHeight,
                required quality,
                required format,
                required keepExif,
                required autoCorrectionAngle,
              }) async => tinyJpeg,
            ),
          ),
          captureCameraFactoryProvider.overrideWithValue((facing) {
            final cam = FakeCamera(facing);
            cameras.add(cam);
            return cam;
          }),
          civicCategoriesProvider.overrideWith((ref) async => const [CivicCategory(id: 1, code: 'ROADS_PAVEMENT', name: 'Roads')]),
          crewMapBuilderProvider.overrideWithValue((context, site) => const SizedBox.expand(key: Key('fake.crewMap'))),
          crewGeoLauncherProvider.overrideWithValue((uri) async {
            launched.add(uri);
            return launchResult;
          }),
        ],
        child: MaterialApp.router(
          debugShowCheckedModeBanner: false,
          routerConfig: router,
          theme: CpTheme.light(arabic: arabic),
          locale: locale,
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: const [AppLocalizations.delegate, ...GlobalMaterialLocalizations.delegates],
        ),
      ),
    );
    await settle(tester);
  }
}

/// Lets fake futures and microtasks finish (no real I/O in these tests).
Future<void> settle(WidgetTester tester, [int frames = 10]) async {
  for (var i = 0; i < frames; i++) {
    await tester.pump(const Duration(milliseconds: 50));
  }
}
