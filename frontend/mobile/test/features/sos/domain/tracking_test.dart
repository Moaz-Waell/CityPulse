import 'dart:convert';

import 'package:citypulse_mobile/features/sos/domain/track_buffer.dart';
import 'package:citypulse_mobile/features/sos/domain/tracking_session.dart';
import 'package:flutter_test/flutter_test.dart';

import '../sos_fakes.dart';

class _Socket implements TrackSocket {
  bool open = true;
  final List<Map<String, dynamic>> frames = [];

  /// Every seq sent since the last [newConnection].
  final List<int> seqsThisConnection = [];

  void newConnection() => seqsThisConnection.clear();

  @override
  bool send(Map<String, dynamic> frame) {
    if (!open) return false;
    // Round-trip through JSON like the real socket.
    final f = jsonDecode(jsonEncode(frame)) as Map<String, dynamic>;
    frames.add(f);
    if (f['type'] == 'gps') seqsThisConnection.add(f['seq'] as int);
    if (f['type'] == 'gps_batch') {
      for (final p in (f['points'] as List).cast<Map<String, dynamic>>()) {
        seqsThisConnection.add(p['seq'] as int);
      }
    }
    return true;
  }
}

TrackPoint point(int seq) => TrackPoint.fromFix(seq, fix(at: t0.add(Duration(seconds: 3 * seq))))!;

/// The server-side checks of `parse_point` (P4-02).
bool validOnWire(Map<String, dynamic> p) {
  final seq = p['seq'];
  final lat = p['lat'];
  final lng = p['lng'];
  final acc = p['acc'];
  final ts = p['ts'];
  return seq is int &&
      seq >= 0 &&
      lat is num &&
      lat.isFinite &&
      lat.abs() <= 90 &&
      lng is num &&
      lng.isFinite &&
      lng.abs() <= 180 &&
      (acc == null || (acc is num && acc >= 0 && acc <= 10000)) &&
      (p['spd'] == null || (p['spd'] as num) >= 0) &&
      (p['hdg'] == null || (p['hdg'] as num) >= 0) &&
      ts is String &&
      ts.endsWith('Z') &&
      DateTime.tryParse(ts) != null;
}

void main() {
  group('TrackPoint hygiene', () {
    test('acc omitted when > 10 000 or not finite; spd/hdg omitted when negative', () {
      expect(TrackPoint.fromFix(1, fix(acc: 20000))!.toJson().containsKey('acc'), isFalse);
      expect(TrackPoint.fromFix(1, fix(acc: double.nan))!.toJson().containsKey('acc'), isFalse);
      expect(TrackPoint.fromFix(1, fix(acc: double.infinity))!.toJson().containsKey('acc'), isFalse);
      final j = TrackPoint.fromFix(1, fix(), speed: -1, heading: -1)!.toJson();
      expect(j.containsKey('spd'), isFalse);
      expect(j.containsKey('hdg'), isFalse);
      expect(TrackPoint.fromFix(1, fix(), speed: 1.4, heading: 90)!.toJson(), containsPair('hdg', 90));
    });

    test('invalid lat/lng → no point', () {
      expect(TrackPoint.fromFix(1, fix(lat: 91)), isNull);
      expect(TrackPoint.fromFix(1, fix(lng: -181)), isNull);
      expect(TrackPoint.fromFix(1, fix(lat: double.nan)), isNull);
    });

    test('ts is always UTC with Z', () {
      final local = DateTime(2026, 12, 8, 12);
      expect(TrackPoint.fromFix(1, fix(at: local))!.toJson()['ts'], endsWith('Z'));
    });

    test('a batch built from mixed points is always valid', () {
      final s = _Socket();
      final session = TrackingSession(socket: s);
      final inputs = [
        fix(),
        fix(acc: 1000000000),
        fix(lat: 95),
        fix(acc: double.nan),
        fix(lng: double.infinity),
        fix(at: DateTime(2026, 12, 8, 12)),
        fix(acc: -3),
      ];
      for (final f in inputs) {
        session
          ..onFix(TrackFix(f, speed: -2, heading: double.nan))
          ..tick();
      }
      session.onReady(0);
      final batch = s.frames.single;
      expect(batch['type'], 'gps_batch');
      final points = (batch['points'] as List).cast<Map<String, dynamic>>();
      expect(points, hasLength(5), reason: 'the two bad coordinates are dropped');
      expect(points.every(validOnWire), isTrue);
    });

    test('toString has no coordinates', () => expect(point(1).toString(), isNot(contains('30.0'))));
  });

  group('TrackBuffer', () {
    test('cap 2 000, oldest dropped', () {
      final b = TrackBuffer();
      for (var i = 1; i <= 2005; i++) {
        b.add(point(i));
      }
      expect(b.length, 2000);
      expect(b.points.first.seq, 6);
      expect(b.dropped, 5);
    });

    test('chunks of ≤ 50 in seq order after a seq', () {
      final b = TrackBuffer();
      for (var i = 1; i <= 120; i++) {
        b.add(point(i));
      }
      final chunks = b.chunksAfter(10);
      expect(chunks.map((c) => c.length), [50, 50, 10]);
      expect(chunks.first.first.seq, 11);
      expect(chunks.last.last.seq, 120);
    });

    test('cut at ack', () {
      final b = TrackBuffer();
      for (var i = 1; i <= 12; i++) {
        b.add(point(i));
      }
      b.ackUpTo(10);
      expect(b.points.map((p) => p.seq), [11, 12]);
    });
  });

  group('TrackingSession', () {
    late _Socket socket;
    late TrackingSession session;

    void tickWith([double lat = 30.0444]) {
      session
        ..onFix(TrackFix(fix(lat: lat)))
        ..tick();
    }

    setUp(() {
      socket = _Socket();
      session = TrackingSession(socket: socket);
    });

    test('nothing is sent before ready', () {
      tickWith();
      tickWith();
      expect(socket.frames, isEmpty);
      expect(session.buffer.length, 2);
    });

    test('one gps per tick (3 s cadence), no new fix → nothing sent', () {
      session.onReady(0);
      tickWith();
      expect(session.tick(), isNull, reason: 'no new fix since the last tick');
      tickWith();
      expect(socket.frames.map((f) => '${f['type']}#${f['seq']}'), ['gps#1', 'gps#2']);
      expect(socket.frames.first['ts'], endsWith('Z'));
    });

    test('ready.last_seq: resume after it (re-attach after an app restart)', () {
      session.onReady(41);
      tickWith();
      expect(socket.frames.single['seq'], 42);
    });

    test('offline points → gps_batch after ready, only seq > last_seq, then live points', () {
      session.onReady(0);
      tickWith(); // seq 1 live
      session.connectionLost();
      socket.open = false;
      for (var i = 0; i < 60; i++) {
        tickWith();
      }
      socket
        ..open = true
        ..newConnection();
      session.onReady(5); // the server has up to 5
      tickWith();
      final types = socket.frames.skip(1).map((f) => f['type']).toList();
      expect(types, ['gps_batch', 'gps_batch', 'gps']);
      final batchSeqs = [
        for (final f in socket.frames.where((f) => f['type'] == 'gps_batch'))
          for (final p in (f['points'] as List).cast<Map<String, dynamic>>()) p['seq'] as int,
      ];
      expect(batchSeqs.first, 6);
      expect(batchSeqs.last, 61);
      expect(socket.frames.where((f) => f['type'] == 'gps_batch').every((f) => (f['points'] as List).length <= 50), isTrue);
      expect(socket.frames.last['seq'], 62);
    });

    test('no seq is ever sent twice on one connection (unacked points are not resent)', () {
      session.onReady(0);
      for (var i = 0; i < 30; i++) {
        tickWith();
        if (i == 9) session.onAck(5); // partial ack
      }
      expect(socket.seqsThisConnection.toSet().length, socket.seqsThisConnection.length);
      // A second ready on the same connection would resend; the server sends one per connection.
      expect(session.buffer.points.first.seq, 6);
    });

    test('a failed send marks the session not ready; the point stays buffered', () {
      session.onReady(0);
      socket.open = false;
      tickWith();
      expect(session.ready, isFalse);
      expect(session.buffer.points.single.seq, 1);
    });

    test('ack cuts the buffer', () {
      session.onReady(0);
      for (var i = 0; i < 7; i++) {
        tickWith();
      }
      session.onAck(5);
      expect(session.buffer.points.map((p) => p.seq), [6, 7]);
    });
  });
}
