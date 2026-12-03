import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Placeholder for the e-KYC flow (FR-01/02, later phase). SOS stays
/// reachable for unverified citizens (D6-3).
class OnboardingScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.onboardingTitle)),
      body: Center(
        child: CpEmptyState(
          icon: PhosphorIconsRegular.identificationCard,
          title: l10n.onboardingTitle,
          help: l10n.onboardingBody,
          actionLabel: l10n.signOut,
          onAction: () => ref.read(sessionControllerProvider.notifier).signOut(),
        ),
      ),
      bottomNavigationBar: SafeArea(child: CpSosBar(onPressed: () => context.push(Routes.sos))),
    );
  }
}
