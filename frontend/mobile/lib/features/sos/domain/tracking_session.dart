import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/features/sos/domain/track_buffer.dart';
import 'package:meta/meta.dart';

/// Where the app sends track frames. `send` returns `false` when the socket
/// is not open (the frame is not sent).
abstract interface class TrackSocket {
  bool send(Map<String, dynamic> frame);
}

/// One GPS fix with the optional motion values (`spd` m/s, `hdg` degrees).
@immutable
class TrackFix {
  const new(this.point, {this.speed, this.heading});

  final GeoPoint point;
  final double? speed;
  final double? heading;
}

/// The live-tracking rules of one alert (FR-07, SAD Table 4.6, P4-02 §10):
///
/// - Nothing is sent before the server's `ready` on each connection.
/// - On `ready {last_seq}`: the next `seq` is `max(next, last_seq + 1)` (so an
///   app restart and re-attach continues after the server's trail), the
///   buffer drops everything ≤ `last_seq`, and the rest goes out as
///   `gps_batch` chunks of ≤ 50 — **only here**, never again on the same
///   connection (the trail has no de-duplication).
/// - Every [tick] (each 3 s) turns the newest unsent fix into one point: it
///   always enters the buffer; while ready it is also sent as one `gps` frame.
/// - `ack {seq}` cuts the buffer up to `seq`.
/// - [connectionLost] → buffered until the next `ready`.
class TrackingSession {
  new({required this.socket, TrackBuffer? buffer}) : buffer = buffer ?? TrackBuffer();

  final TrackSocket socket;
  final TrackBuffer buffer;

  int _nextSeq = 1;
  bool _ready = false;
  TrackFix? _latest;

  /// Highest seq sent on the current connection (no seq is sent twice on one connection).
  int _sentUpTo = -1;

  bool get ready => _ready;

  int get nextSeq => _nextSeq;

  /// Frames sent on the current connection, for the debug log (counts only).
  int framesSent = 0;

  /// The newest fix; [tick] sends it.
  // A method on purpose: it reads like the other `on…` events of the session.
  // ignore: use_setters_to_change_properties
  void onFix(TrackFix fix) => _latest = fix;

  /// The server accepted the auth frame and told us its newest trail seq.
  void onReady(int lastSeq) {
    _ready = true;
    if (lastSeq + 1 > _nextSeq) _nextSeq = lastSeq + 1;
    buffer.ackUpTo(lastSeq);
    _sentUpTo = lastSeq;
    for (final chunk in buffer.chunksAfter(lastSeq)) {
      final sent = _send({
        'type': 'gps_batch',
        'points': [for (final p in chunk) p.toJson()],
      });
      if (!sent) return;
      _sentUpTo = chunk.last.seq;
    }
  }

  void onAck(int seq) => buffer.ackUpTo(seq);

  /// The socket closed or is reconnecting.
  void connectionLost() => _ready = false;

  /// The 3 s cadence: the newest fix becomes the next point. Returns the
  /// point (or `null` when there was no new usable fix).
  TrackPoint? tick() {
    final fix = _latest;
    if (fix == null) return null;
    _latest = null;
    final point = TrackPoint.fromFix(_nextSeq, fix.point, speed: fix.speed, heading: fix.heading);
    if (point == null) return null;
    _nextSeq++;
    buffer.add(point);
    if (_ready && point.seq > _sentUpTo && _send({'type': 'gps', ...point.toJson()})) _sentUpTo = point.seq;
    return point;
  }

  bool _send(Map<String, dynamic> frame) {
    final ok = socket.send(frame);
    if (ok) {
      framesSent++;
    } else {
      _ready = false;
    }
    return ok;
  }
}
