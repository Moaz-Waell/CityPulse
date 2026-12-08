import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_catalog.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';

/// Client labels keyed by wire code (§19.2: "Client labels are l10n strings keyed by code").
abstract final class SosMessages {
  static String branch(AppLocalizations l10n, SosBranch b) => switch (b) {
    SosBranch.police => l10n.branchPolice,
    SosBranch.ambulance => l10n.branchAmbulance,
    SosBranch.fire => l10n.branchFire,
    SosBranch.unclassified => l10n.branchUnclassified,
  };

  static String subType(AppLocalizations l10n, SosSubType s) => switch (s) {
    SosSubType.trafficAccident => l10n.sosSubTrafficAccident,
    SosSubType.violentCrime => l10n.sosSubViolentCrime,
    SosSubType.robberyTheft => l10n.sosSubRobberyTheft,
    SosSubType.publicDisturbance => l10n.sosSubPublicDisturbance,
    SosSubType.severeBleeding => l10n.sosSubSevereBleeding,
    SosSubType.unconscious => l10n.sosSubUnconscious,
    SosSubType.heartBreathing => l10n.sosSubHeartBreathing,
    SosSubType.burnsPoisoning => l10n.sosSubBurnsPoisoning,
    SosSubType.buildingFire => l10n.sosSubBuildingFire,
    SosSubType.vehicleFire => l10n.sosSubVehicleFire,
    SosSubType.gasLeak => l10n.sosSubGasLeak,
    SosSubType.trappedCollapse => l10n.sosSubTrappedCollapse,
  };

  static CpBranchKind branchKind(SosBranch b) => switch (b) {
    SosBranch.police => CpBranchKind.police,
    SosBranch.ambulance => CpBranchKind.ambulance,
    SosBranch.fire => CpBranchKind.fire,
    SosBranch.unclassified => CpBranchKind.unclassified,
  };

  /// DESIGN_SYSTEM §3.2 badge for an alert status.
  static CpStatus status(AlertStatus s) => switch (s) {
    AlertStatus.received => CpStatus.received,
    AlertStatus.acknowledged => CpStatus.acknowledged,
    AlertStatus.dispatched => CpStatus.dispatched,
    AlertStatus.onScene => CpStatus.onScene,
    AlertStatus.closed => CpStatus.closed,
    AlertStatus.cancelled => CpStatus.cancelled,
    AlertStatus.falseAlarm => CpStatus.falseAlarm,
  };

  /// Timeline step labels (citizen wording).
  static String step(AppLocalizations l10n, AlertStatus s) => switch (s) {
    AlertStatus.received => l10n.sosStepReceived,
    AlertStatus.acknowledged => l10n.sosStepAcknowledged,
    AlertStatus.dispatched => l10n.sosStepDispatched,
    AlertStatus.onScene => l10n.sosStepOnScene,
    AlertStatus.closed || AlertStatus.cancelled || AlertStatus.falseAlarm => status(s).label(l10n),
  };

  /// The line under the badge once the alert is final.
  static String finalLine(AppLocalizations l10n, AlertStatus s) => switch (s) {
    AlertStatus.cancelled => l10n.sosFinalCancelled,
    AlertStatus.falseAlarm => l10n.sosFinalFalseAlarm,
    _ => l10n.sosFinalClosed,
  };
}
