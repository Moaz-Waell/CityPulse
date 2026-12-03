import 'package:citypulse_mobile/core/design_system/components/cp_panic_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

/// SOS entry placeholder. Reachable for every signed-in citizen (D6-3).
/// Sending, branch tiles, tracking and call arrive in the SOS phase.
class SosScreen extends StatelessWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.sosTitle)),
      body: SafeArea(
        child: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              CpPanicButton(
                onTriggered: () => ScaffoldMessenger.of(context)
                  ..hideCurrentSnackBar()
                  ..showSnackBar(SnackBar(content: Text(l10n.sosStubSent))),
              ),
              const SizedBox(height: CpSpace.s4),
              Text(l10n.panicHoldHint, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
            ],
          ),
        ),
      ),
    );
  }
}
