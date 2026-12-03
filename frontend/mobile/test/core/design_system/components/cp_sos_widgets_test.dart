import 'package:citypulse_mobile/core/design_system/components/cp_panic_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

import '../../../helpers/pump_app.dart';

void main() {
  group('CpSosBar', () {
    testWidgets('64 dp, full width, red, siren + label, tap fires', (tester) async {
      var taps = 0;
      await tester.pumpApp(
        Align(
          alignment: Alignment.bottomCenter,
          child: CpSosBar(onPressed: () => taps++),
        ),
      );
      final size = tester.getSize(find.byType(CpSosBar));
      expect(size.height, CpSize.sosBarHeight);
      expect(size.width, tester.getSize(find.byType(Scaffold)).width);
      expect(find.text('Emergency SOS'), findsOneWidget);
      expect(find.byIcon(PhosphorIconsFill.siren), findsOneWidget);
      final material = tester.widget<Material>(find.descendant(of: find.byType(CpSosBar), matching: find.byType(Material)));
      expect(material.color, CpSemanticColors.light.emergency);

      await tester.tap(find.byType(CpSosBar));
      expect(taps, 1);
    });
  });

  group('CpPanicButton', () {
    late List<String> haptics;

    setUp(() {
      haptics = [];
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
        if (call.method == 'HapticFeedback.vibrate') haptics.add(call.arguments as String);
        return null;
      });
    });

    tearDown(() {
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null);
    });

    testWidgets('168 dp red circle with labels', (tester) async {
      await tester.pumpApp(Center(child: CpPanicButton(onTriggered: () {})));
      final circle = find.byKey(const ValueKey('cp-panic-circle'));
      expect(tester.getSize(circle), const Size.square(CpSize.panicButtonDiameter));
      expect(find.text('Immediate SOS'), findsOneWidget);
      expect(find.text('Unsure'), findsOneWidget);
    });

    testWidgets('hold for 1 s triggers once, with haptics at start and on send', (tester) async {
      var fired = 0;
      await tester.pumpApp(Center(child: CpPanicButton(onTriggered: () => fired++)));
      final gesture = await tester.startGesture(tester.getCenter(find.byType(CpPanicButton)));
      await tester.pump(); // first frame starts the hold animation
      await tester.pump(const Duration(milliseconds: 500));
      expect(fired, 0);
      expect(tester.widget<CircularProgressIndicator>(find.byType(CircularProgressIndicator)).value, closeTo(0.5, 0.05));
      await tester.pump(const Duration(milliseconds: 510));
      expect(fired, 1);
      expect(haptics, ['HapticFeedbackType.selectionClick', 'HapticFeedbackType.heavyImpact']);
      await gesture.up();
      await tester.pumpAndSettle();
      expect(fired, 1);
    });

    testWidgets('releasing before 1 s cancels (no pocket triggers)', (tester) async {
      var fired = 0;
      await tester.pumpApp(Center(child: CpPanicButton(onTriggered: () => fired++)));
      final gesture = await tester.startGesture(tester.getCenter(find.byType(CpPanicButton)));
      await tester.pump(const Duration(milliseconds: 900));
      await gesture.up();
      await tester.pumpAndSettle();
      expect(fired, 0);
    });

    testWidgets('a single tap does nothing', (tester) async {
      var fired = 0;
      await tester.pumpApp(Center(child: CpPanicButton(onTriggered: () => fired++)));
      await tester.tap(find.byType(CpPanicButton));
      await tester.pumpAndSettle();
      expect(fired, 0);
    });
  });
}
