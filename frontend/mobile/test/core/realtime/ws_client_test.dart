import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:citypulse_mobile/core/realtime/backoff.dart';
import 'package:citypulse_mobile/core/realtime/ws_client.dart';
import 'package:citypulse_mobile/core/realtime/ws_frames.dart';
import 'package:flutter_test/flutter_test.dart';

/// Fake socket: records what the app sent; the test plays the server.
class FakeConnection implements WsConnection {
  new(this.uri);

  final Uri uri;
  final List<Map<String, dynamic>> sent = [];
  final StreamController<dynamic> _server = StreamController<dynamic>();
  final Completer<void> _ready = Completer<void>()..complete();
  int? _closeCode;
  int? clientCloseCode;

  @override
  Future<void> get ready => _ready.future;

  @override
  Stream<dynamic> get stream => _server.stream;

  @override
  void add(String text) => sent.add(jsonDecode(text) as Map<String, dynamic>);

  @override
  Future<void> close([int? code, String? reason]) async {
    clientCloseCode = code;
    if (!_server.isClosed) await _server.close();
  }

  @override
  int? get closeCode => _closeCode;

  void serverSends(Map<String, dynamic> frame) => _server.add(jsonEncode(frame));

  Future<void> serverCloses([int? code]) async {
    _closeCode = code;
    await _server.close();
  }
}

class FakeTokens implements WsTokens {
  int fresh = 0;
  int forced = 0;
  String token = 'access-0';

  @override
  Future<String?> freshAccessToken() async {
    fresh++;
    return token;
  }

  @override
  Future<String?> forceRefresh() async {
    forced++;
    return token = 'access-${forced + 100}';
  }
}

/// Random whose nextDouble() is always [value] (deterministic jitter).
class FixedRandom implements Random {
  new(this.value);

  final double value;

  @override
  double nextDouble() => value;

  @override
  int nextInt(int max) => 0;

  @override
  bool nextBool() => false;
}

void main() {
  late List<FakeConnection> conns;
  late FakeTokens tokens;
  late List<Duration> delays;
  late WsClient client;

  WsClient build() => WsClient(
    url: Uri.parse('ws://gateway.test/ws/emergency/console'),
    tokens: tokens,
    connector: (uri) {
      final c = FakeConnection(uri);
      conns.add(c);
      return c;
    },
    backoff: Backoff(random: FixedRandom(0)),
    delay: (d) async => delays.add(d),
  );

  setUp(() {
    conns = [];
    tokens = FakeTokens();
    delays = [];
    client = build();
  });

  tearDown(() => client.dispose());

  test('first frame is {"type":"auth","token":…} (D6-5); token never in the URL', () async {
    client.connect();
    await pumpEventQueue();

    expect(conns.single.uri.toString(), 'ws://gateway.test/ws/emergency/console');
    expect(conns.single.sent.first, {'type': 'auth', 'token': 'access-0'});
    expect(conns.single.uri.query, isEmpty);
    expect(client.state, WsState.open);
  });

  test('server frames are forwarded; ping is answered with pong and not forwarded', () async {
    final frames = <Map<String, dynamic>>[];
    client.frames.listen(frames.add);
    client.connect();
    await pumpEventQueue();

    conns.single
      ..serverSends({'type': 'ready', 'status': 'RECEIVED', 'last_seq': 0})
      ..serverSends({'type': 'ping'});
    await pumpEventQueue();

    expect(frames, [
      {'type': 'ready', 'status': 'RECEIVED', 'last_seq': 0},
    ]);
    expect(conns.single.sent.last, {'type': 'pong'});
  });

  test('send() only while open; frames over 16 KB are refused', () async {
    expect(client.send({'type': 'gps'}), isFalse);
    client.connect();
    await pumpEventQueue();
    expect(client.send({'type': 'gps', 'seq': 1}), isTrue);
    expect(() => client.send({'type': 'x', 'pad': 'a' * (17 * 1024)}), throwsArgumentError);
  });

  test('drops reconnect with exponential back-off and re-authenticate each time', () async {
    final states = <WsState>[];
    client.states.listen(states.add);
    client.connect();
    await pumpEventQueue();

    for (var i = 0; i < 6; i++) {
      await conns.last.serverCloses(1006);
      await pumpEventQueue();
    }

    expect(delays, const [
      Duration(seconds: 1),
      Duration(seconds: 2),
      Duration(seconds: 4),
      Duration(seconds: 8),
      Duration(seconds: 16),
      Duration(seconds: 30),
    ]);
    expect(conns, hasLength(7));
    for (final c in conns) {
      expect(c.sent.first['type'], 'auth');
    }
    expect(tokens.fresh, 7); // token checked (and refreshed if < 60 s) before every connect
    expect(states, containsAllInOrder([WsState.connecting, WsState.open, WsState.reconnecting, WsState.open]));
  });

  test('back-off resets once the server answers after a reconnect', () async {
    client.connect();
    await pumpEventQueue();
    await conns.last.serverCloses(1006);
    await pumpEventQueue();
    await conns.last.serverCloses(1006);
    await pumpEventQueue();
    conns.last.serverSends({'type': 'ready'});
    await pumpEventQueue();
    await conns.last.serverCloses(1006);
    await pumpEventQueue();
    expect(delays, const [Duration(seconds: 1), Duration(seconds: 2), Duration(seconds: 1)]);
  });

  for (final code in [WsCloseCodes.alertFinal, WsCloseCodes.forbidden, WsCloseCodes.notFound]) {
    test('close $code → stop, no reconnect', () async {
      client.connect();
      await pumpEventQueue();
      await conns.single.serverCloses(code);
      await pumpEventQueue();
      expect(client.state, WsState.closed);
      expect(client.lastCloseCode, code);
      expect(conns, hasLength(1));
      expect(delays, isEmpty);
    });
  }

  test('close 4408 (no auth in 5 s) → reconnect', () async {
    client.connect();
    await pumpEventQueue();
    await conns.single.serverCloses(WsCloseCodes.authTimeout);
    await pumpEventQueue();
    expect(conns, hasLength(2));
  });

  test('close 4401 → refresh once and re-auth with the new token; a second 4401 stops', () async {
    client.connect();
    await pumpEventQueue();
    await conns.single.serverCloses(WsCloseCodes.unauthorized);
    await pumpEventQueue();

    expect(tokens.forced, 1);
    expect(conns, hasLength(2));
    expect(conns.last.sent.first, {'type': 'auth', 'token': 'access-101'});

    await conns.last.serverCloses(WsCloseCodes.unauthorized);
    await pumpEventQueue();
    expect(tokens.forced, 1);
    expect(conns, hasLength(2));
    expect(client.state, WsState.closed);
  });

  test('no token (offline / signed out) → no socket, retry later', () async {
    final t = FakeTokens();
    final c = WsClient(
      url: Uri.parse('ws://gateway.test/x'),
      tokens: _NullTokens(t),
      connector: (uri) => fail('must not connect without a token'),
      delay: (d) async {
        delays.add(d);
        if (delays.length >= 2) await Completer<void>().future; // park the loop
      },
      backoff: Backoff(random: FixedRandom(0)),
    )..connect();
    await pumpEventQueue();
    expect(delays, isNotEmpty);
    expect(c.state, WsState.reconnecting);
    await c.close();
    expect(c.state, WsState.closed);
  });

  test('close() stops for good with code 1000', () async {
    client.connect();
    await pumpEventQueue();
    final c = conns.single;
    await client.close();
    expect(c.clientCloseCode, 1000);
    expect(client.state, WsState.closed);
    await pumpEventQueue();
    expect(conns, hasLength(1));
  });

  group('Backoff', () {
    test('1 s → 30 s, doubling, capped', () {
      final b = Backoff(random: FixedRandom(0));
      expect([for (var i = 0; i < 8; i++) b.next().inSeconds], [1, 2, 4, 8, 16, 30, 30, 30]);
    });

    test('jitter adds up to 20 % and never exceeds 30 s', () {
      final b = Backoff(random: FixedRandom(1));
      expect([for (var i = 0; i < 7; i++) b.next().inMilliseconds], [1200, 2400, 4800, 9600, 19200, 30000, 30000]);
    });
  });
}

class _NullTokens implements WsTokens {
  new(this._inner);

  final FakeTokens _inner;

  @override
  Future<String?> freshAccessToken() async {
    _inner.fresh++;
    return null;
  }

  @override
  Future<String?> forceRefresh() async => null;
}
