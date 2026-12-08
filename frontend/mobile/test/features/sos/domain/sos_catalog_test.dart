import 'dart:convert';

import 'package:citypulse_mobile/features/sos/domain/sos_catalog.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:flutter_test/flutter_test.dart';

import '../sos_fakes.dart';

void main() {
  group('catalog (§19.2)', () {
    test('sub-type codes and default priorities match §19.2 exactly', () {
      final table = {
        for (final b in SosBranch.values) b.wire: [for (final s in b.subTypes) '${s.wire}:${s.defaultPriority.wire}'],
      };
      expect(table, {
        'POLICE': ['TRAFFIC_ACCIDENT:P2', 'VIOLENT_CRIME:P1', 'ROBBERY_THEFT:P2', 'PUBLIC_DISTURBANCE:P3'],
        'AMBULANCE': ['SEVERE_BLEEDING:P1', 'UNCONSCIOUS:P1', 'HEART_BREATHING:P1', 'BURNS_POISONING:P1'],
        'FIRE': ['BUILDING_FIRE:P1', 'VEHICLE_FIRE:P2', 'GAS_LEAK:P1', 'TRAPPED_COLLAPSE:P1'],
        'UNCLASSIFIED': <String>[],
      });
    });

    test('tiles are Police, Ambulance, Fire', () => expect(SosBranch.tiles.map((b) => b.wire), ['POLICE', 'AMBULANCE', 'FIRE']));

    test('wire round trip', () {
      for (final s in SosSubType.values) {
        expect(SosSubType.fromWire(s.wire), s);
      }
      expect(SosBranch.fromWire('NOPE'), isNull);
      expect(AlertStatus.fromWire('FALSE_ALARM'), AlertStatus.falseAlarm);
    });
  });

  group('SosRequest', () {
    final request = SosRequest(
      branch: SosBranch.ambulance,
      subType: SosSubType.heartBreathing,
      location: const SosLocation(lat: 30.0444, lng: 31.2357, accuracyM: 8.7),
      clientTime: DateTime.utc(2026, 12, 8, 10, 0, 0, 123),
    );

    test('body has exactly the §19.4 fields, client_time in UTC with Z', () {
      expect(request.toBody(), {
        'branch': 'AMBULANCE',
        'sub_type': 'HEART_BREATHING',
        'location': {'lat': 30.0444, 'lng': 31.2357, 'accuracy_m': 8.7},
        'client_time': '2026-12-08T10:00:00.123Z',
      });
    });

    test('body is far below 10 KB (Constraint 5)', () {
      expect(request.encodedBytes, lessThan(SosRequest.maxBodyBytes));
      expect(request.fitsLimit, isTrue);
      expect(utf8.encode(jsonEncode(request.toBody())).length, lessThan(300));
    });

    test('panic: UNCLASSIFIED with a null sub_type', () {
      final panic = SosRequest(branch: SosBranch.unclassified, location: request.location, clientTime: t0);
      expect(panic.toBody()['sub_type'], isNull);
      expect(panic.toBody()['branch'], 'UNCLASSIFIED');
    });

    test('shrunk() drops sub_type and rounds accuracy_m (it is required)', () {
      final small = request.shrunk().toBody();
      expect(small['sub_type'], isNull);
      expect((small['location']! as Map)['accuracy_m'], 9.0);
      expect(small['branch'], 'AMBULANCE');
      expect(small['client_time'], request.toBody()['client_time']);
    });

    test('toString carries no coordinates', () => expect('$request ${request.location}', isNot(contains('30.04'))));
  });

  group('AlertView', () {
    test('parses AlertViewOut and builds the step times', () {
      final view = AlertView.fromJson(alertJson(status: 'ACKNOWLEDGED', acknowledgedAt: '2026-12-08T10:00:20Z'))!;
      expect(view.status, AlertStatus.acknowledged);
      expect(view.subType, SosSubType.trafficAccident);
      expect(view.stepTimes.keys, [AlertStatus.received, AlertStatus.acknowledged]);
    });

    test('missing required fields → null', () => expect(AlertView.fromJson({'id': alertId}), isNull));

    test('cancellable only RECEIVED / ACKNOWLEDGED', () {
      expect(AlertStatus.values.where((s) => s.cancellable), [AlertStatus.received, AlertStatus.acknowledged]);
      expect(AlertStatus.values.where((s) => s.isFinal), [AlertStatus.closed, AlertStatus.cancelled, AlertStatus.falseAlarm]);
    });
  });
}
