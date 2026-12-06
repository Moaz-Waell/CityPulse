import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_guided_camera_overlay.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/media/image_quality.dart';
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

class _KycSelfieScreenState extends ConsumerState<KycSelfieScreen> with WidgetsBindingObserver, KycCameraHost<KycSelfieScreen> {
  final _detector = BlinkDetector();
  BlinkState? _blink;
  bool _timedOut = false;
  bool _capturing = false;
  bool _failed = false;
  QualityIssue? _retakeReason;

  @override
  CameraFacing get facing => CameraFacing.front;

  @override
  Future<void> onCameraReady(CaptureCamera camera) => camera.startFrames(_onFrame, minInterval: const Duration(milliseconds: 80));

  @override
  void onCameraClosed() => _detector.reset();

  Future<void> _onFrame(CameraFrame frame) async {
    if (!mounted || _capturing) return;
    final faces = await ref.read(faceAnalyzerProvider).analyze(frame);
    if (!mounted || _capturing) return;
    final state = _detector.onFrame(FaceFrame(faces, frame.at));
    if (state.timedOut) {
      // No blink in 10 s: pause the analysis and let the user start again.
      await camera?.stopFrames();
      if (!mounted) return;
      setState(() {
        _blink = state;
        _timedOut = true;
      });
      return;
    }
    setState(() => _blink = state);
    if (state.readyToCapture) unawaited(_capture(state.completedAt!));
  }

  Future<void> _capture(DateTime blinkCompletedAt) async {
    final cam = camera;
    if (_capturing || cam == null) return;
    setState(() {
      _capturing = true;
      _failed = false;
    });
    QualityIssue? issue;
    try {
      final path = await cam.takePicture();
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

  Future<void> _restart() async {
    _detector.reset();
    if (mounted) {
      setState(() {
        _capturing = false;
        _retakeReason = null;
        _timedOut = false;
        _blink = null;
      });
    }
    final cam = camera;
    if (cam != null && cameraReady) await cam.startFrames(_onFrame, minInterval: const Duration(milliseconds: 80));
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
