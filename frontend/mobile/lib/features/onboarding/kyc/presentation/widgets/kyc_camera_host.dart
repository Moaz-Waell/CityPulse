import 'dart:async';

import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_camera_controller.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Camera use for a capture screen. The camera itself belongs to the flow
/// ([KycCamera]): this mixin holds a lease on [facing] while the screen is
/// shown, follows the camera's state (open, closed, failed), and calls
/// [onCameraReady] whenever a camera becomes usable, so the screen (re)starts
/// its frames. It never disposes a controller itself (live-check bug #6).
mixin KycCameraHost<T extends ConsumerStatefulWidget> on ConsumerState<T> {
  /// The open camera for this screen, or `null`.
  CaptureCamera? camera;
  bool cameraReady = false;
  CameraUnavailable? cameraError;

  late final KycCamera _owner;
  late final KycCameraLease _lease;
  bool _built = false;

  CameraFacing get facing;

  /// Called whenever a camera is ready for this screen (start the frames here).
  Future<void> onCameraReady(CaptureCamera camera);

  /// Reset per-attempt state when the camera goes away.
  void onCameraClosed() {}

  @override
  void initState() {
    super.initState();
    _owner = ref.read(kycCameraProvider.notifier);
    _lease = _owner.acquire(facing);
    ref.listenManual(kycCameraProvider, (_, next) => _follow(next), fireImmediately: true);
    // Later states come from async camera work, never during a build.
    _built = true;
  }

  void _follow(KycCameraState next) {
    final cam = next.readyFor(facing);
    final error = next.status == KycCameraStatus.failed ? next.error : null;
    if (identical(cam, camera) && error == cameraError) return;
    final lost = camera != null && cam == null;
    void apply() {
      camera = cam;
      cameraReady = cam != null;
      cameraError = error;
    }

    // The first state arrives during initState (fireImmediately): no setState there.
    if (_built && mounted) {
      setState(apply);
    } else {
      apply();
    }
    if (lost) onCameraClosed();
    if (cam != null) {
      // After the current build: the handler may call setState.
      unawaited(
        Future.microtask(() async {
          if (mounted && identical(camera, cam)) await onCameraReady(cam);
        }),
      );
    }
  }

  /// Starts (or takes over) the camera's frames for this screen.
  Future<void> startCameraFrames(
    FutureOr<void> Function(CameraFrame frame) onFrame, {
    Duration minInterval = const Duration(milliseconds: 120),
  }) => _owner.startFrames(_lease, onFrame, minInterval: minInterval);

  Future<void> stopCameraFrames() => _owner.stopFrames(_lease);

  /// Throws [CameraUnavailable] when the camera is not open for this screen.
  Future<String> takeCameraPicture() => _owner.takePicture(_lease);

  /// "Try again" on the camera error state.
  Future<void> retryCamera() => _owner.retry();

  @override
  void dispose() {
    _owner.release(_lease);
    super.dispose();
  }

  /// The error state, or `null` while the camera is usable.
  Widget? cameraProblem(BuildContext context) {
    final error = cameraError;
    if (error == null) return null;
    final l10n = AppLocalizations.of(context);
    if (error.denied) {
      return Center(
        child: Padding(
          padding: const EdgeInsetsDirectional.all(CpSpace.s4),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(PhosphorIconsRegular.cameraSlash, size: CpSpace.s12, color: CpSemanticColors.of(context).textMuted),
              const SizedBox(height: CpSpace.s3),
              Text(l10n.kycCameraDenied, textAlign: TextAlign.center, style: CpText.of(CpType.bodyLg)),
              const SizedBox(height: CpSpace.s4),
              CpButton(label: l10n.kycOpenSettings, onPressed: () => unawaited(openAppSettings())),
            ],
          ),
        ),
      );
    }
    return Center(
      child: CpErrorState(title: l10n.kycCameraUnavailable, icon: PhosphorIconsRegular.cameraSlash, retryable: true, onRetry: retryCamera),
    );
  }
}

/// Full-screen "Retake" panel after a still failed the R3 check.
class KycRetakePanel extends StatelessWidget {
  const new({required this.reason, required this.onRetake, super.key, this.actionLabel});

  final String reason;
  final VoidCallback onRetake;

  /// Button text; defaults to "Retake".
  final String? actionLabel;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    return Center(
      child: Padding(
        padding: const EdgeInsetsDirectional.all(CpSpace.s4),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(PhosphorIconsRegular.warningCircle, size: CpSpace.s12, color: c.warning),
            const SizedBox(height: CpSpace.s3),
            Text(
              reason,
              textAlign: TextAlign.center,
              style: CpText.of(CpType.bodyLg).copyWith(color: c.text),
            ),
            const SizedBox(height: CpSpace.s4),
            CpButton(
              label: actionLabel ?? AppLocalizations.of(context).kycRetake,
              icon: PhosphorIconsRegular.arrowCounterClockwise,
              onPressed: onRetake,
            ),
          ],
        ),
      ),
    );
  }
}
