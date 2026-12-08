/// SOS branches, sub-types and default priorities (architecture.md §19.2,
/// FR-06). Wire codes are the API's; client labels are l10n strings keyed by
/// code (`sos_messages.dart`).
library;

/// `branch` on the wire (OpenAPI `Branch`).
enum SosBranch {
  police('POLICE'),
  ambulance('AMBULANCE'),
  fire('FIRE'),

  /// The panic button ("Immediate SOS / Unsure"): no sub-type, always P1.
  unclassified('UNCLASSIFIED');

  new(this.wire);

  final String wire;

  /// The three tiles under the panic button, in screen order.
  static const List<SosBranch> tiles = [police, ambulance, fire];

  static SosBranch? fromWire(Object? wire) {
    for (final b in values) {
      if (b.wire == wire) return b;
    }
    return null;
  }

  /// The four sub-options of this branch, in §19.2 order (empty for UNCLASSIFIED).
  List<SosSubType> get subTypes => [
    for (final s in SosSubType.values)
      if (s.branch == this) s,
  ];
}

/// `priority` on the wire (OpenAPI `Priority`).
enum SosPriority {
  p1('P1'),
  p2('P2'),
  p3('P3');

  new(this.wire);

  final String wire;

  static SosPriority? fromWire(Object? wire) {
    for (final p in values) {
      if (p.wire == wire) return p;
    }
    return null;
  }
}

/// `sub_type` codes (§19.2) with their branch and default priority.
enum SosSubType {
  trafficAccident('TRAFFIC_ACCIDENT', SosBranch.police, SosPriority.p2),
  violentCrime('VIOLENT_CRIME', SosBranch.police, SosPriority.p1),
  robberyTheft('ROBBERY_THEFT', SosBranch.police, SosPriority.p2),
  publicDisturbance('PUBLIC_DISTURBANCE', SosBranch.police, SosPriority.p3),
  severeBleeding('SEVERE_BLEEDING', SosBranch.ambulance, SosPriority.p1),
  unconscious('UNCONSCIOUS', SosBranch.ambulance, SosPriority.p1),
  heartBreathing('HEART_BREATHING', SosBranch.ambulance, SosPriority.p1),
  burnsPoisoning('BURNS_POISONING', SosBranch.ambulance, SosPriority.p1),
  buildingFire('BUILDING_FIRE', SosBranch.fire, SosPriority.p1),
  vehicleFire('VEHICLE_FIRE', SosBranch.fire, SosPriority.p2),
  gasLeak('GAS_LEAK', SosBranch.fire, SosPriority.p1),
  trappedCollapse('TRAPPED_COLLAPSE', SosBranch.fire, SosPriority.p1);

  new(this.wire, this.branch, this.defaultPriority);

  final String wire;
  final SosBranch branch;
  final SosPriority defaultPriority;

  static SosSubType? fromWire(Object? wire) {
    for (final s in values) {
      if (s.wire == wire) return s;
    }
    return null;
  }
}
