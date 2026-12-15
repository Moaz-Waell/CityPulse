import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/otp_step_view.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

/// P7-05 R5 (P2-04 §6 #5): next to the countdown, the OTP screen says when a
/// new code may be requested, as a local clock time. Arabic uses the same
/// time format as the rest of the app (`DateFormat.Hm`, Arabic-Indic digits).
void main() {
  final phone = PhoneNumber.tryParse('01012345678')!;
  const challenge = OtpChallenge(otpId: 'otp-1', expiresIn: 300, resendAfter: 60);
  // 14:31:00 local + 60 s → 14:32.
  DateTime clock() => DateTime(2026, 12, 15, 14, 31);

  Future<void> pump(WidgetTester tester, OtpFlowState state, {Locale locale = const Locale('en')}) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: CpTheme.light(arabic: locale.languageCode == 'ar'),
        locale: locale,
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: const [AppLocalizations.delegate, ...GlobalMaterialLocalizations.delegates],
        home: Scaffold(
          body: OtpStepView(state: state, onCompleted: (_) {}, onResend: () {}, now: clock),
        ),
      ),
    );
    await tester.pump();
  }

  OtpFlowState waiting({int cooldown = 60, int epoch = 1}) =>
      OtpFlowState(phone: phone, challenge: challenge, cooldown: cooldown, cooldownEpoch: epoch);

  testWidgets('English: countdown and "You can resend at 14:32"', (tester) async {
    await pump(tester, waiting());
    expect(find.text('Resend code in 60 s'), findsOneWidget);
    expect(find.text('You can resend at 14:32'), findsOneWidget);
  });

  testWidgets("Arabic: the same time in the app's Arabic time format", (tester) async {
    await pump(tester, waiting(), locale: const Locale('ar'));
    expect(find.text('يمكنك إعادة الإرسال الساعة ١٤:٣٢'), findsOneWidget);
    expect(Directionality.of(tester.element(find.byKey(const Key('otp.resendAt')))), TextDirection.rtl);
  });

  testWidgets('the time stays fixed while the countdown runs, and goes when resend is allowed', (tester) async {
    await pump(tester, waiting());
    await tester.pump(const Duration(seconds: 30));
    expect(find.text('Resend code in 30 s'), findsOneWidget);
    expect(find.text('You can resend at 14:32'), findsOneWidget);
    await tester.pump(const Duration(seconds: 30));
    expect(find.text('Resend code'), findsOneWidget);
    expect(find.byKey(const Key('otp.resendAt')), findsNothing);
  });

  testWidgets('a server wait (Retry-After) restarts it: 14:31 + 125 s → 14:33', (tester) async {
    await pump(tester, waiting());
    await pump(tester, waiting(cooldown: 125, epoch: 2));
    expect(find.text('You can resend at 14:33'), findsOneWidget);
  });

  testWidgets('no cooldown → no resend time', (tester) async {
    await pump(tester, waiting(cooldown: 0));
    expect(find.byKey(const Key('otp.resendAt')), findsNothing);
  });
}
