import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/crew_messages.dart';
import 'package:material_ui/material_ui.dart';

/// DESIGN_SYSTEM §6 `CpWorkOrderCard` (crew, Phase 5): category icon + name,
/// ticket status badge, distance (tnum) or "—", landmark (2 lines),
/// `CP-XXXXXXXX` in mono. One tap opens the work order.
class CpWorkOrderCard extends StatelessWidget {
  const new({
    required this.order,
    required this.categoryName,
    required this.categoryIcon,
    required this.status,
    required this.onTap,
    super.key,
  });

  final WorkOrder order;
  final String categoryName;
  final IconData categoryIcon;

  /// Badge for `ticket_status`.
  final CpStatus status;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final distance = CrewMessages.distance(l10n, order.distanceM);
    final landmark = order.landmarkText;
    return Semantics(
      button: true,
      label: l10n.crewCardLabel(categoryName, status.label(l10n), distance, order.ticketRef),
      excludeSemantics: true,
      child: Material(
        color: c.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(CpRadius.md),
          side: BorderSide(color: c.border),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: CpSpace.s12),
            child: Padding(
              padding: const EdgeInsetsDirectional.all(CpSpace.s4),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(categoryIcon, size: CpSize.iconMd, color: c.text),
                      const SizedBox(width: CpSpace.s2),
                      Expanded(
                        child: Text(
                          categoryName,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: CpText.of(CpType.bodyLg).copyWith(color: c.text, fontWeight: CpText.weight(CpType.label.weight)),
                        ),
                      ),
                      const SizedBox(width: CpSpace.s2),
                      Text(distance, style: CpText.of(CpType.bodyLg).tabular.copyWith(color: c.text)),
                    ],
                  ),
                  const SizedBox(height: CpSpace.s2),
                  Row(
                    children: [
                      CpStatusBadge(status),
                      const Spacer(),
                      Text(order.ticketRef, style: CpText.mono().copyWith(color: c.textMuted)),
                    ],
                  ),
                  if (landmark != null && landmark.isNotEmpty) ...[
                    const SizedBox(height: CpSpace.s2),
                    Text(
                      landmark,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: CpText.of(CpType.body).copyWith(color: c.textMuted),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
