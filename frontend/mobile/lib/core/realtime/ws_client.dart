import 'dart:async';
import 'dart:convert';

import 'package:citypulse_mobile/app/env/env.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/realtime/backoff.dart';
import 'package:citypulse_mobile/core/realtime/ws_frames.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

part 'ws_client.g.dart';

/// Connection state exposed to features.
enum WsState { connecting, open, reconnecting, closed }

/// The socket operations [WsClient] needs. Production wraps
/// `web_socket_channel`; tests pass a fake.
abstract interface class WsConnection {
  /// Completes when the handshake succeeded; errors if it failed.
  Future<void> get ready;

  Stream<dynamic> get stream;

  void add(String text);

  Future<void> close([int? code, String? reason]);

  /// Server close code once [stream] is done (e.g. 4000, 4401).
  int? get closeCode;
}

typedef WsConnector = WsConnection Function(Uri uri);

/// [WsConnector] on `web_socket_channel` 3 (`WebSocketChannel.connect`).
WsConnection connectWebSocket(Uri uri) => _ChannelConnection(WebSocketChannel.connect(uri));

class _ChannelConnection implements WsConnection {
  new(this._channel);

  final WebSocketChannel _channel;

  @override
  Future<void> get ready => _channel.ready;

  @override
  Stream<dynamic> get stream => _channel.stream;

  @override
  void add(String text) => _channel.sink.add(text);

  @override
  Future<void> close([int? code, String? reason]) async {
    await _channel.sink.close(code, reason);
  }

  @override
  int? get closeCode => _channel.closeCode;
}

/// Access tokens for the auth frame (implemented over `SessionController`).
abstract interface class WsTokens {
  /// A token valid for at least 60 s (refreshes first if needed); `null` if none.
  Future<String?> freshAccessToken();

  /// Forces one single-flight refresh (after a 4401 close).
  Future<String?> forceRefresh();
}

/// Reconnecting WebSocket base (P1-05 R7). Channel-agnostic: Phase 4 builds
/// the tracking (Table 4.6) and console (Table 4.7) channels on top.
///
/// - Connects to `WS_BASE_URL + path`; the **first frame** is
///   `{"type":"auth","token":…}`, sent right after the handshake (server
///   deadline 5 s, D6-5). The token is fetched **before** opening the socket,
///   so a refresh never eats into the 5 s.
/// - Reconnects with [Backoff] (1 s → 30 s, jitter) and re-authenticates.
/// - Close codes (SAD Table 4.6): 4000 / 4403 / 4404 stop; 4401 refreshes
///   the token once and reconnects, a second 4401 stops; anything else
///   (incl. 4408 and network drops) reconnects.
/// - Answers server `ping` frames with `pong` (Table 4.7); pings are not
///   forwarded to [frames].
class WsClient {
  new({
    required this.url,
    required this._tokens,
    WsConnector? connector,
    Backoff? backoff,
    Future<void> Function(Duration delay)? delay,
    this.readyTimeout = const Duration(seconds: 10),
  }) : _connector = connector ?? connectWebSocket,
       _backoff = backoff ?? Backoff(),
       _delay = delay ?? Future<void>.delayed;

  /// `WS_BASE_URL` + [path], e.g. `/ws/emergency/console`.
  factory path(String path, {required WsTokens tokens, WsConnector? connector, Backoff? backoff}) =>
      WsClient(url: Uri.parse('${Env.wsBaseUrl}$path'), tokens: tokens, connector: connector, backoff: backoff);

  final Uri url;
  final Duration readyTimeout;
  final WsTokens _tokens;
  final WsConnector _connector;
  final Backoff _backoff;
  final Future<void> Function(Duration delay) _delay;

  final _frames = StreamController<Map<String, dynamic>>.broadcast();
  final _states = StreamController<WsState>.broadcast();

  WsState _state = WsState.closed;
  WsConnection? _conn;
  // Cancelled in _teardown (on close, when the socket is done, before a reconnect).
  // ignore: cancel_subscriptions
  StreamSubscription<dynamic>? _sub;
  bool _running = false;
  bool _authRetried = false;
  bool _receivedSinceOpen = false;
  int? _lastCloseCode;

  /// Server → app frames (decoded JSON objects with a `type`).
  Stream<Map<String, dynamic>> get frames => _frames.stream;

  WsState get state => _state;

  Stream<WsState> get states => _states.stream;

  /// The last close code seen (e.g. 4000 when an alert became final).
  int? get lastCloseCode => _lastCloseCode;

  /// Starts connecting (no-op while already running).
  void connect() {
    if (_running) return;
    _running = true;
    _authRetried = false;
    _backoff.reset();
    unawaited(_open(reconnecting: false));
  }

  /// Sends a JSON frame. Returns `false` when the socket is not open.
  /// Throws [ArgumentError] above [WsFrames.maxFrameBytes].
  bool send(Map<String, dynamic> frame) {
    final conn = _conn;
    if (_state != WsState.open || conn == null) return false;
    final text = WsFrames.encode(frame);
    if (utf8.encode(text).length > WsFrames.maxFrameBytes) throw ArgumentError('frame larger than ${WsFrames.maxFrameBytes} bytes');
    conn.add(text);
    return true;
  }

  /// Stops for good (normal close 1000). Call [connect] to start again.
  Future<void> close() async {
    _running = false;
    await _teardown(code: 1000);
    _setState(WsState.closed);
  }

  /// [close] and release the streams.
  Future<void> dispose() async {
    await close();
    await _frames.close();
    await _states.close();
  }

  Future<void> _open({required bool reconnecting}) async {
    if (!_running) return;
    _setState(reconnecting ? WsState.reconnecting : WsState.connecting);
    final String? token;
    try {
      token = await _tokens.freshAccessToken();
    } on Object {
      await _scheduleReconnect();
      return;
    }
    if (!_running) return;
    if (token == null) {
      await _scheduleReconnect(); // offline or no session yet
      return;
    }

    final conn = _connector(url);
    _conn = conn;
    try {
      await conn.ready.timeout(readyTimeout);
    } on Object {
      if (identical(_conn, conn)) await _teardown();
      await _scheduleReconnect();
      return;
    }
    if (!_running || !identical(_conn, conn)) {
      await conn.close(1000);
      return;
    }
    _receivedSinceOpen = false;
    _sub = conn.stream.listen(
      _onData,
      onDone: () => unawaited(_onClosed(conn)),
      onError: (Object _) {}, // followed by onDone
    );
    conn.add(WsFrames.encode(WsFrames.auth(token)));
    _setState(WsState.open);
  }

  void _onData(dynamic raw) {
    final frame = WsFrames.decode(raw);
    if (frame == null) return;
    if (!_receivedSinceOpen) {
      // The server accepted the auth frame: start the back-off over.
      _receivedSinceOpen = true;
      _backoff.reset();
      _authRetried = false;
    }
    if (frame['type'] == WsFrames.ping) {
      send({'type': WsFrames.pong});
      return;
    }
    _frames.add(frame);
  }

  Future<void> _onClosed(WsConnection conn) async {
    if (!identical(_conn, conn)) return;
    final code = conn.closeCode;
    _lastCloseCode = code;
    await _teardown();
    if (!_running) return;
    AppLog.info('ws ${url.path} closed (${code ?? 'no code'})');
    switch (code) {
      case WsCloseCodes.alertFinal || WsCloseCodes.forbidden || WsCloseCodes.notFound:
        _stop();
      case WsCloseCodes.unauthorized:
        if (_authRetried) return _stop();
        _authRetried = true;
        await _tokens.forceRefresh();
        await _scheduleReconnect();
      default:
        await _scheduleReconnect();
    }
  }

  Future<void> _scheduleReconnect() async {
    if (!_running) return;
    _setState(WsState.reconnecting);
    await _delay(_backoff.next());
    if (_running && _conn == null) await _open(reconnecting: true);
  }

  void _stop() {
    _running = false;
    _setState(WsState.closed);
  }

  Future<void> _teardown({int? code}) async {
    final sub = _sub;
    final conn = _conn;
    _sub = null;
    _conn = null;
    await sub?.cancel();
    if (conn != null && code != null) {
      try {
        await conn.close(code);
      } on Object {
        // already closed
      }
    }
  }

  void _setState(WsState next) {
    if (_state == next) return;
    _state = next;
    if (!_states.isClosed) _states.add(next);
  }
}

/// [WsTokens] over the session (single-flight refresh, 60 s margin).
class SessionWsTokens implements WsTokens {
  new(this._session);

  final SessionController _session;

  @override
  Future<String?> freshAccessToken() => _session.freshAccessToken();

  @override
  Future<String?> forceRefresh() => _session.refresh();
}

/// Creates [WsClient]s bound to the current session (Phase 4 channels).
class WsClientFactory {
  new(this._tokens);

  final WsTokens _tokens;

  WsClient create(String path) => WsClient.path(path, tokens: _tokens);
}

@Riverpod(keepAlive: true)
WsClientFactory wsClientFactory(Ref ref) => WsClientFactory(SessionWsTokens(ref.read(sessionControllerProvider.notifier)));
