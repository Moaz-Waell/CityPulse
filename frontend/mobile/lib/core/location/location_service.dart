import 'dart:async';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/location/location_permission.dart';
import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'location_service.g.dart';

/// Android reported a mock-location fix (R-11). Carries the [point], so the
/// caller decides: e.g. civic completion photos reject it, SOS flags it but
/// still sends it (an emergency is never blocked).
class MockLocationException implements Exception {
  const new(this.point);

  final GeoPoint point;

  @override
  String toString() => 'MockLocationException()';
}

/// No fix could be obtained (services off, permission missing, timeout).
class LocationUnavailableException implements Exception {
  const new(this.reason);

  final LocationUnavailableReason reason;

  @override
  String toString() => 'LocationUnavailableException(${reason.name})';
}

enum LocationUnavailableReason { serviceDisabled, permissionDenied, timeout, unknown }

/// Wraps `geolocator` (P1-05 R6): permission flow, one high-accuracy fix with
/// a 10 s timeout, a 3 s foreground stream, and mock detection. The
/// foreground *service* for SOS tracking comes in P4-05.
class LocationService {
  new({GeolocatorPlatform? platform, TargetPlatform? targetPlatform})
    : _platform = platform ?? GeolocatorPlatform.instance,
      _target = targetPlatform ?? defaultTargetPlatform;

  final GeolocatorPlatform _platform;
  final TargetPlatform _target;

  static const fixTimeout = Duration(seconds: 10);
  static const defaultInterval = Duration(seconds: 3);

  Future<LocationAccess> checkAccess() async {
    if (!await _platform.isLocationServiceEnabled()) return LocationAccess.serviceDisabled;
    return locationAccessFrom(await _platform.checkPermission());
  }

  /// See [runLocationPermissionFlow].
  Future<LocationAccess> ensureAccess({
    required Future<bool> Function() explain,
    required Future<bool> Function(LocationAccess reason) offerSettings,
  }) => runLocationPermissionFlow(platform: _platform, explain: explain, offerSettings: offerSettings);

  Future<bool> openAppSettings() => _platform.openAppSettings();

  /// One high-accuracy fix within [fixTimeout].
  ///
  /// Throws [MockLocationException] for a mocked fix unless [allowMocked]
  /// (then the returned point has `isMocked: true`), and
  /// [LocationUnavailableException] when no fix is possible.
  Future<GeoPoint> currentPosition({bool allowMocked = false}) async {
    final Position position;
    try {
      position = await _platform
          .getCurrentPosition(locationSettings: _settings(timeLimit: fixTimeout))
          .timeout(fixTimeout + const Duration(seconds: 1));
    } on Object catch (e) {
      throw _unavailable(e);
    }
    final point = toGeoPoint(position);
    if (point.isMocked && !allowMocked) throw MockLocationException(point);
    return point;
  }

  /// Fixes every [interval] while the app is in the foreground.
  ///
  /// A mocked fix is delivered as a [MockLocationException] **error event**
  /// (unless [allowMocked]); the stream stays open.
  Stream<GeoPoint> positionStream({Duration interval = defaultInterval, bool allowMocked = false}) => _platform
      .getPositionStream(locationSettings: _settings(interval: interval))
      .handleError((Object e) => throw _unavailable(e), test: (e) => e is! MockLocationException)
      .map((p) {
        final point = toGeoPoint(p);
        if (point.isMocked && !allowMocked) throw MockLocationException(point);
        return point;
      });

  LocationSettings _settings({Duration? timeLimit, Duration? interval}) {
    if (_target == TargetPlatform.android) {
      return AndroidSettings(accuracy: LocationAccuracy.high, timeLimit: timeLimit, intervalDuration: interval);
    }
    return LocationSettings(accuracy: LocationAccuracy.high, timeLimit: timeLimit);
  }

  static GeoPoint toGeoPoint(Position p) =>
      GeoPoint(lat: p.latitude, lng: p.longitude, accuracyM: p.accuracy, capturedAt: p.timestamp.toUtc(), isMocked: p.isMocked);

  static LocationUnavailableException _unavailable(Object e) => switch (e) {
    LocationServiceDisabledException() => const LocationUnavailableException(LocationUnavailableReason.serviceDisabled),
    PermissionDeniedException() => const LocationUnavailableException(LocationUnavailableReason.permissionDenied),
    TimeoutException() => const LocationUnavailableException(LocationUnavailableReason.timeout),
    final LocationUnavailableException u => u,
    _ => const LocationUnavailableException(LocationUnavailableReason.unknown),
  };
}

@Riverpod(keepAlive: true)
LocationService locationService(Ref ref) => LocationService();
