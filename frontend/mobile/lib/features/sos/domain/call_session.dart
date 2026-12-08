import 'dart:async';

import 'package:meta/meta.dart';

/// Connection state of the audio peer (mirrors `RTCPeerConnectionState`).
enum CallPeerState { connecting, connected, disconnected, failed, closed }

/// The WebRTC audio peer of one call (implemented over `flutter_webrtc` in
/// `data/`). Never logs SDP or candidates.
abstract interface class CallPeer {
  /// Creates the peer connection with [iceServers] and the local mic track.
  Future<void> open(
    List<Map<String, dynamic>> iceServers, {
    required void Function(Map<String, dynamic> candidate) onCandidate,
    required void Function(CallPeerState state) onState,
  });

  /// Sets the remote offer, creates + sets the local answer, returns its SDP.
  Future<String> answer(String offerSdp);

  /// A console candidate: an object `{candidate, sdpMid, sdpMLineIndex, usernameFragment}` or a bare string.
  Future<void> addRemoteCandidate(Object candidate);

  Future<void> setMuted({required bool muted});

  Future<void> setSpeaker({required bool on});

  /// Closes the connection and releases the microphone.
  Future<void> close();
}

/// Vibration while ringing (no ringtone asset, DESIGN_SYSTEM §6).
abstract interface class CallRinger {
  void start();

  void stop();
}

enum CallPhase {
  /// No call.
  idle,

  /// `call.incoming` arrived: the sheet shows Answer / Decline.
  ringing,

  /// Answered: waiting for the offer / ICE.
  connecting,

  /// `connectionState == connected`.
  inCall,

  /// Over (any side); the sheet closes.
  ended,
}

/// Why a call ended (for the sheet's last line; not sent anywhere).
enum CallEndReason { declined, hungUp, remoteHangup, iceFailed, micDenied, alertFinal, failed }

@immutable
class CallSnapshot {
  const new({
    this.phase = CallPhase.idle,
    this.callId,
    this.muted = false,
    this.speaker = false,
    this.connectedAt,
    this.endReason,
    this.serverReason,
  });

  final CallPhase phase;
  final String? callId;
  final bool muted;
  final bool speaker;

  /// When the peer connected (for the elapsed timer).
  final DateTime? connectedAt;
  final CallEndReason? endReason;

  /// `reason` of a server `call.hangup` (`CITIZEN_OFFLINE`, `NO_ANSWER`, `ALERT_FINAL`, …).
  final String? serverReason;

  /// The sheet is on screen.
  bool get active => phase == CallPhase.ringing || phase == CallPhase.connecting || phase == CallPhase.inCall;

  CallSnapshot copyWith({
    CallPhase? phase,
    bool? muted,
    bool? speaker,
    DateTime? connectedAt,
    CallEndReason? endReason,
    String? serverReason,
  }) => CallSnapshot(
    phase: phase ?? this.phase,
    callId: callId,
    muted: muted ?? this.muted,
    speaker: speaker ?? this.speaker,
    connectedAt: connectedAt ?? this.connectedAt,
    endReason: endReason ?? this.endReason,
    serverReason: serverReason ?? this.serverReason,
  );

  @override
  String toString() => 'CallSnapshot(${phase.name})';
}

/// The citizen side of the FR-13 call (ADR-011, §19.8, P4-03/P4-04 §10):
///
/// - `call.incoming {call_id, ice_servers}` → ringing (vibrate); `ice_servers` kept.
/// - `call.offer` may arrive before Answer: it is kept. Console `call.ice` may
///   arrive before the offer is applied: queued until the remote description is set.
/// - Answer → mic permission → peer with `ice_servers` → offer → `call.answer {sdp}`;
///   local candidates go out as `call.ice`; `connected` → `call.connected` **once**.
/// - Decline → `call.reject`; later offer / ICE for that call are ignored.
/// - Hang up → `call.hangup`; ICE failure → `call.hangup {reason: ICE_FAILED}`.
/// - Server `call.hangup` (any reason) or socket `4000` → end, release the mic.
/// - Ringing stops on Answer, Decline, server hang-up and `4000`.
/// - Frames for another `call_id` are ignored.
class CallSession {
  new({
    required this.send,
    required this.createPeer,
    required this.ringer,
    required this.micPermission,
    required this.onChange,
    DateTime Function()? now,
    this.log,
  }) : _now = now ?? DateTime.now;

  /// Sends one frame on the track socket; `false` when not open.
  final bool Function(Map<String, dynamic> frame) send;
  final CallPeer Function() createPeer;
  final CallRinger ringer;

  /// Asks for `RECORD_AUDIO` if needed.
  final Future<bool> Function() micPermission;
  final void Function(CallSnapshot snapshot) onChange;
  final void Function(String message)? log;
  final DateTime Function() _now;

  CallSnapshot _snap = const CallSnapshot();
  List<Map<String, dynamic>> _iceServers = const [];
  String? _pendingOffer;
  final List<Object> _queuedIce = [];
  CallPeer? _peer;
  bool _offerApplied = false;
  bool _applying = false;
  bool _connectedSent = false;

  CallSnapshot get snapshot => _snap;

  void _set(CallSnapshot next) {
    _snap = next;
    onChange(next);
  }

  bool _isCurrent(Object? callId) => callId is String && callId == _snap.callId && _snap.active;

  /// A `call.*` frame from the server (track channel; no `id`).
  Future<void> handleFrame(Map<String, dynamic> frame) async {
    final type = frame['type'];
    final callId = frame['call_id'];
    switch (type) {
      case 'call.incoming':
        if (callId is! String || callId.isEmpty || _snap.active) return;
        _reset();
        final servers = frame['ice_servers'];
        _iceServers = [
          if (servers is List)
            for (final s in servers.whereType<Map<String, dynamic>>()) s,
        ];
        _set(CallSnapshot(phase: CallPhase.ringing, callId: callId));
        ringer.start();
        log?.call('call: incoming');
      case 'call.offer':
        if (!_isCurrent(callId) || _offerApplied) return;
        final sdp = frame['sdp'];
        if (sdp is! String || sdp.isEmpty) return;
        _pendingOffer = sdp;
        if (_snap.phase == CallPhase.connecting && _peer != null) await _applyOffer();
      case 'call.ice':
        if (!_isCurrent(callId)) return;
        final Object? candidate = frame['candidate'];
        if (candidate == null) return;
        final peer = _peer;
        if (_offerApplied && peer != null) {
          await _guard(() => peer.addRemoteCandidate(candidate));
        } else {
          _queuedIce.add(candidate);
        }
      case 'call.hangup':
        if (!_isCurrent(callId)) return;
        final reason = frame['reason'];
        log?.call('call: ended by server${reason is String ? ' ($reason)' : ''}');
        await _end(CallEndReason.remoteHangup, serverReason: reason is String ? reason : null);
    }
  }

  /// Answer pressed.
  Future<void> answer() async {
    if (_snap.phase != CallPhase.ringing) return;
    ringer.stop();
    _set(_snap.copyWith(phase: CallPhase.connecting));
    final callId = _snap.callId!;
    if (!await micPermission()) {
      if (_snap.callId == callId && _snap.active) {
        send({'type': 'call.reject', 'call_id': callId});
        await _end(CallEndReason.micDenied);
      }
      return;
    }
    if (!(_snap.callId == callId && _snap.active)) return;
    final peer = createPeer();
    _peer = peer;
    try {
      await peer.open(
        _iceServers,
        onCandidate: (c) {
          if (_snap.callId == callId && _snap.active) send({'type': 'call.ice', 'call_id': callId, 'candidate': c});
        },
        onState: (s) => unawaited(_onPeerState(callId, s)),
      );
    } on Object {
      log?.call('call: peer could not open');
      send({'type': 'call.hangup', 'call_id': callId});
      await _end(CallEndReason.failed);
      return;
    }
    if (!identical(_peer, peer)) return; // ended meanwhile
    if (_pendingOffer != null) await _applyOffer();
  }

  /// Decline pressed: no offer or ICE is waited for afterwards.
  Future<void> decline() async {
    if (_snap.phase != CallPhase.ringing) return;
    ringer.stop();
    send({'type': 'call.reject', 'call_id': _snap.callId});
    await _end(CallEndReason.declined);
  }

  /// Hang up pressed (connecting or in call).
  Future<void> hangUp() async {
    if (_snap.phase != CallPhase.connecting && _snap.phase != CallPhase.inCall) return;
    send({'type': 'call.hangup', 'call_id': _snap.callId});
    await _end(CallEndReason.hungUp);
  }

  Future<void> toggleMute() async {
    final peer = _peer;
    if (peer == null || !_snap.active) return;
    final muted = !_snap.muted;
    await _guard(() => peer.setMuted(muted: muted));
    _set(_snap.copyWith(muted: muted));
  }

  Future<void> toggleSpeaker() async {
    final peer = _peer;
    if (peer == null || !_snap.active) return;
    final on = !_snap.speaker;
    await _guard(() => peer.setSpeaker(on: on));
    _set(_snap.copyWith(speaker: on));
  }

  /// The socket closed with `4000` (alert final): end without sending anything.
  Future<void> alertFinal() async {
    if (!_snap.active) return;
    await _end(CallEndReason.alertFinal);
  }

  /// Releases the peer (controller disposed).
  Future<void> dispose() async {
    ringer.stop();
    await _closePeer();
  }

  Future<void> _applyOffer() async {
    final peer = _peer;
    final offer = _pendingOffer;
    final callId = _snap.callId;
    if (peer == null || offer == null || _offerApplied || _applying) return;
    _applying = true;
    try {
      final sdp = await peer.answer(offer);
      if (!identical(_peer, peer) || !_isCurrent(callId)) return;
      _offerApplied = true;
      _pendingOffer = null;
      send({'type': 'call.answer', 'call_id': callId, 'sdp': sdp});
      final queued = List<Object>.of(_queuedIce);
      _queuedIce.clear();
      for (final c in queued) {
        await _guard(() => peer.addRemoteCandidate(c));
      }
    } on Object {
      log?.call('call: offer could not be applied');
      if (_isCurrent(callId)) {
        send({'type': 'call.hangup', 'call_id': callId});
        await _end(CallEndReason.failed);
      }
    } finally {
      _applying = false;
    }
  }

  Future<void> _onPeerState(String callId, CallPeerState state) async {
    if (!_isCurrent(callId)) return;
    switch (state) {
      case CallPeerState.connected:
        if (!_connectedSent) {
          _connectedSent = true;
          send({'type': 'call.connected', 'call_id': callId});
          _set(_snap.copyWith(phase: CallPhase.inCall, connectedAt: _now()));
        }
      case CallPeerState.failed:
        log?.call('call: ICE failed');
        send({'type': 'call.hangup', 'call_id': callId, 'reason': 'ICE_FAILED'});
        await _end(CallEndReason.iceFailed);
      case CallPeerState.connecting || CallPeerState.disconnected || CallPeerState.closed:
        break;
    }
  }

  Future<void> _end(CallEndReason reason, {String? serverReason}) async {
    ringer.stop();
    _set(_snap.copyWith(phase: CallPhase.ended, endReason: reason, serverReason: serverReason));
    _pendingOffer = null;
    _queuedIce.clear();
    await _closePeer();
  }

  Future<void> _closePeer() async {
    final peer = _peer;
    _peer = null;
    if (peer != null) await _guard(peer.close);
  }

  void _reset() {
    _pendingOffer = null;
    _queuedIce.clear();
    _offerApplied = false;
    _applying = false;
    _connectedSent = false;
    _iceServers = const [];
  }

  Future<void> _guard(Future<void> Function() action) async {
    try {
      await action();
    } on Object {
      log?.call('call: peer operation failed');
    }
  }
}
