import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// DESIGN_SYSTEM §6 `CpErrorState`: icon (48), one-line title, one-line help,
/// one action. "Try again" appears **only** when [retryable] is true and an
/// [onRetry] is given (problem+json `retryable`, SAD §4.7).
///
/// Pass plain-language text (e.g. from `ProblemMapper.message`), never the
/// server's English `detail`.
class CpErrorState extends StatelessWidget {
  const new({required this.title, super.key, this.help, this.retryable = false, this.onRetry, this.icon});

  final String title;
  final String? help;
  final bool retryable;
  final VoidCallback? onRetry;

  /// Defaults to `warning-circle`.
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    return Semantics(
      container: true,
      liveRegion: true,
      child: Padding(
        padding: const EdgeInsetsDirectional.all(CpSpace.s6),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon ?? PhosphorIconsRegular.warningCircle, size: CpSpace.s12, color: c.danger),
            const SizedBox(height: CpSpace.s4),
            Text(
              title,
              textAlign: TextAlign.center,
              style: CpText.of(CpType.h3).copyWith(color: c.text),
            ),
            if (help != null) ...[
              const SizedBox(height: CpSpace.s1),
              Text(
                help!,
                textAlign: TextAlign.center,
                style: CpText.of(CpType.body).copyWith(color: c.textMuted),
              ),
            ],
            if (retryable && onRetry != null) ...[
              const SizedBox(height: CpSpace.s4),
              CpButton(
                label: l10n.tryAgain,
                icon: PhosphorIconsRegular.arrowClockwise,
                variant: CpButtonVariant.secondary,
                onPressed: onRetry,
              ),
            ],
          ],
        ),
      ),
    );
  }
}
