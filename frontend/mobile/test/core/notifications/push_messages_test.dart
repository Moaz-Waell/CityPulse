import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:flutter_test/flutter_test.dart';

const ticket = '7b1cdeaf-0000-4000-8000-0000000000a1';

void main() {
  test('REPORT_ACCEPTED / REPORT_MERGED (params ticket_ref, ticket_id) → /tickets/{ticket_id}', () {
    for (final wire in ['REPORT_ACCEPTED', 'REPORT_MERGED']) {
      final e = PushEvent.fromData({
        'template': wire,
        'ticket_ref': 'CP-7B1CDEAF',
        'ticket_id': ticket,
        'deep_link': 'citypulse://tickets/$ticket',
      }, opened: true)!;
      expect(e.isReport, isTrue);
      expect(e.ticketId, ticket);
      expect(e.route, '/tickets/$ticket');
    }
  });

  test('REPORT_FAILED (param failure_code) → /tickets', () {
    final e = PushEvent.fromData({
      'template': 'REPORT_FAILED',
      'failure_code': 'MEDIA_MISSING',
      'deep_link': 'citypulse://tickets',
    }, opened: true)!;
    expect(e.template, PushTemplate.reportFailed);
    expect(e.failureCode, 'MEDIA_MISSING');
    expect(e.route, '/tickets');
  });

  test('a ticket_id that is not a UUID never becomes part of a route', () {
    final e = PushEvent.fromData({'template': 'REPORT_ACCEPTED', 'ticket_id': '../onboarding'}, opened: true)!;
    expect(e.ticketId, isNull);
    expect(e.route, '/tickets');
  });

  test('KYC pushes keep their route and are not report events', () {
    final e = PushEvent.fromData({'template': 'KYC_REJECTED', 'rejection_code': 'FACE_MISMATCH'}, opened: false)!;
    expect(e.isReport, isFalse);
    expect(e.route, PushEvent.kycStatusRoute);
    expect(e.rejectionCode, 'FACE_MISMATCH');
  });

  test('unknown templates are ignored', () => expect(PushEvent.fromData({'template': 'SOMETHING_ELSE'}, opened: true), isNull));

  group('Phase 5 templates (architecture.md §20.6, worker data maps)', () {
    const workOrder = '7d7e2a41-0822-48a3-b71f-4e98889d3213';

    test('TICKET_RESOLVED / TICKET_UPDATED / TICKET_REJECTED / DISPUTE_DECIDED → /tickets/{ticket_id}', () {
      final cases = {
        'TICKET_RESOLVED': PushTemplate.ticketResolved,
        'TICKET_UPDATED': PushTemplate.ticketUpdated,
        'TICKET_REJECTED': PushTemplate.ticketRejected,
        'DISPUTE_DECIDED': PushTemplate.disputeDecided,
      };
      for (final MapEntry(key: wire, value: template) in cases.entries) {
        final e = PushEvent.fromData({
          'template': wire,
          'ticket_ref': 'CP-7B1CDEAF',
          'ticket_id': ticket,
          'status': 'CLOSED_VERIFIED',
          'decision': 'ACCEPTED',
          'deep_link': 'citypulse://tickets/$ticket',
        }, opened: true)!;
        expect(e.template, template, reason: wire);
        expect(e.route, Routes.ticket(ticket), reason: wire);
        expect(e.isTicket, isTrue, reason: wire);
        expect(e.isReport || e.isWorkOrder || e.isKyc, isFalse, reason: wire);
        expect(e.ticketRef, 'CP-7B1CDEAF');
      }
    });

    test('ticket templates without a valid ticket_id fall back to /tickets', () {
      for (final wire in ['TICKET_RESOLVED', 'TICKET_UPDATED', 'TICKET_REJECTED', 'DISPUTE_DECIDED']) {
        expect(PushEvent.fromData({'template': wire, 'ticket_id': 'nope'}, opened: true)!.route, Routes.tickets, reason: wire);
      }
    });

    test('TICKET_UPDATED carries status; DISPUTE_DECIDED carries decision', () {
      expect(PushEvent.fromData({'template': 'TICKET_UPDATED', 'status': 'CLOSED_AUTO'}, opened: false)!.status, 'CLOSED_AUTO');
      expect(PushEvent.fromData({'template': 'DISPUTE_DECIDED', 'decision': 'REJECTED'}, opened: false)!.decision, 'REJECTED');
    });

    test('WORK_ORDER_ASSIGNED → Routes.crewWorkOrder(work_order_id)', () {
      final e = PushEvent.fromData({
        'template': 'WORK_ORDER_ASSIGNED',
        'ticket_ref': 'CP-7B1CDEAF',
        'work_order_id': workOrder,
        'deep_link': 'citypulse://work-orders/$workOrder',
      }, opened: true)!;
      expect(e.template, PushTemplate.workOrderAssigned);
      expect(e.route, Routes.crewWorkOrder(workOrder));
      expect(e.route, '/crew/work-orders/$workOrder');
      expect(e.isWorkOrder, isTrue);
      expect(e.isTicket || e.isReport || e.isKyc, isFalse);
    });

    test('WORK_ORDER_ASSIGNED with a bad work_order_id → Routes.crew', () {
      expect(PushEvent.fromData({'template': 'WORK_ORDER_ASSIGNED', 'work_order_id': '../x'}, opened: true)!.route, Routes.crew);
    });

    test('WORK_ORDER_CANCELLED → Routes.crew', () {
      final e = PushEvent.fromData({
        'template': 'WORK_ORDER_CANCELLED',
        'ticket_ref': 'CP-7B1CDEAF',
        'deep_link': 'citypulse://work-orders',
      }, opened: true)!;
      expect(e.route, Routes.crew);
      expect(e.isWorkOrder, isTrue);
    });

    test('KYC templates are isKyc only', () {
      final e = PushEvent.fromData({'template': 'KYC_VERIFIED'}, opened: false)!;
      expect(e.isKyc, isTrue);
      expect(e.isTicket || e.isWorkOrder || e.isReport, isFalse);
    });
  });
}
