import 'package:citypulse_mobile/core/design_system/components/cp_branch_tag.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_priority_chip.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/pump_app.dart';

/// English labels must equal the token labels (DESIGN_SYSTEM §3).
const _tokenLabels = <CpStatus, String>{
  CpStatus.submitted: CpStatusTicket.submittedLabel,
  CpStatus.triaged: CpStatusTicket.triagedLabel,
  CpStatus.assigned: CpStatusTicket.assignedLabel,
  CpStatus.enRoute: CpStatusTicket.enRouteLabel,
  CpStatus.inProgress: CpStatusTicket.inProgressLabel,
  CpStatus.resolved: CpStatusTicket.resolvedLabel,
  CpStatus.closedVerified: CpStatusTicket.closedVerifiedLabel,
  CpStatus.closedAuto: CpStatusTicket.closedAutoLabel,
  CpStatus.closedByManager: CpStatusTicket.closedByManagerLabel,
  CpStatus.disputedEscalated: CpStatusTicket.disputedEscalatedLabel,
  CpStatus.reopened: CpStatusTicket.reopenedLabel,
  CpStatus.rejected: CpStatusTicket.rejectedLabel,
  CpStatus.received: CpStatusEmergency.receivedLabel,
  CpStatus.acknowledged: CpStatusEmergency.acknowledgedLabel,
  CpStatus.dispatched: CpStatusEmergency.dispatchedLabel,
  CpStatus.onScene: CpStatusEmergency.onSceneLabel,
  CpStatus.closed: CpStatusEmergency.closedLabel,
  CpStatus.cancelled: CpStatusEmergency.cancelledLabel,
  CpStatus.falseAlarm: CpStatusEmergency.falseAlarmLabel,
  CpStatus.queued: CpStatusReceipt.queuedLabel,
  CpStatus.accepted: CpStatusReceipt.acceptedLabel,
  CpStatus.merged: CpStatusReceipt.mergedLabel,
  CpStatus.failed: CpStatusReceipt.failedLabel,
};

void main() {
  test('label table covers all 23 states', () => expect(_tokenLabels.keys.toSet(), CpStatus.values.toSet()));

  for (final brightness in Brightness.values) {
    testWidgets('every status = icon + token label + token colours (${brightness.name})', (tester) async {
      for (final status in CpStatus.values) {
        await tester.pumpApp(Center(child: CpStatusBadge(status)), brightness: brightness);
        expect(find.text(_tokenLabels[status]!), findsOneWidget, reason: status.name);
        expect(find.byIcon(status.icon), findsOneWidget, reason: status.name);

        final expected = brightness == Brightness.dark ? status.dark : status.light;
        final text = tester.widget<Text>(find.text(_tokenLabels[status]!));
        expect(text.style!.color, expected.fg, reason: status.name);
        final box = tester.widget<DecoratedBox>(find.descendant(of: find.byType(CpStatusBadge), matching: find.byType(DecoratedBox)).first);
        expect((box.decoration as BoxDecoration).color, expected.bg, reason: status.name);
      }
    });
  }

  testWidgets('badge pill: radius xs, padding 2×8', (tester) async {
    await tester.pumpApp(const Center(child: CpStatusBadge(CpStatus.submitted)));
    final box = tester.widget<DecoratedBox>(find.descendant(of: find.byType(CpStatusBadge), matching: find.byType(DecoratedBox)));
    expect((box.decoration as BoxDecoration).borderRadius, BorderRadius.circular(CpRadius.xs));
    final padding = tester.widget<Padding>(find.descendant(of: find.byType(CpStatusBadge), matching: find.byType(Padding)).first);
    expect(padding.padding, const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s2, vertical: CpSpace.s0_5));
  });

  testWidgets('Arabic labels render', (tester) async {
    await tester.pumpApp(const Center(child: CpStatusBadge(CpStatus.disputedEscalated)), locale: const Locale('ar'));
    expect(find.text('متنازع عليه'), findsOneWidget);
  });

  testWidgets('priority chips use token pairs and codes', (tester) async {
    for (final p in CpPriority.values) {
      await tester.pumpApp(Center(child: CpPriorityChip(p)));
      expect(find.text(p.code), findsOneWidget);
      expect(tester.widget<Text>(find.text(p.code)).style!.color, p.light.fg);
    }
  });

  testWidgets('branch tags: solid branch colour, white text, glyph', (tester) async {
    const labels = {
      CpBranchKind.police: CpBranch.policeLabel,
      CpBranchKind.ambulance: CpBranch.ambulanceLabel,
      CpBranchKind.fire: CpBranch.fireLabel,
      CpBranchKind.unclassified: CpBranch.unclassifiedLabel,
    };
    for (final b in CpBranchKind.values) {
      await tester.pumpApp(Center(child: CpBranchTag(b)));
      expect(find.text(labels[b]!), findsOneWidget);
      expect(find.byIcon(b.icon), findsOneWidget);
      expect(tester.widget<Text>(find.text(labels[b]!)).style!.color, CpPalette.ink0);
      final box = tester.widget<DecoratedBox>(find.descendant(of: find.byType(CpBranchTag), matching: find.byType(DecoratedBox)));
      expect((box.decoration as BoxDecoration).color, b.color);
    }
  });
}
