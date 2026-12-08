import 'dart:async';

import 'package:citypulse_mobile/features/sos/data/sos_location.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:geolocator/geolocator.dart';

Position _pos(double lat, DateTime at) => Position(
  latitude: lat,
  longitude: 31.2357,
  timestamp: at,
  accuracy: 5,
  altitude: 0,
  altitudeAccuracy: 0,
  heading: 0,
  headingAccuracy: 0,
  speed: 0,
  speedAccuracy: 0,
);

/// Extends (not implements) [GeolocatorPlatform] so the token check passes.
class _Geo extends GeolocatorPlatform {
  Position? cached;
  final positions = StreamController<Position>.broadcast();
  int streams = 0;

  @override
  Future<LocationPermission> checkPermission() async => LocationPermission.whileInUse;

  @override
  Future<Position?> getLastKnownPosition({bool forceLocationManager = false}) async => cached;

  @override
  Stream<Position> getPositionStream({LocationSettings? locationSettings}) {
    streams++;
    return positions.stream;
  }
}

void main() {
  final stale = DateTime.utc(2026, 12, 8, 9); // an old fix somewhere else (the emulator default, a cell far away)
  final now = DateTime.utc(2026, 12, 8, 10);

  test('warm-up: a newer fix from the warm-up beats the stale platform cache', () async {
    final geo = _Geo()..cached = _pos(37.42, stale);
    final source = GeolocatorFixSource(platform: geo, target: TargetPlatform.android);
    final stop = source.warmUp();
    geo.positions.add(_pos(30.0444, now));
    await pumpEventQueue();
    final last = await source.lastKnown();
    expect(last!.lat, 30.0444);
    expect(last.capturedAt, now, reason: 'the fix time, not the time it arrived (keeps the 10 s rule)');
    stop();
  });

  test('warm-up: the platform cache wins when it is newer', () async {
    final geo = _Geo()..cached = _pos(30.05, now);
    final source = GeolocatorFixSource(platform: geo, target: TargetPlatform.android);
    final stop = source.warmUp();
    geo.positions.add(_pos(30.0444, stale));
    await pumpEventQueue();
    expect((await source.lastKnown())!.lat, 30.05);
    stop();
  });

  test('no warm-up fix yet: the platform cache as before', () async {
    final geo = _Geo()..cached = _pos(37.42, stale);
    final source = GeolocatorFixSource(platform: geo, target: TargetPlatform.android);
    expect((await source.lastKnown())!.lat, 37.42);
  });

  test('stop cancels the warm-up listener', () async {
    final geo = _Geo();
    final source = GeolocatorFixSource(platform: geo, target: TargetPlatform.android);
    final stop = source.warmUp();
    expect(geo.positions.hasListener, isTrue);
    stop();
    await pumpEventQueue();
    expect(geo.positions.hasListener, isFalse);
  });
}
