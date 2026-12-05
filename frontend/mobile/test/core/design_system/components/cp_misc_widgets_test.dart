import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_map_pin.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

import '../../../helpers/pump_app.dart';

void main() {
  group('CpEmptyState', () {
    testWidgets('icon 48, title, help, one action', (tester) async {
      var taps = 0;
      await tester.pumpApp(
        CpEmptyState(
          icon: PhosphorIconsRegular.tray,
          title: 'No reports yet',
          help: 'Report one.',
          actionLabel: 'Report',
          onAction: () => taps++,
        ),
      );
      expect(tester.widget<Icon>(find.byIcon(PhosphorIconsRegular.tray)).size, CpSpace.s12);
      expect(find.text('No reports yet'), findsOneWidget);
      expect(find.text('Report one.'), findsOneWidget);
      expect(find.byType(CpButton), findsOneWidget);
      await tester.tap(find.text('Report'));
      expect(taps, 1);
    });

    testWidgets('no action when none given', (tester) async {
      await tester.pumpApp(const CpEmptyState(icon: PhosphorIconsRegular.tray, title: 'T', help: 'H'));
      expect(find.byType(CpButton), findsNothing);
    });
  });

  group('CpMapPin', () {
    Color fillOf(WidgetTester tester) {
      final c = tester.widget<Container>(find.descendant(of: find.byType(CpMapPin), matching: find.byType(Container)).last);
      return (c.decoration! as BoxDecoration).color!;
    }

    testWidgets('civic pin colour follows the status group', (tester) async {
      for (final g in CpPinGroup.values) {
        await tester.pumpApp(Center(child: CpMapPin.civic(group: g)));
        expect(fillOf(tester), g.color, reason: g.name);
      }
    });

    test('status → group mapping', () {
      expect(CpPinGroup.forStatus(CpStatus.submitted), CpPinGroup.open);
      expect(CpPinGroup.forStatus(CpStatus.inProgress), CpPinGroup.inWork);
      expect(CpPinGroup.forStatus(CpStatus.resolved), CpPinGroup.fixed);
      expect(CpPinGroup.forStatus(CpStatus.disputedEscalated), CpPinGroup.disputed);
      expect(CpPinGroup.forStatus(CpStatus.closedAuto), CpPinGroup.closed);
    });

    testWidgets('selected pin scales 1.2× with a surface outline', (tester) async {
      await tester.pumpApp(const Center(child: CpMapPin.civic(group: CpPinGroup.open, selected: true)));
      final scale = tester.widget<Transform>(find.descendant(of: find.byType(CpMapPin), matching: find.byType(Transform)).first);
      expect(scale.transform.getMaxScaleOnAxis(), closeTo(1.2, 0.001));
      final c = tester.widget<Container>(find.descendant(of: find.byType(CpMapPin), matching: find.byType(Container)).last);
      expect((c.decoration! as BoxDecoration).border, isNotNull);
    });

    testWidgets('emergency marker: red + branch glyph; RECEIVED pulses', (tester) async {
      await tester.pumpApp(const Center(child: CpMapPin.emergency(branch: CpBranchKind.ambulance, received: true)));
      expect(find.byIcon(CpBranchKind.ambulance.icon), findsOneWidget);
      expect(tester.hasRunningAnimations, isTrue);
    });

    testWidgets('reduced motion: RECEIVED shows a static ring, no animation', (tester) async {
      await tester.pumpApp(const Center(child: CpMapPin.emergency(branch: CpBranchKind.police, received: true)), disableAnimations: true);
      expect(tester.hasRunningAnimations, isFalse);
    });

    testWidgets('signal lost: grey marker + dashed ring', (tester) async {
      await tester.pumpApp(const Center(child: CpMapPin.emergency(branch: CpBranchKind.fire, signalLost: true)));
      expect(fillOf(tester), CpPalette.ink400);
      expect(find.descendant(of: find.byType(CpMapPin), matching: find.byType(CustomPaint)), findsWidgets);
    });
  });
}
