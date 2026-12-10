import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_flows.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_orders_repository.dart';

/// Plain-language crew texts keyed on problem `code` (SAD §4.7): never the
/// server's English `detail`.
abstract final class CrewMessages {
  /// "350 m" (rounded) or "1.2 km"; "—" without a distance.
  static String distance(AppLocalizations l10n, double? meters) {
    if (meters == null || meters.isNaN) return l10n.crewDistanceUnknown;
    if (meters < 1000) return l10n.crewDistanceMeters(meters.round());
    return l10n.crewDistanceKm((meters / 1000).toStringAsFixed(1));
  }

  static String problem(AppLocalizations l10n, Problem p) => switch (p.code) {
    CrewProblemCodes.notAssignedCrew => l10n.workOrderNotAssigned,
    CrewProblemCodes.ticketInvalidTransition => l10n.workOrderChanged,
    CrewProblemCodes.outsideGeofence => _geofence(l10n, p.extra['distance_m']),
    CrewProblemCodes.photoTooOld => l10n.completionPhotoTooOld,
    _ => ProblemMapper.message(l10n, p),
  };

  static String _geofence(AppLocalizations l10n, Object? distance) =>
      distance is num ? l10n.completionOutsideGeofence(distance.toDouble().toStringAsFixed(1)) : l10n.completionOutsideGeofenceUnknown;

  /// The completion error the screen shows.
  static String outcome(AppLocalizations l10n, CompletionOutcome o) => switch (o) {
    CompletionOutsideGeofence(:final distanceM) => _geofence(l10n, distanceM),
    CompletionPhotoTooOld() => l10n.completionPhotoTooOld,
    CompletionConflict() => l10n.workOrderChanged,
    CompletionNotAssigned() => l10n.workOrderNotAssigned,
    CompletionFailed(problem: final p?) => problem(l10n, p),
    CompletionFailed() => l10n.completionUploadFailed,
    CompletionDone() => l10n.completionDone,
  };
}
