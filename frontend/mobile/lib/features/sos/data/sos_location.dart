import 'dart:async';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/location/location_service.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_ports.dart';
import 'package:citypulse_mobile/features/sos/domain/tracking_session.dart';
import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'sos_location.g.dart';

/// [SosFixSource] on `geolocator` 14. Never asks for a permission (the SOS
/// screen does that without blocking the send) and never throws.
class GeolocatorFixSource implements SosFixSource {
  new({GeolocatorPlatform? platform, TargetPlatform? target})
    : _platform = platform ?? GeolocatorPlatform.instance,
      _target = target ?? defaultTargetPlatform;

  final GeolocatorPlatform _platform;
  final TargetPlatform _target;

  /// The newest fix of the warm-up listener.
  GeoPoint? _warm;

  Future<bool> _allowed() async {
    try {
      final p = await _platform.checkPermission();
      return p == LocationPermission.whileInUse || p == LocationPermission.always;
    } on Object {
      return false;
    }
  }

  /// The newer of the warm-up fix and the platform cache (by fix time).
  @override
  Future<GeoPoint?> lastKnown() async {
    if (!await _allowed()) return null;
    GeoPoint? cached;
    try {
      final p = await _platform.getLastKnownPosition();
      cached = p == null ? null : LocationService.toGeoPoint(p);
    } on Object {
      cached = null;
    }
    final warm = _warm;
    if (warm == null) return cached;
    if (cached == null) return warm;
    return warm.capturedAt.isAfter(cached.capturedAt) ? warm : cached;
  }

  /// Same settings as tracking: on Android both share one platform stream,
  /// which only stops when its last listener leaves.
  @override
  void Function() warmUp() {
    final sub = _platform
        .getPositionStream(locationSettings: _streamSettings(_target))
        .listen((p) => _warm = LocationService.toGeoPoint(p), onError: (Object _) {});
    return () => unawaited(sub.cancel());
  }

  @override
  Future<GeoPoint?> fresh(Duration cap) async {
    if (!await _allowed()) return null;
    try {
      final settings = _target == TargetPlatform.android
          ? AndroidSettings(accuracy: LocationAccuracy.high, timeLimit: cap)
          : LocationSettings(accuracy: LocationAccuracy.high, timeLimit: cap);
      final p = await _platform.getCurrentPosition(locationSettings: settings).timeout(cap + const Duration(milliseconds: 200));
      return LocationService.toGeoPoint(p);
    } on Object {
      return null;
    }
  }
}

@Riverpod(keepAlive: true)
SosFixSource sosFixSource(Ref ref) => GeolocatorFixSource();

/// Live fixes for tracking (every 3 s while the foreground service holds the
/// process). Mock fixes are delivered too (R-11: logged, never blocking).
typedef TrackFixStream = Stream<TrackFix> Function();

@Riverpod(keepAlive: true)
TrackFixStream trackFixStream(Ref ref) =>
    () => _positions(GeolocatorPlatform.instance);

/// The 3 s GPS stream settings (tracking and the SOS screen's warm-up).
LocationSettings _streamSettings(TargetPlatform target) => target == TargetPlatform.android
    ? AndroidSettings(accuracy: LocationAccuracy.high, intervalDuration: LocationService.defaultInterval)
    : const LocationSettings(accuracy: LocationAccuracy.high);

Stream<TrackFix> _positions(GeolocatorPlatform platform) {
  var mockLogged = false;
  return platform.getPositionStream(locationSettings: _streamSettings(defaultTargetPlatform)).map((p) {
    if (p.isMocked && !mockLogged) {
      mockLogged = true;
      AppLog.info('tracking: mock location reported (sent anyway, R-11)');
    }
    return TrackFix(LocationService.toGeoPoint(p), speed: p.speed, heading: p.heading);
  });
}

/// Location permission on the SOS screen: asked once at open, never awaited
/// by the send. Returns `true` when granted.
typedef SosLocationPermission = Future<bool> Function();

@Riverpod(keepAlive: true)
SosLocationPermission sosLocationPermission(Ref ref) => () async {
  try {
    final platform = GeolocatorPlatform.instance;
    var p = await platform.checkPermission();
    if (p == LocationPermission.denied) p = await platform.requestPermission();
    return p == LocationPermission.whileInUse || p == LocationPermission.always;
  } on Object {
    return false;
  }
};
