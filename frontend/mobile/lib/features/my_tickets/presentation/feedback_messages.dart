import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/feedback_flows.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:material_ui/material_ui.dart';

/// Plain-language texts for the confirm and dispute results (R4).
abstract final class FeedbackMessages {
  /// Toast after a confirm / dispute ended, or `null` when the screen shows
  /// the problem itself ([FeedbackFailed]).
  static (String, CpToastTone)? toast(AppLocalizations l10n, FeedbackOutcome outcome, {required bool dispute}) => switch (outcome) {
    FeedbackDone() => (dispute ? l10n.feedbackDisputeSent : l10n.feedbackRatingSent, CpToastTone.success),
    FeedbackNotReporter() => (l10n.feedbackNotReporter, CpToastTone.warning),
    FeedbackConflict() => (l10n.feedbackAlreadyUpdated, CpToastTone.warning),
    FeedbackDisputeExists() => (l10n.feedbackDisputeExists, CpToastTone.warning),
    FeedbackFailed() => null,
  };

  static void showToast(BuildContext context, FeedbackOutcome outcome, {required bool dispute}) {
    final t = toast(AppLocalizations.of(context), outcome, dispute: dispute);
    if (t != null) CpToast.show(context, t.$1, tone: t.$2);
  }

  /// The error line under the form, for a [FeedbackFailed].
  static String failure(AppLocalizations l10n, FeedbackFailed f) {
    if (f.uploadFailed) return l10n.disputeUploadFailed;
    final p = f.problem;
    if (p == null) return l10n.feedbackSendFailed;
    if (p.code == FeedbackProblemCodes.mediaKeyNotOwned) return l10n.disputeUploadFailed;
    return ProblemMapper.message(l10n, p);
  }

  /// `422` field error for [field] (`errors[].field`), shown under that field.
  static String? fieldError(AppLocalizations l10n, Problem? p, String field) {
    if (p == null || p.status != 422) return null;
    for (final e in p.errors) {
      if (e.field != field) continue;
      return switch (field) {
        'comment' => l10n.confirmCommentTooLong,
        'reason' => l10n.disputeReasonRequired,
        'speed_rating' || 'quality_rating' => l10n.ratingRequired,
        _ => l10n.errorValidation,
      };
    }
    return null;
  }
}
