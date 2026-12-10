import 'dart:math' as math;

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';

/// Server geofence for the completion photo (`GEOFENCE_M`, §20.8). The app
/// only **hints**; PostGIS decides.
const double geofenceM = 50;

/// A completion photo needs a fix at most this old (§20.7).
const Duration freshFixMaxAge = Duration(seconds: 10);

/// How long the shutter waits for a fresh fix before "Waiting for GPS…".
const Duration freshFixWait = Duration(seconds: 5);

/// `accuracy_m` range the API accepts (§20.3).
const double maxAccuracyM = 10000;

const double _earthRadiusM = 6371008.8;

/// Great-circle distance (haversine), for the live hint only.
double distanceMeters(WorkSite a, WorkSite b) {
  double rad(double d) => d * math.pi / 180;
  final dLat = rad(b.lat - a.lat);
  final dLng = rad(b.lng - a.lng);
  final h = math.pow(math.sin(dLat / 2), 2) + math.cos(rad(a.lat)) * math.cos(rad(b.lat)) * math.pow(math.sin(dLng / 2), 2);
  return 2 * _earthRadiusM * math.asin(math.min(1, math.sqrt(h)));
}

/// `true` when [fix] was taken at most [freshFixMaxAge] before [now].
bool isFresh(GeoPoint? fix, DateTime now) => fix != null && now.difference(fix.capturedAt) <= freshFixMaxAge;

bool _accuracyOk(double acc) => !acc.isNaN && acc >= 0 && acc <= maxAccuracyM;

/// The fix may be sent with a completion photo: real (R-11), fresh, and an
/// accuracy the API accepts.
bool canComplete(GeoPoint? fix, DateTime now) => fix != null && !fix.isMocked && isFresh(fix, now) && _accuracyOk(fix.accuracyM);

enum GeofenceState { noFix, inside, outside, mocked }

/// What `CpGeofenceHint` shows for the newest fix.
class GeofenceHint {
  const new(this.state, {this.distanceM, this.accuracyM});

  final GeofenceState state;
  final double? distanceM;
  final double? accuracyM;

  /// No fix yet, or a mock location (R-11). Outside 50 m still may try.
  bool get blocksShutter => state == GeofenceState.noFix || state == GeofenceState.mocked;
}

GeofenceHint geofenceHint(GeoPoint? fix, WorkSite site) {
  if (fix == null) return const GeofenceHint(GeofenceState.noFix);
  if (fix.isMocked) return GeofenceHint(GeofenceState.mocked, accuracyM: fix.accuracyM);
  final d = distanceMeters(WorkSite(lat: fix.lat, lng: fix.lng), site);
  return GeofenceHint(d <= geofenceM ? GeofenceState.inside : GeofenceState.outside, distanceM: d, accuracyM: fix.accuracyM);
}

/// The detail screen's one primary action.
enum CrewAction { startTravel, startWork, complete, none }

CrewAction primaryActionFor(String ticketStatus) => switch (ticketStatus) {
  'ASSIGNED' => CrewAction.startTravel,
  'EN_ROUTE' => CrewAction.startWork,
  'IN_PROGRESS' => CrewAction.complete,
  _ => CrewAction.none,
};
