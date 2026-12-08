import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/sos/presentation/widgets/cp_branch_tile.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Egyptian emergency numbers (FR-06 fallback, §19.11).
abstract final class DirectDialNumbers {
  static const police = '122';
  static const ambulance = '123';
  static const fire = '180';
}

/// DESIGN_SYSTEM §6 `CpDirectDialPanel`: three 64 dp `emergency` buttons that
/// open the dialer (`tel:`), and "We keep trying to send your SOS".
class CpDirectDialPanel extends StatelessWidget {
  const new({required this.onDial, super.key, this.showCaption = true});

  final ValueChanged<String> onDial;

  /// The caption is true only while an SOS is still being sent.
  final bool showCaption;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    Widget dial(String key, String label, String number, IconData icon) => Padding(
      padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s2),
      child: SizedBox(
        height: sosActionHeight,
        child: CpButton(
          key: ValueKey(key),
          label: label,
          icon: icon,
          variant: CpButtonVariant.emergency,
          expand: true,
          onPressed: () => onDial(number),
        ),
      ),
    );
    return Container(
      key: const ValueKey('direct-dial-panel'),
      padding: const EdgeInsetsDirectional.all(CpSpace.s4),
      decoration: BoxDecoration(
        color: c.emergencySubtle,
        borderRadius: BorderRadius.circular(CpRadius.md),
        border: Border.all(color: c.emergency),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(l10n.directDialTitle, style: CpText.of(CpType.h3).copyWith(color: c.text)),
          const SizedBox(height: CpSpace.s3),
          dial('direct-dial-122', l10n.directDialPolice, DirectDialNumbers.police, PhosphorIcons.shieldStar),
          dial('direct-dial-123', l10n.directDialAmbulance, DirectDialNumbers.ambulance, PhosphorIcons.firstAid),
          dial('direct-dial-180', l10n.directDialFire, DirectDialNumbers.fire, PhosphorIcons.fire),
          if (showCaption) Text(l10n.directDialCaption, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
        ],
      ),
    );
  }
}
