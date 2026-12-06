import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_guided_camera_overlay.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/media/guided_capture.dart';
import 'package:citypulse_mobile/core/media/image_quality.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_capture_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_messages.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/widgets/kyc_camera_host.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/widgets/kyc_scaffold.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// `/onboarding/kyc/id-front` and `/id-back` (P2-05 R2–R3): back camera,
/// card frame, live hints, auto-capture after 600 ms steady, manual shutter.
class KycIdCaptureScreen extends ConsumerStatefulWidget {
  const new({required this.document, super.key, this.returnToReview = false})
    : assert(document != KycDocument.selfie, 'use KycSelfieScreen');

  final KycDocument document;

  /// Opened from the review screen's "Retake": go back there when done.
  final bool returnToReview;

  @override
  ConsumerState<KycIdCaptureScreen> createState() => _KycIdCaptureScreenState();
}

class _KycIdCaptureScreenState extends ConsumerState<KycIdCaptureScreen> with WidgetsBindingObserver, KycCameraHost<KycIdCaptureScreen> {
  final _tracker = GuidedQualityTracker();
  QualityIssue? _issue = QualityIssue.notSteady;
  bool _seenFrame = false;
  bool _capturing = false;
  QualityIssue? _retakeReason;
  bool _failed = false;

  @override
  CameraFacing get facing => CameraFacing.back;

  @override
  Future<void> onCameraReady(CaptureCamera camera) => camera.startFrames(_onFrame);

  @override
  void onCameraClosed() => _tracker.reset();

  void _onFrame(CameraFrame frame) {
    if (!mounted || _capturing) return;
    final result = _tracker.onFrame(frame.luma, frame.at);
    if (result.issue != _issue || !_seenFrame) {
      setState(() {
        _issue = result.issue;
        _seenFrame = true;
      });
    }
    if (result.capture) unawaited(_capture());
  }

  Future<void> _capture() async {
    final cam = camera;
    if (_capturing || cam == null) return;
    setState(() {
      _capturing = true;
      _failed = false;
    });
    QualityIssue? issue;
    try {
      final path = await cam.takePicture();
      issue = await ref.read(kycCaptureControllerProvider.notifier).accept(widget.document, path);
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
    context.go(_next());
  }

  String _next() {
    if (widget.returnToReview) return KycRoutes.review;
    return widget.document == KycDocument.idFront ? KycRoutes.idBack : KycRoutes.selfie;
  }

  Future<void> _restart() async {
    _tracker.reset();
    if (mounted) {
      setState(() {
        _capturing = false;
        _retakeReason = null;
        _issue = QualityIssue.notSteady;
      });
    }
    final cam = camera;
    if (cam != null && cameraReady) await cam.startFrames(_onFrame);
  }

  Future<void> _cancel() async {
    await ref.read(kycCaptureControllerProvider.notifier).clear();
    if (mounted) context.go(Routes.onboarding);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final title = l10n.kycDocumentTitle(widget.document);
    final Widget body;
    final problem = cameraProblem(context);
    final reason = _retakeReason;
    if (problem != null) {
      body = problem;
    } else if (reason != null) {
      body = KycRetakePanel(reason: l10n.kycRetakeReason(reason), onRetake: () => unawaited(_restart()));
    } else {
      body = CpGuidedCameraOverlay(
        guide: CpCameraGuide.idCard,
        preview: cameraReady && camera != null ? camera!.buildPreview() : const SizedBox.expand(),
        instruction: title,
        hint: _failed ? l10n.kycPhotoFailed : (_seenFrame ? l10n.kycFrameHint(_issue) : l10n.kycHintAlign),
        aligned: _seenFrame && _issue == null,
        busy: _capturing,
        shutterLabel: l10n.kycShutter,
        onShutter: cameraReady ? () => unawaited(_capture()) : null,
      );
    }
    return KycScaffold(
      title: title,
      body: body,
      onClose: () => unawaited(_cancel()),
      closeLabel: MaterialLocalizations.of(context).closeButtonTooltip,
    );
  }
}
