import 'dart:typed_data';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_ports.dart';
import 'package:meta/meta.dart';

enum VoiceNotePhase {
  /// "Record 10 s voice note" is offered.
  idle,
  recording,
  uploading,

  /// Attached (once per alert): the button is gone.
  sent,

  /// "Voice note not sent" + Try again (keeps the recorded clip).
  failed,

  /// `RECORD_AUDIO` refused.
  micDenied,
}

@immutable
class VoiceNoteState {
  const new({this.phase = VoiceNotePhase.idle, this.secondsLeft = 0});

  final VoiceNotePhase phase;

  /// Seconds left while recording.
  final int secondsLeft;

  bool get busy => phase == VoiceNotePhase.recording || phase == VoiceNotePhase.uploading;
}

/// The 10 s panic audio clip (C-07, §19.4 step 6): record → `POST /{id}/audio-url`
/// → presigned `PUT` (exact headers, no auth) → `POST /{id}/audio {key}`.
/// A failure never blocks the status screen; "Try again" re-sends the same
/// clip without recording again. A storage 403 asks for a new URL once.
class VoiceNoteFlow {
  new({
    required this.repository,
    required this.recorder,
    required this.uploader,
    required this.onChange,
    Future<void> Function(Duration)? sleep,
    this.length = const Duration(seconds: 10),
  }) : _sleep = sleep ?? Future<void>.delayed;

  final SosRepository repository;
  final VoiceRecorder recorder;
  final VoiceUploader uploader;
  final void Function(VoiceNoteState state) onChange;
  final Duration length;
  final Future<void> Function(Duration) _sleep;

  VoiceNoteState _state = const VoiceNoteState();
  Uint8List? _clip;
  bool _interrupted = false;

  VoiceNoteState get state => _state;

  void _set(VoiceNoteState next) {
    _state = next;
    onChange(next);
  }

  /// Records [length] then uploads. No-op unless idle / mic denied.
  Future<void> record(String emergencyId) async {
    if (_state.phase != VoiceNotePhase.idle && _state.phase != VoiceNotePhase.micDenied) return;
    if (!await recorder.ensurePermission()) return _set(const VoiceNoteState(phase: VoiceNotePhase.micDenied));
    _interrupted = false;
    try {
      await recorder.start();
    } on Object {
      return _set(const VoiceNoteState());
    }
    final total = length.inSeconds;
    for (var left = total; left > 0; left--) {
      if (_interrupted) return;
      _set(VoiceNoteState(phase: VoiceNotePhase.recording, secondsLeft: left));
      await _sleep(const Duration(seconds: 1));
    }
    if (_interrupted) return;
    final Uint8List? clip;
    try {
      clip = await recorder.stop();
    } on Object {
      return _set(const VoiceNoteState());
    }
    if (clip == null || clip.isEmpty) return _set(const VoiceNoteState());
    _clip = clip;
    await _upload(emergencyId);
  }

  /// "Try again" after a failed upload (same clip).
  Future<void> retry(String emergencyId) async {
    if (_state.phase != VoiceNotePhase.failed || _clip == null) return;
    await _upload(emergencyId);
  }

  /// The mic is needed elsewhere (an incoming call): drop the recording and
  /// offer the button again.
  Future<void> interrupt() async {
    if (_state.phase != VoiceNotePhase.recording) return;
    _interrupted = true;
    try {
      await recorder.cancel();
    } on Object {
      // already stopped
    }
    _set(const VoiceNoteState());
  }

  Future<void> _upload(String emergencyId) async {
    final clip = _clip!;
    _set(const VoiceNoteState(phase: VoiceNotePhase.uploading));
    try {
      var renewed = false;
      while (true) {
        final ticket = await repository.audioUploadUrl(emergencyId);
        try {
          await uploader.put(ticket, clip);
        } on VoiceUploadFailed catch (e) {
          if (e.expired && !renewed) {
            renewed = true;
            continue;
          }
          rethrow;
        }
        await repository.attachAudio(emergencyId, ticket.key);
        break;
      }
      _clip = null;
      _set(const VoiceNoteState(phase: VoiceNotePhase.sent));
    } on Problem {
      _set(const VoiceNoteState(phase: VoiceNotePhase.failed));
    } on VoiceUploadFailed {
      _set(const VoiceNoteState(phase: VoiceNotePhase.failed));
    }
  }
}
