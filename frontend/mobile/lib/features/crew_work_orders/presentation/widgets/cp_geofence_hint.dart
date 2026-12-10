import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_rules.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// DESIGN_SYSTEM §6 `CpGeofenceHint` (crew, Phase 5): live distance to the
/// pin (tnum), green ≤ 50 m, amber > 50 m ("Move closer to the reported
/// spot"), GPS accuracy, and a blocking state for a mock location (R-11).
/// The distance is a hint; the server decides (PostGIS).
class CpGeofenceHint extends StatelessWidget {
  const new(this.hint, {super.key});

  final GeofenceHint hint;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final meters = hint.distanceM?.round();
    final (Color tone, IconData icon, String title, String? help) = switch (hint.state) {
      GeofenceState.inside => (c.success, PhosphorIconsFill.checkCircle, l10n.completionInside(meters ?? 0), null),
      GeofenceState.outside => (c.warning, PhosphorIconsFill.warning, l10n.completionOutside(meters ?? 0), null),
      GeofenceState.mocked => (c.danger, PhosphorIconsFill.prohibit, l10n.completionMocked, l10n.completionMockedHelp),
      GeofenceState.noFix => (c.textMuted, PhosphorIconsRegular.crosshair, l10n.completionWaitingGps, null),
    };
    final accuracy = hint.accuracyM;
    final accuracyText = accuracy == null || hint.state == GeofenceState.mocked ? null : l10n.completionAccuracy(accuracy.round());
    return Semantics(
      container: true,
      liveRegion: true,
      label: [title, ?help, ?accuracyText].join('. '),
      excludeSemantics: true,
      child: DecoratedBox(
        key: Key('geofence.${hint.state.name}'),
        decoration: BoxDecoration(
          color: c.surface,
          borderRadius: BorderRadius.circular(CpRadius.md),
          border: BorderDirectional(
            start: BorderSide(color: tone, width: CpSpace.s1),
          ),
        ),
        child: Padding(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s3, vertical: CpSpace.s2),
          child: Row(
            children: [
              Icon(icon, size: CpSize.iconLg, color: tone),
              const SizedBox(width: CpSpace.s2),
              Expanded(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: CpText.of(CpType.bodyLg).tabular.copyWith(color: c.text, fontWeight: CpText.weight(CpType.label.weight)),
                    ),
                    if (help != null) Text(help, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
                  ],
                ),
              ),
              if (accuracyText != null) ...[
                const SizedBox(width: CpSpace.s2),
                Text(accuracyText, style: CpText.of(CpType.body).tabular.copyWith(color: c.textMuted)),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
