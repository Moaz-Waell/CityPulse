import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:meta/meta.dart';

/// One point of the live track (SAD Table 4.6 `gps`, P4-02 §10). Built only
/// through [TrackPoint.fromFix], so every point is valid on the wire:
/// `seq` ≥ 0, `lat` −90..90, `lng` −180..180, `acc` 0..10 000 or absent,
/// `spd`/`hdg` ≥ 0 or absent, `ts` UTC ending in `Z`.
@immutable
class TrackPoint {
  const new _({required this.seq, required this.lat, required this.lng, required this.ts, this.acc, this.spd, this.hdg});

  /// Largest `acc` the server accepts.
  static const maxAccuracyM = 10000.0;

  final int seq;
  final double lat;
  final double lng;
  final double? acc;
  final double? spd;
  final double? hdg;

  /// UTC.
  final DateTime ts;

  /// `null` when the fix cannot be sent (bad coordinates or a negative seq).
  static TrackPoint? fromFix(int seq, GeoPoint fix, {double? speed, double? heading}) {
    if (seq < 0) return null;
    if (!fix.lat.isFinite || !fix.lng.isFinite || fix.lat.abs() > 90 || fix.lng.abs() > 180) return null;
    final acc = fix.accuracyM;
    return TrackPoint._(
      seq: seq,
      lat: fix.lat,
      lng: fix.lng,
      acc: acc.isFinite && acc >= 0 && acc <= maxAccuracyM ? acc : null,
      spd: _nonNegative(speed),
      hdg: heading != null && heading.isFinite && heading >= 0 && heading <= 360 ? heading : null,
      ts: fix.capturedAt.toUtc(),
    );
  }

  static double? _nonNegative(double? v) => v != null && v.isFinite && v >= 0 ? v : null;

  /// The point as it goes inside a `gps` frame or a `gps_batch`.
  Map<String, Object> toJson() => {
    'seq': seq,
    'lat': lat,
    'lng': lng,
    'acc': ?acc,
    'spd': ?spd,
    'hdg': ?hdg,
    'ts': ts.toUtc().toIso8601String(),
  };

  /// No coordinates (personal data).
  @override
  String toString() => 'TrackPoint(#$seq)';
}

/// Points not yet confirmed by an `ack` (FR-07, §19.11): at most [capacity]
/// (oldest dropped), cut at each `ack`, resent after a reconnect as
/// `gps_batch` chunks of ≤ [chunkSize].
class TrackBuffer {
  new({this.capacity = 2000, this.chunkSize = 50});

  final int capacity;
  final int chunkSize;
  final List<TrackPoint> _points = [];

  int get length => _points.length;

  bool get isEmpty => _points.isEmpty;

  List<TrackPoint> get points => List.unmodifiable(_points);

  /// Points dropped because the buffer was full (for the log only).
  int dropped = 0;

  void add(TrackPoint point) {
    _points.add(point);
    if (_points.length > capacity) {
      final over = _points.length - capacity;
      _points.removeRange(0, over);
      dropped += over;
    }
  }

  /// The server has every point up to [seq] (`ack` or `ready.last_seq`).
  void ackUpTo(int seq) => _points.removeWhere((p) => p.seq <= seq);

  /// Points with `seq > afterSeq`, in `seq` order, as chunks of ≤ [chunkSize].
  List<List<TrackPoint>> chunksAfter(int afterSeq) {
    final pending = [
      for (final p in _points)
        if (p.seq > afterSeq) p,
    ]..sort((a, b) => a.seq.compareTo(b.seq));
    return [
      for (var i = 0; i < pending.length; i += chunkSize)
        pending.sublist(i, i + chunkSize > pending.length ? pending.length : i + chunkSize),
    ];
  }
}
