import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/auth/session_store.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../helpers/fake_http.dart';
import '../../helpers/fake_onboarding_api.dart';
import '../../helpers/fake_session.dart';

/// A small app for onboarding screens: [routes] under a GoRouter starting
/// at [initial], a stored citizen session (restored from the fake
/// identity server with [kyc]) and the fake onboarding API behind the app's
/// [ApiClient] (no auth interceptor needed here).
Future<ProviderContainer> pumpOnboarding(
  WidgetTester tester, {
  required FakeOnboardingApi api,
  required List<RouteBase> routes,
  required String initial,
  KycStatus kyc = KycStatus.unverified,
  Locale locale = const Locale('en'),
  List<Override> overrides = const [],
}) async {
  // A phone-sized surface so whole forms are built.
  tester.view
    ..physicalSize = const Size(1080, 2400)
    ..devicePixelRatio = 2.5;
  addTearDown(tester.view.reset);
  final identity = FakeIdentity(kyc: kyc);
  final authDio = Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(identity.handle);
  final apiDio = Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(api.handle);
  final container = ProviderContainer(
    overrides: [
      sessionStoreProvider.overrideWithValue(MemorySessionStore(refreshToken: 'rt-stored')),
      authDioProvider.overrideWithValue(authDio),
      apiClientProvider.overrideWithValue(ApiClient(apiDio)),
      ...overrides,
    ],
  );
  addTearDown(container.dispose);
  final router = GoRouter(initialLocation: initial, routes: routes);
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
  return container;
}

/// Lets Dio futures (fake adapter) complete: requests started in the fake-async
/// zone need fake time, the ones started in `restore()` need real time.
Future<void> settle(WidgetTester tester) async {
  for (var i = 0; i < 10; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
    await tester.pump(const Duration(milliseconds: 50));
  }
}

/// Placeholder for a route the test does not exercise.
GoRoute stubRoute(String path, String label) => GoRoute(
  path: path,
  builder: (context, state) => Scaffold(body: Text(label)),
);

/// Routes for the onboarding paths, nested like the app router.
const hubLabel = 'HUB';
String child(String full) => full.substring(full.lastIndexOf('/') + 1);
