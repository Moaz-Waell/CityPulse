import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/media/report_camera.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/feedback_flows.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/controllers/feedback_controllers.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/feedback_messages.dart';
import 'package:flutter/services.dart' show MaxLengthEnforcement;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/tickets/:ticketId/dispute` (R3): reason → in-app camera (back lens, one
/// [ReportCamera] lease for the whole flow, **no gallery**) → review
/// (retake) → upload `DISPUTE` + send. No location is sent.
class DisputeScreen extends ConsumerStatefulWidget {
  const new({required this.ticketId, super.key});

  final String ticketId;

  @override
  ConsumerState<DisputeScreen> createState() => _DisputeScreenState();
}

class _DisputeScreenState extends ConsumerState<DisputeScreen> {
  ReportCamera? _camera;
  ReportCameraLease? _lease;

  /// The camera opens when the camera step is first reached and stays open
  /// (same controller) for retakes until the screen goes away.
  void _ensureCamera() {
    if (_lease != null) return;
    _camera = ref.read(reportCameraProvider.notifier);
    _lease = _camera!.acquire();
  }

  @override
  void dispose() {
    if (_lease != null) _camera!.release(_lease!);
    super.dispose();
  }

  void _backToTicket() => context.go(Routes.ticket(widget.ticketId));

  Future<void> _send() async {
    final outcome = await ref.read(disputeControllerProvider(widget.ticketId).notifier).send();
    if (!mounted || outcome == null || outcome is FeedbackFailed) return;
    FeedbackMessages.showToast(context, outcome, dispute: true);
    _backToTicket();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final provider = disputeControllerProvider(widget.ticketId);
    final s = ref.watch(provider);
    final notifier = ref.read(provider.notifier);
    if (s.step == DisputeStep.camera) _ensureCamera();

    final body = switch (s.step) {
      DisputeStep.reason => _ReasonStep(state: s, onChanged: notifier.setReason, onNext: notifier.next),
      DisputeStep.camera => _CameraStep(
        lease: _lease!,
        shooting: s.shooting,
        onShoot: () => unawaited(notifier.shoot(() => _camera!.takePicture(_lease!))),
      ),
      DisputeStep.review ||
      DisputeStep.sending ||
      DisputeStep.done => _ReviewStep(state: s, onRetake: notifier.retake, onSend: () => unawaited(_send())),
    };

    return PopScope(
      canPop: s.step != DisputeStep.camera,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) notifier.backToReason();
      },
      child: Scaffold(
        appBar: AppBar(
          title: Text(l10n.disputeTitle),
          leading: IconButton(
            tooltip: MaterialLocalizations.of(context).backButtonTooltip,
            icon: const Icon(PhosphorIconsRegular.arrowLeft),
            onPressed: s.step == DisputeStep.camera ? notifier.backToReason : _backToTicket,
          ),
        ),
        body: SafeArea(child: body),
      ),
    );
  }
}

class _ReasonStep extends StatefulWidget {
  const new({required this.state, required this.onChanged, required this.onNext});

  final DisputeState state;
  final ValueChanged<String> onChanged;
  final VoidCallback onNext;

  @override
  State<_ReasonStep> createState() => _ReasonStepState();
}

class _ReasonStepState extends State<_ReasonStep> {
  late final _text = TextEditingController(text: widget.state.reason);

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final s = widget.state;
    final String? error;
    if (s.reasonTooLong) {
      error = l10n.disputeReasonTooLong;
    } else if (s.showErrors && !s.reasonValid) {
      error = l10n.disputeReasonRequired;
    } else {
      error = FeedbackMessages.fieldError(l10n, s.failure?.problem, 'reason');
    }
    return ListView(
      padding: const EdgeInsetsDirectional.all(CpSpace.s4),
      children: [
        Text(l10n.disputeReasonLabel, style: CpText.of(CpType.h3).copyWith(color: c.text)),
        const SizedBox(height: CpSpace.s2),
        TextField(
          key: const Key('dispute.reason'),
          controller: _text,
          onChanged: widget.onChanged,
          minLines: 3,
          maxLines: 6,
          maxLength: maxFeedbackText,
          maxLengthEnforcement: MaxLengthEnforcement.none,
          decoration: InputDecoration(hintText: l10n.disputeReasonHint, errorText: error),
        ),
        const SizedBox(height: CpSpace.s4),
        CpButton(
          key: const Key('dispute.next'),
          label: l10n.disputeNext,
          icon: PhosphorIconsRegular.camera,
          expand: true,
          onPressed: widget.onNext,
        ),
      ],
    );
  }
}

class _CameraStep extends ConsumerWidget {
  const new({required this.lease, required this.shooting, required this.onShoot});

  final ReportCameraLease lease;
  final bool shooting;
  final VoidCallback onShoot;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final camera = ref.watch(reportCameraProvider);
    final open = camera.readyFor(CameraFacing.back);
    final enabled = open != null && !shooting;

    final Widget preview;
    if (camera.status == ReportCameraStatus.failed) {
      preview = camera.error?.denied ?? false
          ? CpEmptyState(
              key: const Key('dispute.cameraDenied'),
              icon: PhosphorIconsRegular.cameraSlash,
              title: l10n.disputeCameraFailed,
              help: l10n.disputeCameraDenied,
              actionLabel: l10n.disputeOpenSettings,
              onAction: () => unawaited(openAppSettings()),
            )
          : CpErrorState(
              key: const Key('dispute.cameraFailed'),
              title: l10n.disputeCameraFailed,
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
      key: const Key('dispute.camera'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s3, CpSpace.s4, 0),
          child: Text(l10n.disputeCameraHint, style: CpText.of(CpType.body).copyWith(color: c.text)),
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
        Center(
          child: Semantics(
            button: true,
            enabled: enabled,
            label: l10n.disputeShutter,
            excludeSemantics: true,
            child: SizedBox.square(
              dimension: CpSpace.s16 + CpSpace.s2,
              child: IconButton.filled(
                key: const Key('dispute.shutter'),
                onPressed: enabled ? onShoot : null,
                iconSize: CpSpace.s8,
                icon: shooting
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

class _ReviewStep extends StatelessWidget {
  const new({required this.state, required this.onRetake, required this.onSend});

  final DisputeState state;
  final VoidCallback onRetake;
  final VoidCallback onSend;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final s = state;
    final sending = s.step == DisputeStep.sending || s.step == DisputeStep.done;
    final waiting = s.waiting;

    final String? status;
    if (waiting != null) {
      status = l10n.feedbackWaitSeconds(waiting.inSeconds);
    } else if (sending) {
      status = s.progress != null ? l10n.disputeUploading : l10n.disputeSending;
    } else if (s.failure != null) {
      status = FeedbackMessages.failure(l10n, s.failure!);
    } else {
      status = null;
    }
    final canRetry = s.failure == null || s.failure!.retryable;

    return ListView(
      key: const Key('dispute.review'),
      padding: const EdgeInsetsDirectional.all(CpSpace.s4),
      children: [
        Text(l10n.disputeReviewTitle, style: CpText.of(CpType.h3).copyWith(color: c.text)),
        const SizedBox(height: CpSpace.s3),
        if (s.photo != null)
          ClipRRect(
            borderRadius: BorderRadius.circular(CpRadius.md),
            child: AspectRatio(
              aspectRatio: 3 / 4,
              child: Image.memory(s.photo!, key: const Key('dispute.photo'), fit: BoxFit.cover, gaplessPlayback: true),
            ),
          ),
        const SizedBox(height: CpSpace.s3),
        Text(validDisputeReason(s.reason) ?? '', style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
        if (sending) ...[
          const SizedBox(height: CpSpace.s3),
          LinearProgressIndicator(value: waiting == null && s.progress != null && s.progress! < 1 ? s.progress : null),
        ],
        if (status != null) ...[
          const SizedBox(height: CpSpace.s2),
          Semantics(
            liveRegion: true,
            child: Text(
              status,
              key: Key(s.failure != null && !sending ? 'dispute.error' : 'dispute.status'),
              style: CpText.of(CpType.body).tabular.copyWith(color: s.failure != null && !sending ? c.danger : c.textMuted),
            ),
          ),
        ],
        const SizedBox(height: CpSpace.s4),
        CpButton(
          key: const Key('dispute.send'),
          label: waiting != null
              ? l10n.feedbackWaitSeconds(waiting.inSeconds)
              : (s.failure != null ? l10n.feedbackTryAgain : l10n.disputeSend),
          loading: sending && waiting == null,
          expand: true,
          onPressed: sending || waiting != null || !canRetry ? null : onSend,
        ),
        const SizedBox(height: CpSpace.s2),
        CpButton(
          key: const Key('dispute.retake'),
          label: l10n.disputeRetake,
          icon: PhosphorIconsRegular.arrowCounterClockwise,
          variant: CpButtonVariant.secondary,
          expand: true,
          onPressed: sending ? null : onRetake,
        ),
      ],
    );
  }
}
