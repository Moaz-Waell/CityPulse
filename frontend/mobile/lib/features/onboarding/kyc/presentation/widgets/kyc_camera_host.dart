import 'dart:async';

import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Camera life for a capture screen: opens [facing] on start, releases it
/// when the app goes to the background and reopens it on return, and shows
/// the "camera denied / unavailable" state.
mixin KycCameraHost<T extends ConsumerStatefulWidget> on ConsumerState<T>, WidgetsBindingObserver {
  CaptureCamera? camera;
  bool cameraReady = false;
  CameraUnavailable? cameraError;

  CameraFacing get facing;

  /// Called once the camera is ready (start the frame analysis here).
  Future<void> onCameraReady(CaptureCamera camera);

  /// Reset per-attempt state when the camera is (re)opened.
  void onCameraClosed() {}

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    // After initState: openCamera calls setState.
    unawaited(Future.microtask(openCamera));
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.inactive || state == AppLifecycleState.paused) {
      unawaited(closeCamera());
    } else if (state == AppLifecycleState.resumed && camera == null) {
      unawaited(openCamera());
    }
  }

  Future<void> openCamera() async {
    if (!mounted) return;
    final cam = ref.read(captureCameraFactoryProvider)(facing);
    camera = cam;
    setState(() {
      cameraReady = false;
      cameraError = null;
    });
    try {
      await cam.initialize();
      if (!mounted || camera != cam) {
        await cam.dispose();
        return;
      }
      setState(() => cameraReady = true);
      await onCameraReady(cam);
    } on CameraUnavailable catch (e) {
      if (mounted) setState(() => cameraError = e);
    }
  }

  Future<void> closeCamera() async {
    final cam = camera;
    camera = null;
    onCameraClosed();
    if (mounted) setState(() => cameraReady = false);
    await cam?.dispose();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    final cam = camera;
    camera = null;
    unawaited(cam?.dispose());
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
      child: CpErrorState(title: l10n.kycCameraUnavailable, icon: PhosphorIconsRegular.cameraSlash, retryable: true, onRetry: openCamera),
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
