import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/fake_http.dart';
import '../../onboarding/onboarding_test_app.dart' show settle;
import '../civic_fakes.dart';

Finder key(String k) => find.byKey(Key(k));

void main() {
  late CivicHarness h;

  setUp(() => h = CivicHarness());

  FakeReply receipt(String status, {String? ticketId, String? failureCode}) =>
      FakeReply.json(200, FakeCivicApi.receiptJson(status, ticketId: ticketId, failureCode: failureCode));

  testWidgets('QUEUED → tracker "Sending…" with the receipt id in mono; ACCEPTED → "Received" + View report', (tester) async {
    h.api.receiptReplies.add(receipt('QUEUED'));
    await h.pump(tester, initial: Routes.receipt(receiptA));
    expect(find.text('Sending…'), findsOneWidget);
    expect(find.text(receiptA), findsOneWidget);
    expect(key('receipt.queued'), findsOneWidget);

    await settleFor(tester, const Duration(seconds: 2));
    expect(h.api.receiptCalls, 2);
    expect(find.text('Received'), findsOneWidget);
    expect(find.text('Your report CP-7B1CDEAF is now open.'), findsOneWidget);
    await tester.tap(key('receipt.viewReport'));
    await settle(tester);
    expect(h.location, Routes.ticket(ticketA));
  });

  testWidgets('MERGED → "Added as upvote"', (tester) async {
    h.api.receiptReplies.add(receipt('MERGED', ticketId: ticketB));
    await h.pump(tester, initial: Routes.receipt(receiptA));
    expect(find.text('Added as upvote'), findsOneWidget);
    expect(find.text('Your report was added to CP-8C2D0000 as an upvote.'), findsOneWidget);
  });

  const failures = {
    'MEDIA_MISSING': "Your photos didn't upload completely. Please take them again.",
    'CATEGORY_INACTIVE': 'This problem type is no longer available. Please choose another one.',
    'UPVOTE_TARGET_CLOSED': 'The report you supported is already closed. You can send yours as a new report.',
    'INTAKE_FAILED': "We couldn't process your report. Please try again.",
  };
  for (final MapEntry(key: code, value: text) in failures.entries) {
    testWidgets('FAILED $code → plain-language text + Try again', (tester) async {
      h.api.receiptReplies.add(receipt('FAILED', failureCode: code));
      await h.pump(tester, initial: Routes.receipt(receiptA));
      expect(find.text('Not sent'), findsOneWidget);
      expect(find.text(text), findsOneWidget);
      expect(key('receipt.tryAgain'), findsOneWidget);
      expect(find.textContaining(code), findsNothing, reason: 'never the raw code');
    });
  }

  testWidgets('FAILED MEDIA_MISSING → Try again reopens the flow: category, pin, landmark kept; photos re-taken', (tester) async {
    h.geo.fix = position(30.0450, 31.2360);
    h.api.receiptStatus = 'FAILED';
    h.api.receiptReplies.add(receipt('FAILED', failureCode: 'MEDIA_MISSING'));
    await h.pump(tester);
    await tester.tap(key('category.ROADS_PAVEMENT'));
    await settle(tester);
    await tester.tap(key('photos.take'));
    await settle(tester);
    await tester.tap(key('photos.continue'));
    await tester.pump(const Duration(milliseconds: 650));
    await settle(tester);
    await tester.enterText(key('report.landmark'), 'By the kiosk');
    await settle(tester);
    await tester.tap(key('location.continue'));
    await settle(tester);
    await tester.ensureVisible(key('review.submit'));
    await tester.tap(key('review.submit'));
    await settle(tester);
    expect(h.location, Routes.receipt(receiptA));

    await tester.tap(key('receipt.tryAgain'));
    await settle(tester);
    expect(h.location, Routes.report);
    final flow = h.container.read(reportFlowControllerProvider);
    expect(flow.step, ReportStep.photos);
    expect(flow.draft.category?.code, 'ROADS_PAVEMENT');
    expect(flow.draft.landmark, 'By the kiosk');
    expect(flow.draft.location?.lat, 30.0450);
    expect(flow.draft.photos, isEmpty);
    expect(flow.session, isNull, reason: 'a new submission → a new key');
  });

  testWidgets('404 RECEIPT_NOT_FOUND → "Check My reports", polling stops', (tester) async {
    h.api.receiptReplies.add(FakeReply.problem(404, 'RECEIPT_NOT_FOUND'));
    await h.pump(tester, initial: Routes.receipt(receiptA));
    expect(key('receipt.gone'), findsOneWidget);
    await settleFor(tester, const Duration(seconds: 10));
    expect(h.api.receiptCalls, 1);
    await tester.tap(key('receipt.myReports'));
    await settle(tester);
    expect(h.location, Routes.tickets);
  });

  testWidgets('a REPORT_* push re-polls at once', (tester) async {
    h.api.receiptReplies.addAll([receipt('QUEUED'), receipt('QUEUED')]);
    await h.pump(tester, initial: Routes.receipt(receiptA));
    expect(h.api.receiptCalls, 1);
    h.pushes.add(const PushEvent(template: PushTemplate.reportAccepted, opened: false, ticketId: ticketA));
    await settle(tester); // 500 ms of fake time: well before the 2 s poll
    expect(h.api.receiptCalls, 2);
    expect(find.text('Received'), findsNothing, reason: 'the second answer was still QUEUED');
  });

  testWidgets('leaving the screen stops polling', (tester) async {
    h.api.receiptStatus = 'QUEUED';
    await h.pump(tester, initial: Routes.receipt(receiptA));
    await settleFor(tester, const Duration(seconds: 4));
    final calls = h.api.receiptCalls;
    expect(calls, greaterThanOrEqualTo(2));
    h.router.go(Routes.home);
    await settle(tester);
    await settleFor(tester, const Duration(seconds: 20));
    expect(h.api.receiptCalls, calls);
  });

  testWidgets('Arabic: receipt screen is right-to-left with Arabic labels', (tester) async {
    h.api.receiptReplies.add(receipt('ACCEPTED', ticketId: ticketA));
    await h.pump(tester, initial: Routes.receipt(receiptA), locale: const Locale('ar'));
    expect(Directionality.of(tester.element(key('receipt.badge'))), TextDirection.rtl);
    expect(find.text('تم الاستلام'), findsOneWidget);
    expect(find.text('عرض البلاغ'), findsOneWidget);
    expect(find.text(receiptA), findsOneWidget, reason: 'the id stays as-is');
    expect(tester.takeException(), isNull);
  });
}
