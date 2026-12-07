import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_guided_camera_overlay.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/media/image_quality.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/face_analyzer.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/blink_detector.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_capture_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_messages.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/widgets/kyc_camera_host.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/widgets/kyc_scaffold.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// `/onboarding/kyc/selfie` (P2-05 R5): front camera, oval, "Blink slowly".
/// ML Kit finds exactly one face; after a blink (both eyes < 0.3 then > 0.7
/// within 10 s) and 1 s with the eyes open, the still is taken. No gallery.
class KycSelfieScreen extends ConsumerStatefulWidget {
  const new({super.key, this.returnToReview = false});

  final bool returnToReview;

  @override
  ConsumerState<KycSelfieScreen> createState() => _KycSelfieScreenState();
}

/// The blink window, on its own clock (P2-05 R5).
const kycBlinkWindow = Duration(seconds: 10);

/// Longest wait for one ML Kit analysis before it counts as failed.
const kycAnalysisTimeout = Duration(seconds: 2);

/// Failed analyses in a row that end the attempt early (same panel as no blink).
const kycMaxAnalysisFailures = 30;

class _KycSelfieScreenState extends ConsumerState<KycSelfieScreen> with KycCameraHost<KycSelfieScreen> {
  final _detector = BlinkDetector();
  BlinkState? _blink;
  bool _timedOut = false;
  bool _capturing = false;
  bool _failed = false;
  QualityIssue? _retakeReason;

  /// One analyzer for the life of the screen (live-check bug #7: reading the
  /// auto-dispose provider per frame created and closed a detector each time).
  late final FaceAnalyzer _analyzer;

  /// The 10 s window runs whether or not frames are analysed.
  Timer? _blinkTimer;
  int _failuresInRow = 0;
  bool _failureWarned = false;

  @override
  CameraFacing get facing => CameraFacing.front;

  @override
  void initState() {
    super.initState();
    // Kept alive by this subscription until the screen is disposed.
    _analyzer = ref.listenManual(faceAnalyzerProvider, (_, _) {}).read();
  }

  @override
  Future<void> onCameraReady(CaptureCamera camera) async {
    // Behind the Try again / Retake panel the user starts the next window.
    if (_timedOut || _retakeReason != null || _capturing) return;
    await _startAttempt();
  }

  @override
  void onCameraClosed() {
    _blinkTimer?.cancel();
    _detector.reset();
  }

  @override
  void dispose() {
    _blinkTimer?.cancel();
    super.dispose();
  }

  /// Starts a blink window: frames on, the 10 s clock running.
  Future<void> _startAttempt() async {
    _detector.reset();
    _failuresInRow = 0;
    _blinkTimer?.cancel();
    _blinkTimer = Timer(kycBlinkWindow, () => unawaited(_endAttempt()));
    await startCameraFrames(_onFrame, minInterval: const Duration(milliseconds: 80));
  }

  /// No blink in time (or the analysis keeps failing): pause and offer Try again.
  Future<void> _endAttempt() async {
    _blinkTimer?.cancel();
    if (!mounted || _timedOut || _capturing) return;
    setState(() => _timedOut = true);
    await stopCameraFrames();
  }

  Future<void> _onFrame(CameraFrame frame) async {
    if (!mounted || _capturing || _timedOut) return;
    final List<FaceSample> faces;
    try {
      faces = await _analyzer.analyze(frame).timeout(kycAnalysisTimeout);
    } on Object catch (e) {
      _onAnalysisFailed(e);
      return;
    }
    _failuresInRow = 0;
    if (!mounted || _capturing || _timedOut) return;
    final state = _detector.onFrame(FaceFrame(faces, frame.at));
    if (state.timedOut) {
      // The detector's own frame-time window ran out.
      setState(() => _blink = state);
      await _endAttempt();
      return;
    }
    // Blink seen: the settle second must not be cut off by the window.
    if (state.phase == BlinkPhase.settling || state.readyToCapture) _blinkTimer?.cancel();
    setState(() => _blink = state);
    if (state.readyToCapture) unawaited(_capture(state.completedAt!));
  }

  void _onAnalysisFailed(Object error) {
    _failuresInRow++;
    // Class name only: never bytes, sizes or paths (CLAUDE.md §1.5).
    if (_failuresInRow == 1) AppLog.info('kyc selfie: face analysis failed (${error.runtimeType})');
    if (_failuresInRow > kycMaxAnalysisFailures) {
      if (!_failureWarned) {
        _failureWarned = true;
        AppLog.warn('kyc selfie: face analysis failed $kycMaxAnalysisFailures times in a row (${error.runtimeType})');
      }
      unawaited(_endAttempt());
    }
  }

  Future<void> _capture(DateTime blinkCompletedAt) async {
    if (_capturing || camera == null) return;
    _blinkTimer?.cancel();
    setState(() {
      _capturing = true;
      _failed = false;
    });
    QualityIssue? issue;
    try {
      final path = await takeCameraPicture();
      issue = await ref.read(kycCaptureControllerProvider.notifier).accept(KycDocument.selfie, path, blinkCompletedAt: blinkCompletedAt);
    } on Object catch (_) {
      if (mounted) setState(() => _failed = true);
      await _restart();
      return;
    }
    if (!mounted) return;
    if (issue != null) {
      setState(() {
        _capturing = false;
        _retakeReason = issue;
      });
      return;
    }
    context.go(KycRoutes.review);
  }

  /// "Try again" / "Retake": a fresh blink window.
  Future<void> _restart() async {
    if (mounted) {
      setState(() {
        _capturing = false;
        _retakeReason = null;
        _timedOut = false;
        _blink = null;
      });
    }
    if (camera != null && cameraReady) await _startAttempt();
  }

  Future<void> _cancel() async {
    await ref.read(kycCaptureControllerProvider.notifier).clear();
    if (mounted) context.go(Routes.onboarding);
  }

  String _hint(AppLocalizations l10n) {
    if (_failed) return l10n.kycPhotoFailed;
    final blink = _blink;
    return blink == null ? l10n.kycHintBlink : l10n.kycBlinkHint(blink.hint);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final problem = cameraProblem(context);
    final reason = _retakeReason;
    final Widget body;
    if (problem != null) {
      body = problem;
    } else if (_timedOut) {
      body = KycRetakePanel(reason: l10n.kycBlinkTimeout, actionLabel: l10n.kycTryAgain, onRetake: () => unawaited(_restart()));
    } else if (reason != null) {
      body = KycRetakePanel(reason: l10n.kycRetakeReason(reason), onRetake: () => unawaited(_restart()));
    } else {
      body = CpGuidedCameraOverlay(
        guide: CpCameraGuide.selfie,
        preview: cameraReady && camera != null ? camera!.buildPreview() : const SizedBox.expand(),
        instruction: l10n.kycStepSelfie,
        hint: _hint(l10n),
        aligned: _blink?.phase == BlinkPhase.settling || (_blink?.readyToCapture ?? false),
        busy: _capturing,
        shutterLabel: l10n.kycShutter,
        // Liveness needs the blink: the shutter only works once it was seen.
        onShutter: cameraReady && _blink?.completedAt != null ? () => unawaited(_capture(_blink!.completedAt!)) : null,
      );
    }
    return KycScaffold(
      title: l10n.kycStepSelfie,
      body: body,
      onClose: () => unawaited(_cancel()),
      closeLabel: MaterialLocalizations.of(context).closeButtonTooltip,
    );
  }
}
