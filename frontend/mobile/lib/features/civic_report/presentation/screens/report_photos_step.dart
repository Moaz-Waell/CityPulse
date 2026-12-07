import 'dart:async';

import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_photo_capture_tile.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/media/report_camera.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_draft.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/report_messages.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// R2: 1–3 photos. The in-app camera stays open for the whole step (one
/// controller, [ReportCamera]); "Choose from gallery" is allowed for these
/// initial report photos only.
class ReportPhotosStep extends ConsumerStatefulWidget {
  const new({super.key});

  @override
  ConsumerState<ReportPhotosStep> createState() => _ReportPhotosStepState();
}

class _ReportPhotosStepState extends ConsumerState<ReportPhotosStep> {
  late final ReportCamera _camera;
  late final ReportCameraLease _lease;
  bool _shooting = false;

  @override
  void initState() {
    super.initState();
    _camera = ref.read(reportCameraProvider.notifier);
    _lease = _camera.acquire();
  }

  @override
  void dispose() {
    _camera.release(_lease);
    super.dispose();
  }

  Future<void> _takePhoto() async {
    if (_shooting) return;
    setState(() => _shooting = true);
    try {
      final path = await _camera.takePicture(_lease);
      await _keep(path, fromGallery: false);
    } on CameraUnavailable {
      if (mounted) CpToast.show(context, AppLocalizations.of(context).reportCameraUnavailable, tone: CpToastTone.error);
    } finally {
      if (mounted) setState(() => _shooting = false);
    }
  }

  Future<void> _pickFromGallery() async {
    String? path;
    try {
      path = await ref.read(galleryPickerProvider)();
    } on Object catch (e) {
      AppLog.warn('report: gallery failed (${e.runtimeType})');
    }
    if (path == null) return;
    await _keep(path, fromGallery: true);
  }

  Future<void> _keep(String path, {required bool fromGallery}) async {
    final issue = await ref.read(reportFlowControllerProvider.notifier).addPhoto(path, fromGallery: fromGallery);
    if (issue != null && mounted) {
      CpToast.show(context, ReportMessages.photoIssue(AppLocalizations.of(context), issue), tone: CpToastTone.warning);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final flow = ref.watch(reportFlowControllerProvider);
    final draft = flow.draft;
    final camera = ref.watch(reportCameraProvider);
    final open = camera.readyFor(_lease.facing);
    final busy = _shooting || flow.processingPhoto;

    Widget preview;
    if (camera.status == ReportCameraStatus.failed) {
      preview = camera.error?.denied ?? false
          ? CpEmptyState(
              key: const Key('photos.cameraDenied'),
              icon: PhosphorIconsRegular.cameraSlash,
              title: l10n.reportCameraDenied,
              help: l10n.reportCameraDeniedHelp,
              actionLabel: l10n.reportOpenSettings,
              onAction: () => unawaited(openAppSettings()),
            )
          : CpErrorState(
              key: const Key('photos.cameraFailed'),
              title: l10n.reportCameraUnavailable,
              icon: PhosphorIconsRegular.cameraSlash,
              retryable: true,
              onRetry: () => unawaited(_camera.retry()),
            );
    } else if (!draft.canAddPhoto) {
      preview = Center(
        child: Text(
          l10n.reportPhotosFull,
          textAlign: TextAlign.center,
          style: CpText.of(CpType.body).copyWith(color: c.textMuted),
        ),
      );
    } else if (open == null) {
      preview = const Center(child: CircularProgressIndicator());
    } else {
      preview = ClipRRect(borderRadius: BorderRadius.circular(CpRadius.md), child: open.buildPreview());
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s3, CpSpace.s4, CpSpace.s2),
          child: Text(l10n.reportPhotosIntro, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
        ),
        Expanded(
          child: Padding(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4),
            child: DecoratedBox(
              decoration: BoxDecoration(color: c.surfaceSunken, borderRadius: BorderRadius.circular(CpRadius.md)),
              child: preview,
            ),
          ),
        ),
        const SizedBox(height: CpSpace.s3),
        Padding(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4),
          child: Row(
            children: [
              Expanded(
                child: CpButton(
                  key: const Key('photos.take'),
                  label: l10n.reportTakePhoto,
                  icon: PhosphorIconsRegular.camera,
                  loading: busy,
                  onPressed: open != null && draft.canAddPhoto ? () => unawaited(_takePhoto()) : null,
                ),
              ),
              const SizedBox(width: CpSpace.s2),
              Expanded(
                child: CpButton(
                  key: const Key('photos.gallery'),
                  label: l10n.reportChooseGallery,
                  icon: PhosphorIconsRegular.images,
                  variant: CpButtonVariant.secondary,
                  onPressed: draft.canAddPhoto && !busy ? () => unawaited(_pickFromGallery()) : null,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: CpSpace.s3),
        Padding(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4),
          // Three square slots that fit any phone width (360 dp included).
          child: LayoutBuilder(
            builder: (context, box) {
              final side = ((box.maxWidth - 2 * CpSpace.s2) / ReportRules.maxPhotos).clamp(0.0, CpPhotoCaptureTile.defaultSize);
              return Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  for (var i = 0; i < ReportRules.maxPhotos; i++)
                    if (i < draft.photos.length)
                      CpPhotoCaptureTile(
                        key: ValueKey(draft.photos[i].id),
                        index: i,
                        dimension: side,
                        image: draft.photos[i].bytes,
                        onRemove: busy ? null : () => ref.read(reportFlowControllerProvider.notifier).removePhoto(draft.photos[i].id),
                      )
                    else
                      CpPhotoCaptureTile(index: i, dimension: side, onTap: open != null && !busy ? () => unawaited(_takePhoto()) : null),
                ],
              );
            },
          ),
        ),
        Padding(
          padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s1, CpSpace.s4, CpSpace.s0),
          child: Text(
            l10n.reportPhotosCount(draft.photos.length, ReportRules.maxPhotos),
            key: const Key('photos.count'),
            style: CpText.of(CpType.caption).copyWith(color: c.textMuted),
          ),
        ),
        Padding(
          padding: const EdgeInsetsDirectional.all(CpSpace.s4),
          child: CpButton(
            key: const Key('photos.continue'),
            label: l10n.reportContinue,
            expand: true,
            onPressed: draft.hasEnoughPhotos && !busy
                ? () => ref
                      .read(reportFlowControllerProvider.notifier)
                      .goTo(draft.kind == ReportKind.upvote ? ReportStep.review : ReportStep.location)
                : null,
          ),
        ),
      ],
    );
  }
}
