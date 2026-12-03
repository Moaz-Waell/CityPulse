import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

import '../../../helpers/pump_app.dart';

void main() {
  testWidgets('every variant renders its label and fires onPressed', (tester) async {
    for (final variant in CpButtonVariant.values) {
      var taps = 0;
      await tester.pumpApp(
        Center(
          child: CpButton(label: 'Go ${variant.name}', variant: variant, onPressed: () => taps++),
        ),
      );
      await tester.tap(find.text('Go ${variant.name}'));
      expect(taps, 1, reason: variant.name);
    }
  });

  testWidgets('touch target is at least 48 dp', (tester) async {
    await tester.pumpApp(
      Center(
        child: CpButton(label: 'OK', onPressed: () {}),
      ),
    );
    final size = tester.getSize(find.byType(CpButton));
    expect(size.height, greaterThanOrEqualTo(CpSize.touchTargetMobile));
    expect(size.width, greaterThanOrEqualTo(CpSize.touchTargetMobile));
  });

  testWidgets('disabled button does not fire', (tester) async {
    await tester.pumpApp(const Center(child: CpButton(label: 'Off', onPressed: null)));
    await tester.tap(find.text('Off'));
    expect(tester.getSemantics(find.byType(CpButton)), isSemantics(isButton: true, hasEnabledState: true, isEnabled: false));
  });

  testWidgets('loading: spinner replaces the icon, label and width stay, taps ignored', (tester) async {
    var taps = 0;
    Widget build({required bool loading}) => Center(
      child: CpButton(label: 'Submit', icon: PhosphorIconsRegular.paperPlaneTilt, loading: loading, onPressed: () => taps++),
    );

    await tester.pumpApp(build(loading: false));
    final idleWidth = tester.getSize(find.byType(CpButton)).width;
    expect(find.byIcon(PhosphorIconsRegular.paperPlaneTilt), findsOneWidget);

    await tester.pumpApp(build(loading: true));
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    expect(find.byIcon(PhosphorIconsRegular.paperPlaneTilt), findsNothing);
    expect(find.text('Submit'), findsOneWidget);
    expect(tester.getSize(find.byType(CpButton)).width, idleWidth);

    await tester.tap(find.text('Submit'));
    expect(taps, 0);
  });

  testWidgets('loading without icon keeps width', (tester) async {
    await tester.pumpApp(
      Center(
        child: CpButton(label: 'Save changes', onPressed: () {}),
      ),
    );
    final idle = tester.getSize(find.byType(CpButton)).width;
    await tester.pumpApp(
      Center(
        child: CpButton(label: 'Save changes', loading: true, onPressed: () {}),
      ),
    );
    expect(tester.getSize(find.byType(CpButton)).width, idle);
  });

  testWidgets('expand stretches to the available width', (tester) async {
    await tester.pumpApp(CpButton(label: 'Wide', expand: true, onPressed: () {}));
    expect(tester.getSize(find.byType(CpButton)).width, tester.getSize(find.byType(Scaffold)).width);
  });
}
