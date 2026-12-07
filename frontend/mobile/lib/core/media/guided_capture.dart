import 'package:citypulse_mobile/core/media/image_quality.dart';

/// Result of one analysed preview frame.
class GuidedFrameResult {
  const new({required this.issue, required this.capture});

  /// First failing check, `null` when the frame is good (frame turns green).
  final QualityIssue? issue;

  /// Checks have passed for 600 ms: take the photo now.
  final bool capture;
}

/// Preview-frame checks + the 600 ms steady rule for document photos
/// (P2-05 R2; reusable for civic photos, P3-03). Feed it the downscaled luma
/// of each analysed frame.
class GuidedQualityTracker {
  new({this.thresholds = const QualityThresholds(), SteadyTimer? steady}) : _steady = steady ?? SteadyTimer();

  final QualityThresholds thresholds;
  final SteadyTimer _steady;
  LumaImage? _previous;

  GuidedFrameResult onFrame(LumaImage frame, DateTime at) {
    final issue = checkFrame(frame, previous: _previous, t: thresholds);
    _previous = frame;
    final capture = _steady.update(passing: issue == null, at: at);
    return GuidedFrameResult(issue: issue, capture: capture);
  }

  void reset() {
    _previous = null;
    _steady.reset();
  }
}
