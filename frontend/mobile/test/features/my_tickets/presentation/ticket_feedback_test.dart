import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/fake_http.dart';
import '../feedback_harness.dart';

void main() {
  late FeedbackHarness h;
  setUp(() => h = FeedbackHarness());

  group('detail (R1)', () {
    testWidgets('reporter + RESOLVED: before/after, banner, Confirm & rate and Dispute', (tester) async {
      await h.pump(tester);
      expect(key('ticket.beforeAfter'), findsOneWidget);
      expect(key('ticket.photos'), findsNothing, reason: 'before/after replaces the plain carousel');
      expect(find.text('The city says this is fixed. Is it?'), findsOneWidget);
      expect(key('feedback.confirm'), findsOneWidget);
      expect(key('feedback.dispute'), findsOneWidget);
      expect(find.text('Fixed – confirm?'), findsWidgets);
    });

    testWidgets('upvoter: no actions, "You\'re following this report"', (tester) async {
      h.api.source = 'UPVOTE';
      await h.pump(tester);
      expect(key('feedback.actions'), findsNothing);
      expect(key('feedback.following'), findsOneWidget);
      expect(find.text("You're following this report"), findsOneWidget);
      expect(key('ticket.beforeAfter'), findsOneWidget, reason: 'everyone sees the repair photos');
    });

    testWidgets('reporter in any other status: no actions; every status renders its badge', (tester) async {
      for (final status in TicketStatuses.all.where((s) => s != TicketStatuses.resolved)) {
        h = FeedbackHarness();
        h.api.detailStatus = status;
        await h.pump(tester);
        expect(key('feedback.actions'), findsNothing, reason: status);
        expect(tester.widget<CpStatusBadge>(key('ticket.status')), isNotNull, reason: status);
      }
    });

    testWidgets('Disputed shows the orange DISPUTED_ESCALATED badge', (tester) async {
      h.api.detailStatus = 'DISPUTED_ESCALATED';
      await h.pump(tester);
      expect(tester.widget<CpStatusBadge>(key('ticket.status')).status, CpStatus.disputedEscalated);
      expect(find.text('Disputed'), findsWidgets);
    });

    testWidgets('no COMPLETION photo: the plain photo carousel, no before/after', (tester) async {
      h.api.withCompletion = false;
      h.api.detailStatus = 'IN_PROGRESS';
      await h.pump(tester);
      expect(key('ticket.beforeAfter'), findsNothing);
      expect(key('ticket.photos'), findsOneWidget);
    });

    testWidgets('a foreground TICKET_* push for this ticket reloads it', (tester) async {
      await h.pump(tester);
      final before = h.api.detailCalls;
      h.civic.pushes.add(const PushEvent(template: PushTemplate.ticketUpdated, opened: false, ticketId: ticketA));
      await settle(tester);
      expect(h.api.detailCalls, greaterThan(before));
    });

    testWidgets('Arabic: actions are right-to-left', (tester) async {
      await h.pump(tester, locale: const Locale('ar'));
      expect(find.text('تأكيد وتقييم'), findsOneWidget);
      expect(Directionality.of(tester.element(key('feedback.actions'))), TextDirection.rtl);
      expect(tester.takeException(), isNull);
    });
  });

  group('confirm & rate (R2)', () {
    Future<void> openSheet(WidgetTester tester) async {
      await h.pump(tester);
      await tester.tap(key('feedback.confirm'));
      await settle(tester);
      expect(key('confirm.sheet'), findsOneWidget);
    }

    Future<void> rate(WidgetTester tester, int speed, int quality) async {
      await tester.tap(find.descendant(of: key('rating.speed'), matching: key('star.$speed')));
      await tester.tap(find.descendant(of: key('rating.quality'), matching: key('star.$quality')));
      await tester.pump();
    }

    testWidgets('both ratings required: Send without them sends nothing', (tester) async {
      await openSheet(tester);
      await tester.tap(key('confirm.send'));
      await settle(tester);
      expect(find.text('Choose 1 to 5 stars'), findsNWidgets(2));
      expect(h.api.confirmBodies, isEmpty);
    });

    testWidgets('5/4 + comment → 201 → sheet closes, toast, detail reloads to CLOSED_VERIFIED', (tester) async {
      await openSheet(tester);
      await rate(tester, 5, 4);
      await tester.enterText(key('confirm.comment'), '  Quick and clean  ');
      final detailsBefore = h.api.detailCalls;
      h.api.detailStatus = 'CLOSED_VERIFIED';
      await tester.tap(key('confirm.send'));
      await settle(tester);
      expect(h.api.confirmBodies.single, {'speed_rating': 5, 'quality_rating': 4, 'comment': 'Quick and clean'});
      expect(key('confirm.sheet'), findsNothing);
      expect(find.text('Thanks — your rating was sent'), findsOneWidget);
      expect(h.api.detailCalls, greaterThan(detailsBefore));
      expect(find.text('Closed · verified'), findsWidgets);
      expect(key('feedback.actions'), findsNothing);
    });

    testWidgets('double tap: one request', (tester) async {
      h.api.confirmReplies.add(
        FakeReply.json(201, h.api.feedbackDetail(ticketA, status: 'CLOSED_VERIFIED'), delay: const Duration(milliseconds: 200)),
      );
      await openSheet(tester);
      await rate(tester, 3, 3);
      await tester.tap(key('confirm.send'));
      await tester.pump();
      await tester.tap(key('confirm.send'), warnIfMissed: false);
      await tester.pump();
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 300)));
      await settle(tester);
      expect(h.api.confirmBodies, hasLength(1));
    });

    testWidgets('NOT_TICKET_REPORTER → actions hidden + plain message', (tester) async {
      h.api.confirmReplies.add(FakeReply.problem(403, 'NOT_TICKET_REPORTER'));
      await openSheet(tester);
      await rate(tester, 2, 2);
      await tester.tap(key('confirm.send'));
      await settle(tester);
      expect(key('feedback.actions'), findsNothing);
      expect(find.text('Only the person who reported this can confirm or dispute it'), findsWidgets);
    });

    testWidgets('TICKET_INVALID_TRANSITION → reload + "This ticket was already updated"', (tester) async {
      h.api.confirmReplies.add(FakeReply.problem(409, 'TICKET_INVALID_TRANSITION', extra: {'current_status': 'CLOSED_AUTO'}));
      await openSheet(tester);
      await rate(tester, 2, 2);
      final before = h.api.detailCalls;
      h.api.detailStatus = 'CLOSED_AUTO';
      await tester.tap(key('confirm.send'));
      await settle(tester);
      expect(find.text('This ticket was already updated'), findsOneWidget);
      expect(h.api.detailCalls, greaterThan(before));
      expect(key('feedback.actions'), findsNothing);
    });

    testWidgets('503 → "Wait N s", then resends the same body', (tester) async {
      h.api.confirmReplies.add(FakeReply.problem(503, 'SERVICE_UNAVAILABLE', retryable: true, headers: const {'Retry-After': '5'}));
      await openSheet(tester);
      await rate(tester, 4, 5);
      await tester.tap(key('confirm.send'));
      await settle(tester);
      expect(h.sleeps, [const Duration(seconds: 5)]);
      expect(h.api.confirmBodies, hasLength(2));
      expect(h.api.confirmBodies.last, h.api.confirmBodies.first);
      expect(find.text('Thanks — your rating was sent'), findsOneWidget);
    });

    testWidgets('422 comment → error under the comment field', (tester) async {
      h.api.confirmReplies.add(
        FakeReply.problem(
          422,
          'VALIDATION_FAILED',
          extra: {
            'errors': [
              {'field': 'comment', 'code': 'VALIDATION_FAILED', 'message': 'too long'},
            ],
          },
        ),
      );
      await openSheet(tester);
      await rate(tester, 4, 5);
      await tester.tap(key('confirm.send'));
      await settle(tester);
      expect(key('confirm.sheet'), findsOneWidget);
      expect(find.text('Use 500 characters or fewer.'), findsOneWidget);
    });
  });

  group('dispute (R3)', () {
    Future<void> toCamera(WidgetTester tester) async {
      await h.pump(tester);
      await tester.tap(key('feedback.dispute'));
      await settle(tester);
      expect(h.location, Routes.ticketDispute(ticketA));
      await tester.enterText(key('dispute.reason'), ' The hole is back after one day ');
      await tester.tap(key('dispute.next'));
      await settle(tester);
      expect(key('dispute.camera'), findsOneWidget);
    }

    Future<void> shoot(WidgetTester tester) async {
      await tester.tap(key('dispute.shutter'));
      await settle(tester);
      expect(key('dispute.review'), findsOneWidget);
    }

    testWidgets('reason is required before the camera', (tester) async {
      await h.pump(tester, initial: Routes.ticketDispute(ticketA));
      await tester.tap(key('dispute.next'));
      await settle(tester);
      expect(find.text('Tell us what is still wrong.'), findsOneWidget);
      expect(key('dispute.camera'), findsNothing);
      expect(h.civic.cameras, isEmpty, reason: 'the camera opens only at the camera step');
    });

    testWidgets('in-app camera only: back lens, no gallery button', (tester) async {
      await toCamera(tester);
      expect(h.civic.cameras.single.facing.name, 'back');
      expect(find.byKey(const Key('fake-preview')), findsOneWidget);
      expect(find.textContaining('gallery'), findsNothing);
      expect(find.textContaining('Gallery'), findsNothing);
    });

    testWidgets('shoot → review → send: upload-urls DISPUTE, PUT without auth, POST {reason, media_key}', (tester) async {
      await toCamera(tester);
      await shoot(tester);
      expect(key('dispute.photo'), findsOneWidget);
      h.api.detailStatus = 'DISPUTED_ESCALATED';
      await tester.tap(key('dispute.send'));
      await settle(tester);

      expect(h.api.uploadUrlBodies.single, {'media_type': 'DISPUTE', 'count': 1, 'ticket_id': ticketA});
      expect(h.api.storagePuts, hasLength(1));
      final body = h.api.disputeBodies.single;
      expect(body['reason'], 'The hole is back after one day');
      expect(body['media_key'] as String, startsWith('uploads/$citizenSub/'));
      expect(body.keys, unorderedEquals(['reason', 'media_key']), reason: 'no location is sent');

      expect(h.location, Routes.ticket(ticketA));
      expect(find.text('A manager will review your dispute.'), findsOneWidget);
      expect(find.text('Disputed'), findsWidgets);
      expect(h.civic.files.deleted, isNotEmpty, reason: 'the raw camera file is deleted');
    });

    testWidgets('retake keeps the same camera (one controller per flow)', (tester) async {
      await toCamera(tester);
      await shoot(tester);
      await tester.tap(key('dispute.retake'));
      await settle(tester);
      expect(key('dispute.camera'), findsOneWidget);
      await shoot(tester);
      expect(h.civic.cameras, hasLength(1));
    });

    testWidgets('expired upload URL → new URL once, then sent', (tester) async {
      h.api.storageReplies.add(FakeReply.problem(403, 'AccessDenied'));
      await toCamera(tester);
      await shoot(tester);
      await tester.tap(key('dispute.send'));
      await settle(tester);
      expect(h.api.uploadUrlBodies, hasLength(2));
      expect(h.api.disputeBodies, hasLength(1));
      expect(h.location, Routes.ticket(ticketA));
    });

    testWidgets('expired twice → upload error with Try again (no dispute sent)', (tester) async {
      h.api.storageReplies.addAll([FakeReply.problem(403, 'AccessDenied'), FakeReply.problem(403, 'AccessDenied')]);
      await toCamera(tester);
      await shoot(tester);
      await tester.tap(key('dispute.send'));
      await settle(tester);
      expect(find.text('The photo could not be uploaded. Try again.'), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);
      expect(h.api.disputeBodies, isEmpty);
    });

    testWidgets('DISPUTE_EXISTS → back to the ticket + "You already disputed this repair"', (tester) async {
      h.api.disputeReplies.add(FakeReply.problem(409, 'DISPUTE_EXISTS'));
      await toCamera(tester);
      await shoot(tester);
      await tester.tap(key('dispute.send'));
      await settle(tester);
      expect(h.location, Routes.ticket(ticketA));
      expect(find.text('You already disputed this repair'), findsOneWidget);
    });

    testWidgets('MEDIA_KEY_NOT_OWNED → new URL + upload, resent once', (tester) async {
      h.api.disputeReplies.add(FakeReply.problem(403, 'MEDIA_KEY_NOT_OWNED'));
      await toCamera(tester);
      await shoot(tester);
      await tester.tap(key('dispute.send'));
      await settle(tester);
      expect(h.api.uploadUrlBodies, hasLength(2));
      expect(h.api.disputeBodies, hasLength(2));
      expect(h.api.disputeBodies[0]['media_key'], isNot(h.api.disputeBodies[1]['media_key']));
      expect(h.location, Routes.ticket(ticketA));
    });

    testWidgets('lost response: 503 then 409 DISPUTE_EXISTS on the resend → treated as sent', (tester) async {
      h.api.disputeReplies.addAll([
        FakeReply.problem(503, 'SERVICE_UNAVAILABLE', retryable: true),
        FakeReply.problem(409, 'DISPUTE_EXISTS'),
      ]);
      await toCamera(tester);
      await shoot(tester);
      await tester.tap(key('dispute.send'));
      await settle(tester);
      expect(h.location, Routes.ticket(ticketA));
      expect(find.text('A manager will review your dispute.'), findsOneWidget);
    });
  });
}
