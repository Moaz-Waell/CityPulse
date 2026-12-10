import 'package:citypulse_mobile/app/app.dart';
import 'package:citypulse_mobile/app/router/app_router.dart';
import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/auth/session_store.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/login_screen.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/splash_screen.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/staff_use_web_screen.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/citizen_home_screen.dart';
import 'package:citypulse_mobile/features/crew_work_orders/data/work_orders_api.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/crew_home_screen.dart';
import 'package:citypulse_mobile/features/onboarding/hub/presentation/onboarding_hub_screen.dart';
import 'package:citypulse_mobile/features/sos/presentation/screens/sos_screen.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../features/crew_work_orders/crew_fakes.dart';
import '../../helpers/fake_http.dart';
import '../../helpers/fake_session.dart';

/// The real router + real SessionController over a memory store and a fake
/// identity server (no stub session any more).
void main() {
  late ProviderContainer container;
  late FakeIdentity identity;
  late MemorySessionStore store;

  setUp(() {
    identity = FakeIdentity();
    store = MemorySessionStore();
  });

  Future<void> pumpRouterApp(WidgetTester tester) async {
    final dio = Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(identity.handle);
    container = ProviderContainer(
      overrides: [
        sessionStoreProvider.overrideWithValue(store),
        authDioProvider.overrideWithValue(dio),
        // /crew loads work orders (P5-03): fakes, no real I/O.
        workOrdersRepositoryProvider.overrideWithValue(FakeWorkOrdersRepository()),
        crewPositionsProvider.overrideWithValue(FakePositions()),
      ],
    );
    addTearDown(container.dispose);
    await tester.pumpWidget(UncontrolledProviderScope(container: container, child: const CityPulseApp()));
    await tester.pumpAndSettle();
  }

  Future<void> signIn(WidgetTester tester, UserRole role, {KycStatus kyc = KycStatus.verified}) async {
    identity
      ..role = role
      ..kyc = kyc;
    // Real Dio futures: run outside the fake-async zone.
    await tester.runAsync(() => container.read(sessionControllerProvider.notifier).login(testPhone, testPassword));
    await tester.pumpAndSettle();
  }

  testWidgets('signed out lands on the login screen', (tester) async {
    await pumpRouterApp(tester);
    expect(find.byType(LoginScreen), findsOneWidget);
  });

  testWidgets('while restore() runs the splash shows (no flash of /login)', (tester) async {
    store.refreshToken = 'rt-stored';
    identity.refreshDelay = const Duration(milliseconds: 300);
    final dio = Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(identity.handle);
    container = ProviderContainer(overrides: [sessionStoreProvider.overrideWithValue(store), authDioProvider.overrideWithValue(dio)]);
    addTearDown(container.dispose);
    await tester.pumpWidget(UncontrolledProviderScope(container: container, child: const CityPulseApp()));
    await tester.pump();

    expect(find.byType(SplashScreen), findsOneWidget);
    expect(find.byType(LoginScreen), findsNothing);

    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 400)));
    await tester.pumpAndSettle();
    expect(find.byType(CitizenHomeScreen), findsOneWidget);
  });

  testWidgets('unverified citizen → onboarding, and SOS bar opens /sos (D6-3)', (tester) async {
    await pumpRouterApp(tester);
    await signIn(tester, UserRole.citizen, kyc: KycStatus.unverified);
    expect(find.byType(OnboardingHubScreen), findsOneWidget);

    await tester.tap(find.text('Emergency SOS'));
    await tester.pumpAndSettle();
    expect(find.byType(SosScreen), findsOneWidget);
  });

  testWidgets('verified citizen → home with SOS bar', (tester) async {
    await pumpRouterApp(tester);
    await signIn(tester, UserRole.citizen);
    expect(find.byType(CitizenHomeScreen), findsOneWidget);
    expect(find.text('Emergency SOS'), findsOneWidget);
  });

  testWidgets('worker → crew; manager → staff screen; sign-out → login', (tester) async {
    await pumpRouterApp(tester);
    await signIn(tester, UserRole.worker);
    expect(find.byType(CrewHomeScreen), findsOneWidget);

    await tester.runAsync(() => container.read(sessionControllerProvider.notifier).logout());
    await tester.pumpAndSettle();
    expect(find.byType(LoginScreen), findsOneWidget);

    await signIn(tester, UserRole.manager);
    expect(find.byType(StaffUseWebScreen), findsOneWidget);

    await tester.tap(find.text('Sign out'));
    await tester.pumpAndSettle();
    expect(find.byType(LoginScreen), findsOneWidget);
    expect(store.refreshToken, isNull);
  });

  testWidgets('deep link to /sos for an unverified citizen is not redirected', (tester) async {
    await pumpRouterApp(tester);
    await signIn(tester, UserRole.citizen, kyc: KycStatus.unverified);
    container.read(appRouterProvider).go(Routes.sos);
    await tester.pumpAndSettle();
    expect(find.byType(SosScreen), findsOneWidget);
  });

  testWidgets('restored offline → role home from the cached user, not /login (amendment 1)', (tester) async {
    store
      ..refreshToken = 'rt-stored'
      ..user = const SessionUser(id: 'u-4', fullName: 'Karim Crew', role: UserRole.worker, kycStatus: KycStatus.verified);
    identity.refreshReply = const FakeReply.offline();
    await pumpRouterApp(tester);
    expect(find.byType(CrewHomeScreen), findsOneWidget);
  });

  testWidgets('restore with a revoked refresh token → /login', (tester) async {
    store
      ..refreshToken = 'rt-old'
      ..user = const SessionUser(id: 'u-4', fullName: 'Karim Crew', role: UserRole.worker, kycStatus: KycStatus.verified);
    identity.refreshReply = FakeReply.problem(401, 'TOKEN_REVOKED');
    await pumpRouterApp(tester);
    expect(find.byType(LoginScreen), findsOneWidget);
    expect(store.refreshToken, isNull);
  });
}
