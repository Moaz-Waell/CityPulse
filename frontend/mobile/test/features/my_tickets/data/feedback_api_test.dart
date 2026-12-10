import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/my_tickets/data/feedback_api.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_session.dart' show testBaseUrl;
import '../../civic_report/civic_fakes.dart' show FakeCivicApi, citizenSub, ticketA;

/// `DisputeOut` exactly as the P5-02 report §10 shows it.
const Map<String, Object?> disputeOut = {
  'id': '8483deb1-13b7-40e0-a3f5-0517bc8312a4',
  'ticket_id': ticketA,
  'work_order_id': '7d7e2a41-0822-48a3-b71f-4e98889d3213',
  'status': 'OPEN',
  'reason': 'The hole is back after one day',
  'created_at': '2026-12-10T13:47:43.302867Z',
  'decided_at': null,
  'decision_reason': null,
};

void main() {
  late List<RequestOptions> requests;
  late FakeReply Function(RequestOptions r) reply;

  FeedbackApi api() {
    requests = [];
    final dio = Dio(apiBaseOptions(baseUrl: testBaseUrl))
      ..httpClientAdapter = FakeAdapter((r) {
        requests.add(r);
        return reply(r);
      });
    return FeedbackApi(ApiClient(dio));
  }

  test('confirm: POST /tickets/{id}/confirmation → 201 citizen detail', () async {
    reply = (r) => FakeReply.json(201, {
      ...FakeCivicApi.detailJson(ticketA),
      'status': 'CLOSED_VERIFIED',
      'source': 'REPORTER',
      'closed_at': '2026-12-10T14:00:00Z',
    });
    final d = await api().confirm(ticketA, ConfirmationRequest(speedRating: 5, qualityRating: 4, comment: 'Thanks'));
    expect(requests.single.method, 'POST');
    expect(requests.single.path, '/api/civic/tickets/$ticketA/confirmation');
    expect(requests.single.data, {'speed_rating': 5, 'quality_rating': 4, 'comment': 'Thanks'});
    expect(d.summary.status, 'CLOSED_VERIFIED');
    expect(d.summary.source, TicketSource.reporter);
    expect(d.closedAt, DateTime.utc(2026, 12, 10, 14));
  });

  test('dispute upload URL: media_type DISPUTE, count 1, ticket_id', () async {
    reply = (r) => FakeReply.json(200, {
      'items': [
        {
          'key': 'uploads/$citizenSub/1a265f00-0000-4000-8000-000000000000.jpg',
          'url': 'http://localhost:9000/media/civic-media/uploads/x.jpg?X-Amz-Signature=sig',
          'method': 'PUT',
          'headers': {'Content-Type': 'image/jpeg'},
          'max_bytes': 1048576,
          'expires_at': '2026-12-10T14:02:43Z',
        },
      ],
    });
    final t = await api().disputeUploadUrl(ticketA);
    expect(requests.single.path, '/api/civic/media/upload-urls');
    expect(requests.single.data, {'media_type': 'DISPUTE', 'count': 1, 'ticket_id': ticketA});
    expect(t.key, startsWith('uploads/$citizenSub/'));
    expect(t.headers, {'Content-Type': 'image/jpeg'});
    expect(t.toString(), isNot(contains('http')), reason: 'presigned URLs are never printed');
  });

  test('dispute: POST /tickets/{id}/disputes {reason, media_key} → DisputeOut', () async {
    reply = (r) => FakeReply.json(201, disputeOut);
    final d = await api().dispute(ticketA, const DisputeRequest(reason: 'The hole is back after one day', mediaKey: 'uploads/a/b.jpg'));
    expect(requests.single.path, '/api/civic/tickets/$ticketA/disputes');
    expect(requests.single.data, {'reason': 'The hole is back after one day', 'media_key': 'uploads/a/b.jpg'});
    expect(d.id, '8483deb1-13b7-40e0-a3f5-0517bc8312a4');
    expect(d.ticketId, ticketA);
    expect(d.workOrderId, '7d7e2a41-0822-48a3-b71f-4e98889d3213');
    expect(d.status, 'OPEN');
    expect(d.createdAt, DateTime.utc(2026, 12, 10, 13, 47, 43, 302, 867));
    expect(d.decidedAt, isNull);
    expect(d.decisionReason, isNull);
  });

  test('a malformed DisputeOut is a Problem', () {
    expect(() => FeedbackApi.parseDispute({'id': 1}), throwsA(isA<Problem>()));
  });

  group('problem codes reach the flow as Problems', () {
    final cases = <(int, String, Map<String, Object?>)>[
      (403, 'NOT_TICKET_REPORTER', {}),
      (409, 'TICKET_INVALID_TRANSITION', {'current_status': 'CLOSED_AUTO'}),
      (409, 'DISPUTE_EXISTS', {}),
      (403, 'MEDIA_KEY_NOT_OWNED', {}),
      (
        422,
        'VALIDATION_FAILED',
        {
          'errors': [
            {'field': 'reason', 'code': 'VALIDATION_FAILED', 'message': 'too long'},
          ],
        },
      ),
    ];
    for (final (status, code, extra) in cases) {
      test(code, () async {
        reply = (r) => FakeReply.problem(status, code, extra: extra);
        try {
          await api().dispute(ticketA, const DisputeRequest(reason: 'r', mediaKey: 'k'));
          fail('expected a Problem');
        } on Problem catch (p) {
          expect(p.code, code);
          expect(p.status, status);
          if (code == 'TICKET_INVALID_TRANSITION') expect(p.extra['current_status'], 'CLOSED_AUTO');
          if (code == 'VALIDATION_FAILED') expect(p.errors.single.field, 'reason');
        }
      });
    }

    test('503 carries Retry-After', () async {
      reply = (r) => FakeReply.problem(503, 'SERVICE_UNAVAILABLE', retryable: true, headers: const {'Retry-After': '7'});
      try {
        await api().confirm(ticketA, ConfirmationRequest(speedRating: 1, qualityRating: 1));
        fail('expected a Problem');
      } on Problem catch (p) {
        expect(p.retryAfter, 7);
        expect(p.retryable, isTrue);
      }
    });
  });
}
