import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Full-width red bar, 64 dp, pinned above the bottom nav on every citizen
/// tab. Always reachable, including before KYC is VERIFIED (D6-3).
class CpSosBar extends StatelessWidget {
  const new({required this.onPressed, super.key});

  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final label = AppLocalizations.of(context).sosBarLabel;
    return Semantics(
      button: true,
      label: label,
      excludeSemantics: true,
      child: Material(
        color: c.emergency,
        child: InkWell(
          onTap: onPressed,
          child: SizedBox(
            height: CpSize.sosBarHeight,
            width: double.infinity,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(PhosphorIconsFill.siren, color: c.onEmergency, size: CpSize.iconLg),
                const SizedBox(width: CpSpace.s3),
                Text(label, style: CpText.of(CpType.h3).copyWith(color: c.onEmergency)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
