import 'package:citypulse_mobile/app/router/role_guard.dart';
import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_photo_capture_tile.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_rules.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/widgets/cp_geofence_hint.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/widgets/cp_work_order_card.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

import '../../../helpers/pump_app.dart';
import '../crew_fakes.dart';

void main() {
  group('CpWorkOrderCard', () {
    Widget card(WorkOrder o, {VoidCallback? onTap}) => CpWorkOrderCard(
      order: o,
      categoryName: 'Roads & pavement',
      categoryIcon: PhosphorIconsRegular.roadHorizon,
      status: CpStatus.assigned,
      onTap: onTap ?? () {},
    );

    testWidgets('distance (tnum), landmark in 2 lines, CP ref in mono, one tap', (tester) async {
      var taps = 0;
      await tester.pumpApp(card(order(distanceM: 349.6, landmark: 'a very long landmark ' * 10), onTap: () => taps++));
      expect(find.text('350 m'), findsOneWidget);
      expect(find.text('CP-0A6F1C3B'), findsOneWidget);
      final landmark = tester.widget<Text>(find.textContaining('a very long landmark'));
      expect(landmark.maxLines, 2);
      expect(landmark.overflow, TextOverflow.ellipsis);
      final distance = tester.widget<Text>(find.text('350 m'));
      expect(distance.style?.fontFeatures, contains(const FontFeature.tabularFigures()));
      await tester.tap(find.byType(CpWorkOrderCard));
      expect(taps, 1);
      expect(tester.getSize(find.byType(CpWorkOrderCard)).height, greaterThanOrEqualTo(48));
    });

    testWidgets('no distance → "—"; one screen-reader label', (tester) async {
      final semantics = tester.ensureSemantics();
      await tester.pumpApp(card(order(distanceM: null)));
      expect(find.text('—'), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^Roads & pavement, Assigned, —, CP-0A6F1C3B$')), findsOneWidget);
      semantics.dispose();
    });
  });

  group('CpGeofenceHint', () {
    testWidgets('inside: green, distance and accuracy', (tester) async {
      await tester.pumpApp(const CpGeofenceHint(GeofenceHint(GeofenceState.inside, distanceM: 12.4, accuracyM: 7.6)));
      expect(find.byKey(const Key('geofence.inside')), findsOneWidget);
      expect(find.text('12 m from the reported spot'), findsOneWidget);
      expect(find.text('± 8 m'), findsOneWidget);
      expect(find.byIcon(PhosphorIconsFill.checkCircle), findsOneWidget);
    });

    testWidgets('outside: amber, "Move closer to the reported spot"', (tester) async {
      await tester.pumpApp(const CpGeofenceHint(GeofenceHint(GeofenceState.outside, distanceM: 80.2, accuracyM: 5)));
      expect(find.text('80 m away. Move closer to the reported spot'), findsOneWidget);
      expect(find.byIcon(PhosphorIconsFill.warning), findsOneWidget);
    });

    testWidgets('mocked: blocking message, no accuracy', (tester) async {
      await tester.pumpApp(const CpGeofenceHint(GeofenceHint(GeofenceState.mocked, accuracyM: 3)));
      expect(find.text('Turn off mock location to continue'), findsOneWidget);
      expect(find.text('Completion photos need your real location.'), findsOneWidget);
      expect(find.textContaining('±'), findsNothing);
    });

    testWidgets('no fix: waiting for GPS; screen-reader label is live', (tester) async {
      final semantics = tester.ensureSemantics();
      await tester.pumpApp(const CpGeofenceHint(GeofenceHint(GeofenceState.noFix)));
      expect(find.bySemanticsLabel('Waiting for GPS…'), findsOneWidget);
      semantics.dispose();
    });

    testWidgets('Arabic: right-to-left, no overflow', (tester) async {
      await tester.pumpApp(
        const CpGeofenceHint(GeofenceHint(GeofenceState.outside, distanceM: 80, accuracyM: 5)),
        locale: const Locale('ar'),
      );
      expect(Directionality.of(tester.element(find.byType(CpGeofenceHint))), TextDirection.rtl);
      expect(find.text('على بُعد 80 م. اقترب من موقع البلاغ'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  testWidgets('CpPhotoCaptureTile completion variant: camera-only caption + GPS accuracy (DS §6)', (tester) async {
    await tester.pumpApp(CpPhotoCaptureTile(index: 0, image: tinyJpeg, cameraOnly: true, gpsAccuracyM: 7.6));
    expect(find.text('In-app camera only'), findsOneWidget);
    expect(find.text('GPS ± 8 m'), findsOneWidget);
    expect(find.byKey(const Key('photoTile.remove.0')), findsNothing, reason: 'no remove without onRemove');
  });

  group('role guard (R7)', () {
    String? guard(SessionState s, String location) => roleRedirect(s, location, devKitEnabled: false);

    test('a WORKER reaches /crew/work-orders/:id and /complete', () {
      const worker = SessionState.signedIn(role: UserRole.worker);
      expect(guard(worker, Routes.crewWorkOrder(woA)), isNull);
      expect(guard(worker, Routes.crewCompletion(woA)), isNull);
    });

    test('a CITIZEN deep-linked to a crew path is redirected as today', () {
      const citizen = SessionState.signedIn(role: UserRole.citizen, kycStatus: KycStatus.verified);
      expect(guard(citizen, Routes.crewWorkOrder(woA)), Routes.home);
      expect(guard(const SessionState.signedOut(), Routes.crewCompletion(woA)), Routes.login);
    });

    test('route builders match the patterns', () {
      expect(Routes.crewWorkOrder(woA), '/crew/work-orders/$woA');
      expect(Routes.crewCompletion(woA), '/crew/work-orders/$woA/complete');
      expect(Routes.crewWorkOrderPattern, '/crew/work-orders/:workOrderId');
      expect(Routes.crewCompletionPattern, '/crew/work-orders/:workOrderId/complete');
    });
  });
}
