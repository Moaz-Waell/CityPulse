import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:material_ui/material_ui.dart';

/// Icon (48), one-line title, one-line help, one action (DESIGN_SYSTEM §6).
class CpEmptyState extends StatelessWidget {
  const new({required this.icon, required this.title, required this.help, super.key, this.actionLabel, this.onAction});

  final IconData icon;
  final String title;
  final String help;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    return Padding(
      padding: const EdgeInsetsDirectional.all(CpSpace.s6),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: CpSpace.s12, color: c.textMuted),
          const SizedBox(height: CpSpace.s4),
          Text(
            title,
            textAlign: TextAlign.center,
            style: CpText.of(CpType.h3).copyWith(color: c.text),
          ),
          const SizedBox(height: CpSpace.s1),
          Text(
            help,
            textAlign: TextAlign.center,
            style: CpText.of(CpType.body).copyWith(color: c.textMuted),
          ),
          if (actionLabel != null && onAction != null) ...[
            const SizedBox(height: CpSpace.s4),
            CpButton(label: actionLabel!, onPressed: onAction, variant: CpButtonVariant.secondary),
          ],
        ],
      ),
    );
  }
}
