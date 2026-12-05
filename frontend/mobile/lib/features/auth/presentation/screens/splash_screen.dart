import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

/// Shown while `SessionController.restore()` runs at start-up, so a signed-in
/// user never sees a flash of `/login`.
class SplashScreen extends StatelessWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(l10n.appTitle, style: CpText.of(CpType.h1).copyWith(color: c.text)),
              const SizedBox(height: CpSpace.s6),
              SizedBox.square(
                dimension: CpSize.iconLg,
                child: CircularProgressIndicator(strokeWidth: 2, color: c.primary),
              ),
              const SizedBox(height: CpSpace.s3),
              Text(l10n.splashLoading, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
            ],
          ),
        ),
      ),
    );
  }
}
