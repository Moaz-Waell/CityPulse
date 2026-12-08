import 'dart:async';

import 'package:flutter_webrtc/flutter_webrtc.dart';

/// Connection state reported by [WebRtcAudioPeer] (from `RTCPeerConnectionState`).
enum AudioPeerState { connecting, connected, disconnected, failed, closed }

/// Audio-only WebRTC peer for the FR-13 call (ADR-011): the app always
/// **answers** the console's offer. Opus is negotiated by the platform.
///
/// - [open]: `getUserMedia({audio: true, video: false})` + `RTCPeerConnection({iceServers})`
///   + the local audio track.
/// - [answer]: remote offer → local answer (returns its SDP).
/// - Candidates: local ones via `onCandidate` as `{candidate, sdpMid, sdpMLineIndex[, usernameFragment]}`;
///   remote ones accepted as that object or a bare candidate string.
/// - [close] stops the mic track and closes the connection.
///
/// Never logs SDP or candidates (they carry IP addresses).
class WebRtcAudioPeer {
  RTCPeerConnection? _pc;
  MediaStream? _local;

  Future<void> open(
    List<Map<String, dynamic>> iceServers, {
    required void Function(Map<String, dynamic> candidate) onCandidate,
    required void Function(AudioPeerState state) onState,
  }) async {
    final local = await navigator.mediaDevices.getUserMedia({'audio': true, 'video': false});
    _local = local;
    final pc = await createPeerConnection({'iceServers': iceServers, 'sdpSemantics': 'unified-plan'});
    _pc = pc;
    pc
      ..onIceCandidate = (c) {
        if (c.candidate == null || c.candidate!.isEmpty) return; // end-of-candidates is not sent
        onCandidate({
          'candidate': c.candidate,
          'sdpMid': c.sdpMid,
          'sdpMLineIndex': c.sdpMLineIndex,
          if (c.usernameFragment != null) 'usernameFragment': c.usernameFragment,
        });
      }
      ..onConnectionState = (s) => onState(stateOf(s));
    for (final track in local.getAudioTracks()) {
      await pc.addTrack(track, local);
    }
  }

  Future<String> answer(String offerSdp) async {
    final pc = _pc ?? (throw StateError('peer not open'));
    await pc.setRemoteDescription(RTCSessionDescription(offerSdp, 'offer'));
    final answer = await pc.createAnswer({'offerToReceiveAudio': true, 'offerToReceiveVideo': false});
    await pc.setLocalDescription(answer);
    return answer.sdp ?? '';
  }

  Future<void> addRemoteCandidate(Object candidate) async {
    final pc = _pc;
    if (pc == null) return;
    final c = candidateFrom(candidate);
    if (c != null) await pc.addCandidate(c);
  }

  Future<void> setMuted({required bool muted}) async {
    for (final track in _local?.getAudioTracks() ?? const <MediaStreamTrack>[]) {
      track.enabled = !muted;
    }
  }

  Future<void> setSpeaker({required bool on}) => Helper.setSpeakerphoneOn(on);

  Future<void> close() async {
    final local = _local;
    final pc = _pc;
    _local = null;
    _pc = null;
    for (final track in local?.getTracks() ?? const <MediaStreamTrack>[]) {
      await track.stop();
    }
    await local?.dispose();
    await pc?.close();
  }

  /// A console candidate (object or bare string) → `RTCIceCandidate`.
  static RTCIceCandidate? candidateFrom(Object candidate) {
    if (candidate is String) return candidate.isEmpty ? null : RTCIceCandidate(candidate, null, 0);
    if (candidate is Map) {
      final text = candidate['candidate'];
      if (text is! String || text.isEmpty) return null;
      final mid = candidate['sdpMid'];
      final index = candidate['sdpMLineIndex'];
      final ufrag = candidate['usernameFragment'];
      return RTCIceCandidate(
        text,
        mid is String ? mid : null,
        index is int ? index : (mid == null ? 0 : null),
        usernameFragment: ufrag is String ? ufrag : null,
      );
    }
    return null;
  }

  static AudioPeerState stateOf(RTCPeerConnectionState s) => switch (s) {
    RTCPeerConnectionState.RTCPeerConnectionStateConnected => AudioPeerState.connected,
    RTCPeerConnectionState.RTCPeerConnectionStateFailed => AudioPeerState.failed,
    RTCPeerConnectionState.RTCPeerConnectionStateDisconnected => AudioPeerState.disconnected,
    RTCPeerConnectionState.RTCPeerConnectionStateClosed => AudioPeerState.closed,
    RTCPeerConnectionState.RTCPeerConnectionStateNew ||
    RTCPeerConnectionState.RTCPeerConnectionStateConnecting => AudioPeerState.connecting,
  };
}
