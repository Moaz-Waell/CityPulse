import 'package:citypulse_mobile/core/auth/session_store.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/login_screen.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_session.dart';

Future<FakeIdentity> _pumpLogin(WidgetTester tester, {Locale locale = const Locale('en')}) async {
  final identity = FakeIdentity();
  final dio = Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(identity.handle);
  await tester.pumpWidget(
    ProviderScope(
      overrides: [sessionStoreProvider.overrideWithValue(MemorySessionStore()), authDioProvider.overrideWithValue(dio)],
      child: MaterialApp(
        theme: CpTheme.light(arabic: locale.languageCode == 'ar'),
        locale: locale,
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: const [AppLocalizations.delegate, ...GlobalMaterialLocalizations.delegates],
        home: const LoginScreen(),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return identity;
}

Future<void> _signIn(WidgetTester tester, {String phone = '01000000009', String password = 'wrong-password'}) async {
  await tester.enterText(find.byKey(const Key('login.phone')), phone);
  await tester.enterText(find.byKey(const Key('login.password')), password);
  await tester.tap(find.byKey(const Key('login.submit')));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('INVALID_CREDENTIALS shows the plain-language message', (tester) async {
    final identity = await _pumpLogin(tester);
    identity.loginReply = FakeReply.problem(401, ProblemCodes.invalidCredentials);

    await _signIn(tester);

    expect(find.text('Phone number or password is wrong.'), findsOneWidget);
  });

  testWidgets('ACCOUNT_DISABLED and offline show their messages', (tester) async {
    final identity = await _pumpLogin(tester);
    identity.loginReply = FakeReply.problem(403, ProblemCodes.accountDisabled);
    await _signIn(tester);
    expect(find.text('This account is disabled. Contact the municipality.'), findsOneWidget);

    identity.loginReply = const FakeReply.offline();
    await _signIn(tester);
    expect(find.text("You're offline. Check your connection and try again."), findsOneWidget);
  });

  testWidgets('Arabic: INVALID_CREDENTIALS message in Arabic, layout RTL', (tester) async {
    final identity = await _pumpLogin(tester, locale: const Locale('ar'));
    identity.loginReply = FakeReply.problem(401, ProblemCodes.invalidCredentials);
    await _signIn(tester);
    expect(find.text('رقم الهاتف أو كلمة المرور غير صحيحة.'), findsOneWidget);
    expect(Directionality.of(tester.element(find.byType(LoginScreen))), TextDirection.rtl);
  });

  testWidgets('invalid phone shows the field error and sends nothing', (tester) async {
    final identity = await _pumpLogin(tester);
    await _signIn(tester, phone: '0131');
    expect(find.text('Enter an Egyptian mobile number, for example 010 1234 5678.'), findsOneWidget);
    expect(identity.issued, isEmpty);
  });

  testWidgets('password is obscured and can be shown', (tester) async {
    await _pumpLogin(tester);
    TextField field() => tester.widget<TextField>(find.byKey(const Key('login.password')));
    expect(field().obscureText, isTrue);
    await tester.tap(find.byTooltip('Show password'));
    await tester.pump();
    expect(field().obscureText, isFalse);
  });

  testWidgets('P2-04: "Create account" and "Forgot password?" are shown', (tester) async {
    await _pumpLogin(tester);
    expect(kSignUpEnabled, isTrue);
    expect(find.text('New to CityPulse? Create an account'), findsOneWidget);
    expect(find.text('Forgot password?'), findsOneWidget);
  });

  testWidgets('P2-04: Arabic-Indic digits typed in the phone field are sent as ASCII', (tester) async {
    final identity = await _pumpLogin(tester);
    identity.loginReply = FakeReply.problem(401, ProblemCodes.invalidCredentials);
    // ٠١٠٠٠٠٠٠٠٠٩ (Arabic-Indic digits)
    await _signIn(tester, phone: '٠١٠٠٠٠٠٠٠٠٩');
    final field = tester.widget<TextField>(find.byKey(const Key('login.phone')));
    expect(field.controller!.text, '01000000009');
    expect(find.text('Phone number or password is wrong.'), findsOneWidget);
  });
}
