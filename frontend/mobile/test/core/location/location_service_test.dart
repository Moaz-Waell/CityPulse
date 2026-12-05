import 'dart:async';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/location/location_permission.dart';
import 'package:citypulse_mobile/core/location/location_service.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:geolocator/geolocator.dart';

Position _pos({bool mocked = false, double lat = 30.0444, double lng = 31.2357}) => Position(
  latitude: lat,
  longitude: lng,
  timestamp: DateTime.utc(2026, 12, 5, 10),
  accuracy: 8,
  altitude: 0,
  altitudeAccuracy: 0,
  heading: 0,
  headingAccuracy: 0,
  speed: 0,
  speedAccuracy: 0,
  isMocked: mocked,
);

/// Fake platform: extends (not implements) [GeolocatorPlatform] so the
/// plugin-interface token check passes.
class FakeGeolocator extends GeolocatorPlatform {
  bool serviceEnabled = true;
  LocationPermission permission = LocationPermission.whileInUse;
  LocationPermission afterRequest = LocationPermission.whileInUse;
  Exception? currentError;
  Position current = _pos();
  final StreamController<Position> positions = StreamController<Position>();
  int requests = 0;
  int appSettingsOpened = 0;
  int locationSettingsOpened = 0;
  LocationSettings? lastSettings;

  @override
  Future<bool> isLocationServiceEnabled() async => serviceEnabled;

  @override
  Future<LocationPermission> checkPermission() async => permission;

  @override
  Future<LocationPermission> requestPermission() async {
    requests++;
    return permission = afterRequest;
  }

  @override
  Future<Position> getCurrentPosition({LocationSettings? locationSettings}) async {
    lastSettings = locationSettings;
    if (currentError != null) throw currentError!;
    return current;
  }

  @override
  Stream<Position> getPositionStream({LocationSettings? locationSettings}) {
    lastSettings = locationSettings;
    return positions.stream;
  }

  @override
  Future<bool> openAppSettings() async {
    appSettingsOpened++;
    return true;
  }

  @override
  Future<bool> openLocationSettings() async {
    locationSettingsOpened++;
    return true;
  }
}

void main() {
  late FakeGeolocator platform;
  late LocationService service;

  setUp(() {
    platform = FakeGeolocator();
    service = LocationService(platform: platform, targetPlatform: TargetPlatform.android);
  });

  group('currentPosition', () {
    test('returns a pure-Dart GeoPoint (high accuracy, 10 s limit on Android)', () async {
      final p = await service.currentPosition();
      expect(p, GeoPoint(lat: 30.0444, lng: 31.2357, accuracyM: 8, capturedAt: DateTime.utc(2026, 12, 5, 10)));
      final s = platform.lastSettings! as AndroidSettings;
      expect(s.accuracy, LocationAccuracy.high);
      expect(s.timeLimit, LocationService.fixTimeout);
    });

    test('mocked fix → MockLocationException carrying the point (R-11)', () async {
      platform.current = _pos(mocked: true);
      await expectLater(
        service.currentPosition(),
        throwsA(isA<MockLocationException>().having((e) => e.point.isMocked, 'point.isMocked', isTrue)),
      );
    });

    test('allowMocked: the caller decides (e.g. SOS flags, never blocks)', () async {
      platform.current = _pos(mocked: true);
      final p = await service.currentPosition(allowMocked: true);
      expect(p.isMocked, isTrue);
    });

    test('errors map to LocationUnavailableException', () async {
      for (final (error, reason) in [
        (const LocationServiceDisabledException(), LocationUnavailableReason.serviceDisabled),
        (const PermissionDeniedException('no'), LocationUnavailableReason.permissionDenied),
        (TimeoutException('slow'), LocationUnavailableReason.timeout),
        (Exception('x'), LocationUnavailableReason.unknown),
      ]) {
        platform.currentError = error;
        await expectLater(
          service.currentPosition(),
          throwsA(isA<LocationUnavailableException>().having((e) => e.reason, 'reason', reason)),
        );
      }
    });
  });

  group('positionStream', () {
    test('3 s interval; a mocked fix is an error event and the stream stays open', () async {
      final events = <Object>[];
      final sub = service.positionStream().listen(events.add, onError: events.add);
      addTearDown(sub.cancel);

      platform.positions
        ..add(_pos())
        ..add(_pos(mocked: true))
        ..add(_pos(lat: 30.05));
      await pumpEventQueue();

      expect((platform.lastSettings! as AndroidSettings).intervalDuration, const Duration(seconds: 3));
      expect(events, hasLength(3));
      expect(events[0], isA<GeoPoint>());
      expect(events[1], isA<MockLocationException>());
      expect((events[2] as GeoPoint).lat, 30.05);
    });

    test('allowMocked passes mocked fixes through with isMocked = true', () async {
      final points = <GeoPoint>[];
      final sub = service.positionStream(allowMocked: true).listen(points.add);
      addTearDown(sub.cancel);
      platform.positions.add(_pos(mocked: true));
      await pumpEventQueue();
      expect(points.single.isMocked, isTrue);
    });
  });

  group('permission flow: explain → request → open settings', () {
    Future<LocationAccess> run({bool explainResult = true, bool settingsResult = true, List<String>? log}) => service.ensureAccess(
      explain: () async {
        log?.add('explain');
        return explainResult;
      },
      offerSettings: (reason) async {
        log?.add('settings:${reason.name}');
        return settingsResult;
      },
    );

    test('already granted: no UI, no request', () async {
      final log = <String>[];
      expect(await run(log: log), LocationAccess.granted);
      expect(log, isEmpty);
      expect(platform.requests, 0);
    });

    test('denied: explanation first, then the system request', () async {
      platform.permission = LocationPermission.denied;
      final log = <String>[];
      expect(await run(log: log), LocationAccess.granted);
      expect(log, ['explain']);
      expect(platform.requests, 1);
    });

    test('user declines the explanation: no system request', () async {
      platform.permission = LocationPermission.denied;
      expect(await run(explainResult: false), LocationAccess.denied);
      expect(platform.requests, 0);
    });

    test('denied forever: offer settings and open them', () async {
      platform.permission = LocationPermission.deniedForever;
      final log = <String>[];
      expect(await run(log: log), LocationAccess.deniedForever);
      expect(log, ['settings:deniedForever']);
      expect(platform.appSettingsOpened, 1);
    });

    test('request answered "don\'t ask again" → settings offered', () async {
      platform
        ..permission = LocationPermission.denied
        ..afterRequest = LocationPermission.deniedForever;
      final log = <String>[];
      expect(await run(log: log, settingsResult: false), LocationAccess.deniedForever);
      expect(log, ['explain', 'settings:deniedForever']);
      expect(platform.appSettingsOpened, 0);
    });

    test('services off: location settings offered', () async {
      platform.serviceEnabled = false;
      expect(await run(), LocationAccess.serviceDisabled);
      expect(platform.locationSettingsOpened, 1);
      expect(await service.checkAccess(), LocationAccess.serviceDisabled);
    });
  });

  test('GeoPoint.toString never prints coordinates', () {
    final p = GeoPoint(lat: 30.0444, lng: 31.2357, accuracyM: 8, capturedAt: DateTime.utc(2026));
    expect(p.toString(), isNot(contains('30.0')));
    expect(p.toLatLng(), {'lat': 30.0444, 'lng': 31.2357});
  });
}
