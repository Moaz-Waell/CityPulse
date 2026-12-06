import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/onboarding/kyc` placeholder. **P2-05 replaces this route's builder**
/// with the ID card + selfie flow (`features/onboarding/kyc/**`).
class KycPlaceholderScreen extends StatelessWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.onboardingStepKyc)),
      body: Center(
        child: CpEmptyState(
          icon: PhosphorIconsRegular.identificationCard,
          title: l10n.onboardingKycPlaceholderTitle,
          help: l10n.onboardingKycPlaceholderBody,
          actionLabel: l10n.onboardingBackToSteps,
          onAction: () => context.go(Routes.onboarding),
        ),
      ),
      bottomNavigationBar: SafeArea(child: CpSosBar(onPressed: () => context.push(Routes.sos))),
    );
  }
}
