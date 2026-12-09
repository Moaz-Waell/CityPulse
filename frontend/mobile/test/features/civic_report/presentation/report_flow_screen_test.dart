import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_photo_capture_tile.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_draft.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

import '../../../helpers/fake_http.dart';
import '../../onboarding/onboarding_test_app.dart' show settle;
import '../civic_fakes.dart';

Finder key(String k) => find.byKey(Key(k));

void main() {
  late CivicHarness h;

  setUp(() {
    h = CivicHarness();
    h.geo.fix = position(30.0450, 31.2360);
  });

  Future<void> tap(WidgetTester tester, String k) async {
    await tester.ensureVisible(key(k));
    await tester.pump();
    await tester.tap(key(k));
    await settle(tester);
  }

  bool enabled(WidgetTester tester, String k) => tester.widget<CpButton>(key(k)).onPressed != null;

  Future<void> chooseRoads(WidgetTester tester) => tap(tester, 'category.ROADS_PAVEMENT');

  Future<void> shoot(WidgetTester tester, int n) async {
    for (var i = 0; i < n; i++) {
      await tap(tester, 'photos.take');
    }
  }

  /// Photos → location; waits for the GPS move + the 600 ms debounce.
  Future<void> toLocation(WidgetTester tester) async {
    await tap(tester, 'photos.continue');
    await tester.pump(const Duration(milliseconds: 650));
    await settle(tester);
  }

  ReportFlowState flow() => h.container.read(reportFlowControllerProvider);

  testWidgets('happy path: Roads → 3 photos (4th blocked) → GPS pin → landmark → submit → receipt ACCEPTED', (tester) async {
    await h.pump(tester);
    expect(find.text('Roads & pavement'), findsOneWidget);
    expect(find.text('Step 1 of 4'), findsOneWidget);

    await chooseRoads(tester);
    expect(find.text('Step 2 of 4'), findsOneWidget);
    expect(h.cameras, hasLength(1));

    await shoot(tester, 3);
    expect(find.text('3 of 3 photos'), findsOneWidget);
    expect(enabled(tester, 'photos.take'), isFalse, reason: '4th photo blocked');
    expect(enabled(tester, 'photos.gallery'), isFalse);
    expect(h.cameras, hasLength(1), reason: 'one camera for all three photos');
    expect(h.qualities, [80, 80, 80]);
    expect(h.files.deleted, ['cache/CAP1.jpg', 'cache/CAP2.jpg', 'cache/CAP3.jpg'], reason: 'raw files deleted after compression');

    await toLocation(tester);
    expect(h.cameras.single.disposed, isTrue, reason: 'camera released when the photos step is left');
    expect(h.map.moves.single, (lat: 30.0450, lng: 31.2360));
    expect(h.api.nearbyCalls, 1, reason: 'one check, at the GPS position (not at the Cairo default)');
    expect(h.api.requests.lastWhere((r) => r.path.endsWith('/nearby')).queryParameters['lat'], 30.0450);

    await tester.enterText(key('report.landmark'), 'Near the metro exit');
    await settle(tester);
    await tap(tester, 'location.continue');
    expect(find.text('Step 4 of 4'), findsOneWidget);

    await tap(tester, 'review.submit');
    expect(h.api.uploadUrlCounts, [3]);
    expect(h.api.storagePuts, hasLength(3));
    final body = h.api.submitBodies.single;
    expect(body['category_id'], 1);
    expect(body['landmark_text'], 'Near the metro exit');
    expect(body['location'], {'lat': 30.0450, 'lng': 31.2360});
    expect(h.location, Routes.receipt(receiptA));
    expect(find.text('Received'), findsOneWidget);
    expect(key('receipt.viewReport'), findsOneWidget);
    expect(find.textContaining('CP-7B1CDEAF'), findsOneWidget);
  });

  testWidgets('nearby match → sheet → "Upvote this report" → upvote body (upvote_ticket_id, no category_id)', (tester) async {
    h.api.nearbyMatch = {'ticket_id': ticketA, 'status': 'SUBMITTED', 'distance_m': 20.0, 'upvote_count': 4, 'photo_url': null};
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 1);
    await toLocation(tester);

    expect(key('nearby.sheet'), findsOneWidget);
    expect(key('nearby.placeholder'), findsOneWidget, reason: 'photo_url null → placeholder');
    expect(find.text('20 m away · 4 upvotes'), findsOneWidget);
    expect(find.text('Submitted'), findsOneWidget);
    await tap(tester, 'nearby.upvote');

    expect(key('review.upvote'), findsOneWidget);
    await tap(tester, 'review.submit');
    final body = h.api.submitBodies.single;
    expect(body['upvote_ticket_id'], ticketA);
    expect(body.containsKey('category_id'), isFalse);
    expect(body['media_keys'], hasLength(1));
  });

  testWidgets('"It\'s a different problem" → report body; the sheet is not offered again for that ticket', (tester) async {
    h.api.nearbyMatch = {'ticket_id': ticketA, 'status': 'TRIAGED', 'distance_m': 12.4, 'upvote_count': 1, 'photo_url': null};
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 1);
    await toLocation(tester);
    expect(find.textContaining('the same problem, we may still add it to the nearby report'), findsOneWidget);
    await tap(tester, 'nearby.different');
    expect(key('nearby.sheet'), findsNothing);

    // The map moves again: same match, no sheet.
    h.map.onIdle!((lat: 30.0451, lng: 31.2361));
    await tester.pump(const Duration(milliseconds: 650));
    await settle(tester);
    expect(h.api.nearbyCalls, 2);
    expect(key('nearby.sheet'), findsNothing);

    await tap(tester, 'location.continue');
    await tap(tester, 'review.submit');
    final body = h.api.submitBodies.single;
    expect(body['category_id'], 1);
    expect(body.containsKey('upvote_ticket_id'), isFalse);
  });

  testWidgets('§6 #10 (D6-3): with the nearby sheet open the SOS bar is visible and tappable → SOS', (tester) async {
    h.api.nearbyMatch = {'ticket_id': ticketA, 'status': 'SUBMITTED', 'distance_m': 20.0, 'upvote_count': 4, 'photo_url': null};
    await h.pump(tester, size: const Size(900, 1600)); // 360 × 640 dp: the smallest supported phone
    await chooseRoads(tester);
    await shoot(tester, 1);
    await toLocation(tester);

    expect(key('nearby.sheet'), findsOneWidget);
    expect(find.text('Emergency SOS'), findsWidgets);
    expect(key('nearby.sos').hitTestable(), findsOneWidget, reason: 'on screen and not covered by the barrier');
    await tester.tap(key('nearby.sos'));
    await settle(tester);

    expect(h.location, Routes.sos);
    expect(flow().dismissedNearbyId, isNull, reason: 'SOS is not an answer to the sheet');
    expect(flow().draft.upvoteTarget, isNull);
    expect(flow().draft.photos, hasLength(1), reason: 'the draft is kept behind SOS');
  });

  testWidgets('a failed nearby check never blocks the flow', (tester) async {
    h.api.nearbyReplies.add(FakeReply.problem(503, 'SERVICE_UNAVAILABLE', retryable: true));
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 1);
    await toLocation(tester);
    expect(key('nearby.sheet'), findsNothing);
    expect(enabled(tester, 'location.continue'), isTrue);
  });

  testWidgets('mock location is rejected with a message; the pin stays and the check runs there', (tester) async {
    h.geo.fix = position(30.1, 31.3, mocked: true);
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 1);
    await toLocation(tester);
    expect(find.textContaining('Turn off mock location'), findsOneWidget);
    expect(h.map.moves, isEmpty);
    expect(h.api.nearbyCalls, 1);
    expect(h.api.requests.lastWhere((r) => r.path.endsWith('/nearby')).queryParameters['lat'], 30.0444);
    expect(key('report.useMyLocation'), findsOneWidget);
  });

  testWidgets('pin outside Egypt → Continue disabled with a hint', (tester) async {
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 1);
    await toLocation(tester);
    h.map.onIdle!((lat: 51.5, lng: -0.12));
    await tester.pump(const Duration(milliseconds: 650));
    await settle(tester);
    expect(key('report.outsideEgypt'), findsOneWidget);
    expect(enabled(tester, 'location.continue'), isFalse);
  });

  testWidgets('category load error → CpErrorState → Try again loads the list', (tester) async {
    h.api.categoriesReplies.add(const FakeReply.offline());
    await h.pump(tester);
    expect(key('category.error'), findsOneWidget);
    await tester.tap(find.text('Try again'));
    await settle(tester);
    expect(key('category.ROADS_PAVEMENT'), findsOneWidget);
  });

  testWidgets('gallery photo is compressed and its temp copy deleted; too-large photo → "take it again"', (tester) async {
    await h.pump(tester);
    await chooseRoads(tester);
    await tap(tester, 'photos.gallery');
    expect(flow().draft.photos.single.fromGallery, isTrue);
    expect(h.files.deleted, ['cache/gallery1.jpg']);

    h.compressedSize = {80: 2000000, 70: 1500000, 60: 1048577};
    h.qualities.clear();
    await tap(tester, 'photos.take');
    expect(h.qualities, [80, 70, 60]);
    expect(find.text('Photo is too large, take it again.'), findsOneWidget);
    expect(flow().draft.photos, hasLength(1));
    expect(h.files.deleted, contains('cache/CAP1.jpg'));
  });

  testWidgets('back keeps the data; leaving with data asks to discard', (tester) async {
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 1);
    await tap(tester, 'report.back');
    expect(find.text('Step 1 of 4'), findsOneWidget);
    expect(flow().draft.photos, hasLength(1), reason: 'photos kept');
    await tap(tester, 'report.back');
    expect(key('report.discardDialog'), findsOneWidget);
    await tap(tester, 'report.discard');
    expect(h.location, Routes.home);
    expect(flow().draft.isEmpty, isTrue);
  });

  testWidgets('503 during submit: retry UI, then "Try again" succeeds with the same key and one upload', (tester) async {
    h.api.submitReplies.addAll(List.generate(4, (_) => FakeReply.problem(503, 'INTAKE_UNAVAILABLE', retryable: true)));
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 2);
    await toLocation(tester);
    await tap(tester, 'location.continue');
    await tap(tester, 'review.submit');

    expect(h.sleeps, [const Duration(seconds: 2), const Duration(seconds: 4), const Duration(seconds: 8)]);
    // §6 #11: the server answered 503 INTAKE_UNAVAILABLE — not the connection text.
    expect(find.textContaining('Reporting is temporarily unavailable'), findsOneWidget);
    expect(find.textContaining('Check your connection'), findsNothing);
    expect(find.text('Try again'), findsOneWidget);
    await tap(tester, 'review.submit');

    expect(h.location, Routes.receipt(receiptA));
    expect(h.api.submitKeys, hasLength(5));
    expect(h.api.submitKeys.toSet(), hasLength(1));
    expect(h.api.uploadUrlCounts, [2]);
    expect(h.api.storagePuts, hasLength(2));
  });

  testWidgets('§6 #11: a network error keeps the connection text (not "temporarily unavailable")', (tester) async {
    h.api.submitReplies.addAll(List.generate(4, (_) => const FakeReply.offline()));
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 1);
    await toLocation(tester);
    await tap(tester, 'location.continue');
    await tap(tester, 'review.submit');

    expect(find.textContaining('Check your connection and try again'), findsOneWidget);
    expect(find.textContaining('Reporting is temporarily unavailable'), findsNothing);
    expect(enabled(tester, 'review.submit'), isTrue, reason: 'no Retry-After → no wait');
  });

  testWidgets('§6 #9: after Retry-After, "Try again" is disabled while "Please wait N s" shows, then enables', (tester) async {
    h.api.submitReplies.addAll(List.generate(4, (_) => FakeCivicApi.intakeUnavailable())); // Retry-After: 5
    final hold = Completer<void>();
    // The 3 back-offs run at once; the 4th sleep is the "wait N s" hold.
    h.onSleep = (n) async {
      if (n > 3) await hold.future;
    };
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 1);
    await toLocation(tester);
    await tap(tester, 'location.continue');
    await tap(tester, 'review.submit');

    expect(h.sleeps.last, const Duration(seconds: 5), reason: 'held for exactly Retry-After');
    expect(find.text('Please wait 5 s before trying again.'), findsOneWidget);
    expect(find.text('Try again'), findsOneWidget);
    expect(enabled(tester, 'review.submit'), isFalse);
    await tester.tap(key('review.submit'), warnIfMissed: false);
    await settle(tester);
    expect(h.api.submitKeys, hasLength(4), reason: 'a tap during the wait sends nothing');

    hold.complete();
    await settle(tester);
    expect(enabled(tester, 'review.submit'), isTrue);
    expect(find.text('Please wait 5 s before trying again.'), findsNothing);
    expect(find.textContaining('Reporting is temporarily unavailable'), findsOneWidget);

    await tap(tester, 'review.submit');
    expect(h.location, Routes.receipt(receiptA));
    expect(h.api.submitKeys.toSet(), hasLength(1), reason: 'same Idempotency-Key');
  });

  testWidgets('403 KYC_REQUIRED → onboarding', (tester) async {
    h.api.submitReplies.add(FakeReply.problem(403, 'KYC_REQUIRED'));
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 1);
    await toLocation(tester);
    await tap(tester, 'location.continue');
    await tap(tester, 'review.submit');
    expect(h.location, Routes.onboarding);
  });

  testWidgets('422 field errors are listed in plain words', (tester) async {
    h.api.submitReplies.add(
      FakeReply.problem(
        422,
        'VALIDATION_FAILED',
        extra: {
          'errors': [
            {'field': 'landmark_text', 'code': 'TOO_LONG', 'message': 'x'},
          ],
        },
      ),
    );
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 1);
    await toLocation(tester);
    await tap(tester, 'location.continue');
    await tap(tester, 'review.submit');
    expect(find.text('The landmark'), findsOneWidget);
  });

  testWidgets('photos step fits a 360 dp phone with three photos (no overflow)', (tester) async {
    await h.pump(tester, size: const Size(900, 2000));
    await chooseRoads(tester);
    await shoot(tester, 3);
    expect(tester.takeException(), isNull);
    final tile = tester.getSize(find.byType(CpPhotoCaptureTile).first);
    expect(tile.width, lessThan(112));
  });

  testWidgets('AC3: no URL, storage key, token, idempotency key or coordinate in any log line', (tester) async {
    final printed = <String>[];
    final original = debugPrint;
    debugPrint = (message, {wrapWidth}) => printed.add(message ?? '');
    addTearDown(() => debugPrint = original);

    h.api.nearbyMatch = {'ticket_id': ticketA, 'status': 'SUBMITTED', 'distance_m': 20.0, 'upvote_count': 4, 'photo_url': null};
    h.api.storageReplies.add(const FakeReply(403, '', contentType: 'application/xml'));
    h.api.submitReplies.add(FakeCivicApi.intakeUnavailable());
    await h.pump(tester);
    await chooseRoads(tester);
    await shoot(tester, 2);
    await toLocation(tester);
    await tap(tester, 'nearby.different');
    await tap(tester, 'location.continue');
    await tap(tester, 'review.submit');
    expect(h.location, Routes.receipt(receiptA));

    final lines = [...h.httpLogs, ...printed];
    expect(h.httpLogs, contains('HTTP GET /api/civic/tickets/nearby → 200'));
    expect(h.httpLogs, contains('HTTP GET /api/civic/receipts/{id} → 200'));
    final all = lines.join('\n');
    for (final secret in [
      'http://',
      'X-Amz',
      'uploads/',
      citizenSub,
      receiptA,
      ticketA,
      ...h.api.submitKeys,
      '30.04',
      '31.23',
      'lat=',
      'Bearer',
      'Near the metro',
    ]) {
      expect(all, isNot(contains(secret)), reason: 'leaked "$secret"');
    }
    expect(flow().draft.kind, ReportKind.report);
  });

  for (final locale in [const Locale('en'), const Locale('ar')]) {
    testWidgets('category chevrons point forward in ${locale.languageCode} (P4-06 R5: caretRight, Phosphor mirrors it in RTL)', (
      tester,
    ) async {
      await h.pump(tester, locale: locale);
      // caretLeft in RTL would be mirrored again by matchTextDirection and point backwards.
      expect(find.byIcon(PhosphorIconsRegular.caretRight), findsNWidgets(h.api.categories.length));
      expect(find.byIcon(PhosphorIconsRegular.caretLeft), findsNothing);
    });
  }
}
