import 'package:citypulse_mobile/app/app.dart';
import 'package:citypulse_mobile/app/router/app_router.dart';
import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/login_screen.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/staff_use_web_screen.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/citizen_home_screen.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/crew_home_screen.dart';
import 'package:citypulse_mobile/features/onboarding/presentation/screens/onboarding_screen.dart';
import 'package:citypulse_mobile/features/sos/presentation/screens/sos_screen.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  late ProviderContainer container;

  Future<void> pumpRouterApp(WidgetTester tester) async {
    container = ProviderContainer();
    addTearDown(container.dispose);
    await tester.pumpWidget(UncontrolledProviderScope(container: container, child: const CityPulseApp()));
    await tester.pumpAndSettle();
  }

  Future<void> signIn(WidgetTester tester, SessionState s) async {
    container.read(sessionControllerProvider.notifier).setStub(s);
    await tester.pumpAndSettle();
  }

  testWidgets('signed out lands on the login screen', (tester) async {
    await pumpRouterApp(tester);
    expect(find.byType(LoginScreen), findsOneWidget);
  });

  testWidgets('unverified citizen → onboarding, and SOS bar opens /sos (D6-3)', (tester) async {
    await pumpRouterApp(tester);
    await signIn(tester, const SessionState.signedIn(role: UserRole.citizen));
    expect(find.byType(OnboardingScreen), findsOneWidget);

    await tester.tap(find.text('Emergency SOS'));
    await tester.pumpAndSettle();
    expect(find.byType(SosScreen), findsOneWidget);
  });

  testWidgets('verified citizen → home with SOS bar', (tester) async {
    await pumpRouterApp(tester);
    await signIn(tester, const SessionState.signedIn(role: UserRole.citizen, kycStatus: KycStatus.verified));
    expect(find.byType(CitizenHomeScreen), findsOneWidget);
    expect(find.text('Emergency SOS'), findsOneWidget);
  });

  testWidgets('worker → crew; dispatcher → staff screen; sign-out → login', (tester) async {
    await pumpRouterApp(tester);
    await signIn(tester, const SessionState.signedIn(role: UserRole.worker, kycStatus: KycStatus.verified));
    expect(find.byType(CrewHomeScreen), findsOneWidget);

    await signIn(tester, const SessionState.signedIn(role: UserRole.dispatcher, kycStatus: KycStatus.verified));
    expect(find.byType(StaffUseWebScreen), findsOneWidget);

    container.read(sessionControllerProvider.notifier).signOut();
    await tester.pumpAndSettle();
    expect(find.byType(LoginScreen), findsOneWidget);
  });

  testWidgets('deep link to /sos for an unverified citizen is not redirected', (tester) async {
    await pumpRouterApp(tester);
    await signIn(tester, const SessionState.signedIn(role: UserRole.citizen));
    container.read(appRouterProvider).go(Routes.sos);
    await tester.pumpAndSettle();
    expect(find.byType(SosScreen), findsOneWidget);
  });
}
