import 'package:meta/meta.dart';

/// A GPS fix, platform-free (pure Dart). JSON shape of SAD Table 4.1
/// coordinates is `{"lat": …, "lng": …}`; [accuracyM] maps to `accuracy_m`.
@immutable
class GeoPoint {
  const new({required this.lat, required this.lng, required this.accuracyM, required this.capturedAt, this.isMocked = false});

  final double lat;
  final double lng;

  /// Horizontal accuracy radius in metres.
  final double accuracyM;

  /// UTC time of the fix.
  final DateTime capturedAt;

  /// Android reported the fix as coming from a mock-location provider (R-11).
  final bool isMocked;

  /// `{"lat", "lng"}` (SAD Table 4.1).
  Map<String, double> toLatLng() => {'lat': lat, 'lng': lng};

  @override
  bool operator ==(Object other) =>
      other is GeoPoint &&
      other.lat == lat &&
      other.lng == lng &&
      other.accuracyM == accuracyM &&
      other.capturedAt == capturedAt &&
      other.isMocked == isMocked;

  @override
  int get hashCode => Object.hash(lat, lng, accuracyM, capturedAt, isMocked);

  /// No coordinates: a position is personal data.
  @override
  String toString() => 'GeoPoint(acc: ${accuracyM.toStringAsFixed(0)} m, mocked: $isMocked)';
}
