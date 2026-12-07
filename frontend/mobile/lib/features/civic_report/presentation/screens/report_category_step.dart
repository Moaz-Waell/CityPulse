import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/categories_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/report_messages.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// R1: one tap on a category continues to the photos.
class ReportCategoryStep extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final categories = ref.watch(civicCategoriesProvider);
    final selected = ref.watch(reportFlowControllerProvider.select((s) => s.draft.category?.id));

    return switch (categories) {
      AsyncData(:final value) => ListView(
        padding: const EdgeInsetsDirectional.all(CpSpace.s4),
        children: [
          Text(l10n.reportCategoryIntro, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
          const SizedBox(height: CpSpace.s3),
          for (final category in value)
            Padding(
              padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s2),
              child: Material(
                color: category.id == selected ? c.primarySubtle : c.surfaceRaised,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(CpRadius.md),
                  side: BorderSide(color: category.id == selected ? c.primary : c.border),
                ),
                child: ListTile(
                  key: Key('category.${category.code}'),
                  minTileHeight: CpSize.touchTargetMobile + CpSpace.s2,
                  leading: Icon(ReportMessages.categoryIcon(category.code), color: c.primary, size: CpSize.iconLg),
                  title: Text(ReportMessages.category(l10n, category), style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
                  trailing: Icon(
                    Directionality.of(context) == TextDirection.rtl ? PhosphorIconsRegular.caretLeft : PhosphorIconsRegular.caretRight,
                    size: CpSize.iconMd,
                    color: c.textMuted,
                  ),
                  onTap: () => ref.read(reportFlowControllerProvider.notifier).selectCategory(category),
                ),
              ),
            ),
        ],
      ),
      AsyncError(:final error) => Center(
        child: CpErrorState(
          key: const Key('category.error'),
          title: error is Problem ? ProblemMapper.message(l10n, error) : l10n.errorUnexpected,
          help: l10n.reportCategoryLoadFailed,
          retryable: true,
          onRetry: () => ref.invalidate(civicCategoriesProvider),
        ),
      ),
      _ => const Center(child: CircularProgressIndicator()),
    };
  }
}
