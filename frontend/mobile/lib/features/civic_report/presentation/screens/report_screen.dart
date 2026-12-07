import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/report_category_step.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/report_location_step.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/report_photos_step.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/report_review_step.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/report` (P3-03 R1–R5, R7): category → photos → location → review, one
/// [ReportFlowController] for all of them. Back goes one step back and keeps
/// every field; leaving with entered data asks to discard. The SOS bar stays
/// on every step (D6-3).
class ReportScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final step = ref.watch(reportFlowControllerProvider.select((s) => s.step));
    final title = switch (step) {
      ReportStep.category => l10n.reportCategoryTitle,
      ReportStep.photos => l10n.reportPhotosTitle,
      ReportStep.location => l10n.reportLocationTitle,
      ReportStep.review => l10n.reportReviewTitle,
    };
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) unawaited(handleBack(context, ref));
      },
      child: Scaffold(
        appBar: AppBar(
          leading: IconButton(
            key: const Key('report.back'),
            tooltip: MaterialLocalizations.of(context).backButtonTooltip,
            icon: const Icon(PhosphorIconsRegular.arrowLeft),
            onPressed: () => unawaited(handleBack(context, ref)),
          ),
          title: Text(title),
          bottom: PreferredSize(
            preferredSize: const Size.fromHeight(CpSpace.s6),
            child: Padding(
              padding: const EdgeInsetsDirectional.only(start: CpSpace.s4, end: CpSpace.s4, bottom: CpSpace.s2),
              child: Align(
                alignment: AlignmentDirectional.centerStart,
                child: Text(
                  l10n.reportStepOf(step.index + 1, ReportStep.values.length),
                  key: const Key('report.stepLabel'),
                  style: CpText.of(CpType.caption).copyWith(color: c.textMuted),
                ),
              ),
            ),
          ),
        ),
        body: SafeArea(
          child: switch (step) {
            ReportStep.category => const ReportCategoryStep(),
            ReportStep.photos => const ReportPhotosStep(),
            ReportStep.location => const ReportLocationStep(),
            ReportStep.review => const ReportReviewStep(),
          },
        ),
        bottomNavigationBar: SafeArea(child: CpSosBar(onPressed: () => context.push(Routes.sos))),
      ),
    );
  }

  /// Back: previous step; on the first step leave (asking first when the
  /// draft has data).
  static Future<void> handleBack(BuildContext context, WidgetRef ref) async {
    final controller = ref.read(reportFlowControllerProvider.notifier);
    if (controller.back()) return;
    final draft = ref.read(reportFlowControllerProvider).draft;
    if (!draft.isEmpty) {
      final l10n = AppLocalizations.of(context);
      final discard = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          key: const Key('report.discardDialog'),
          title: Text(l10n.reportDiscardTitle),
          content: Text(l10n.reportDiscardBody),
          actions: [
            TextButton(onPressed: () => Navigator.of(context).pop(false), child: Text(l10n.reportDiscardKeep)),
            TextButton(key: const Key('report.discard'), onPressed: () => Navigator.of(context).pop(true), child: Text(l10n.reportDiscard)),
          ],
        ),
      );
      if (discard != true || !context.mounted) return;
      controller.discard();
    }
    if (!context.mounted) return;
    if (context.canPop()) {
      context.pop();
    } else {
      context.go(Routes.home);
    }
  }
}
