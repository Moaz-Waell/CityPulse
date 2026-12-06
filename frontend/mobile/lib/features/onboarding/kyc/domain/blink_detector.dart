import 'package:meta/meta.dart';

/// One face of one analysed preview frame (ML Kit classification probabilities, 0–1).
@immutable
class FaceSample {
  const new({this.leftEyeOpen, this.rightEyeOpen});

  final double? leftEyeOpen;
  final double? rightEyeOpen;
}

/// The faces found in one front-camera frame at [at].
@immutable
class FaceFrame {
  const new(this.faces, this.at);

  final List<FaceSample> faces;
  final DateTime at;
}

/// What the selfie screen should tell the citizen.
enum BlinkHint {
  /// Face found, waiting for the blink: "Blink slowly".
  blinkSlowly,

  /// No face in the frame: "Keep only your face in the oval".
  noFace,

  /// More than one face: "Keep only your face in the oval".
  multipleFaces,

  /// Blink seen; keep the eyes open for the photo: "Hold still".
  holdStill,
}

enum BlinkPhase { waitingForClose, eyesClosed, settling, ready }

/// State after a frame.
@immutable
class BlinkState {
  const new({required this.phase, required this.hint, this.completedAt, this.timedOut = false});

  final BlinkPhase phase;
  final BlinkHint hint;

  /// When the eyes re-opened (UTC); set from [BlinkPhase.settling] on.
  final DateTime? completedAt;

  /// The 10 s window passed without a blink; a new window has started.
  final bool timedOut;

  /// Take the still now (the eyes have been open for the settle time).
  bool get readyToCapture => phase == BlinkPhase.ready;
}

/// Blink liveness (P2-05 R5): exactly one face; both eye-open probabilities
/// fall below [closedBelow] and then rise above [openAbove] within [window];
/// the still is taken once the eyes have stayed open for [settle] after the
/// blink, so the selfie never shows closed eyes.
///
/// No face / two faces cancel a blink in progress. A window that ends
/// without a blink reports [BlinkState.timedOut] once and starts again.
class BlinkDetector {
  new({this.closedBelow = 0.3, this.openAbove = 0.7, this.window = const Duration(seconds: 10), this.settle = const Duration(seconds: 1)});

  final double closedBelow;
  final double openAbove;
  final Duration window;
  final Duration settle;

  BlinkPhase _phase = BlinkPhase.waitingForClose;
  DateTime? _windowStart;
  DateTime? _completedAt;

  BlinkPhase get phase => _phase;

  void reset() {
    _phase = BlinkPhase.waitingForClose;
    _windowStart = null;
    _completedAt = null;
  }

  BlinkState onFrame(FaceFrame frame) {
    final t = frame.at.toUtc();
    _windowStart ??= t;
    if (_phase == BlinkPhase.ready) return _state(BlinkHint.holdStill);

    if (frame.faces.length != 1) {
      final hint = frame.faces.isEmpty ? BlinkHint.noFace : BlinkHint.multipleFaces;
      if (_phase != BlinkPhase.waitingForClose) {
        _phase = BlinkPhase.waitingForClose;
        _completedAt = null;
      }
      return _checkTimeout(t, hint);
    }

    final face = frame.faces.single;
    final left = face.leftEyeOpen;
    final right = face.rightEyeOpen;
    final closed = left != null && right != null && left < closedBelow && right < closedBelow;
    final open = left != null && right != null && left > openAbove && right > openAbove;

    switch (_phase) {
      case BlinkPhase.waitingForClose:
        if (closed) _phase = BlinkPhase.eyesClosed;
        return _checkTimeout(t, BlinkHint.blinkSlowly);
      case BlinkPhase.eyesClosed:
        if (open) {
          _phase = BlinkPhase.settling;
          _completedAt = t;
          return _state(BlinkHint.holdStill);
        }
        return _checkTimeout(t, BlinkHint.blinkSlowly);
      case BlinkPhase.settling:
        if (closed) {
          // Blinked again: the settle time starts over from the next re-opening.
          _phase = BlinkPhase.eyesClosed;
          return _state(BlinkHint.blinkSlowly);
        }
        if (open && t.difference(_completedAt!) >= settle) _phase = BlinkPhase.ready;
        return _state(BlinkHint.holdStill);
      case BlinkPhase.ready:
        return _state(BlinkHint.holdStill);
    }
  }

  BlinkState _checkTimeout(DateTime t, BlinkHint hint) {
    if (t.difference(_windowStart!) > window) {
      _windowStart = t;
      _phase = BlinkPhase.waitingForClose;
      _completedAt = null;
      return BlinkState(phase: _phase, hint: hint == BlinkHint.holdStill ? BlinkHint.blinkSlowly : hint, timedOut: true);
    }
    return _state(hint);
  }

  BlinkState _state(BlinkHint hint) => BlinkState(phase: _phase, hint: hint, completedAt: _completedAt);
}
