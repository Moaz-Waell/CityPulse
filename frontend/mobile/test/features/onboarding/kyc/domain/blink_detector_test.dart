import 'package:citypulse_mobile/features/onboarding/kyc/domain/blink_detector.dart';
import 'package:flutter_test/flutter_test.dart';

final _t0 = DateTime.utc(2026, 12, 6, 12);

const _open = FaceSample(leftEyeOpen: 0.95, rightEyeOpen: 0.9);
const _closed = FaceSample(leftEyeOpen: 0.1, rightEyeOpen: 0.2);
const _half = FaceSample(leftEyeOpen: 0.5, rightEyeOpen: 0.5);

FaceFrame _f(int ms, List<FaceSample> faces) => FaceFrame(faces, _t0.add(Duration(milliseconds: ms)));

void main() {
  test('open → closed → open, then 1 s with open eyes → ready; completedAt = re-opening time', () {
    final d = BlinkDetector();
    expect(d.onFrame(_f(0, [_open])).hint, BlinkHint.blinkSlowly);
    expect(d.onFrame(_f(200, [_closed])).phase, BlinkPhase.eyesClosed);
    final reopened = d.onFrame(_f(400, [_open]));
    expect(reopened.phase, BlinkPhase.settling);
    expect(reopened.hint, BlinkHint.holdStill);
    expect(reopened.completedAt, _t0.add(const Duration(milliseconds: 400)));
    expect(d.onFrame(_f(900, [_open])).readyToCapture, isFalse, reason: 'only 0.5 s after the blink');
    final ready = d.onFrame(_f(1400, [_open]));
    expect(ready.readyToCapture, isTrue);
    expect(ready.completedAt, _t0.add(const Duration(milliseconds: 400)));
  });

  test('half-closed eyes are not a blink (thresholds 0.3 / 0.7)', () {
    final d = BlinkDetector()
      ..onFrame(_f(0, [_open]))
      ..onFrame(_f(100, [_half]));
    expect(d.onFrame(_f(200, [_open])).phase, BlinkPhase.waitingForClose);
  });

  test('no blink within 10 s → timedOut once, then a new window', () {
    final d = BlinkDetector()..onFrame(_f(0, [_open]));
    expect(d.onFrame(_f(9000, [_open])).timedOut, isFalse);
    final timeout = d.onFrame(_f(10001, [_open]));
    expect(timeout.timedOut, isTrue);
    expect(timeout.hint, BlinkHint.blinkSlowly);
    expect(d.onFrame(_f(10100, [_open])).timedOut, isFalse);
    // The new window still accepts a blink.
    d
      ..onFrame(_f(11000, [_closed]))
      ..onFrame(_f(11200, [_open]));
    expect(d.onFrame(_f(12300, [_open])).readyToCapture, isTrue);
  });

  test('two faces → "keep only your face" and a blink in progress is cancelled', () {
    final d = BlinkDetector()
      ..onFrame(_f(0, [_open]))
      ..onFrame(_f(100, [_closed]));
    final two = d.onFrame(_f(200, [_open, _open]));
    expect(two.hint, BlinkHint.multipleFaces);
    expect(two.phase, BlinkPhase.waitingForClose);
    expect(d.onFrame(_f(300, [_open])).phase, BlinkPhase.waitingForClose, reason: 'the earlier close no longer counts');
  });

  test('no face → noFace hint; a face lost while settling restarts the blink', () {
    final d = BlinkDetector();
    expect(d.onFrame(_f(0, [])).hint, BlinkHint.noFace);
    d
      ..onFrame(_f(100, [_closed]))
      ..onFrame(_f(200, [_open]));
    expect(d.phase, BlinkPhase.settling);
    d.onFrame(_f(500, []));
    expect(d.phase, BlinkPhase.waitingForClose);
    expect(d.onFrame(_f(1500, [_open])).readyToCapture, isFalse);
  });

  test('closing the eyes again while settling restarts the settle time', () {
    final d = BlinkDetector()
      ..onFrame(_f(0, [_closed]))
      ..onFrame(_f(100, [_open]))
      ..onFrame(_f(800, [_closed]))
      ..onFrame(_f(900, [_open]));
    expect(d.onFrame(_f(1200, [_open])).readyToCapture, isFalse);
    expect(d.onFrame(_f(1950, [_open])).readyToCapture, isTrue);
  });

  test('missing probabilities never count as a blink', () {
    final d = BlinkDetector()
      ..onFrame(_f(0, [const FaceSample()]))
      ..onFrame(_f(100, [const FaceSample(leftEyeOpen: 0.1)]));
    expect(d.phase, BlinkPhase.waitingForClose);
  });
}
