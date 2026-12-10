import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_photo_capture_tile.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/report_camera.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_rules.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/completion_controller.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/work_order_detail_controller.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/crew_messages.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/widgets/cp_geofence_hint.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/crew/work-orders/:workOrderId/complete` (P5-03 R3–R5): the in-app
/// camera (back lens, [ReportCamera] lease, **no gallery**), the live
/// [CpGeofenceHint], and upload + submit with progress.
class CompletionCameraScreen extends ConsumerStatefulWidget {
  const new({required this.workOrderId, super.key});

  final String workOrderId;

  @override
  ConsumerState<CompletionCameraScreen> createState() => _CompletionCameraScreenState();
}

class _CompletionCameraScreenState extends ConsumerState<CompletionCameraScreen> {
  late final ReportCamera _camera;
  late final ReportCameraLease _lease;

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

  void _backToList() => context.go(Routes.crew);

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final provider = completionProvider(widget.workOrderId);
    ref.listen(provider.select((s) => s.phase), (previous, phase) {
      if (phase == CompletionPhase.conflict) {
        CpToast.show(context, l10n.workOrderChanged, tone: CpToastTone.warning);
        // The detail screen is under this one (nested route): it reloads.
        unawaited(ref.read(workOrderDetailProvider(widget.workOrderId).notifier).reload());
        context.go(Routes.crewWorkOrder(widget.workOrderId));
      }
    });
    final s = ref.watch(provider);

    final body = switch (s.phase) {
      CompletionPhase.loading || CompletionPhase.conflict => const Center(child: CircularProgressIndicator()),
      CompletionPhase.notAssigned => Center(
        child: CpEmptyState(
          key: const Key('completion.notAssigned'),
          icon: PhosphorIconsRegular.wrench,
          title: l10n.workOrderNotAssigned,
          help: l10n.workOrderNotAssignedHelp,
          actionLabel: l10n.workOrderBackToList,
          onAction: _backToList,
        ),
      ),
      CompletionPhase.done => Center(
        child: CpEmptyState(
          key: const Key('completion.done'),
          icon: PhosphorIconsRegular.checkCircle,
          title: l10n.completionDone,
          help: l10n.crewEmptyHelp,
          actionLabel: l10n.workOrderBackToList,
          onAction: _backToList,
        ),
      ),
      CompletionPhase.sending || CompletionPhase.failed => _Result(workOrderId: widget.workOrderId, state: s),
      CompletionPhase.aiming || CompletionPhase.gettingFix || CompletionPhase.noFix => _Viewfinder(
        state: s,
        lease: _lease,
        onShoot: () => unawaited(ref.read(provider.notifier).shoot(() => _camera.takePicture(_lease))),
      ),
    };
    return Scaffold(
      appBar: AppBar(title: Text(l10n.completionTitle)),
      body: SafeArea(child: body),
    );
  }
}

class _Viewfinder extends ConsumerWidget {
  const new({required this.state, required this.lease, required this.onShoot});

  final CompletionState state;
  final ReportCameraLease lease;
  final VoidCallback onShoot;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final camera = ref.watch(reportCameraProvider);
    final open = camera.readyFor(lease.facing);
    final gettingFix = state.phase == CompletionPhase.gettingFix;
    final enabled = open != null && state.shutterEnabled && !gettingFix;

    final Widget preview;
    if (camera.status == ReportCameraStatus.failed) {
      preview = camera.error?.denied ?? false
          ? CpEmptyState(
              key: const Key('completion.cameraDenied'),
              icon: PhosphorIconsRegular.cameraSlash,
              title: l10n.reportCameraDenied,
              help: l10n.completionCameraDeniedHelp,
              actionLabel: l10n.reportOpenSettings,
              onAction: () => unawaited(openAppSettings()),
            )
          : CpErrorState(
              key: const Key('completion.cameraFailed'),
              title: l10n.reportCameraUnavailable,
              icon: PhosphorIconsRegular.cameraSlash,
              retryable: true,
              onRetry: () => unawaited(ref.read(reportCameraProvider.notifier).retry()),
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
          child: CpGeofenceHint(state.hint, key: const Key('completion.hint')),
        ),
        if (state.phase == CompletionPhase.noFix || gettingFix)
          Padding(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4),
            child: Text(
              gettingFix ? l10n.completionWaitingGps : l10n.completionNoFixHelp,
              key: const Key('completion.waitingGps'),
              style: CpText.of(CpType.body).copyWith(color: c.warning),
            ),
          ),
        Expanded(
          child: Padding(
            padding: const EdgeInsetsDirectional.all(CpSpace.s4),
            child: DecoratedBox(
              decoration: BoxDecoration(color: c.surfaceSunken, borderRadius: BorderRadius.circular(CpRadius.md)),
              child: preview,
            ),
          ),
        ),
        Text(
          l10n.completionCameraOnly,
          textAlign: TextAlign.center,
          style: CpText.of(CpType.caption).copyWith(color: c.textMuted),
        ),
        const SizedBox(height: CpSpace.s2),
        Center(
          child: Semantics(
            button: true,
            enabled: enabled,
            label: l10n.completionShutter,
            excludeSemantics: true,
            child: SizedBox.square(
              dimension: CpSpace.s16 + CpSpace.s2,
              child: IconButton.filled(
                key: const Key('completion.shutter'),
                onPressed: enabled ? onShoot : null,
                iconSize: CpSpace.s8,
                icon: gettingFix
                    ? SizedBox.square(
                        dimension: CpSpace.s6,
                        child: CircularProgressIndicator(strokeWidth: 2, color: c.onPrimary),
                      )
                    : const Icon(PhosphorIconsFill.camera),
              ),
            ),
          ),
        ),
        const SizedBox(height: CpSpace.s4),
      ],
    );
  }
}

/// The shot being sent, or why it was refused.
class _Result extends ConsumerWidget {
  const new({required this.workOrderId, required this.state});

  final String workOrderId;
  final CompletionState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final notifier = ref.read(completionProvider(workOrderId).notifier);
    final sending = state.phase == CompletionPhase.sending;
    final outcome = state.outcome;
    final waiting = state.waiting;
    final progress = state.progress ?? 0;

    final String status;
    if (sending && waiting != null) {
      status = l10n.completionRetryIn(waiting.inSeconds);
    } else if (sending && progress < 1) {
      status = l10n.completionUploading((progress * 100).round());
    } else if (sending) {
      status = l10n.completionSending;
    } else {
      status = outcome == null ? l10n.errorUnexpected : CrewMessages.outcome(l10n, outcome);
    }

    return ListView(
      padding: const EdgeInsetsDirectional.all(CpSpace.s4),
      children: [
        Center(
          child: CpPhotoCaptureTile(
            key: const Key('completion.photo'),
            index: 0,
            image: state.photo,
            cameraOnly: true,
            gpsAccuracyM: state.photoFix?.accuracyM,
            dimension: CpPhotoCaptureTile.defaultSize * 2,
          ),
        ),
        const SizedBox(height: CpSpace.s4),
        if (sending) ...[
          LinearProgressIndicator(value: waiting == null && progress < 1 ? progress : null),
          const SizedBox(height: CpSpace.s2),
        ],
        Semantics(
          liveRegion: true,
          child: Text(
            status,
            key: Key(sending ? 'completion.sending' : 'completion.error'),
            textAlign: TextAlign.center,
            style: CpText.of(sending ? CpType.body : CpType.bodyLg).tabular.copyWith(color: sending ? c.textMuted : c.danger),
          ),
        ),
        if (!sending) ...[
          const SizedBox(height: CpSpace.s4),
          if (state.canTryAgain) ...[
            CpButton(
              key: const Key('completion.tryAgain'),
              label: l10n.tryAgain,
              icon: PhosphorIconsRegular.arrowClockwise,
              expand: true,
              onPressed: () => unawaited(notifier.tryAgain()),
            ),
            const SizedBox(height: CpSpace.s2),
          ],
          CpButton(
            key: const Key('completion.retake'),
            label: l10n.completionRetake,
            icon: PhosphorIconsRegular.camera,
            expand: true,
            variant: state.canTryAgain ? CpButtonVariant.secondary : CpButtonVariant.primary,
            onPressed: notifier.retake,
          ),
        ],
        if (state.hint.state != GeofenceState.noFix) ...[const SizedBox(height: CpSpace.s4), CpGeofenceHint(state.hint)],
      ],
    );
  }
}
