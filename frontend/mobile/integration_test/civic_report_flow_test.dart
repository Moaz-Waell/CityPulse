// P7-05 R1 — civic report on the live stack (FR-03, FR-04, FR-05 app side).
//
//   make android-ports            # repo root, stack up
//   flutter test integration_test/civic_report_flow_test.dart -d emulator-5554 --dart-define-from-file=env/local.json
//
// Sara (VERIFIED) signs in, reports a road problem with one photo (the
// synthetic fixture through a fake camera) at a free point in the seeded
// Downtown zone, and the receipt goes QUEUED → ACCEPTED within 30 s. The
// ticket is then in My reports. Prints `submit_to_accepted_s`.

import 'package:citypulse_mobile/core/location/location_service.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/live_stack.dart';

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('Sara: new report → receipt QUEUED → ACCEPTED ≤ 30 s → in My reports', (tester) async {
    final api = LiveApi();
    final roads = await api.categoryId(SeedAccounts.sara, 'Roads & Pavement');
    final point = await api.freePoint(SeedAccounts.sara, roads);

    await startApp(
      tester,
      overrides: [
        locationServiceProvider.overrideWithValue(FixedLocationService(point)),
        captureCameraFactoryProvider.overrideWithValue(FixturePhotoCamera.new),
      ],
    );
    await signIn(tester, SeedAccounts.sara);

    // Home → new report.
    await pumpUntil(tester, find.byKey(const Key('home.report')), what: 'the citizen home');
    await tester.tap(find.byKey(const Key('home.report')));

    // 1. Category.
    await pumpUntil(tester, find.byKey(const Key('category.ROADS_PAVEMENT')), what: 'the category list');
    await tester.tap(find.byKey(const Key('category.ROADS_PAVEMENT')));

    // 2. One photo from the fixture camera.
    await pumpUntil(tester, find.byKey(const Key('photos.take')), what: 'the photo step');
    await pumpUntil(tester, find.byKey(const Key('fixture-preview')), what: 'the (fixture) camera preview');
    await tester.tap(find.byKey(const Key('photos.take')));
    await pumpUntil(tester, find.text('1 of 3 photos'), what: 'one photo kept');
    await tester.tap(find.byKey(const Key('photos.continue')));

    // 3. Pin: starts at the fixed fix inside Downtown; the nearby check finds nothing.
    await pumpUntil(tester, find.byKey(const Key('location.continue')), what: 'the location step');
    await pumpUntil(tester, find.byKey(const Key('report.pin')), what: 'the map pin');
    await _settle(tester, const Duration(seconds: 3)); // map idle + 600 ms debounce + nearby answer
    expect(find.byKey(const Key('nearby.sheet')), findsNothing, reason: 'a free point was chosen; no merge offer expected');
    await tester.tap(find.byKey(const Key('location.continue')));

    // 4. Review → submit.
    await pumpUntil(tester, find.byKey(const Key('review.submit')), what: 'the review step');
    await tester.ensureVisible(find.byKey(const Key('review.submit')));
    final watch = Stopwatch()..start();
    await tester.tap(find.byKey(const Key('review.submit')));

    // 5. Receipt: QUEUED first, then ACCEPTED (not merged, not failed) within
    // 30 s. QUEUED can last only one frame (the first poll may already answer
    // ACCEPTED), so every frame is checked.
    final seen = <String>[];
    final end = DateTime.now().add(const Duration(seconds: 30));
    while (DateTime.now().isBefore(end)) {
      await tester.pump();
      if (find.byKey(const Key('receipt.queued')).evaluate().isNotEmpty && !seen.contains('QUEUED')) seen.add('QUEUED');
      if (find.byKey(const Key('receipt.failed')).evaluate().isNotEmpty) seen.add('FAILED');
      if (find.byKey(const Key('receipt.done')).evaluate().isNotEmpty) {
        seen.add('DONE');
        break;
      }
      if (seen.contains('FAILED')) break;
    }
    watch.stop();
    expect(seen, ['QUEUED', 'DONE'], reason: 'receipt states in order of first appearance');
    expect(find.byKey(const Key('receipt.failed')), findsNothing);
    final accepted = find.textContaining(RegExp(r'Your report CP-[0-9A-F]{8} is now open\.'));
    expect(accepted, findsOneWidget, reason: 'ACCEPTED as a new ticket (not MERGED)');
    final ref = RegExp('CP-[0-9A-F]{8}').firstMatch(tester.widget<Text>(accepted).data!)!.group(0)!;
    reportTiming('civic_report', 'submit_to_accepted_s', watch.elapsedMilliseconds / 1000, 's');
    await screenshot(binding, tester, 'r1-receipt-accepted');

    // 6. Close the receipt → home → My reports lists the new ticket.
    await tester.tap(find.byKey(const Key('receipt.close')));
    await pumpUntil(tester, find.byKey(const Key('home.myReports')), what: 'the citizen home');
    await tester.tap(find.byKey(const Key('home.myReports')));
    await pumpUntil(tester, find.byKey(const Key('tickets.list')), what: 'My reports');
    await pumpUntil(tester, find.text(ref), what: 'the new ticket in My reports');
  });
}

/// Real time passes while frames are pumped (platform view + network).
Future<void> _settle(WidgetTester tester, Duration d) async {
  final end = DateTime.now().add(d);
  while (DateTime.now().isBefore(end)) {
    await tester.pump(const Duration(milliseconds: 100));
  }
}
