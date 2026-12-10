import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_rating_stars.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/feedback_flows.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/controllers/feedback_controllers.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/feedback_messages.dart';
import 'package:flutter/services.dart' show MaxLengthEnforcement;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

/// Opens the Confirm & rate sheet; completes with the outcome once a send
/// ended in something other than an error the sheet shows itself.
Future<FeedbackOutcome?> showConfirmSheet(BuildContext context, String ticketId) => showModalBottomSheet<FeedbackOutcome>(
  context: context,
  isScrollControlled: true,
  useSafeArea: true,
  showDragHandle: true,
  builder: (context) => ConfirmSheet(ticketId: ticketId),
);

/// R2: `CpRatingStars` (speed + quality, both required), optional comment
/// (≤ 500, counter), "Send rating" with a loading state (one request).
class ConfirmSheet extends ConsumerStatefulWidget {
  const new({required this.ticketId, super.key});

  final String ticketId;

  @override
  ConsumerState<ConfirmSheet> createState() => _ConfirmSheetState();
}

class _ConfirmSheetState extends ConsumerState<ConfirmSheet> {
  Future<void> _send() async {
    final outcome = await ref.read(confirmControllerProvider(widget.ticketId).notifier).submit();
    if (!mounted || outcome == null || outcome is FeedbackFailed) return;
    Navigator.of(context).pop(outcome);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final provider = confirmControllerProvider(widget.ticketId);
    final s = ref.watch(provider);
    final notifier = ref.read(provider.notifier);
    final problem = s.failure?.problem;
    final commentError = s.draft.commentTooLong ? l10n.confirmCommentTooLong : FeedbackMessages.fieldError(l10n, problem, 'comment');
    final ratingError =
        FeedbackMessages.fieldError(l10n, problem, 'speed_rating') ?? FeedbackMessages.fieldError(l10n, problem, 'quality_rating');

    final String? status;
    if (s.waiting != null) {
      status = l10n.feedbackWaitSeconds(s.waiting!.inSeconds);
    } else if (s.failure != null && ratingError == null && commentError == null) {
      status = FeedbackMessages.failure(l10n, s.failure!);
    } else {
      status = null;
    }

    return Padding(
      padding: EdgeInsetsDirectional.only(start: CpSpace.s4, end: CpSpace.s4, bottom: MediaQuery.viewInsetsOf(context).bottom + CpSpace.s4),
      child: SingleChildScrollView(
        key: const Key('confirm.sheet'),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(l10n.confirmTitle, style: CpText.of(CpType.h2).copyWith(color: c.text)),
            const SizedBox(height: CpSpace.s1),
            Text(l10n.confirmHelp, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
            const SizedBox(height: CpSpace.s4),
            CpRatingStars(
              speed: s.draft.speed,
              quality: s.draft.quality,
              onSpeed: notifier.setSpeed,
              onQuality: notifier.setQuality,
              showErrors: s.showErrors,
              enabled: !s.sending,
            ),
            if (ratingError != null)
              Padding(
                padding: const EdgeInsetsDirectional.only(top: CpSpace.s1),
                child: Text(ratingError, style: CpText.of(CpType.caption).copyWith(color: c.danger)),
              ),
            const SizedBox(height: CpSpace.s4),
            TextField(
              key: const Key('confirm.comment'),
              enabled: !s.sending,
              onChanged: notifier.setComment,
              minLines: 2,
              maxLines: 4,
              maxLength: maxFeedbackText,
              // Show the counter, never cut what was typed (the error says why).
              maxLengthEnforcement: MaxLengthEnforcement.none,
              decoration: InputDecoration(labelText: l10n.confirmComment, errorText: commentError),
            ),
            if (status != null) ...[
              const SizedBox(height: CpSpace.s2),
              Semantics(
                liveRegion: true,
                child: Text(
                  status,
                  key: const Key('confirm.status'),
                  style: CpText.of(CpType.body).tabular.copyWith(color: s.waiting != null ? c.textMuted : c.danger),
                ),
              ),
            ],
            const SizedBox(height: CpSpace.s4),
            CpButton(
              key: const Key('confirm.send'),
              label: s.waiting != null ? l10n.feedbackWaitSeconds(s.waiting!.inSeconds) : l10n.confirmSend,
              loading: s.sending && s.waiting == null,
              expand: true,
              onPressed: s.canSend ? _send : null,
            ),
          ],
        ),
      ),
    );
  }
}
