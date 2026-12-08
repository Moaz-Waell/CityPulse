import 'dart:convert';

import 'package:citypulse_mobile/core/realtime/ws_client.dart';
import 'package:citypulse_mobile/core/realtime/ws_frames.dart';
import 'package:citypulse_mobile/features/sos/domain/tracking_session.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'tracking_channel.g.dart';

/// [TrackSocket] over the shared reconnecting [WsClient] (auth first frame,
/// back-off, `pong`, 4401 refresh — P1-05). One client per alert carries both
/// the GPS frames and the call signalling (ADR-011).
class WsTrackSocket implements TrackSocket {
  new(this.client);

  final WsClient client;

  @override
  bool send(Map<String, dynamic> frame) {
    // > 16 KB would close the socket with 1009: never sent (≤ 50 points is far below).
    if (utf8.encode(WsFrames.encode(frame)).length > WsFrames.maxFrameBytes) return false;
    return client.send(frame);
  }
}

/// Opens `WS_BASE_URL + trackPath` (e.g. `/ws/emergency/{id}/track`). Tests
/// pass a [WsClient] on a fake connector.
typedef TrackClientFactory = WsClient Function(String trackPath);

@Riverpod(keepAlive: true)
TrackClientFactory trackClientFactory(Ref ref) => ref.watch(wsClientFactoryProvider).create;
