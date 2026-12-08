import 'dart:async';

import 'package:citypulse_mobile/core/call/webrtc_audio_peer.dart';
import 'package:citypulse_mobile/features/sos/domain/call_session.dart';
import 'package:flutter/services.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'call_peer_adapter.g.dart';

/// [CallPeer] on [WebRtcAudioPeer] (`flutter_webrtc` 1.7, audio only).
class WebRtcCallPeer implements CallPeer {
  final _peer = WebRtcAudioPeer();

  @override
  Future<void> open(
    List<Map<String, dynamic>> iceServers, {
    required void Function(Map<String, dynamic> candidate) onCandidate,
    required void Function(CallPeerState state) onState,
  }) => _peer.open(
    iceServers,
    onCandidate: onCandidate,
    onState: (s) => onState(switch (s) {
      AudioPeerState.connecting => CallPeerState.connecting,
      AudioPeerState.connected => CallPeerState.connected,
      AudioPeerState.disconnected => CallPeerState.disconnected,
      AudioPeerState.failed => CallPeerState.failed,
      AudioPeerState.closed => CallPeerState.closed,
    }),
  );

  @override
  Future<String> answer(String offerSdp) => _peer.answer(offerSdp);

  @override
  Future<void> addRemoteCandidate(Object candidate) => _peer.addRemoteCandidate(candidate);

  @override
  Future<void> setMuted({required bool muted}) => _peer.setMuted(muted: muted);

  @override
  Future<void> setSpeaker({required bool on}) => _peer.setSpeaker(on: on);

  @override
  Future<void> close() => _peer.close();
}

/// Vibrates every 1.5 s while the call rings (no ringtone asset, DESIGN_SYSTEM §6).
class HapticRinger implements CallRinger {
  Timer? _timer;

  @override
  void start() {
    _timer?.cancel();
    unawaited(HapticFeedback.vibrate());
    _timer = Timer.periodic(const Duration(milliseconds: 1500), (_) => unawaited(HapticFeedback.vibrate()));
  }

  @override
  void stop() {
    _timer?.cancel();
    _timer = null;
  }
}

typedef CallPeerFactory = CallPeer Function();

@Riverpod(keepAlive: true)
CallPeerFactory callPeerFactory(Ref ref) => WebRtcCallPeer.new;

@Riverpod(keepAlive: true)
CallRinger callRinger(Ref ref) => HapticRinger();

/// `RECORD_AUDIO` for the call (asked on Answer).
typedef MicPermission = Future<bool> Function();

@Riverpod(keepAlive: true)
MicPermission micPermission(Ref ref) => () async {
  try {
    return (await Permission.microphone.request()).isGranted;
  } on Object {
    return false;
  }
};
