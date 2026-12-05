import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

/// Solid branch tag, white text + branch glyph (DESIGN_SYSTEM §3.2).
class CpBranchTag extends StatelessWidget {
  const new(this.branch, {super.key});

  final CpBranchKind branch;

  @override
  Widget build(BuildContext context) {
    return CpPill(
      foreground: CpPalette.ink0,
      background: branch.color,
      icon: branch.icon,
      label: branch.label(AppLocalizations.of(context)),
    );
  }
}
