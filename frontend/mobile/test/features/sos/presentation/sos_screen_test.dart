import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_catalog.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

import '../sos_fakes.dart';
import '../sos_harness.dart';

const ValueKey<String> _panel = ValueKey('direct-dial-panel');

void main() {
  testWidgets('panic hold 1 s → UNCLASSIFIED sent → status screen', (tester) async {
    final h = SosHarness();
    await h.pump(tester);
    await holdPanic(tester);
    await tester.pump();
    await tester.pump();
    expect(h.repo.sentRequests.single.branch, SosBranch.unclassified);
    expect(h.repo.sentRequests.single.subType, isNull);
    expect(h.location, Routes.sosAlert(alertId));
    expect(find.byKey(const ValueKey('sos-status')), findsOneWidget);
    await h.finish(tester);
  });

  testWidgets('a short press does not send', (tester) async {
    final h = SosHarness();
    await h.pump(tester);
    final g = await tester.startGesture(tester.getCenter(find.byKey(const ValueKey('cp-panic-circle'))));
    await tester.pump(const Duration(milliseconds: 400));
    await g.up();
    await tester.pump(const Duration(seconds: 2));
    expect(h.repo.sentRequests, isEmpty);
    await h.finish(tester);
  });

  testWidgets('branch tile + sub-option = 2 taps → POLICE / TRAFFIC_ACCIDENT', (tester) async {
    final h = SosHarness();
    await h.pump(tester);
    await tester.tap(find.byKey(const ValueKey('sos-branch-POLICE')));
    await tester.pumpAndSettle();
    expect(find.text('Traffic accident'), findsOneWidget);
    expect(find.text('Public disturbance'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('sos-subtype-TRAFFIC_ACCIDENT')));
    await tester.pumpAndSettle();
    expect(h.repo.sentRequests.single.branch, SosBranch.police);
    expect(h.repo.sentRequests.single.subType, SosSubType.trafficAccident);
    expect(h.location, Routes.sosAlert(alertId));
    await h.finish(tester);
  });

  testWidgets('no answer within 3 s → direct-dial panel at once; the same SOS still lands and the screen switches', (tester) async {
    final h = SosHarness();
    final pending = Completer<SosReceipt>();
    h.repo.sendReplies.add(pending);
    await h.pump(tester);
    await holdPanic(tester);
    expect(find.byKey(_panel), findsNothing);
    await tester.pump(const Duration(seconds: 3));
    expect(find.byKey(_panel), findsOneWidget);
    expect(find.text('We keep trying to send your SOS.'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('direct-dial-122')));
    await tester.pump();
    expect(h.dialed, ['122']);
    pending.complete(receipt());
    await tester.pump();
    await tester.pump();
    expect(h.location, Routes.sosAlert(alertId));
    expect(h.repo.sentRequests, hasLength(1));
    await h.finish(tester);
  });

  testWidgets('tracking starts with the 201 even when the SOS screen is gone (e.g. the citizen is in the dialer)', (tester) async {
    final h = SosHarness();
    h.repo.activeReplies.add(null); // the SOS screen's re-attach check: 204
    h.repo.defaultActive = active(); // later reads: the new alert is active
    final pending = Completer<SosReceipt>();
    h.repo.sendReplies.add(pending);
    await h.pump(tester);
    await holdPanic(tester);
    h.router.go(Routes.home);
    await tester.pumpAndSettle();
    expect(find.text('HOME'), findsOneWidget);
    expect(h.connections, isEmpty);
    pending.complete(receipt());
    await tester.pump();
    await tester.pump();
    expect(h.location, Routes.home, reason: 'no screen pushed while away');
    expect(h.connections, hasLength(1), reason: 'the track socket opened at once');
    expect(h.sent.first['type'], 'auth');
    await h.finish(tester);
  });

  testWidgets('503 → direct dial at once, retried with the same key until 201', (tester) async {
    final h = SosHarness();
    h.repo.sendReplies.addAll([problem(503, SosProblemCodes.unavailable, retryAfter: 5), const Problem.network()]);
    await h.pump(tester);
    await holdPanic(tester);
    await tester.pump();
    expect(find.byKey(_panel), findsOneWidget);
    expect(find.textContaining('Trying again in 5 s'), findsOneWidget);
    await tester.pump(const Duration(seconds: 5));
    await tester.pump(const Duration(seconds: 3)); // back-off 2 s + up to 20 % jitter
    await tester.pump();
    expect(h.repo.sentKeys, ['key-1', 'key-1', 'key-1']);
    expect(h.location, Routes.sosAlert(alertId));
    await h.finish(tester);
  });

  testWidgets('location allowed → GPS warms up while the screen is open (a fresh fix is ready for the hold); stopped on leave', (
    tester,
  ) async {
    final h = SosHarness();
    h.repo.activeReplies.add(null);
    await h.pump(tester);
    await tester.pump();
    expect(h.fixes.warmUps, 1);
    expect(h.fixes.warmStops, 0);
    h.router.go(Routes.home);
    await tester.pumpAndSettle();
    expect(h.fixes.warmStops, 1);
    await h.finish(tester);
  });

  testWidgets('location refused → no warm-up', (tester) async {
    final h = SosHarness()..locationPermission = false;
    await h.pump(tester);
    await tester.pump();
    expect(h.fixes.warmUps, 0);
    await h.finish(tester);
  });

  testWidgets('every permission denied: the panic still works — direct dial at once, the SOS waits for a fix', (tester) async {
    final h = SosHarness()
      ..locationPermission = false
      ..service.location = false;
    h.fixes
      ..last = null
      ..freshFix = null;
    await h.pump(tester);
    expect(find.byKey(const ValueKey('sos-location-off')), findsOneWidget);
    await holdPanic(tester);
    await tester.pump();
    expect(find.byKey(_panel), findsOneWidget);
    expect(find.text('Waiting for GPS. Your SOS goes out as soon as your location is found.'), findsOneWidget);
    expect(h.repo.sentRequests, isEmpty, reason: 'never a made-up location');
    expect(h.service.calls, isNot(contains('start')), reason: 'no service without location permission');
    // Location comes back (e.g. allowed in settings): the SOS goes out.
    h.fixes.laterFixes.add(fix());
    await tester.pump(const Duration(seconds: 2));
    await tester.pump();
    await tester.pump();
    expect(h.repo.sentRequests, hasLength(1));
    expect(h.location, Routes.sosAlert(alertId));
    await h.finish(tester);
  });

  testWidgets('notification permission is asked after the POST went out, and the send does not wait for it', (tester) async {
    final h = SosHarness();
    final pending = Completer<SosReceipt>();
    h.repo.sendReplies.add(pending);
    await h.pump(tester);
    await holdPanic(tester);
    await tester.pump();
    expect(h.repo.sentRequests, hasLength(1));
    expect(h.service.calls, contains('notification'));
    expect(h.service.notificationAnswer.isCompleted, isFalse, reason: 'the dialog is still open');
    pending.complete(receipt());
    await tester.pump();
    await tester.pump();
    expect(h.location, Routes.sosAlert(alertId));
    await h.finish(tester);
  });

  testWidgets('mock location never blocks an SOS', (tester) async {
    final h = SosHarness();
    h.fixes.last = fix(mocked: true, at: DateTime.now().toUtc());
    await h.pump(tester);
    await holdPanic(tester);
    await tester.pump();
    await tester.pump();
    expect(h.repo.sentRequests, hasLength(1));
    expect(h.location, Routes.sosAlert(alertId));
    await h.finish(tester);
  });

  testWidgets('refusal (403) keeps the direct-dial panel with the reason', (tester) async {
    final h = SosHarness();
    h.repo.sendReplies.add(problem(403, ProblemCodes.authRoleForbidden));
    await h.pump(tester);
    await holdPanic(tester);
    await tester.pump();
    expect(find.byKey(_panel), findsOneWidget);
    expect(find.textContaining('Your SOS could not be sent.'), findsOneWidget);
    expect(h.location, Routes.sos);
    await h.finish(tester);
  });

  testWidgets('open /sos with an active alert → re-attach to its status screen (R1)', (tester) async {
    final h = SosHarness();
    h.repo.activeReplies.addAll([active(), active()]);
    await h.pump(tester);
    await tester.pump();
    await tester.pump();
    expect(h.location, Routes.sosAlert(alertId));
    expect(h.repo.sentRequests, isEmpty);
    await h.finish(tester);
  });

  testWidgets('/mine/active down: the SOS screen stays usable', (tester) async {
    final h = SosHarness();
    h.repo.activeReplies.add(problem(503, SosProblemCodes.unavailable));
    await h.pump(tester);
    await tester.pump();
    expect(h.location, Routes.sos);
    expect(find.byKey(const ValueKey('sos-panic')), findsOneWidget);
    await h.finish(tester);
  });

  testWidgets('SOS actions are ≥ 64 dp and labelled for TalkBack', (tester) async {
    final h = SosHarness();
    final semantics = tester.ensureSemantics();
    await h.pump(tester);
    for (final b in SosBranch.tiles) {
      expect(tester.getSize(find.byKey(ValueKey('sos-branch-${b.wire}'))).height, greaterThanOrEqualTo(64));
    }
    expect(find.bySemanticsLabel(RegExp('Immediate SOS')), findsOneWidget);
    expect(find.bySemanticsLabel('Police'), findsOneWidget);
    semantics.dispose();
    await h.finish(tester);
  });

  testWidgets('direct-dial buttons are 64 dp', (tester) async {
    final h = SosHarness();
    h.repo.sendReplies.add(problem(403, ProblemCodes.authRoleForbidden)); // refusal: panel stays, no retry timer
    await h.pump(tester);
    await holdPanic(tester);
    await tester.pump();
    for (final n in ['122', '123', '180']) {
      expect(tester.getSize(find.byKey(ValueKey('direct-dial-$n'))).height, greaterThanOrEqualTo(64));
    }
    await h.finish(tester);
  });

  testWidgets('Arabic: RTL layout and Arabic strings', (tester) async {
    final h = SosHarness();
    await h.pump(tester, locale: const Locale('ar'));
    expect(Directionality.of(tester.element(find.byKey(const ValueKey('sos-screen')))), TextDirection.rtl);
    expect(find.text('اضغط مطولًا على الزر الأحمر، أو اختر ما حدث.'), findsOneWidget);
    await h.finish(tester);
  });

  for (final locale in [const Locale('en'), const Locale('ar')]) {
    testWidgets('branch chevrons point forward in ${locale.languageCode} (Phosphor mirrors caretRight itself in RTL)', (tester) async {
      final h = SosHarness();
      await h.pump(tester, locale: locale);
      // caretLeft in RTL would be mirrored again by matchTextDirection and point backwards.
      expect(find.byIcon(PhosphorIcons.caretRight), findsNWidgets(3));
      expect(find.byIcon(PhosphorIcons.caretLeft), findsNothing);
      await h.finish(tester);
    });
  }
}
