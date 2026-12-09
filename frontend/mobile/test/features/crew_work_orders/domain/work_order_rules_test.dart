import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_rules.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final now = DateTime.utc(2026, 12, 9, 10);
  const site = WorkSite(lat: 30.0444, lng: 31.2357);

  GeoPoint fix({double lat = 30.0444, double lng = 31.2357, double acc = 8, Duration age = Duration.zero, bool mocked = false}) =>
      GeoPoint(lat: lat, lng: lng, accuracyM: acc, capturedAt: now.subtract(age), isMocked: mocked);

  group('distanceMeters (hint only)', () {
    test('same point is 0', () => expect(distanceMeters(site, site), 0));

    test('0.001° of latitude is about 111 m', () {
      expect(distanceMeters(site, const WorkSite(lat: 30.0454, lng: 31.2357)), closeTo(111.2, 0.5));
    });

    test('0.001° of longitude at Cairo is about 96 m', () {
      expect(distanceMeters(site, const WorkSite(lat: 30.0444, lng: 31.2367)), closeTo(96.3, 0.5));
    });
  });

  group('isFresh (≤ 10 s)', () {
    test('a fix taken now or 10 s ago is fresh', () {
      expect(isFresh(fix(), now), isTrue);
      expect(isFresh(fix(age: const Duration(seconds: 10)), now), isTrue);
    });

    test('a fix 11 s old is stale', () => expect(isFresh(fix(age: const Duration(seconds: 11)), now), isFalse));

    test('a fix from the near future (clock skew) is fresh', () {
      expect(isFresh(fix(age: const Duration(seconds: -2)), now), isTrue);
    });

    test('no fix is never fresh', () => expect(isFresh(null, now), isFalse));
  });

  group('geofence hint', () {
    test('≤ 50 m → inside', () {
      expect(geofenceHint(fix(), site).state, GeofenceState.inside);
      expect(geofenceHint(fix(lat: 30.04484), site).state, GeofenceState.inside); // ~49 m
    });

    test('> 50 m → outside, still allowed to try', () {
      final hint = geofenceHint(fix(lat: 30.04512), site); // ~80 m
      expect(hint.state, GeofenceState.outside);
      expect(hint.distanceM, closeTo(80, 1));
      expect(hint.blocksShutter, isFalse);
    });

    test('a mocked fix blocks the shutter (R-11)', () {
      final hint = geofenceHint(fix(mocked: true), site);
      expect(hint.state, GeofenceState.mocked);
      expect(hint.blocksShutter, isTrue);
    });

    test('no fix yet → waiting, shutter blocked', () {
      final hint = geofenceHint(null, site);
      expect(hint.state, GeofenceState.noFix);
      expect(hint.blocksShutter, isTrue);
    });
  });

  group('primary action by ticket_status', () {
    test('ASSIGNED → Start travel, EN_ROUTE → Start work, IN_PROGRESS → Complete', () {
      expect(primaryActionFor('ASSIGNED'), CrewAction.startTravel);
      expect(primaryActionFor('EN_ROUTE'), CrewAction.startWork);
      expect(primaryActionFor('IN_PROGRESS'), CrewAction.complete);
    });

    test('any other status → none', () {
      for (final s in ['SUBMITTED', 'TRIAGED', 'RESOLVED', 'CLOSED_VERIFIED', 'REOPENED', 'REJECTED', 'X']) {
        expect(primaryActionFor(s), CrewAction.none, reason: s);
      }
    });

    test('status actions carry the wire value and their target status', () {
      expect(WorkOrderStatusAction.startTravel.wire, 'START_TRAVEL');
      expect(WorkOrderStatusAction.startTravel.toStatus, 'EN_ROUTE');
      expect(WorkOrderStatusAction.startWork.wire, 'START_WORK');
      expect(WorkOrderStatusAction.startWork.toStatus, 'IN_PROGRESS');
    });
  });

  group('canComplete', () {
    test('fresh, real, accurate fix → yes', () => expect(canComplete(fix(), now), isTrue));
    test('mocked → no', () => expect(canComplete(fix(mocked: true), now), isFalse));
    test('stale → no', () => expect(canComplete(fix(age: const Duration(seconds: 30)), now), isFalse));
    test('accuracy outside 0–10 000 → no', () {
      expect(canComplete(fix(acc: -1), now), isFalse);
      expect(canComplete(fix(acc: 10001), now), isFalse);
      expect(canComplete(fix(acc: double.nan), now), isFalse);
    });
  });

  test('CompletionProof JSON uses the §20.3 names and UTC with Z', () {
    final proof = CompletionProof(mediaKey: 'uploads/u/m.jpg', fix: fix(acc: 7.5), capturedAt: DateTime.utc(2026, 12, 9, 10, 0, 1, 250));
    expect(proof.toJson(), {
      'media_key': 'uploads/u/m.jpg',
      'capture_location': {'lat': 30.0444, 'lng': 31.2357, 'accuracy_m': 7.5},
      'captured_at': '2026-12-09T10:00:01.250Z',
    });
  });

  test('ticketRefFor: CP- + first 8 hex, upper case', () {
    expect(ticketRefFor('0a6f1c3b-ad0a-471a-b33d-075df9abd203'), 'CP-0A6F1C3B');
  });
}
