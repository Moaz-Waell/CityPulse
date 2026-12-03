import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

/// Badge icon size fixed by DESIGN_SYSTEM §3 ("Phosphor icon 14 px").
const double _badgeIconSize = 14;

/// Status pill: icon + label + token colours — state is never colour-only
/// (DESIGN_SYSTEM §1.3, §3).
class CpStatusBadge extends StatelessWidget {
  const new(this.status, {super.key});

  final CpStatus status;

  @override
  Widget build(BuildContext context) {
    final pair = CpStatusColors.of(context).status(status);
    final label = status.label(AppLocalizations.of(context));
    return CpPill(foreground: pair.fg, background: pair.bg, icon: status.icon, label: label);
  }
}

/// Shared pill shape for badges, chips and tags: radius `xs`, padding 2×8,
/// `label` text style.
class CpPill extends StatelessWidget {
  const new({required this.foreground, required this.background, required this.label, super.key, this.icon});

  final Color foreground;
  final Color background;
  final String label;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: label,
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(color: background, borderRadius: BorderRadius.circular(CpRadius.xs)),
        child: Padding(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s2, vertical: CpSpace.s0_5),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (icon != null) ...[Icon(icon, size: _badgeIconSize, color: foreground), const SizedBox(width: CpSpace.s1)],
              Text(label, style: CpText.of(CpType.label).copyWith(color: foreground)),
            ],
          ),
        ),
      ),
    );
  }
}
