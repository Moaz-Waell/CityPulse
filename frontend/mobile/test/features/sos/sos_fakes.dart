import 'dart:async';
import 'dart:collection';
import 'dart:convert';
import 'dart:typed_data';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/realtime/ws_client.dart';
import 'package:citypulse_mobile/features/sos/domain/call_session.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_ports.dart';

const alertId = '0b6e5d2a-1111-4c2b-9a77-3f0d6c1e2a10';
const callId = '9a8b7c6d-2222-4e5f-8a90-112233445566';

final t0 = DateTime.utc(2026, 12, 8, 10);

GeoPoint fix({double lat = 30.0444, double lng = 31.2357, double acc = 8, DateTime? at, bool mocked = false}) =>
    GeoPoint(lat: lat, lng: lng, accuracyM: acc, capturedAt: at ?? t0, isMocked: mocked);

Map<String, dynamic> alertJson({String status = 'RECEIVED', String? acknowledgedAt, bool audio = false}) => {
  'id': alertId,
  'branch': 'POLICE',
  'sub_type': 'TRAFFIC_ACCIDENT',
  'priority': 'P2',
  'status': status,
  'location': {'lat': 30.0444, 'lng': 31.2357},
  'accuracy_m': 8.0,
  'reporter_kyc_status': 'UNVERIFIED',
  'handled_by': null,
  'audio_available': audio,
  'seq': 1,
  'created_at': '2026-12-08T10:00:00Z',
  'acknowledged_at': acknowledgedAt,
  'dispatched_at': null,
  'on_scene_at': null,
  'closed_at': null,
};

SosReceipt receipt([String status = 'RECEIVED']) =>
    SosReceipt.fromJson({'emergency_id': alertId, 'status': status, 'priority': 'P1', 'track_url': '/ws/emergency/$alertId/track'})!;

Problem problem(int status, String code, {int? retryAfter}) =>
    Problem(code: code, title: code, status: status, retryable: status >= 500, retryAfter: retryAfter);

/// Scriptable emergency API. Each list answers in order; an entry is a value,
/// a [Problem] (thrown) or a [Completer] (answered by the test).
class FakeSosRepository implements SosRepository {
  final Queue<Object> sendReplies = Queue();
  final Queue<Object?> activeReplies = Queue();
  final Queue<Object> cancelReplies = Queue();
  final Queue<Object> audioUrlReplies = Queue();
  final Queue<Object> attachReplies = Queue();

  final List<SosRequest> sentRequests = [];
  final List<String> sentKeys = [];
  final List<String> sentBodies = [];
  int activeCalls = 0;

  /// `GET /mine/active` once [activeReplies] is empty (`null` = 204).
  ActiveAlert? defaultActive;
  int cancelCalls = 0;
  int audioUrlCalls = 0;
  final List<String> attachedKeys = [];

  static Future<T> _answer<T>(Object? reply, T Function() fallback) {
    if (reply is Problem) return Future.error(reply);
    if (reply is Completer<T>) return reply.future;
    if (reply is T) return Future.syncValue(reply);
    return Future.syncValue(fallback());
  }

  @override
  Future<SosReceipt> send(SosRequest request, {required String idempotencyKey}) {
    sentRequests.add(request);
    sentKeys.add(idempotencyKey);
    sentBodies.add(jsonEncode(request.toBody()));
    return _answer(sendReplies.isEmpty ? null : sendReplies.removeFirst(), receipt);
  }

  @override
  Future<ActiveAlert?> mineActive() {
    activeCalls++;
    final reply = activeReplies.isEmpty ? defaultActive : activeReplies.removeFirst();
    if (reply is Problem) return Future.error(reply);
    if (reply is Completer<ActiveAlert?>) return reply.future;
    return Future.syncValue(reply as ActiveAlert?);
  }

  @override
  Future<AlertView> cancel(String emergencyId) {
    cancelCalls++;
    return _answer(cancelReplies.isEmpty ? null : cancelReplies.removeFirst(), () => AlertView.fromJson(alertJson(status: 'CANCELLED'))!);
  }

  @override
  Future<AudioUploadTicket> audioUploadUrl(String emergencyId) {
    audioUrlCalls++;
    return _answer(
      audioUrlReplies.isEmpty ? null : audioUrlReplies.removeFirst(),
      () => const AudioUploadTicket(key: 'sos/$alertId/audio.m4a', url: 'http://storage.test/put', headers: {'Content-Type': 'audio/mp4'}),
    );
  }

  @override
  Future<void> attachAudio(String emergencyId, String key) async {
    attachedKeys.add(key);
    final reply = attachReplies.isEmpty ? null : attachReplies.removeFirst();
    if (reply is Problem) throw reply;
  }
}

ActiveAlert active({String status = 'RECEIVED'}) => ActiveAlert(
  alert: AlertView.fromJson(alertJson(status: status))!,
  trackUrl: '/ws/emergency/$alertId/track',
);

/// GPS for the send flow.
class FakeFixSource implements SosFixSource {
  new({this.last, this.freshFix});

  GeoPoint? last;
  GeoPoint? freshFix;
  int freshCalls = 0;
  int warmUps = 0;
  int warmStops = 0;

  /// Fresh fixes for the later "wait for a fix" polls (`null` = still none).
  final Queue<GeoPoint?> laterFixes = Queue();

  @override
  Future<GeoPoint?> lastKnown() async => last;

  @override
  void Function() warmUp() {
    warmUps++;
    return () => warmStops++;
  }

  @override
  Future<GeoPoint?> fresh(Duration cap) async {
    freshCalls++;
    if (freshCalls == 1) return freshFix;
    return laterFixes.isEmpty ? freshFix : laterFixes.removeFirst();
  }
}

/// Timers fired by the test.
class FakeTimers {
  final List<FakeTimer> timers = [];

  Timer start(Duration d, void Function() cb) {
    final t = FakeTimer(d, cb);
    timers.add(t);
    return t;
  }

  /// Fires every timer still active with exactly [d].
  void fire(Duration d) {
    for (final t in List.of(timers)) {
      if (t.isActive && t.duration == d) t.fire();
    }
  }
}

class FakeTimer implements Timer {
  new(this.duration, this._cb);

  final Duration duration;
  final void Function() _cb;
  bool _active = true;

  void fire() {
    if (!_active) return;
    _active = false;
    _cb();
  }

  @override
  void cancel() => _active = false;

  @override
  bool get isActive => _active;

  @override
  int get tick => 0;
}

/// Recorded sleeps; instant.
class FakeSleep {
  final List<Duration> waits = [];

  Future<void> call(Duration d) async => waits.add(d);
}

/// Fake socket (copied from the WsClient tests): records sends; the test plays the server.
class FakeConnection implements WsConnection {
  new(this.uri);

  final Uri uri;
  final List<Map<String, dynamic>> sent = [];
  final StreamController<dynamic> _server = StreamController<dynamic>();
  int? _closeCode;

  @override
  Future<void> get ready => Future.value();

  @override
  Stream<dynamic> get stream => _server.stream;

  @override
  void add(String text) => sent.add(jsonDecode(text) as Map<String, dynamic>);

  @override
  Future<void> close([int? code, String? reason]) async {
    if (!_server.isClosed) unawaited(_server.close());
  }

  @override
  int? get closeCode => _closeCode;

  void serverSends(Map<String, dynamic> frame) => _server.add(jsonEncode(frame));

  /// Closes from the server side. Not awaited: the done event reaches the
  /// client on the next microtask (pump to deliver it).
  Future<void> serverCloses([int? code]) async {
    _closeCode = code;
    if (!_server.isClosed) unawaited(_server.close());
  }
}

class FakeTokens implements WsTokens {
  int forced = 0;

  @override
  Future<String?> freshAccessToken() async => 'access-token';

  @override
  Future<String?> forceRefresh() async {
    forced++;
    return 'access-token-2';
  }
}

/// Fake WebRTC peer.
class FakePeer implements CallPeer {
  final List<String> log = [];
  List<Map<String, dynamic>>? iceServers;
  void Function(Map<String, dynamic>)? onCandidate;
  void Function(CallPeerState)? onState;
  final List<Object> remoteCandidates = [];
  bool closed = false;
  bool failOpen = false;
  String? appliedOffer;

  @override
  Future<void> open(
    List<Map<String, dynamic>> iceServers, {
    required void Function(Map<String, dynamic> candidate) onCandidate,
    required void Function(CallPeerState state) onState,
  }) async {
    if (failOpen) throw StateError('no mic');
    log.add('open');
    this.iceServers = iceServers;
    this.onCandidate = onCandidate;
    this.onState = onState;
  }

  @override
  Future<String> answer(String offerSdp) async {
    log.add('answer');
    appliedOffer = offerSdp;
    return 'v=0 answer';
  }

  @override
  Future<void> addRemoteCandidate(Object candidate) async {
    log.add('ice');
    remoteCandidates.add(candidate);
  }

  bool muted = false;
  bool speaker = false;

  @override
  Future<void> setMuted({required bool muted}) async => this.muted = muted;

  @override
  Future<void> setSpeaker({required bool on}) async => speaker = on;

  @override
  Future<void> close() async {
    log.add('close');
    closed = true;
  }
}

class FakeRinger implements CallRinger {
  bool ringing = false;
  int starts = 0;
  int stops = 0;

  @override
  void start() {
    ringing = true;
    starts++;
  }

  @override
  void stop() {
    ringing = false;
    stops++;
  }
}

class FakeRecorder implements VoiceRecorder {
  bool permission = true;
  bool recording = false;
  int starts = 0;
  int cancels = 0;
  Uint8List? clip = Uint8List.fromList(List.filled(64, 7));

  @override
  Future<bool> ensurePermission() async => permission;

  @override
  Future<void> start() async {
    recording = true;
    starts++;
  }

  @override
  Future<Uint8List?> stop() async {
    recording = false;
    return clip;
  }

  @override
  Future<void> cancel() async {
    recording = false;
    cancels++;
  }
}

class FakeVoiceUploader implements VoiceUploader {
  final Queue<Object> replies = Queue();
  final List<AudioUploadTicket> puts = [];

  @override
  Future<void> put(AudioUploadTicket ticket, Uint8List bytes) async {
    puts.add(ticket);
    final reply = replies.isEmpty ? null : replies.removeFirst();
    if (reply is VoiceUploadFailed) throw reply;
  }
}
