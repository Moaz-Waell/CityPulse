import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_before_after.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/controllers/feedback_controllers.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/feedback_messages.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/widgets/confirm_sheet.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Before/after for a ticket with a `COMPLETION` photo (R1).
class TicketBeforeAfter extends StatelessWidget {
  const new({required this.pair, this.onImageError, super.key});

  final BeforeAfterPair pair;
  final VoidCallback? onImageError;

  static CpComparePhoto _photo(TicketPhoto? p) => p == null ? const CpComparePhoto() : CpComparePhoto(url: p.url, takenAt: photoTime(p));

  @override
  Widget build(BuildContext context) => CpBeforeAfter(
    key: const Key('ticket.beforeAfter'),
    before: _photo(pair.before),
    after: _photo(pair.after),
    onImageError: onImageError,
  );
}

/// The reporter's Confirm & rate / Dispute actions, or the upvoter's
/// "You're following this report" (R1, Table 1.3 rule 2).
class TicketFeedbackPanel extends ConsumerWidget {
  const new({required this.detail, super.key});

  final TicketDetail detail;

  Future<void> _confirm(BuildContext context) async {
    final outcome = await showConfirmSheet(context, detail.id);
    if (outcome != null && context.mounted) FeedbackMessages.showToast(context, outcome, dispute: false);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final blocked = ref.watch(feedbackBlockedProvider(detail.id));

    if (canAct(detail) && blocked) {
      return _Note(key: const Key('feedback.notReporter'), icon: PhosphorIconsRegular.info, title: l10n.feedbackNotReporter);
    }
    if (canAct(detail)) {
      return Container(
        key: const Key('feedback.actions'),
        padding: const EdgeInsetsDirectional.all(CpSpace.s4),
        decoration: BoxDecoration(
          color: c.surfaceRaised,
          border: Border.all(color: c.border),
          borderRadius: BorderRadius.circular(CpRadius.md),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Icon(PhosphorIconsRegular.checkCircle, size: CpSize.iconLg, color: c.success),
                const SizedBox(width: CpSpace.s2),
                Expanded(
                  child: Text(l10n.feedbackResolvedBanner, style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
                ),
              ],
            ),
            const SizedBox(height: CpSpace.s3),
            CpButton(
              key: const Key('feedback.confirm'),
              label: l10n.feedbackConfirmAction,
              icon: PhosphorIconsRegular.star,
              expand: true,
              onPressed: () => unawaited(_confirm(context)),
            ),
            const SizedBox(height: CpSpace.s2),
            CpButton(
              key: const Key('feedback.dispute'),
              label: l10n.feedbackDisputeAction,
              icon: PhosphorIconsRegular.warningDiamond,
              variant: CpButtonVariant.secondary,
              expand: true,
              onPressed: () => context.go(Routes.ticketDispute(detail.id)),
            ),
          ],
        ),
      );
    }
    if (isFollower(detail)) {
      return _Note(
        key: const Key('feedback.following'),
        icon: PhosphorIconsRegular.bellRinging,
        title: l10n.feedbackFollowing,
        help: l10n.feedbackFollowingHelp,
      );
    }
    return const SizedBox.shrink();
  }
}

class _Note extends StatelessWidget {
  const new({required this.icon, required this.title, this.help, super.key});

  final IconData icon;
  final String title;
  final String? help;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    return Container(
      padding: const EdgeInsetsDirectional.all(CpSpace.s3),
      decoration: BoxDecoration(color: c.surfaceSunken, borderRadius: BorderRadius.circular(CpRadius.md)),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: CpSize.iconMd, color: c.textMuted),
          const SizedBox(width: CpSpace.s2),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: CpText.of(CpType.body).copyWith(color: c.text, fontWeight: CpText.weight(CpType.label.weight)),
                ),
                if (help != null) ...[
                  const SizedBox(height: CpSpace.s1),
                  Text(help!, style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}
