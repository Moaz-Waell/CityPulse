import 'dart:convert';

import 'package:citypulse_mobile/core/media/presigned_uploader.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/crew_work_orders/data/work_orders_api.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_orders_repository.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../../helpers/fake_http.dart';
import '../crew_fakes.dart';

/// The exact JSON of P5-01 report B10 / Part A §10.
const Map<String, Object?> workOrderOut = {
  'id': 'c3cb8805-7ab5-4b7a-8be9-401dfd387dbc',
  'ticket_id': '0a6f1c3b-ad0a-471a-b33d-075df9abd203',
  'crew_id': 1,
  'status': 'ACTIVE',
  'ticket_status': 'ASSIGNED',
  'assigned_at': '2026-12-09T01:17:15.750231Z',
  'completed_at': null,
};

const Map<String, Object?> mineBody = {
  'items': [
    {
      ...workOrderOut,
      'category_id': 1,
      'severity': 'MEDIUM',
      'location': {'lat': 30.044399997384474, 'lng': 31.23652950293025},
      'landmark_text': 'next to the kiosk',
      'distance_m': 80.0,
    },
  ],
};

const Map<String, Object?> outsideGeofence = {
  'type': 'https://citypulse.local/problems/outside-geofence',
  'title': 'Photo taken outside the work site',
  'status': 422,
  'detail': 'The completion photo was taken 63.4 m from the ticket location (limit 50 m).',
  'instance': '/api/civic/work-orders/8bc90917-532a-43aa-81d5-934bfdf19c60/completion',
  'code': 'OUTSIDE_GEOFENCE',
  'trace_id': '<trace id>',
  'retryable': false,
  'errors': [
    {
      'field': 'capture_location',
      'code': 'OUTSIDE_GEOFENCE',
      'message': 'The completion photo was taken 63.4 m from the ticket location (limit 50 m).',
    },
  ],
  'distance_m': 63.4,
};

const Map<String, Object?> invalidTransition = {
  'type': 'https://citypulse.local/problems/ticket-invalid-transition',
  'title': "Not possible in the ticket's current status",
  'status': 409,
  'detail': 'This action is not possible while the ticket is RESOLVED.',
  'instance': '/api/civic/work-orders/7b1c0000-0000-4000-8000-000000000000/status',
  'code': 'TICKET_INVALID_TRANSITION',
  'trace_id': '<trace id>',
  'retryable': false,
  'current_status': 'RESOLVED',
};

Map<String, Object?> ticketBody({bool nullWorkOrder = false, bool omitWorkOrder = false}) => {
  'id': ticketA,
  'category_id': 1,
  'status': 'IN_PROGRESS',
  'severity': null,
  'location': {'lat': 30.0444, 'lng': 31.2357},
  'landmark_text': 'next to the kiosk',
  'upvote_count': 0,
  'zone_id': 1,
  'created_at': '2026-12-09T01:00:00Z',
  'updated_at': '2026-12-09T01:20:00Z',
  'resolved_at': null,
  'closed_at': null,
  'source': null,
  'history': [
    {'from_status': null, 'to_status': 'SUBMITTED', 'actor_role': 'CITIZEN', 'reason': null, 'changed_at': '2026-12-09T01:00:00Z'},
    {'from_status': 'EN_ROUTE', 'to_status': 'IN_PROGRESS', 'actor_role': 'WORKER', 'reason': null, 'changed_at': '2026-12-09T01:20:00Z'},
  ],
  'photos': [
    {
      'id': 'p1',
      'media_type': 'INITIAL',
      'url': 'http://storage.test/a',
      'expires_at': '2026-12-09T01:35:00Z',
      'captured_at': null,
      'created_at': '2026-12-09T01:00:00Z',
    },
    {
      'id': 'p2',
      'media_type': 'COMPLETION',
      'url': 'http://storage.test/b',
      'expires_at': '2026-12-09T01:35:00Z',
      'captured_at': '2026-12-09T01:30:00Z',
      'created_at': '2026-12-09T01:30:00Z',
    },
  ],
  if (!omitWorkOrder)
    'work_order': nullWorkOrder
        ? null
        : {'id': woA, 'crew_id': 1, 'status': 'ACTIVE', 'assigned_at': '2026-12-09T01:17:15Z', 'completed_at': null},
};

void main() {
  late FakeAdapter adapter;
  late WorkOrdersApi api;
  var reply = FakeReply.json(200, mineBody);

  setUp(() {
    reply = FakeReply.json(200, mineBody);
    adapter = FakeAdapter((_) => reply);
    api = WorkOrdersApi(ApiClient(Dio(apiBaseOptions(baseUrl: 'http://gateway.test'))..httpClientAdapter = adapter));
  });

  Map<String, dynamic> sentBody() =>
      jsonDecode(adapter.requests.last.data is String ? adapter.requests.last.data as String : jsonEncode(adapter.requests.last.data))
          as Map<String, dynamic>;

  group('GET /work-orders/mine', () {
    test('parses WorkOrderItem with the §20.3 names', () async {
      final items = await api.mine(lat: 30.0444, lng: 31.2357);
      final r = adapter.requests.single;
      expect(r.path, '/api/civic/work-orders/mine');
      expect(r.queryParameters, {'lat': 30.0444, 'lng': 31.2357});
      final w = items.single;
      expect(w.id, woA);
      expect(w.ticketId, ticketA);
      expect(w.crewId, 1);
      expect(w.status, 'ACTIVE');
      expect(w.ticketStatus, 'ASSIGNED');
      expect(w.assignedAt, DateTime.utc(2026, 12, 9, 1, 17, 15, 750, 231));
      expect(w.completedAt, isNull);
      expect(w.categoryId, 1);
      expect(w.severity, 'MEDIUM');
      expect(w.location!.lat, closeTo(30.0444, 1e-6));
      expect(w.landmarkText, 'next to the kiosk');
      expect(w.distanceM, 80.0);
      expect(w.ticketRef, 'CP-0A6F1C3B');
    });

    test('without a position: no query, distance_m and severity null', () async {
      reply = FakeReply.json(200, {
        'items': [
          {...(mineBody['items']! as List).first as Map<String, Object?>, 'distance_m': null, 'severity': null, 'landmark_text': null},
        ],
      });
      final w = (await api.mine()).single;
      expect(adapter.requests.single.queryParameters, isEmpty);
      expect(w.distanceM, isNull);
      expect(w.severity, isNull);
      expect(w.landmarkText, isNull);
    });

    test('malformed item → Problem', () async {
      reply = FakeReply.json(200, {
        'items': [
          {'id': 1},
        ],
      });
      await expectLater(api.mine(), throwsA(isA<Problem>()));
    });
  });

  test('POST /status sends the action and parses WorkOrderOut', () async {
    reply = FakeReply.json(200, {...workOrderOut, 'ticket_status': 'EN_ROUTE'});
    final w = await api.changeStatus(woA, WorkOrderStatusAction.startTravel);
    expect(adapter.requests.single.path, '/api/civic/work-orders/$woA/status');
    expect(sentBody(), {'action': 'START_TRAVEL'});
    expect(w.ticketStatus, 'EN_ROUTE');
    expect(w.location, isNull, reason: 'WorkOrderOut has no item fields');
  });

  test('409 TICKET_INVALID_TRANSITION → Problem with current_status', () async {
    reply = FakeReply(409, jsonEncode(invalidTransition), contentType: 'application/problem+json');
    try {
      await api.changeStatus(woA, WorkOrderStatusAction.startWork);
      fail('expected a Problem');
    } on Problem catch (p) {
      expect(p.code, CrewProblemCodes.ticketInvalidTransition);
      expect(p.extra['current_status'], 'RESOLVED');
    }
  });

  test('POST /completion sends the proof; 422 OUTSIDE_GEOFENCE keeps distance_m', () async {
    reply = FakeReply(422, jsonEncode(outsideGeofence), contentType: 'application/problem+json');
    final proof = CompletionProof(
      mediaKey: 'uploads/u/m.jpg',
      fix: fixAt(DateTime.utc(2026, 12, 9, 10), acc: 8),
      capturedAt: DateTime.utc(2026, 12, 9, 10),
    );
    try {
      await api.complete(woB, proof);
      fail('expected a Problem');
    } on Problem catch (p) {
      expect(p.code, CrewProblemCodes.outsideGeofence);
      expect(p.extra['distance_m'], 63.4);
      expect(p.errors.single.field, 'capture_location');
    }
    expect(adapter.requests.single.path, '/api/civic/work-orders/$woB/completion');
    expect(sentBody(), proof.toJson());
  });

  test('POST /completion 200 → COMPLETED / RESOLVED', () async {
    reply = FakeReply.json(200, {
      ...workOrderOut,
      'status': 'COMPLETED',
      'ticket_status': 'RESOLVED',
      'completed_at': '2026-12-09T01:24:03.995053Z',
    });
    final proof = CompletionProof(mediaKey: 'k', fix: fixAt(DateTime.utc(2026)), capturedAt: DateTime.utc(2026));
    final w = await api.complete(woA, proof);
    expect(w.status, 'COMPLETED');
    expect(w.ticketStatus, 'RESOLVED');
    expect(w.completedAt, isNotNull);
  });

  group('GET /tickets/{id}', () {
    test('location, landmark, photos, history and work_order', () async {
      reply = FakeReply.json(200, ticketBody());
      final t = await api.ticket(ticketA);
      expect(adapter.requests.single.path, '/api/civic/tickets/$ticketA');
      expect(t.status, 'IN_PROGRESS');
      expect(t.location, const WorkSite(lat: 30.0444, lng: 31.2357));
      expect(t.landmarkText, 'next to the kiosk');
      expect(t.initialPhotos.map((p) => p.id), ['p1']);
      expect(t.photos, hasLength(2));
      expect(t.history.map((h) => h.toStatus), ['SUBMITTED', 'IN_PROGRESS']);
      expect(t.workOrder!.id, woA);
      expect(t.workOrder!.status, 'ACTIVE');
    });

    test('work_order null or missing → null', () async {
      reply = FakeReply.json(200, ticketBody(nullWorkOrder: true));
      expect((await api.ticket(ticketA)).workOrder, isNull);
      reply = FakeReply.json(200, ticketBody(omitWorkOrder: true));
      expect((await api.ticket(ticketA)).workOrder, isNull);
    });
  });

  test('POST /media/upload-urls COMPLETION with ticket_id', () async {
    reply = FakeReply.json(200, {
      'items': [
        {
          'key': 'uploads/7c1a0000-0000-4000-8000-000000000004/9f0e0000-0000-4000-8000-000000000001.jpg',
          'url': 'http://localhost:9000/media/x',
          'method': 'PUT',
          'headers': {'Content-Type': 'image/jpeg'},
          'expires_at': '2026-12-09T01:35:00Z',
          'max_bytes': 1048576,
        },
      ],
    });
    final slot = await api.completionUploadUrl(ticketA);
    expect(adapter.requests.single.path, '/api/civic/media/upload-urls');
    expect(sentBody(), {'media_type': 'COMPLETION', 'count': 1, 'ticket_id': ticketA});
    expect(slot.key, startsWith('uploads/'));
    expect(slot.headers, {'Content-Type': 'image/jpeg'});
    expect(slot.toString(), isNot(contains('localhost')));
  });

  group('PresignedCompletionUploader', () {
    test('storage 403 → UploadExpired; 500 → UploadFailed; no auth header', () async {
      var status = 403;
      final storage = FakeAdapter((_) => FakeReply(status, ''));
      final uploader = PresignedCompletionUploader(PresignedUploader(dio: Dio()..httpClientAdapter = storage, sleep: (_) async {}));
      const slot = UploadSlot(key: 'k', url: 'http://storage.test/x', headers: {'Content-Type': 'image/jpeg'});
      await expectLater(uploader.upload(slot, tinyJpeg), throwsA(isA<UploadExpired>()));
      status = 500;
      await expectLater(uploader.upload(slot, tinyJpeg), throwsA(isA<UploadFailed>()));
      status = 200;
      await uploader.upload(slot, tinyJpeg);
      expect(storage.requests.last.headers.keys.map((k) => k.toLowerCase()), isNot(contains('authorization')));
      expect(storage.requests.last.headers['Content-Type'] ?? storage.requests.last.contentType, 'image/jpeg');
    });
  });
}
