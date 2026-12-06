import 'package:citypulse_mobile/app/app.dart';
import 'package:citypulse_mobile/app/router/app_router.dart';
import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_store.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/login_screen.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/reset_screens.dart';
import 'package:citypulse_mobile/features/onboarding/account/presentation/screens/signup_screens.dart';
import 'package:citypulse_mobile/features/onboarding/hub/presentation/onboarding_hub_screen.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_onboarding_api.dart';
import '../../../helpers/fake_session.dart';
import '../onboarding_test_app.dart';

/// The real app + router, signed out, with the fake onboarding API.
void main() {
  late FakeOnboardingApi api;
  late ProviderContainer container;
  late MemorySessionStore store;

  Future<void> pumpApp(WidgetTester tester) async {
    tester.view
      ..physicalSize = const Size(1080, 2400)
      ..devicePixelRatio = 2.5;
    addTearDown(tester.view.reset);
    api = FakeOnboardingApi();
    store = MemorySessionStore();
    final identity = FakeIdentity();
    final authDio = Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(identity.handle);
    final apiDio = Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(api.handle);
    container = ProviderContainer(
      overrides: [
        sessionStoreProvider.overrideWithValue(store),
        authDioProvider.overrideWithValue(authDio),
        apiClientProvider.overrideWithValue(ApiClient(apiDio)),
      ],
    );
    addTearDown(container.dispose);
    await tester.pumpWidget(UncontrolledProviderScope(container: container, child: const CityPulseApp()));
    await settle(tester);
    await tester.pumpAndSettle();
  }

  Future<void> tapKey(WidgetTester tester, String key) async {
    await tester.tap(find.byKey(Key(key)));
    await settle(tester);
    await tester.pumpAndSettle();
  }

  Future<void> toOtp(WidgetTester tester, {String phone = '01012345678'}) async {
    await tapKey(tester, 'login.signup');
    expect(find.byType(SignupPhoneScreen), findsOneWidget);
    await tester.enterText(find.byKey(const Key('flow.phone')), phone);
    await tapKey(tester, 'flow.sendCode');
  }

  Future<void> typeCode(WidgetTester tester, String code) async {
    await tester.enterText(find.byKey(const Key('otp.input')), code);
    await settle(tester);
    await tester.pumpAndSettle();
  }

  testWidgets('sign-up: phone (Arabic digits) → OTP → details → lands on the hub', (tester) async {
    await pumpApp(tester);
    expect(find.byType(LoginScreen), findsOneWidget);

    await toOtp(tester, phone: '٠١٠١٢٣٤٥٦٧٨');
    expect(find.byType(SignupOtpScreen), findsOneWidget);
    expect(api.bodies.first, {'phone_number': '+201012345678', 'purpose': 'SIGNUP'});
    expect(find.text('Code valid for 5 minutes'), findsOneWidget);

    await typeCode(tester, '123456');
    expect(find.byType(SignupDetailsScreen), findsOneWidget);

    await tester.enterText(find.byKey(const Key('signup.name')), 'Nour Citizen');
    await tester.enterText(find.byKey(const Key('flow.password')), 'Live-pass-2026');
    await tapKey(tester, 'signup.submit');

    expect(find.byType(OnboardingHubScreen), findsOneWidget);
    expect(store.refreshToken, 'rt-signup');
    // Signed in: the sign-up routes are no longer reachable.
    container.read(appRouterProvider).go(Routes.signup);
    await tester.pumpAndSettle();
    expect(find.byType(OnboardingHubScreen), findsOneWidget);
  });

  testWidgets('PHONE_ALREADY_REGISTERED: message + "Sign in instead" back to /login', (tester) async {
    await pumpApp(tester);
    api.otpReply = FakeReply.problem(409, 'PHONE_ALREADY_REGISTERED');
    await toOtp(tester);
    expect(find.text('This number already has an account. Sign in instead.'), findsOneWidget);
    await tapKey(tester, 'signup.signIn');
    expect(find.byType(LoginScreen), findsOneWidget);
  });

  testWidgets('OTP_INVALID from /signup → back on the OTP screen, boxes empty, message shown', (tester) async {
    await pumpApp(tester);
    await toOtp(tester);
    await typeCode(tester, '999999');
    api.signupReply = FakeReply.problem(422, 'OTP_INVALID');
    await tester.enterText(find.byKey(const Key('signup.name')), 'Nour Citizen');
    await tester.enterText(find.byKey(const Key('flow.password')), 'Live-pass-2026');
    await tapKey(tester, 'signup.submit');

    expect(find.byType(SignupOtpScreen), findsOneWidget);
    expect(find.text('That code is not right. Check the SMS and try again.'), findsOneWidget);
    expect(tester.widget<TextField>(find.byKey(const Key('otp.input'))).controller!.text, isEmpty);

    // Name and password are kept on the way back.
    api.signupReply = null;
    await typeCode(tester, '123456');
    expect(tester.widget<TextField>(find.byKey(const Key('signup.name'))).controller!.text, 'Nour Citizen');
  });

  testWidgets('/signup/otp without a sent code → /signup', (tester) async {
    await pumpApp(tester);
    container.read(appRouterProvider).go(Routes.signupOtp);
    await tester.pumpAndSettle();
    expect(find.byType(SignupPhoneScreen), findsOneWidget);
  });

  testWidgets('forgot password: RESET → code → new password → /login with the toast', (tester) async {
    await pumpApp(tester);
    await tapKey(tester, 'login.forgot');
    expect(find.byType(ResetPhoneScreen), findsOneWidget);
    await tester.enterText(find.byKey(const Key('flow.phone')), '01012345678');
    await tapKey(tester, 'flow.sendCode');
    expect(api.bodies.last['purpose'], 'RESET');
    await typeCode(tester, '654321');
    expect(find.byType(ResetPasswordScreen), findsOneWidget);
    await tester.enterText(find.byKey(const Key('flow.password')), 'Reset-pass-2026');
    await tester.tap(find.byKey(const Key('reset.submit')));
    await settle(tester);
    await tester.pump();

    expect(find.byType(LoginScreen), findsOneWidget);
    expect(find.text('Password changed. Sign in with your new password.'), findsOneWidget);
    expect(api.bodies.last, {'otp_id': 'otp-1', 'code': '654321', 'new_password': 'Reset-pass-2026'});
    expect(container.read(sessionControllerProvider).loggedIn, isFalse);
  });

  testWidgets('every sign-up / reset path resolves to its own page (no router error screen)', (tester) async {
    await pumpApp(tester);
    final router = container.read(appRouterProvider);
    for (final path in [Routes.signup, Routes.signupOtp, Routes.signupDetails, Routes.resetPhone, Routes.resetOtp, Routes.resetPassword]) {
      final matches = router.configuration.findMatch(Uri.parse(path));
      expect(matches.isError, isFalse, reason: path);
      expect(matches.uri.path, path);
    }
    for (final path in [Routes.onboarding, Routes.onboardingAddress, Routes.onboardingKyc]) {
      expect(router.configuration.findMatch(Uri.parse(path)).isError, isFalse, reason: path);
    }
  });

  testWidgets('reset phone screen links back to /login (system back cannot)', (tester) async {
    await pumpApp(tester);
    await tapKey(tester, 'login.forgot');
    expect(find.byType(ResetPhoneScreen), findsOneWidget);
    await tapKey(tester, 'reset.backToSignIn');
    expect(find.byType(LoginScreen), findsOneWidget);
  });
}
