import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Which state machine a status belongs to (DESIGN_SYSTEM §3).
enum CpStatusKind { civic, emergency, receipt }

/// Shared status vocabulary: 12 civic (SAD Table 1.3) + 7 emergency
/// (SAD Table 1.4) + 4 intake-receipt states. Colours come only from
/// `tokens.g.dart`.
enum CpStatus {
  // Civic ticket
  submitted(CpStatusKind.civic, CpStatusTicket.submittedLight, CpStatusTicket.submittedDark, PhosphorIconsFill.paperPlaneTilt),
  triaged(CpStatusKind.civic, CpStatusTicket.triagedLight, CpStatusTicket.triagedDark, PhosphorIconsFill.funnel),
  assigned(CpStatusKind.civic, CpStatusTicket.assignedLight, CpStatusTicket.assignedDark, PhosphorIconsFill.userCheck),
  enRoute(CpStatusKind.civic, CpStatusTicket.enRouteLight, CpStatusTicket.enRouteDark, PhosphorIconsFill.truck),
  inProgress(CpStatusKind.civic, CpStatusTicket.inProgressLight, CpStatusTicket.inProgressDark, PhosphorIconsFill.wrench),
  resolved(CpStatusKind.civic, CpStatusTicket.resolvedLight, CpStatusTicket.resolvedDark, PhosphorIconsFill.checkCircle),
  closedVerified(CpStatusKind.civic, CpStatusTicket.closedVerifiedLight, CpStatusTicket.closedVerifiedDark, PhosphorIconsFill.sealCheck),
  closedAuto(CpStatusKind.civic, CpStatusTicket.closedAutoLight, CpStatusTicket.closedAutoDark, PhosphorIconsFill.clock),
  closedByManager(CpStatusKind.civic, CpStatusTicket.closedByManagerLight, CpStatusTicket.closedByManagerDark, PhosphorIconsFill.gavel),
  disputedEscalated(
    CpStatusKind.civic,
    CpStatusTicket.disputedEscalatedLight,
    CpStatusTicket.disputedEscalatedDark,
    PhosphorIconsFill.warningDiamond,
  ),
  reopened(CpStatusKind.civic, CpStatusTicket.reopenedLight, CpStatusTicket.reopenedDark, PhosphorIconsFill.arrowCounterClockwise),
  rejected(CpStatusKind.civic, CpStatusTicket.rejectedLight, CpStatusTicket.rejectedDark, PhosphorIconsFill.xCircle),

  // Emergency
  received(CpStatusKind.emergency, CpStatusEmergency.receivedLight, CpStatusEmergency.receivedDark, PhosphorIconsFill.siren),
  acknowledged(CpStatusKind.emergency, CpStatusEmergency.acknowledgedLight, CpStatusEmergency.acknowledgedDark, PhosphorIconsFill.eye),
  dispatched(
    CpStatusKind.emergency,
    CpStatusEmergency.dispatchedLight,
    CpStatusEmergency.dispatchedDark,
    PhosphorIconsFill.navigationArrow,
  ),
  onScene(CpStatusKind.emergency, CpStatusEmergency.onSceneLight, CpStatusEmergency.onSceneDark, PhosphorIconsFill.mapPin),
  closed(CpStatusKind.emergency, CpStatusEmergency.closedLight, CpStatusEmergency.closedDark, PhosphorIconsFill.check),
  cancelled(CpStatusKind.emergency, CpStatusEmergency.cancelledLight, CpStatusEmergency.cancelledDark, PhosphorIconsFill.prohibit),
  falseAlarm(CpStatusKind.emergency, CpStatusEmergency.falseAlarmLight, CpStatusEmergency.falseAlarmDark, PhosphorIconsFill.bellSlash),

  // Intake receipt (Redis only). The token file has no dark pairs for
  // receipts, so dark mode reuses the light pair (see P0-05 report §6).
  queued(CpStatusKind.receipt, CpStatusReceipt.queuedLight, CpStatusReceipt.queuedLight, PhosphorIconsFill.hourglassMedium),
  accepted(CpStatusKind.receipt, CpStatusReceipt.acceptedLight, CpStatusReceipt.acceptedLight, PhosphorIconsFill.checkCircle),
  merged(CpStatusKind.receipt, CpStatusReceipt.mergedLight, CpStatusReceipt.mergedLight, PhosphorIconsFill.arrowFatUp),
  failed(CpStatusKind.receipt, CpStatusReceipt.failedLight, CpStatusReceipt.failedLight, PhosphorIconsFill.warningCircle);

  new(this.kind, this.light, this.dark, this.icon);

  final CpStatusKind kind;
  final CpStatusPair light;
  final CpStatusPair dark;

  /// Phosphor *fill* weight — DESIGN_SYSTEM §1 allows fill for status badges.
  final IconData icon;

  /// Localised label (DESIGN_SYSTEM §3 wording; English copy = token labels).
  String label(AppLocalizations l10n) => switch (this) {
    submitted => l10n.statusSubmitted,
    triaged => l10n.statusTriaged,
    assigned => l10n.statusAssigned,
    enRoute => l10n.statusEnRoute,
    inProgress => l10n.statusInProgress,
    resolved => l10n.statusResolved,
    closedVerified => l10n.statusClosedVerified,
    closedAuto => l10n.statusClosedAuto,
    closedByManager => l10n.statusClosedByManager,
    disputedEscalated => l10n.statusDisputedEscalated,
    reopened => l10n.statusReopened,
    rejected => l10n.statusRejected,
    received => l10n.statusReceived,
    acknowledged => l10n.statusAcknowledged,
    dispatched => l10n.statusDispatched,
    onScene => l10n.statusOnScene,
    closed => l10n.statusClosed,
    cancelled => l10n.statusCancelled,
    falseAlarm => l10n.statusFalseAlarm,
    queued => l10n.statusQueued,
    accepted => l10n.statusAccepted,
    merged => l10n.statusMerged,
    failed => l10n.statusFailed,
  };
}

/// Emergency priority chips (DESIGN_SYSTEM §3.2).
enum CpPriority {
  p1(CpStatusPriority.p1Light, CpStatusPriority.p1Dark, CpStatusPriority.p1Label),
  p2(CpStatusPriority.p2Light, CpStatusPriority.p2Dark, CpStatusPriority.p2Label),
  p3(CpStatusPriority.p3Light, CpStatusPriority.p3Dark, CpStatusPriority.p3Label);

  new(this.light, this.dark, this.code);

  final CpStatusPair light;
  final CpStatusPair dark;

  /// "P1".."P3" — a code, shown as-is in every locale.
  final String code;
}

/// Emergency branches (DESIGN_SYSTEM §3.2): solid colour, white text.
enum CpBranchKind {
  police(CpBranch.police, PhosphorIconsFill.shieldStar),
  ambulance(CpBranch.ambulance, PhosphorIconsFill.firstAid),
  fire(CpBranch.fire, PhosphorIconsFill.fire),
  unclassified(CpBranch.unclassified, PhosphorIconsFill.siren);

  new(this.color, this.icon);

  final Color color;
  final IconData icon;

  String label(AppLocalizations l10n) => switch (this) {
    police => l10n.branchPolice,
    ambulance => l10n.branchAmbulance,
    fire => l10n.branchFire,
    unclassified => l10n.branchUnclassified,
  };
}

/// `ThemeExtension` that resolves status / priority colours for the current
/// brightness (DESIGN_SYSTEM §9).
@immutable
class CpStatusColors extends ThemeExtension<CpStatusColors> {
  const new _(this.brightness);

  static const light = CpStatusColors._(Brightness.light);
  static const dark = CpStatusColors._(Brightness.dark);

  final Brightness brightness;

  static CpStatusColors of(BuildContext context) => Theme.of(context).extension<CpStatusColors>() ?? light;

  CpStatusPair status(CpStatus s) => brightness == Brightness.dark ? s.dark : s.light;

  CpStatusPair priority(CpPriority p) => brightness == Brightness.dark ? p.dark : p.light;

  @override
  CpStatusColors copyWith({Brightness? brightness}) =>
      (brightness ?? this.brightness) == Brightness.dark ? CpStatusColors.dark : CpStatusColors.light;

  @override
  CpStatusColors lerp(CpStatusColors? other, double t) => t < 0.5 || other == null ? this : other;
}
