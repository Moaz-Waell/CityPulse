import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../helpers/fake_http.dart';
import '../civic_report/civic_fakes.dart';
import '../onboarding/onboarding_test_app.dart' show settle;

Finder key(String k) => find.byKey(Key(k));

String id(int i) => '${i.toRadixString(16).padLeft(8, '0')}-0000-4000-8000-000000000000';

void main() {
  late CivicHarness h;

  setUp(() => h = CivicHarness());

  FakeReply page(List<Map<String, Object?>> items, String? next) => FakeReply.json(200, {'items': items, 'next_cursor': next});

  testWidgets('rows: category, ticket_ref, status badge, Reported / Upvoted chip, relative time, upvotes', (tester) async {
    h.api.mineReplies.add(
      page([
        FakeCivicApi.mineItem(ticketA, createdAt: DateTime.utc(2026, 12, 7, 11, 55)),
        FakeCivicApi.mineItem(ticketB, status: 'IN_PROGRESS', source: 'UPVOTE', upvotes: 3, createdAt: DateTime.utc(2026, 12, 5, 12)),
      ], null),
    );
    await h.pump(tester, initial: Routes.tickets);
    expect(find.text('Roads & pavement'), findsNWidgets(2));
    expect(find.text('CP-7B1CDEAF'), findsOneWidget);
    expect(find.text('Submitted'), findsOneWidget);
    expect(find.text('In progress'), findsOneWidget);
    expect(find.text('Reported'), findsOneWidget);
    expect(find.text('Upvoted'), findsOneWidget);
    expect(find.text('5 min ago · No upvotes'), findsOneWidget);
    expect(find.text('2 days ago · 3 upvotes'), findsOneWidget);

    await tester.tap(key('ticket.$ticketA'));
    await settle(tester);
    expect(h.location, Routes.ticket(ticketA));
  });

  testWidgets('infinite scroll: next_cursor loads the next page once; null ends it', (tester) async {
    h.api.mineReplies.addAll([
      page([for (var i = 1; i <= 20; i++) FakeCivicApi.mineItem(id(i))], 'CURSOR-2'),
      page([for (var i = 21; i <= 25; i++) FakeCivicApi.mineItem(id(i))], null),
    ]);
    await h.pump(tester, initial: Routes.tickets);
    expect(h.api.mineCursors, [null]);
    await tester.drag(key('tickets.list'), const Offset(0, -6000));
    await settle(tester);
    expect(h.api.mineCursors, [null, 'CURSOR-2']);
    await tester.drag(key('tickets.list'), const Offset(0, -6000));
    await settle(tester);
    expect(h.api.mineCalls, 2, reason: 'no request after the last page');
    expect(find.text(ticketRefOf(25)), findsOneWidget);
  });

  testWidgets('empty → CpEmptyState with "Report a problem"', (tester) async {
    await h.pump(tester, initial: Routes.tickets);
    expect(key('tickets.empty'), findsOneWidget);
    await tester.tap(find.text('Report a problem'));
    await settle(tester);
    expect(h.location, Routes.report);
  });

  testWidgets('pull to refresh and a REPORT_* push reload the first page', (tester) async {
    await h.pump(tester, initial: Routes.tickets);
    expect(h.api.mineCalls, 1);
    h.pushes.add(const PushEvent(template: PushTemplate.reportMerged, opened: false, ticketId: ticketA));
    await settle(tester);
    expect(h.api.mineCalls, 2);
    await tester.fling(find.byType(Scrollable).first, const Offset(0, 600), 1000);
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));
    await settle(tester);
    expect(h.api.mineCalls, 3);
  });

  testWidgets('Arabic: My reports list is right-to-left (dates use the Arabic locale)', (tester) async {
    h.api.mineReplies.add(page([FakeCivicApi.mineItem(ticketA, createdAt: DateTime.utc(2026, 11, 1, 8))], null));
    await h.pump(tester, initial: Routes.tickets, locale: const Locale('ar'));
    expect(Directionality.of(tester.element(key('ticket.$ticketA'))), TextDirection.rtl);
    expect(find.text('بلاغاتي'), findsOneWidget);
    expect(find.text('مُبلّغ'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  group('detail', () {
    testWidgets('photos, status, map pin, history; a broken photo refetches the detail once', (tester) async {
      await h.pump(tester, initial: Routes.ticket(ticketA));
      expect(key('ticket.photos'), findsOneWidget);
      expect(key('ticket.status'), findsOneWidget);
      expect(key('fake.ticketMap'), findsOneWidget);
      expect(find.text('History'), findsOneWidget);
      expect(find.text('CP-7B1CDEAF'), findsOneWidget);
      // Network images fail under flutter_test (HTTP 400): like an expired presigned URL.
      await settle(tester);
      await settle(tester);
      expect(h.api.detailCalls, 2, reason: 'one refetch for fresh URLs, not a loop');
    });

    testWidgets('404 TICKET_NOT_FOUND → friendly not-found', (tester) async {
      h.api.detailReplies.add(FakeReply.problem(404, 'TICKET_NOT_FOUND'));
      await h.pump(tester, initial: Routes.ticket(ticketA));
      expect(key('ticket.notFound'), findsOneWidget);
      expect(find.text('Report not found'), findsOneWidget);
      await tester.tap(find.text('Back to My reports'));
      await settle(tester);
      expect(h.location, Routes.tickets);
    });
  });
}

String ticketRefOf(int i) => 'CP-${i.toRadixString(16).padLeft(8, '0').toUpperCase()}';
