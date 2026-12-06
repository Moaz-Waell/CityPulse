import 'package:meta/meta.dart';

/// Fields of the home address form (`PUT /api/identity/me/address`).
enum AddressField { governorate, district, street, building, floor, apartment }

/// Why a field is not accepted.
enum AddressFieldIssue { required, tooLong }

/// Limits of P2-01 R5: governorate, district, street, building 1–100
/// characters; floor, apartment optional, at most 20.
abstract final class AddressLimits {
  static const requiredMax = 100;
  static const optionalMax = 20;

  static const Set<AddressField> required = {AddressField.governorate, AddressField.district, AddressField.street, AddressField.building};

  static int maxFor(AddressField f) => required.contains(f) ? requiredMax : optionalMax;
}

/// Reverse-geocoder answer (`GET /address/lookup`), any part may be `null`.
@immutable
class AddressSuggestion {
  const new({this.governorate, this.district, this.street});

  factory fromJson(Map<String, dynamic> json) {
    String? text(String key) => json[key] is String && (json[key] as String).trim().isNotEmpty ? json[key] as String : null;
    return AddressSuggestion(governorate: text('governorate'), district: text('district'), street: text('street'));
  }

  final String? governorate;
  final String? district;
  final String? street;

  @override
  String toString() => 'AddressSuggestion()';
}

/// What the user typed + where the pin is. Validate with [validate], then
/// turn into a [HomeAddress] with [toAddress].
@immutable
class HomeAddressDraft {
  const new({
    required this.lat,
    required this.lng,
    this.governorate = '',
    this.district = '',
    this.street = '',
    this.building = '',
    this.floor = '',
    this.apartment = '',
  });

  final double lat;
  final double lng;
  final String governorate;
  final String district;
  final String street;
  final String building;
  final String floor;
  final String apartment;

  String valueOf(AddressField f) => switch (f) {
    AddressField.governorate => governorate,
    AddressField.district => district,
    AddressField.street => street,
    AddressField.building => building,
    AddressField.floor => floor,
    AddressField.apartment => apartment,
  };

  /// Empty map = valid. Values are trimmed before the checks.
  Map<AddressField, AddressFieldIssue> validate() => {for (final f in AddressField.values) f: ?_issue(f)};

  AddressFieldIssue? _issue(AddressField f) {
    final v = valueOf(f).trim();
    if (AddressLimits.required.contains(f) && v.isEmpty) return AddressFieldIssue.required;
    if (v.length > AddressLimits.maxFor(f)) return AddressFieldIssue.tooLong;
    return null;
  }

  /// Trimmed; empty optional fields become `null` (never `""`).
  HomeAddress toAddress() {
    String? optional(String v) => v.trim().isEmpty ? null : v.trim();
    return HomeAddress(
      lat: lat,
      lng: lng,
      governorate: governorate.trim(),
      district: district.trim(),
      street: street.trim(),
      building: building.trim(),
      floor: optional(floor),
      apartment: optional(apartment),
    );
  }

  @override
  String toString() => 'HomeAddressDraft()';
}

/// The saved home address (SAD Table 4.3 `PUT /me/address`).
@immutable
class HomeAddress {
  const new({
    required this.lat,
    required this.lng,
    required this.governorate,
    required this.district,
    required this.street,
    required this.building,
    this.floor,
    this.apartment,
  });

  final double lat;
  final double lng;
  final String governorate;
  final String district;
  final String street;
  final String building;
  final String? floor;
  final String? apartment;

  /// Request body: `{home: {lat, lng}, governorate, district, street, building, floor, apartment}`.
  Map<String, Object?> toJson() => {
    'home': {'lat': lat, 'lng': lng},
    'governorate': governorate,
    'district': district,
    'street': street,
    'building': building,
    'floor': floor,
    'apartment': apartment,
  };

  /// No address text or coordinates in logs.
  @override
  String toString() => 'HomeAddress()';
}
