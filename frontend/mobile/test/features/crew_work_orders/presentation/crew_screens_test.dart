import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../crew_fakes.dart';
import 'crew_harness.dart';

void main() {
  late CrewHarness h;

  setUp(() => h = CrewHarness());

  group('list /crew (R1)', () {
    testWidgets('cards nearest first: category, status, distance, landmark, CP ref; tap opens the detail', (tester) async {
      h.positions.current = fixAt(h.now);
      h.repo.items = [order(distanceM: 350), order(id: woB, ticketId: ticketB, ticketStatus: 'EN_ROUTE', distanceM: 1234, landmark: null)];
      await h.pump(tester);
      expect(find.text('Roads & pavement'), findsNWidgets(2));
      expect(find.text('350 m'), findsOneWidget);
      expect(find.text('1.2 km'), findsOneWidget);
      expect(find.text('CP-0A6F1C3B'), findsOneWidget);
      expect(find.text('next to the kiosk'), findsOneWidget);
      expect(find.text('Assigned'), findsOneWidget);
      expect(find.text('Crew en route'), findsOneWidget);
      expect(h.repo.mineCalls.single, (lat: 30.0444, lng: 31.2357));

      await tester.tap(key('workOrder.card.$woA'));
      await settle(tester);
      expect(h.location, Routes.crewWorkOrder(woA));
    });

    testWidgets('no fix → "—" and mine without lat/lng', (tester) async {
      h.repo.items = [order(distanceM: null)];
      await h.pump(tester);
      expect(find.text('—'), findsOneWidget);
      expect(h.repo.mineCalls.single, (lat: null, lng: null));
    });

    testWidgets('empty → "No work orders right now"', (tester) async {
      h.repo.items = [];
      await h.pump(tester);
      expect(key('crew.empty'), findsOneWidget);
      expect(find.text('No work orders right now'), findsOneWidget);
    });

    testWidgets('503 → "Wait N s", then Try again appears', (tester) async {
      h.repo.mineReplies.add(() => throw problem(503, 'SERVICE_UNAVAILABLE', retryable: true, retryAfter: 3));
      await h.pump(tester);
      expect(key('crew.error'), findsOneWidget);
      expect(find.text('Wait 3 s'), findsOneWidget);
      expect(find.text('Try again'), findsNothing);
      await tester.pump(const Duration(seconds: 3));
      expect(find.text('Try again'), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await settle(tester);
      expect(key('workOrder.card.$woA'), findsOneWidget);
    });

    testWidgets('non-retryable problem → no Try again', (tester) async {
      h.repo.mineReplies.add(() => throw problem(403, 'AUTH_ROLE_FORBIDDEN'));
      await h.pump(tester);
      expect(key('crew.error'), findsOneWidget);
      expect(find.text('Try again'), findsNothing);
    });

    testWidgets('refreshes every 30 s while visible, not while the detail is on top', (tester) async {
      await h.pump(tester);
      expect(h.repo.mineCalls, hasLength(1));
      await tester.pump(const Duration(seconds: 30));
      await settle(tester);
      expect(h.repo.mineCalls, hasLength(2));
      await tester.tap(key('workOrder.card.$woA'));
      await settle(tester);
      final before = h.repo.mineCalls.length;
      await tester.pump(const Duration(seconds: 30));
      await settle(tester);
      expect(h.repo.mineCalls, hasLength(before));
    });

    testWidgets('pull to refresh asks again', (tester) async {
      await h.pump(tester);
      await tester.fling(key('crew.list'), const Offset(0, 600), 1000);
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
      await settle(tester);
      expect(h.repo.mineCalls, hasLength(2));
    });

    testWidgets('Arabic: list is right-to-left', (tester) async {
      await h.pump(tester, locale: const Locale('ar'));
      expect(Directionality.of(tester.element(key('workOrder.card.$woA'))), TextDirection.rtl);
      expect(find.text('أوامر العمل'), findsOneWidget);
      expect(find.text('350 م'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  group('detail (R2, R6)', () {
    testWidgets('pin map, photos, history, landmark; Start travel → Start work', (tester) async {
      await h.pump(tester, initial: Routes.crewWorkOrder(woA));
      expect(key('fake.crewMap'), findsOneWidget);
      expect(key('workOrder.photos'), findsOneWidget);
      expect(find.text('next to the kiosk'), findsOneWidget);
      await tester.scrollUntilVisible(find.text('History'), 200, scrollable: find.byType(Scrollable).first);
      expect(find.text('History'), findsOneWidget);
      expect(find.text('Start travel'), findsOneWidget);

      await tester.tap(key('workOrder.action'));
      await settle(tester);
      expect(h.repo.statusCalls.single.$2.wire, 'START_TRAVEL');
      expect(find.text('Start work'), findsOneWidget);
      expect(find.text('Status updated'), findsOneWidget);
    });

    testWidgets('IN_PROGRESS → Complete opens the completion camera', (tester) async {
      h.repo.items = [order(ticketStatus: 'IN_PROGRESS')];
      await h.pump(tester, initial: Routes.crewWorkOrder(woA));
      await tester.tap(find.text('Complete'));
      await settle(tester);
      expect(h.location, Routes.crewCompletion(woA));
    });

    testWidgets('409 → refreshed + "This job changed — refreshed"', (tester) async {
      await h.pump(tester, initial: Routes.crewWorkOrder(woA));
      h.repo.items = [order(ticketStatus: 'IN_PROGRESS')];
      h.repo.statusReplies.add(() => throw conflict('IN_PROGRESS'));
      await tester.tap(key('workOrder.action'));
      await settle(tester);
      expect(find.text('This job changed — refreshed'), findsOneWidget);
      expect(find.text('Complete'), findsOneWidget);
    });

    testWidgets('403 NOT_ASSIGNED_CREW → "no longer assigned" + back to the list', (tester) async {
      await h.pump(tester, initial: Routes.crewWorkOrder(woA));
      h.repo.statusReplies.add(() => throw problem(403, 'NOT_ASSIGNED_CREW'));
      await tester.tap(key('workOrder.action'));
      await settle(tester);
      expect(find.text('This job is no longer assigned to your crew'), findsOneWidget);
      await tester.tap(find.text('Back to work orders'));
      await settle(tester);
      expect(h.location, Routes.crew);
    });

    testWidgets('cold start with an unknown id (cancelled push) → no longer assigned', (tester) async {
      await h.pump(tester, initial: Routes.crewWorkOrder(woB));
      expect(key('workOrder.notAssigned'), findsOneWidget);
    });

    testWidgets('Open in Maps sends a geo: intent; failure → toast', (tester) async {
      await h.pump(tester, initial: Routes.crewWorkOrder(woA));
      await tester.tap(key('workOrder.openMaps'));
      await settle(tester);
      expect(h.launched.single.scheme, 'geo');
      h.launchResult = false;
      await tester.tap(key('workOrder.openMaps'));
      await settle(tester);
      expect(find.text('No maps app could open this location.'), findsOneWidget);
    });
  });

  group('completion camera (R3–R5)', () {
    setUp(() => h.repo.items = [order(ticketStatus: 'IN_PROGRESS')]);

    Future<void> open(WidgetTester tester) => h.pump(tester, initial: Routes.crewCompletion(woA));

    testWidgets('green hint ≤ 50 m; shutter → upload → done; no gallery anywhere', (tester) async {
      await open(tester);
      h.positions.emit(fixAt(h.now, lat: 30.04444, acc: 8));
      await settle(tester);
      expect(key('geofence.inside'), findsOneWidget);
      expect(find.text('± 8 m'), findsOneWidget);
      expect(find.textContaining('gallery', findRichText: true), findsNothing);
      expect(find.bySemanticsLabel('Take the completion photo'), findsOneWidget);

      await tester.tap(key('completion.shutter'));
      await settle(tester);
      expect(key('completion.done'), findsOneWidget);
      expect(find.text('Job completed — the citizen will be asked to confirm'), findsOneWidget);
      expect(h.repo.completeCalls.single.$2['captured_at'], '2026-12-09T10:00:00.000Z');

      await tester.tap(find.text('Back to work orders'));
      await settle(tester);
      expect(h.location, Routes.crew);
      expect(key('crew.empty'), findsOneWidget, reason: 'the completed job left the list');
    });

    testWidgets('amber hint > 50 m still allows a try; OUTSIDE_GEOFENCE shows the server distance; Retake', (tester) async {
      await open(tester);
      h.positions.emit(fixAt(h.now, lat: 30.04512));
      await settle(tester);
      expect(key('geofence.outside'), findsOneWidget);
      expect(find.textContaining('Move closer to the reported spot'), findsOneWidget);
      h.repo.completeReplies.add(() => throw problem(422, 'OUTSIDE_GEOFENCE', extra: {'distance_m': 63.4}));
      await tester.tap(key('completion.shutter'));
      await settle(tester);
      expect(find.text('You are 63.4 m from the reported spot (limit 50 m). Move closer and retake.'), findsOneWidget);
      expect(key('completion.photo'), findsOneWidget);
      expect(find.text('In-app camera only'), findsOneWidget);
      await tester.tap(key('completion.retake'));
      await settle(tester);
      expect(key('completion.shutter'), findsOneWidget);
    });

    testWidgets('PHOTO_TOO_OLD → "The photo is too old" + Retake', (tester) async {
      await open(tester);
      h.positions.emit(fixAt(h.now));
      await settle(tester);
      h.repo.completeReplies.add(() => throw problem(422, 'PHOTO_TOO_OLD'));
      await tester.tap(key('completion.shutter'));
      await settle(tester);
      expect(find.text('The photo is too old. Take a new one.'), findsOneWidget);
      expect(key('completion.retake'), findsOneWidget);
    });

    testWidgets('mocked fix: blocking message, shutter disabled (R-11)', (tester) async {
      await open(tester);
      h.positions.emit(fixAt(h.now, mocked: true));
      await settle(tester);
      expect(key('geofence.mocked'), findsOneWidget);
      expect(find.text('Turn off mock location to continue'), findsOneWidget);
      final shutter = tester.widget<IconButton>(key('completion.shutter'));
      expect(shutter.onPressed, isNull);
      await tester.tap(key('completion.shutter'), warnIfMissed: false);
      await settle(tester);
      expect(h.cameras.single.pictures, 0);
    });

    testWidgets('stale fix and no fresh one in 5 s → "Waiting for GPS", nothing sent', (tester) async {
      await open(tester);
      h.positions.emit(fixAt(h.now.subtract(const Duration(seconds: 40))));
      await settle(tester);
      await tester.tap(key('completion.shutter'));
      await tester.pump();
      expect(find.text('Waiting for GPS…'), findsWidgets);
      await tester.pump(const Duration(seconds: 5));
      await settle(tester);
      expect(key('completion.waitingGps'), findsOneWidget);
      expect(h.repo.completeCalls, isEmpty);
    });

    testWidgets('409 → back to the refreshed detail with "This job changed"', (tester) async {
      await open(tester);
      h.positions.emit(fixAt(h.now));
      await settle(tester);
      h.repo.completeReplies.add(() => throw conflict('EN_ROUTE'));
      await tester.tap(key('completion.shutter'));
      await settle(tester);
      expect(h.location, Routes.crewWorkOrder(woA));
      expect(find.text('This job changed — refreshed'), findsOneWidget);
    });

    testWidgets('network down → Try again (same upload) → done', (tester) async {
      await open(tester);
      h.positions.emit(fixAt(h.now));
      await settle(tester);
      for (var i = 0; i < 4; i++) {
        h.repo.completeReplies.add(() => throw const Problem.network());
      }
      await tester.tap(key('completion.shutter'));
      await settle(tester);
      expect(key('completion.tryAgain'), findsOneWidget);
      await tester.tap(key('completion.tryAgain'));
      await settle(tester);
      expect(key('completion.done'), findsOneWidget);
      expect(h.repo.slotCalls, 1);
    });
  });
}
