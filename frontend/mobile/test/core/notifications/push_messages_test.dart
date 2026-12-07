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
}
