import 'package:citypulse_mobile/features/sos/domain/call_session.dart';
import 'package:flutter_test/flutter_test.dart';

import '../sos_fakes.dart';

void main() {
  late List<Map<String, dynamic>> sent;
  late FakePeer peer;
  late FakeRinger ringer;
  late List<CallSnapshot> snaps;
  late bool micGranted;
  late CallSession call;

  const ice = [
    {'urls': 'stun:stun.l.google.com:19302'},
  ];
  Map<String, dynamic> incoming([String id = callId]) => {
    'type': 'call.incoming',
    'call_id': id,
    'emergency_id': alertId,
    'ice_servers': ice,
  };
  Map<String, dynamic> offer([String id = callId]) => {'type': 'call.offer', 'call_id': id, 'sdp': 'v=0 offer'};
  Map<String, dynamic> remoteIce([Object candidate = 'candidate:1 1 udp 1 10.0.0.1 5000 typ host']) => {
    'type': 'call.ice',
    'call_id': callId,
    'candidate': candidate,
  };

  List<String> types() => [for (final f in sent) f['type'] as String];

  setUp(() {
    sent = [];
    peer = FakePeer();
    ringer = FakeRinger();
    snaps = [];
    micGranted = true;
    call = CallSession(
      send: (f) {
        sent.add(f);
        return true;
      },
      createPeer: () => peer,
      ringer: ringer,
      micPermission: () async => micGranted,
      onChange: snaps.add,
      now: () => t0,
    );
  });

  test('call.incoming → ringing and vibrating; ice_servers kept for the peer', () async {
    await call.handleFrame(incoming());
    expect(call.snapshot.phase, CallPhase.ringing);
    expect(ringer.ringing, isTrue);
    await call.answer();
    expect(peer.iceServers, ice);
  });

  test('offer before answer is kept; ICE before the offer is queued until the remote description is set', () async {
    await call.handleFrame(incoming());
    await call.handleFrame(offer());
    await call.handleFrame(remoteIce());
    await call.handleFrame(remoteIce({'candidate': 'candidate:2', 'sdpMid': '0', 'sdpMLineIndex': 0, 'usernameFragment': 'u'}));
    expect(peer.log, isEmpty);
    await call.answer();
    expect(peer.log, ['open', 'answer', 'ice', 'ice']);
    expect(peer.appliedOffer, 'v=0 offer');
    expect(types(), ['call.answer']);
    expect(sent.single, {'type': 'call.answer', 'call_id': callId, 'sdp': 'v=0 answer'});
  });

  test('answer first, offer later: ICE before the offer still waits', () async {
    await call.handleFrame(incoming());
    await call.answer();
    await call.handleFrame(remoteIce());
    expect(peer.remoteCandidates, isEmpty);
    await call.handleFrame(offer());
    expect(peer.log, ['open', 'answer', 'ice']);
    await call.handleFrame(remoteIce());
    expect(peer.remoteCandidates, hasLength(2));
  });

  test('local candidates go out as call.ice; call.connected is sent once', () async {
    await call.handleFrame(incoming());
    await call.handleFrame(offer());
    await call.answer();
    peer.onCandidate!({'candidate': 'candidate:9', 'sdpMid': '0', 'sdpMLineIndex': 0});
    peer.onState!(CallPeerState.connected);
    await pumpEventQueue();
    peer.onState!(CallPeerState.connected);
    await pumpEventQueue();
    expect(types(), ['call.answer', 'call.ice', 'call.connected']);
    expect(sent[1]['call_id'], callId);
    expect(call.snapshot.phase, CallPhase.inCall);
    expect(call.snapshot.connectedAt, t0);
  });

  test('Answer stops the ringing', () async {
    await call.handleFrame(incoming());
    await call.answer();
    expect(ringer.ringing, isFalse);
  });

  test('Decline → call.reject, ringing stops, late offer and ICE ignored, mic never opened', () async {
    await call.handleFrame(incoming());
    await call.decline();
    expect(ringer.ringing, isFalse);
    expect(sent.single, {'type': 'call.reject', 'call_id': callId});
    await call.handleFrame(offer());
    await call.handleFrame(remoteIce());
    expect(peer.log, isEmpty);
    expect(call.snapshot.phase, CallPhase.ended);
    expect(call.snapshot.endReason, CallEndReason.declined);
  });

  for (final reason in ['CITIZEN_OFFLINE', 'NO_ANSWER', 'ALERT_FINAL']) {
    test('server call.hangup ($reason) while ringing → ringing stops', () async {
      await call.handleFrame(incoming());
      await call.handleFrame({'type': 'call.hangup', 'call_id': callId, 'reason': reason});
      expect(ringer.ringing, isFalse);
      expect(call.snapshot.phase, CallPhase.ended);
      expect(call.snapshot.serverReason, reason);
      expect(sent, isEmpty);
    });
  }

  test('server call.hangup in call → ends and releases the mic', () async {
    await call.handleFrame(incoming());
    await call.handleFrame(offer());
    await call.answer();
    await call.handleFrame({'type': 'call.hangup', 'call_id': callId});
    expect(peer.closed, isTrue);
    expect(call.snapshot.endReason, CallEndReason.remoteHangup);
  });

  test('socket 4000 → ringing stops, call ends, nothing sent', () async {
    await call.handleFrame(incoming());
    await call.alertFinal();
    expect(ringer.ringing, isFalse);
    expect(call.snapshot.endReason, CallEndReason.alertFinal);
    expect(sent, isEmpty);
  });

  test('socket 4000 in call releases the mic', () async {
    await call.handleFrame(incoming());
    await call.handleFrame(offer());
    await call.answer();
    await call.alertFinal();
    expect(peer.closed, isTrue);
  });

  test('Hang up → call.hangup and the mic is released', () async {
    await call.handleFrame(incoming());
    await call.handleFrame(offer());
    await call.answer();
    await call.hangUp();
    expect(types(), ['call.answer', 'call.hangup']);
    expect(sent.last.containsKey('reason'), isFalse);
    expect(peer.closed, isTrue);
  });

  test('ICE failure → call.hangup {reason: ICE_FAILED}', () async {
    await call.handleFrame(incoming());
    await call.handleFrame(offer());
    await call.answer();
    peer.onState!(CallPeerState.failed);
    await pumpEventQueue();
    expect(sent.last, {'type': 'call.hangup', 'call_id': callId, 'reason': 'ICE_FAILED'});
    expect(call.snapshot.endReason, CallEndReason.iceFailed);
    expect(peer.closed, isTrue);
  });

  test('mic refused → call.reject, no peer', () async {
    micGranted = false;
    await call.handleFrame(incoming());
    await call.answer();
    expect(types(), ['call.reject']);
    expect(peer.log, isEmpty);
    expect(call.snapshot.endReason, CallEndReason.micDenied);
  });

  test('frames for another call_id are ignored', () async {
    await call.handleFrame(incoming());
    await call.handleFrame(offer('other'));
    await call.handleFrame({'type': 'call.hangup', 'call_id': 'other'});
    expect(call.snapshot.phase, CallPhase.ringing);
    await call.handleFrame(incoming('other'));
    expect(call.snapshot.callId, callId, reason: 'one call at a time');
  });

  test('mute and speaker reach the peer', () async {
    await call.handleFrame(incoming());
    await call.handleFrame(offer());
    await call.answer();
    await call.toggleMute();
    await call.toggleSpeaker();
    expect(peer.muted, isTrue);
    expect(peer.speaker, isTrue);
    expect(call.snapshot.muted && call.snapshot.speaker, isTrue);
  });

  test('a new call after the previous one ended', () async {
    await call.handleFrame(incoming());
    await call.decline();
    await call.handleFrame(incoming('second'));
    expect(call.snapshot.phase, CallPhase.ringing);
    expect(call.snapshot.callId, 'second');
  });
}
