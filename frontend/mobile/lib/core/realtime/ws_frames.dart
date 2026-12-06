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
