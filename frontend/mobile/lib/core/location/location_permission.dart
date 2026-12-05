import 'package:geolocator/geolocator.dart';

/// Where the app stands with location access.
enum LocationAccess {
  /// While-in-use or always.
  granted,

  /// Denied this time; asking again is allowed.
  denied,

  /// "Don't ask again" / restricted: only the system settings can change it.
  deniedForever,

  /// Location services (GPS) are switched off on the device.
  serviceDisabled,
}

LocationAccess locationAccessFrom(LocationPermission p) => switch (p) {
  LocationPermission.always || LocationPermission.whileInUse => LocationAccess.granted,
  LocationPermission.deniedForever => LocationAccess.deniedForever,
  LocationPermission.denied || LocationPermission.unableToDetermine => LocationAccess.denied,
};

/// Explain → request → "open settings" (P1-05 R6). The UI pieces are
/// callbacks so each feature shows its own copy:
///
/// - [explain] shows why location is needed; return `false` to stop.
/// - [offerSettings] runs when access is denied forever (or services are
///   off); return `true` if the user chose "Open settings".
///
/// Returns the access after the flow. Never requests a permission without
/// the explanation first.
Future<LocationAccess> runLocationPermissionFlow({
  required GeolocatorPlatform platform,
  required Future<bool> Function() explain,
  required Future<bool> Function(LocationAccess reason) offerSettings,
}) async {
  if (!await platform.isLocationServiceEnabled()) {
    if (await offerSettings(LocationAccess.serviceDisabled)) await platform.openLocationSettings();
    return LocationAccess.serviceDisabled;
  }
  var access = locationAccessFrom(await platform.checkPermission());
  if (access == LocationAccess.granted) return access;

  if (access == LocationAccess.denied) {
    if (!await explain()) return access;
    access = locationAccessFrom(await platform.requestPermission());
  }
  if (access == LocationAccess.deniedForever && await offerSettings(LocationAccess.deniedForever)) {
    await platform.openAppSettings();
  }
  return access;
}
