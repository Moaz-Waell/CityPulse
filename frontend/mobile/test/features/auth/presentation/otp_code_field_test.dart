import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/ascii_digits_formatter.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/otp_code_field.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/otp_step_view.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/pump_app.dart';

String boxText(WidgetTester tester, int i) =>
    tester.widget<Text>(find.descendant(of: find.byKey(Key('otp.box.$i')), matching: find.byType(Text))).data ?? '';

String allBoxes(WidgetTester tester) => [for (var i = 0; i < 6; i++) boxText(tester, i)].join();

OtpFlowState challenged({int cooldown = 60, int epoch = 1, int clearEpoch = 0, OtpFailure? failure}) => OtpFlowState(
  phone: PhoneNumber.tryParse('01012345678'),
  challenge: const OtpChallenge(otpId: 'otp-1', expiresIn: 300, resendAfter: 60),
  cooldown: cooldown,
  cooldownEpoch: epoch,
  clearEpoch: clearEpoch,
  failure: failure,
);

void main() {
  group('OtpCodeField', () {
    testWidgets('paste of six digits fills all boxes and auto-submits once', (tester) async {
      final completed = <String>[];
      await tester.pumpApp(OtpCodeField(onCompleted: completed.add));
      await tester.enterText(find.byKey(const Key('otp.input')), '123456');
      await tester.pump();
      expect(allBoxes(tester), '123456');
      expect(completed, ['123456']);

      // A rebuild with the same code does not submit again.
      await tester.pump();
      expect(completed, hasLength(1));
    });

    testWidgets('digits one by one: auto-submit only on the sixth', (tester) async {
      final completed = <String>[];
      await tester.pumpApp(OtpCodeField(onCompleted: completed.add));
      for (final partial in ['1', '12', '123', '1234', '12345']) {
        await tester.enterText(find.byKey(const Key('otp.input')), partial);
        await tester.pump();
      }
      expect(completed, isEmpty);
      expect(boxText(tester, 4), '5');
      expect(boxText(tester, 5), '');
      await tester.enterText(find.byKey(const Key('otp.input')), '123456');
      await tester.pump();
      expect(completed, ['123456']);
    });

    testWidgets('Arabic-Indic / Persian digits become ASCII; extra text is dropped', (tester) async {
      final completed = <String>[];
      await tester.pumpApp(OtpCodeField(onCompleted: completed.add));
      await tester.enterText(find.byKey(const Key('otp.input')), '١٢٣۴۵۶');
      await tester.pump();
      expect(completed, ['123456']);

      await tester.enterText(find.byKey(const Key('otp.input')), 'Code: 6543219');
      await tester.pump();
      expect(allBoxes(tester), '654321');
    });

    testWidgets('numeric keyboard + one-time-code autofill', (tester) async {
      await tester.pumpApp(OtpCodeField(onCompleted: (_) {}));
      final field = tester.widget<TextField>(find.byKey(const Key('otp.input')));
      expect(field.keyboardType, TextInputType.number);
      expect(field.autofillHints, contains(AutofillHints.oneTimeCode));
    });

    testWidgets('controller.clear() empties the boxes and allows the same code again', (tester) async {
      final completed = <String>[];
      final controller = OtpCodeController();
      addTearDown(controller.dispose);
      await tester.pumpApp(OtpCodeField(controller: controller, onCompleted: completed.add));
      await tester.enterText(find.byKey(const Key('otp.input')), '111111');
      await tester.pump();
      controller.clear();
      await tester.pump();
      expect(allBoxes(tester), '');
      await tester.enterText(find.byKey(const Key('otp.input')), '111111');
      await tester.pump();
      expect(completed, ['111111', '111111']);
    });

    testWidgets('Arabic locale: boxes still read left-to-right', (tester) async {
      await tester.pumpApp(OtpCodeField(onCompleted: (_) {}), locale: const Locale('ar'));
      await tester.enterText(find.byKey(const Key('otp.input')), '12');
      await tester.pump();
      final first = tester.getCenter(find.byKey(const Key('otp.box.0')));
      final second = tester.getCenter(find.byKey(const Key('otp.box.1')));
      expect(first.dx, lessThan(second.dx));
      expect(boxText(tester, 0), '1');
    });
  });

  group('AsciiDigitsFormatter', () {
    test('phone: converts and keeps + space - ( ) .', () {
      expect(AsciiDigitsFormatter.phone().apply('+٢٠ (١٠) ۱۲۳-٤٥٦٧.٨'), '+20 (10) 123-4567.8');
      expect(AsciiDigitsFormatter.phone().apply('01x0'), '010');
    });
    test('digitsOnly with max length', () => expect(AsciiDigitsFormatter.digitsOnly(maxLength: 6).apply('١٢٣٤٥٦٧'), '123456'));
  });

  group('OtpStepView', () {
    Widget view(OtpFlowState s, {void Function()? onResend, ValueChanged<String>? onCompleted}) =>
        OtpStepView(state: s, onCompleted: onCompleted ?? (_) {}, onResend: onResend ?? () {});

    testWidgets('countdown from resend_after, then "Resend code" is enabled', (tester) async {
      var resends = 0;
      await tester.pumpApp(view(challenged(), onResend: () => resends++));
      expect(find.text('Resend code in 60 s'), findsOneWidget);
      expect(find.text('Code valid for 5 minutes'), findsOneWidget);
      await tester.tap(find.byKey(const Key('otp.resend')));
      expect(resends, 0);

      await tester.pump(const Duration(seconds: 30));
      expect(find.text('Resend code in 30 s'), findsOneWidget);
      await tester.pump(const Duration(seconds: 30));
      expect(find.text('Resend code'), findsOneWidget);
      await tester.tap(find.byKey(const Key('otp.resend')));
      expect(resends, 1);
    });

    testWidgets('OTP_INVALID: boxes cleared (clearEpoch) and the message shown', (tester) async {
      final state = ValueNotifier(challenged());
      addTearDown(state.dispose);
      await tester.pumpApp(ValueListenableBuilder(valueListenable: state, builder: (context, s, _) => view(s)));
      await tester.enterText(find.byKey(const Key('otp.input')), '999999');
      await tester.pump();
      expect(allBoxes(tester), '999999');

      state.value = challenged(clearEpoch: 1, failure: const OtpFailure(OtpFailureKind.otpInvalid));
      await tester.pump();
      expect(allBoxes(tester), '');
      expect(find.text('That code is not right. Check the SMS and try again.'), findsOneWidget);
    });

    testWidgets('429 with Retry-After restarts the countdown with the server wait', (tester) async {
      final state = ValueNotifier(challenged(cooldown: 0));
      addTearDown(state.dispose);
      await tester.pumpApp(ValueListenableBuilder(valueListenable: state, builder: (context, s, _) => view(s)));
      expect(find.text('Resend code'), findsOneWidget);

      state.value = challenged(cooldown: 42, epoch: 2, failure: const OtpFailure(OtpFailureKind.tooManyTries, retryAfter: 42));
      await tester.pump();
      expect(find.text('Too many tries. Wait 42 seconds.'), findsOneWidget);
      expect(find.text('Resend code in 42 s'), findsOneWidget);
      await tester.pump(const Duration(seconds: 42));
      expect(find.text('Resend code'), findsOneWidget);
    });
  });
}
