import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/location/foreground_tracking.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/realtime/ws_client.dart';
import 'package:citypulse_mobile/core/realtime/ws_frames.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/sos/data/call_peer_adapter.dart';
import 'package:citypulse_mobile/features/sos/data/sos_api.dart';
import 'package:citypulse_mobile/features/sos/data/sos_location.dart';
import 'package:citypulse_mobile/features/sos/data/tracking_channel.dart';
import 'package:citypulse_mobile/features/sos/data/voice_note_uploader.dart';
import 'package:citypulse_mobile/features/sos/domain/call_session.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/tracking_session.dart';
import 'package:citypulse_mobile/features/sos/domain/voice_note_flow.dart';
import 'package:citypulse_mobile/features/sos/presentation/controllers/sos_send_controller.dart';
import 'package:go_router/go_router.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'sos_alert_controller.g.dart';

/// The tracking indicator of `CpSosStatus`.
enum TrackingIndicator { sharing, reconnecting, noGps, stopped }

/// How the tracking cadence and the "no GPS" timeout are timed (tests shorten nothing:
/// widget tests pump these durations).
abstract final class SosTiming {
  static const gpsEvery = Duration(seconds: 3);
  static const noGpsAfter = Duration(seconds: 10);
  static const reconnectAfterStop = Duration(seconds: 5);
}

@immutable
class SosAlertState {
  const new({
    required this.alertId,
    this.status,
    this.stepTimes = const {},
    this.indicator = TrackingIndicator.reconnecting,
    this.ended = false,
    this.cancelling = false,
    this.cancelRefused = false,
    this.cancelError,
    this.voice = const VoiceNoteState(),
    this.call = const CallSnapshot(),
    this.reattachTo,
  });

  final String alertId;

  /// `null` until `GET /mine/active` or the socket's `ready`/`status` tells.
  final AlertStatus? status;
  final Map<AlertStatus, DateTime> stepTimes;
  final TrackingIndicator indicator;

  /// The alert is gone (`4403`/`4404` and `GET /mine/active` = `204`, or `4000`
  /// with no final status seen): "This alert has ended".
  final bool ended;
  final bool cancelling;

  /// `409` on cancel: the button is hidden.
  final bool cancelRefused;
  final Problem? cancelError;
  final VoiceNoteState voice;
  final CallSnapshot call;

  /// `GET /mine/active` named another active alert: open it.
  final String? reattachTo;

  bool get isFinal => (status?.isFinal ?? false) || ended;

  bool get canCancel => !cancelRefused && !isFinal && (status?.cancellable ?? false);

  /// Voice note offered (once per alert; not while the mic is used by a call).
  bool get canRecord => !isFinal && !call.active;

  SosAlertState copyWith({
    AlertStatus? status,
    Map<AlertStatus, DateTime>? stepTimes,
    TrackingIndicator? indicator,
    bool? ended,
    bool? cancelling,
    bool? cancelRefused,
    Problem? cancelError,
    bool clearCancelError = false,
    VoiceNoteState? voice,
    CallSnapshot? call,
    String? reattachTo,
  }) => SosAlertState(
    alertId: alertId,
    status: status ?? this.status,
    stepTimes: stepTimes ?? this.stepTimes,
    indicator: indicator ?? this.indicator,
    ended: ended ?? this.ended,
    cancelling: cancelling ?? this.cancelling,
    cancelRefused: cancelRefused ?? this.cancelRefused,
    cancelError: clearCancelError ? null : (cancelError ?? this.cancelError),
    voice: voice ?? this.voice,
    call: call ?? this.call,
    reattachTo: reattachTo ?? this.reattachTo,
  );

  @override
  String toString() => 'SosAlertState(${status?.wire}, ${indicator.name}, call: ${call.phase.name})';
}

/// A `call.incoming` on [alertId]'s socket. A new object per ring, so two
/// rings in a row both notify.
@immutable
class SosIncomingCall {
  const new(this.alertId);
  final String alertId;
}

/// The last incoming call on any alert of this phone. `app.dart` listens and
/// calls [openAlertOnIncomingCall], so the sheet shows wherever the citizen is.
@Riverpod(keepAlive: true)
class SosIncomingCalls extends _$SosIncomingCalls {
  @override
  SosIncomingCall? build() => null;

  void ring(String alertId) => state = SosIncomingCall(alertId);
}

/// Opens the status screen of the ringing alert unless it is already shown
/// (the incoming-call sheet lives on that screen).
void openAlertOnIncomingCall(GoRouter router, SosIncomingCall? call) {
  if (call == null) return;
  final target = Routes.sosAlert(call.alertId);
  if (router.state.uri.path != target) router.go(target);
}

/// One active alert on this phone (P4-05 R4–R6): the tracking socket (GPS +
/// call signalling on one [WsClient]), the 3 s GPS cadence, the foreground
/// service, the status timeline, cancel, the voice note and the call.
///
/// Kept alive: leaving the status screen does not stop tracking. It stops
/// itself at a final state (`status` frame, `4000`, cancel) or when the
/// alert is gone.
@Riverpod(keepAlive: true)
class SosAlertController extends _$SosAlertController {
  late WsClient _client;
  late TrackingSession _tracking;
  late CallSession _call;
  late VoiceNoteFlow _voice;
  late ForegroundTracking _service;
  final List<StreamSubscription<Object?>> _subs = [];
  StreamSubscription<TrackFix>? _gps;
  Timer? _ticker;
  Timer? _reconnect;
  DateTime? _lastFixAt;
  bool _gpsError = false;
  bool _stopped = false;
  bool _disposed = false;

  @override
  SosAlertState build(String alertId) {
    _service = ref.read(foregroundTrackingProvider);
    final socket = ref.read(trackClientFactoryProvider)(SosReceipt.trackPath(alertId));
    _client = socket;
    final track = WsTrackSocket(socket);
    _tracking = TrackingSession(socket: track);
    _call = CallSession(
      send: track.send,
      createPeer: ref.read(callPeerFactoryProvider),
      ringer: ref.read(callRingerProvider),
      micPermission: ref.read(micPermissionProvider),
      onChange: (snap) => _update(state.copyWith(call: snap)),
      log: AppLog.info,
    );
    _voice = VoiceNoteFlow(
      repository: ref.read(sosRepositoryProvider),
      recorder: ref.read(voiceRecorderProvider),
      uploader: ref.read(voiceUploaderProvider),
      onChange: (v) => _update(state.copyWith(voice: v)),
    );
    ref.onDispose(_dispose);

    // Both listeners before connect(): an early call.incoming is never lost.
    _subs
      ..add(socket.frames.listen(_onFrame))
      ..add(socket.states.listen(_onSocketState));
    socket.connect();
    _startGps();
    _ticker = Timer.periodic(SosTiming.gpsEvery, (_) => _tick());
    final l10n = ref.read(sosNotificationL10nProvider);
    unawaited(_service.start(title: l10n.sosNotificationTitle, text: l10n.sosNotificationText));
    unawaited(Future<void>.microtask(refresh));
    return SosAlertState(alertId: alertId);
  }

  void _update(SosAlertState next) {
    if (!_disposed) state = next;
  }

  // ---------------------------------------------------------------- GPS
  void _startGps() {
    _gps = ref.read(trackFixStreamProvider)().listen((fix) {
      _lastFixAt = DateTime.now();
      _gpsError = false;
      _tracking.onFix(fix);
    }, onError: (Object _) => _gpsError = true);
  }

  void _tick() {
    if (_stopped) return;
    _tracking.tick();
    _refreshIndicator();
  }

  void _refreshIndicator() {
    if (_stopped) return _update(state.copyWith(indicator: TrackingIndicator.stopped));
    final last = _lastFixAt;
    final noGps = _gpsError || last == null || DateTime.now().difference(last) > SosTiming.noGpsAfter;
    final next = !_tracking.ready
        ? TrackingIndicator.reconnecting
        : noGps
        ? TrackingIndicator.noGps
        : TrackingIndicator.sharing;
    if (next != state.indicator) _update(state.copyWith(indicator: next));
  }

  // ---------------------------------------------------------------- socket
  void _onFrame(Map<String, dynamic> frame) {
    final type = frame['type'];
    switch (type) {
      case TrackFrameTypes.ready:
        final lastSeq = frame['last_seq'];
        _tracking.onReady(lastSeq is int ? lastSeq : 0);
        AppLog.info('tracking: ready (${_tracking.framesSent} frames sent)');
        _applyStatus(AlertStatus.fromWire(frame['status']), null);
        _refreshIndicator();
      case TrackFrameTypes.ack:
        final seq = frame['seq'];
        if (seq is int) _tracking.onAck(seq);
      case TrackFrameTypes.status:
        _applyStatus(AlertStatus.fromWire(frame['status']), AlertView.parseTime(frame['at']));
      case _ when TrackFrameTypes.isCall(type):
        if (type == TrackFrameTypes.callIncoming) {
          unawaited(_voice.interrupt());
          ref.read(sosIncomingCallsProvider.notifier).ring(state.alertId);
        }
        unawaited(_call.handleFrame(frame));
    }
  }

  void _applyStatus(AlertStatus? status, DateTime? at) {
    if (status == null) return;
    final times = Map<AlertStatus, DateTime>.of(state.stepTimes);
    if (at != null) times.putIfAbsent(status, () => at);
    _update(state.copyWith(status: status, stepTimes: times));
    if (status.isFinal) unawaited(_stop());
  }

  void _onSocketState(WsState s) {
    switch (s) {
      case WsState.connecting || WsState.reconnecting:
        _tracking.connectionLost();
        _refreshIndicator();
      case WsState.open:
        break; // nothing is sent before `ready`
      case WsState.closed:
        _tracking.connectionLost();
        if (_stopped) return;
        unawaited(_onClosed(_client.lastCloseCode));
    }
  }

  Future<void> _onClosed(int? code) async {
    AppLog.info('tracking: socket stopped (${code ?? 'no code'})');
    switch (code) {
      case WsCloseCodes.alertFinal:
        if (!(state.status?.isFinal ?? false)) _update(state.copyWith(ended: true));
        await _stop();
      case WsCloseCodes.forbidden || WsCloseCodes.notFound:
        await _stop();
        await refresh(afterGone: true);
      default:
        // E.g. a second 4401 in a row: try again later, never log the user out.
        _refreshIndicator();
        _reconnect?.cancel();
        _reconnect = Timer(SosTiming.reconnectAfterStop, () {
          if (!_stopped) _client.connect();
        });
    }
  }

  /// Stops GPS, the socket and the service; ends a call. Idempotent.
  Future<void> _stop() async {
    if (_stopped) return;
    _stopped = true;
    _ticker?.cancel();
    _reconnect?.cancel();
    // Never wait on a cancel/close: the platform side may answer late.
    unawaited(_gps?.cancel());
    _gps = null;
    _tracking.connectionLost();
    _update(state.copyWith(indicator: TrackingIndicator.stopped));
    await _call.alertFinal();
    await _voice.interrupt();
    await _service.stop();
    unawaited(_client.close());
  }

  // ---------------------------------------------------------------- REST
  /// `GET /mine/active` (open, resume, after 4403/4404 or a 409 on cancel).
  Future<void> refresh({bool afterGone = false}) async {
    final ActiveAlert? active;
    try {
      active = await ref.read(sosRepositoryProvider).mineActive();
    } on Problem {
      return; // keep what the socket says
    }
    if (_disposed) return;
    if (active == null) {
      if (!(state.status?.isFinal ?? false)) _update(state.copyWith(ended: true));
      await _stop();
      return;
    }
    if (active.alert.id != state.alertId) {
      await _stop();
      _update(state.copyWith(reattachTo: active.alert.id));
      return;
    }
    final view = active.alert;
    _update(state.copyWith(status: view.status, stepTimes: {...state.stepTimes, ...view.stepTimes}));
    if (afterGone && !_stopped) _client.connect();
  }

  Future<void> cancel() async {
    if (!state.canCancel || state.cancelling) return;
    _update(state.copyWith(cancelling: true, clearCancelError: true));
    try {
      final view = await ref.read(sosRepositoryProvider).cancel(state.alertId);
      _update(state.copyWith(cancelling: false));
      _applyStatus(view.status, view.closedAt);
    } on Problem catch (p) {
      if (p.status == 409) {
        _update(state.copyWith(cancelling: false, cancelRefused: true, cancelError: p));
        await refresh();
      } else {
        _update(state.copyWith(cancelling: false, cancelError: p));
      }
    }
  }

  // ---------------------------------------------------------------- voice + call
  Future<void> recordVoiceNote() async {
    if (!state.canRecord) return;
    await _voice.record(state.alertId);
  }

  Future<void> retryVoiceNote() => _voice.retry(state.alertId);

  Future<void> answerCall() => _call.answer();

  Future<void> declineCall() => _call.decline();

  Future<void> hangUp() => _call.hangUp();

  Future<void> toggleMute() => _call.toggleMute();

  Future<void> toggleSpeaker() => _call.toggleSpeaker();

  void _dispose() {
    _disposed = true;
    _ticker?.cancel();
    _reconnect?.cancel();
    for (final s in _subs) {
      unawaited(s.cancel());
    }
    unawaited(_gps?.cancel());
    unawaited(_call.dispose());
    unawaited(_client.dispose());
    if (!_stopped) unawaited(_service.stop());
  }
}
