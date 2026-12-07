import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_submit_flow.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Plain-language texts, icons and status badges of the civic screens
/// (SAD §4.7: the app shows its own text keyed on codes).
abstract final class ReportMessages {
  /// Localised category name by `code`; the server's `name` for unknown codes.
  static String category(AppLocalizations l10n, CivicCategory c) => switch (c.code) {
    'ROADS_PAVEMENT' => l10n.reportCategoryRoads,
    'STREET_LIGHTING' => l10n.reportCategoryLighting,
    'WATER_SEWAGE' => l10n.reportCategoryWater,
    'WASTE_MANAGEMENT' => l10n.reportCategoryWaste,
    'PARKS_PUBLIC' => l10n.reportCategoryParks,
    _ => c.name,
  };

  static IconData categoryIcon(String code) => switch (code) {
    'ROADS_PAVEMENT' => PhosphorIconsRegular.roadHorizon,
    'STREET_LIGHTING' => PhosphorIconsRegular.lightbulb,
    'WATER_SEWAGE' => PhosphorIconsRegular.drop,
    'WASTE_MANAGEMENT' => PhosphorIconsRegular.trash,
    'PARKS_PUBLIC' => PhosphorIconsRegular.tree,
    _ => PhosphorIconsRegular.mapPinLine,
  };

  /// Ticket state wire value (SAD Table 1.3) → the shared badge (DESIGN_SYSTEM §3.1).
  static CpStatus ticketStatus(String wire) => switch (wire) {
    'SUBMITTED' => CpStatus.submitted,
    'TRIAGED' => CpStatus.triaged,
    'ASSIGNED' => CpStatus.assigned,
    'EN_ROUTE' => CpStatus.enRoute,
    'IN_PROGRESS' => CpStatus.inProgress,
    'RESOLVED' => CpStatus.resolved,
    'CLOSED_VERIFIED' => CpStatus.closedVerified,
    'CLOSED_AUTO' => CpStatus.closedAuto,
    'CLOSED_BY_MANAGER' => CpStatus.closedByManager,
    'DISPUTED_ESCALATED' => CpStatus.disputedEscalated,
    'REOPENED' => CpStatus.reopened,
    'REJECTED' => CpStatus.rejected,
    _ => CpStatus.submitted,
  };

  /// Receipt state → the shared receipt badge (DESIGN_SYSTEM §3.1).
  static CpStatus receiptStatus(ReceiptStatus s) => switch (s) {
    ReceiptStatus.queued => CpStatus.queued,
    ReceiptStatus.accepted => CpStatus.accepted,
    ReceiptStatus.merged => CpStatus.merged,
    ReceiptStatus.failed => CpStatus.failed,
  };

  /// Receipt `failure_code` in plain words (SAD Table 4.11).
  static String failure(AppLocalizations l10n, String? code) => switch (code) {
    ReceiptFailureCodes.mediaMissing => l10n.receiptFailedMediaMissing,
    ReceiptFailureCodes.categoryInactive => l10n.receiptFailedCategoryInactive,
    ReceiptFailureCodes.upvoteTargetClosed => l10n.receiptFailedUpvoteClosed,
    _ => l10n.receiptFailedIntake,
  };

  static String photoIssue(AppLocalizations l10n, PhotoIssue issue) => switch (issue) {
    PhotoIssue.tooLarge => l10n.reportPhotoTooLarge,
    PhotoIssue.failed => l10n.reportPhotoFailed,
    PhotoIssue.full => l10n.reportPhotosFull,
  };

  /// The review screen's error line for a failed submit.
  static String submitFailed(AppLocalizations l10n, SubmitFailed f) {
    if (f.uploadExpired || f.upload != null) return l10n.reportUploadFailed;
    final p = f.problem;
    if (p == null) return l10n.errorUnexpected;
    // The server is up but intake is paused (stream publish failed): not the citizen's connection.
    if (p.code == CivicProblemCodes.intakeUnavailable) return l10n.reportIntakeUnavailable;
    if (p.isNetwork || p.status == 503) return l10n.reportSendFailed;
    if (p.code == CivicProblemCodes.mediaKeyNotOwned) return l10n.reportUploadFailed;
    return ProblemMapper.message(l10n, p);
  }

  /// Field errors of a `422` (SAD §4.7 `errors[]`), one line each.
  static List<String> fieldErrors(AppLocalizations l10n, Problem p) {
    String field(String f) => switch (f) {
      'category_id' => l10n.reportFieldCategory,
      'location' || 'location.lat' || 'location.lng' => l10n.reportFieldLocation,
      'landmark_text' => l10n.reportFieldLandmark,
      'media_keys' => l10n.reportFieldPhotos,
      _ => l10n.reportFieldOther,
    };
    final lines = {for (final e in p.errors) field(e.field)}.toList();
    return lines.isEmpty ? [ProblemMapper.message(l10n, p)] : lines;
  }
}
