import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:material_ui/material_ui.dart';

/// P1 / P2 / P3 chip (DESIGN_SYSTEM §3.2). The code itself carries the
/// meaning, so the chip has no icon.
class CpPriorityChip extends StatelessWidget {
  const new(this.priority, {super.key});

  final CpPriority priority;

  @override
  Widget build(BuildContext context) {
    final pair = CpStatusColors.of(context).priority(priority);
    return CpPill(foreground: pair.fg, background: pair.bg, label: priority.code);
  }
}
