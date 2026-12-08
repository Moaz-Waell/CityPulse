import 'package:citypulse_mobile/core/call/webrtc_audio_peer.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';

void main() {
  group('candidateFrom (console shape {candidate, sdpMid, sdpMLineIndex, usernameFragment} or a bare string)', () {
    test('object', () {
      final c = WebRtcAudioPeer.candidateFrom({
        'candidate': 'candidate:1 1 udp 1 h 5 typ host',
        'sdpMid': '0',
        'sdpMLineIndex': 0,
        'usernameFragment': 'u',
      })!;
      expect(c.candidate, startsWith('candidate:1'));
      expect(c.sdpMid, '0');
      expect(c.sdpMLineIndex, 0);
      expect(c.usernameFragment, 'u');
    });

    test('bare string', () {
      final c = WebRtcAudioPeer.candidateFrom('candidate:2 1 udp 1 h 5 typ host')!;
      expect(c.candidate, startsWith('candidate:2'));
      expect(c.sdpMLineIndex, 0);
    });

    test('empty / end-of-candidates / junk → null', () {
      expect(WebRtcAudioPeer.candidateFrom(''), isNull);
      expect(WebRtcAudioPeer.candidateFrom({'candidate': ''}), isNull);
      expect(WebRtcAudioPeer.candidateFrom(42), isNull);
    });
  });

  test('connection states map to the call states', () {
    expect(WebRtcAudioPeer.stateOf(RTCPeerConnectionState.RTCPeerConnectionStateConnected), AudioPeerState.connected);
    expect(WebRtcAudioPeer.stateOf(RTCPeerConnectionState.RTCPeerConnectionStateFailed), AudioPeerState.failed);
    expect(WebRtcAudioPeer.stateOf(RTCPeerConnectionState.RTCPeerConnectionStateNew), AudioPeerState.connecting);
    expect(WebRtcAudioPeer.stateOf(RTCPeerConnectionState.RTCPeerConnectionStateClosed), AudioPeerState.closed);
  });
}
