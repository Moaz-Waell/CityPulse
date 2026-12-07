import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/features/civic_report/data/civic_intake_api.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/my_tickets/data/tickets_api.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_session.dart';
import '../civic_fakes.dart';

/// The P3-01 report §10 JSON → domain objects.
void main() {
  late FakeCivicApi api;
  late ApiClient client;

  setUp(() {
    api = FakeCivicApi();
    client = ApiClient(Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(api.handle));
  });

  test('categories', () async {
    final list = await CivicIntakeApi(client).categories();
    expect(list.first, const CivicCategory(id: 1, code: 'ROADS_PAVEMENT', name: 'Roads & Pavement'));
    expect(list.first.slaHours, 72);
    expect(list, hasLength(5));
  });

  test('upload-urls → targets with key, headers, max_bytes; toString redacted', () async {
    final targets = await CivicIntakeApi(client).initialUploadUrls(2);
    expect(api.requests.single.data, {'media_type': 'INITIAL', 'count': 2});
    expect(targets, hasLength(2));
    expect(targets.first.key, startsWith('uploads/$citizenSub/'));
    expect(targets.first.headers, {'Content-Type': 'image/jpeg'});
    expect(targets.first.maxBytes, 1048576);
    expect(targets.first.toString(), isNot(contains('http')));
  });

  test('nearby: match and null', () async {
    api.nearbyMatch = {
      'ticket_id': ticketA,
      'status': 'SUBMITTED',
      'distance_m': 20.0,
      'upvote_count': 4,
      'photo_url': 'http://localhost:9000/media/x.jpg?X-Amz-Signature=s',
    };
    final m = await CivicIntakeApi(client).nearby(const ReportLocation(lat: 30.0444, lng: 31.2357), 1);
    expect(m!.ticketId, ticketA);
    expect(m.distanceM, 20);
    expect(m.upvoteCount, 4);
    expect(api.requests.single.queryParameters, {'lat': 30.0444, 'lng': 31.2357, 'category_id': 1});

    api.nearbyMatch = null;
    expect(await CivicIntakeApi(client).nearby(const ReportLocation(lat: 30.0444, lng: 31.2357), 1), isNull);
  });

  test('submit sends Idempotency-Key; receipt parses every state', () async {
    final r = await CivicIntakeApi(client).submit({'category_id': 1}, idempotencyKey: 'k-1');
    expect(r, const IntakeReceipt(receiptId: receiptA, status: ReceiptStatus.queued));
    expect(api.submitKeys, ['k-1']);

    api.receiptReplies.add(FakeReply.json(200, FakeCivicApi.receiptJson('MERGED', ticketId: ticketA)));
    expect((await CivicIntakeApi(client).receipt(receiptA)).status, ReceiptStatus.merged);
    api.receiptReplies.add(FakeReply.json(200, FakeCivicApi.receiptJson('FAILED', failureCode: 'MEDIA_MISSING')));
    expect((await CivicIntakeApi(client).receipt(receiptA)).failureCode, 'MEDIA_MISSING');
  });

  test('tickets/mine page + detail', () async {
    api.mineReplies.add(
      FakeReply.json(200, {
        'items': [FakeCivicApi.mineItem(ticketA), FakeCivicApi.mineItem(ticketB, source: 'UPVOTE', upvotes: 3)],
        'next_cursor': 'MjAy',
      }),
    );
    final page = await TicketsApi(client).mine();
    expect(page.nextCursor, 'MjAy');
    expect(page.items.map((t) => t.source), [TicketSource.reporter, TicketSource.upvote]);
    expect(page.items.first.ref, 'CP-7B1CDEAF');
    expect(page.items.first.createdAt, DateTime.utc(2026, 12, 1, 8));
    expect(api.requests.single.queryParameters, {'limit': 20}, reason: 'no cursor on the first page');

    final d = await TicketsApi(client).detail(ticketA);
    expect(d.photos, hasLength(2));
    expect(d.history.single.toStatus, 'SUBMITTED');
    expect(d.severity, 'MEDIUM');
    expect(d.photos.first.toString(), isNot(contains('http')));
  });
}
