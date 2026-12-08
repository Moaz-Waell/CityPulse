import 'dart:convert';

/// WebSocket close codes the server uses (SAD **Table 4.6**, live tracking
/// channel; Table 4.7 reuses the auth rule). Not in Table 4.10, which only
/// lists REST problem `code` families.
abstract final class WsCloseCodes {
  /// Alert final: stop, never reconnect.
  static const alertFinal = 4000;

  /// Bad or missing auth: refresh the token once, then stop.
  static const unauthorized = 4401;

  /// Not the alert's reporter (or wrong role): stop.
  static const forbidden = 4403;

  /// Unknown alert: stop.
  static const notFound = 4404;

  /// No auth frame within 5 s: reconnect with back-off.
  static const authTimeout = 4408;

  /// 3 pings without a `pong`: reconnect (P4-02 §10).
  static const goingAway = 1001;

  /// Too many malformed frames: reconnect (and fix the client).
  static const policyViolation = 1008;

  /// A frame over 16 KB: reconnect (and fix the client).
  static const tooBig = 1009;

  /// Send queue full, Redis down at connect or JWKS not loaded: reconnect
  /// with back-off — **never** a logout.
  static const tryAgainLater = 1013;
}

/// Frame `type`s of the live tracking channel `/ws/emergency/{id}/track`
/// (SAD Table 4.6, architecture.md §19.8, P4-02/P4-03 §10).
abstract final class TrackFrameTypes {
  // Server → app.
  static const ready = 'ready';
  static const ack = 'ack';
  static const status = 'status';
  static const callIncoming = 'call.incoming';
  static const callOffer = 'call.offer';

  // App → server.
  static const gps = 'gps';
  static const gpsBatch = 'gps_batch';
  static const callAnswer = 'call.answer';
  static const callReject = 'call.reject';
  static const callConnected = 'call.connected';

  // Both ways.
  static const callIce = 'call.ice';
  static const callHangup = 'call.hangup';

  /// Most points in one `gps_batch` (more → the server drops the whole frame).
  static const maxBatchPoints = 50;

  static bool isCall(Object? type) => type is String && type.startsWith('call.');
}

/// Frame helpers shared by every channel (JSON text frames, SAD §4.5).
abstract final class WsFrames {
  /// D6-5: the first frame on every socket, sent within 5 s of opening.
  /// The token is never put in the URL.
  static Map<String, dynamic> auth(String accessToken) => {'type': 'auth', 'token': accessToken};

  static const ping = 'ping';
  static const pong = 'pong';

  /// Frames larger than this are refused by `send` (call signalling limit, CLAUDE.md §6).
  static const int maxFrameBytes = 16 * 1024;

  /// Parses a text frame; `null` for anything that is not a JSON object with a string `type`.
  static Map<String, dynamic>? decode(Object? raw) {
    if (raw is! String) return null;
    try {
      final json = jsonDecode(raw);
      if (json is Map<String, dynamic> && json['type'] is String) return json;
    } on FormatException {
      return null;
    }
    return null;
  }

  static String encode(Map<String, dynamic> frame) => jsonEncode(frame);
}
