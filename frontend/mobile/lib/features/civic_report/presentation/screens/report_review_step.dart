import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_photo_capture_tile.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_draft.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_submit_flow.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/report_messages.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// R5: summary + Submit. Progress, back-off waits and the result of the
/// last run come from [ReportFlowController].
class ReportReviewStep extends ConsumerWidget {
  const new({super.key});

  static Future<void> submit(BuildContext context, WidgetRef ref) async {
    final outcome = await ref.read(reportFlowControllerProvider.notifier).submit();
    if (!context.mounted) return;
    switch (outcome) {
      case SubmitAccepted(:final receipt):
        context.go(Routes.receipt(receipt.receiptId));
      case SubmitKycRequired():
        context.go(Routes.onboarding);
      case _:
        break;
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final flow = ref.watch(reportFlowControllerProvider);
    final draft = flow.draft;
    final controller = ref.read(reportFlowControllerProvider.notifier);
    final upvote = draft.upvoteTarget;

    Widget row(IconData icon, String title, String? value, {Key? key, VoidCallback? onEdit}) => ListTile(
      key: key,
      contentPadding: EdgeInsetsDirectional.zero,
      leading: Icon(icon, color: c.primary, size: CpSize.iconLg),
      title: Text(title, style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
      subtitle: value == null ? null : Text(value, style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
      trailing: onEdit == null || flow.submitting ? null : TextButton(onPressed: onEdit, child: Text(l10n.reportEdit)),
    );

    return ListView(
      padding: const EdgeInsetsDirectional.all(CpSpace.s4),
      children: [
        if (upvote != null)
          row(
            PhosphorIconsRegular.arrowFatUp,
            l10n.reportReviewUpvoting,
            ticketRef(upvote.ticketId),
            key: const Key('review.upvote'),
            onEdit: controller.cancelUpvote,
          )
        else if (draft.category != null)
          row(
            ReportMessages.categoryIcon(draft.category!.code),
            l10n.reportReviewCategory,
            ReportMessages.category(l10n, draft.category!),
            key: const Key('review.category'),
            onEdit: () => controller.goTo(ReportStep.category),
          ),
        row(
          PhosphorIconsRegular.mapPinLine,
          l10n.reportReviewLocation,
          draft.landmarkText ?? l10n.reportReviewPinSet,
          onEdit: () => controller.goTo(ReportStep.location),
        ),
        const SizedBox(height: CpSpace.s2),
        Text(l10n.reportReviewPhotos(draft.photos.length), style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
        const SizedBox(height: CpSpace.s2),
        Wrap(
          spacing: CpSpace.s2,
          runSpacing: CpSpace.s2,
          children: [
            for (var i = 0; i < draft.photos.length; i++)
              CpPhotoCaptureTile(
                key: ValueKey(draft.photos[i].id),
                index: i,
                image: draft.photos[i].bytes,
                // Upvotes may drop photos (0–3); a report keeps at least one.
                onRemove: flow.submitting || (draft.kind == ReportKind.report && draft.photos.length <= ReportRules.minReportPhotos)
                    ? null
                    : () => controller.removePhoto(draft.photos[i].id),
              ),
          ],
        ),
        if (!flow.submitting)
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: TextButton(onPressed: () => controller.goTo(ReportStep.photos), child: Text(l10n.reportEditPhotos)),
          ),
        const SizedBox(height: CpSpace.s4),
        _SubmitStatus(flow: flow),
        const SizedBox(height: CpSpace.s3),
        CpButton(
          key: const Key('review.submit'),
          label: flow.outcome is SubmitFailed ? l10n.tryAgain : (upvote != null ? l10n.reportSubmitUpvote : l10n.reportSubmit),
          icon: flow.outcome is SubmitFailed ? PhosphorIconsRegular.arrowClockwise : PhosphorIconsRegular.paperPlaneTilt,
          loading: flow.submitting,
          expand: true,
          onPressed: draft.readyToSubmit && !flow.retryWaiting && _canSubmit(flow.outcome) ? () => unawaited(submit(context, ref)) : null,
        ),
      ],
    );
  }

  /// "Try again" only when the failure is retryable (and, after a
  /// `Retry-After`, only once the wait is over: `flow.retryWaiting`).
  static bool _canSubmit(SubmitOutcome? outcome) => switch (outcome) {
    SubmitFailed(:final retryable) => retryable,
    _ => true,
  };
}

class _SubmitStatus extends StatelessWidget {
  const new({required this.flow});

  final ReportFlowState flow;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    if (flow.submitting) {
      final text = switch (flow.progress) {
        SubmitUploading(:final fraction) => l10n.reportUploading((fraction * 100).round()),
        SubmitWaiting(:final delay, rateLimited: true) => l10n.reportWaitSeconds(delay.inSeconds),
        SubmitWaiting(:final delay) => l10n.reportRetryingIn(delay.inSeconds),
        _ => l10n.reportSending,
      };
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          LinearProgressIndicator(
            value: switch (flow.progress) {
              SubmitUploading(:final fraction) => fraction,
              _ => null,
            },
          ),
          const SizedBox(height: CpSpace.s2),
          Semantics(
            liveRegion: true,
            child: Text(
              text,
              key: const Key('review.progress'),
              style: CpText.of(CpType.body).copyWith(color: c.textMuted),
            ),
          ),
        ],
      );
    }
    final lines = switch (flow.outcome) {
      SubmitFailed() && final f => [
        ReportMessages.submitFailed(l10n, f),
        if (flow.retryWaiting) l10n.reportWaitSeconds(flow.retryWaitSeconds),
      ],
      SubmitInvalid(:final problem) => [l10n.reportFixFields, ...ReportMessages.fieldErrors(l10n, problem)],
      _ when flow.retryWaiting => [l10n.reportWaitSeconds(flow.retryWaitSeconds)],
      _ => const <String>[],
    };
    if (lines.isEmpty) return const SizedBox.shrink();
    return Semantics(
      liveRegion: true,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(PhosphorIconsRegular.warningCircle, size: CpSize.iconMd, color: c.danger),
          const SizedBox(width: CpSpace.s2),
          Expanded(
            child: Column(
              key: const Key('review.error'),
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [for (final l in lines) Text(l, style: CpText.of(CpType.body).copyWith(color: c.text))],
            ),
          ),
        ],
      ),
    );
  }
}
