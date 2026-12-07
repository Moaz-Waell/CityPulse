import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/onboarding/hub/data/onboarding_profile_repository.dart';
import 'package:citypulse_mobile/features/onboarding/hub/domain/onboarding_progress.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/onboarding` (P2-04 R3): the steps a citizen finishes before civic
/// reporting opens. SOS stays one tap away (D6-3).
class OnboardingHubScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final session = ref.watch(sessionControllerProvider);
    final hasAddress = ref.watch(onboardingHasAddressProvider);
    final progress = OnboardingProgress.from(hasAddress: hasAddress.value ?? false, kycStatus: session.kycStatus ?? KycStatus.unverified);

    final (String? actionLabel, String? actionPath) = switch (progress.next) {
      OnboardingStepId.address => (l10n.onboardingAddAddress, Routes.onboardingAddress),
      OnboardingStepId.identity when session.kycStatus == KycStatus.rejected => (l10n.onboardingRetryKyc, Routes.onboardingKyc),
      OnboardingStepId.identity => (l10n.onboardingStartKyc, Routes.onboardingKyc),
      _ => (null, null),
    };

    return Scaffold(
      appBar: AppBar(title: Text(l10n.onboardingHubTitle)),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsetsDirectional.all(CpSpace.s4),
          children: [
            Text(l10n.onboardingHubIntro, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
            const SizedBox(height: CpSpace.s4),
            if (hasAddress.isLoading) const LinearProgressIndicator(),
            if (hasAddress.hasError && !hasAddress.isLoading)
              Padding(
                padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s3),
                child: Row(
                  children: [
                    Icon(PhosphorIconsRegular.warningCircle, size: CpSize.iconMd, color: c.danger),
                    const SizedBox(width: CpSpace.s2),
                    Expanded(
                      child: Text(l10n.onboardingProfileError, style: CpText.of(CpType.body).copyWith(color: c.text)),
                    ),
                    CpButton(
                      key: const Key('hub.retry'),
                      label: l10n.tryAgain,
                      variant: CpButtonVariant.ghost,
                      onPressed: () => ref.invalidate(onboardingHasAddressProvider),
                    ),
                  ],
                ),
              ),
            for (final (i, step) in progress.steps.indexed) _StepTile(index: i + 1, step: step),
            const SizedBox(height: CpSpace.s6),
            if (actionLabel != null && actionPath != null)
              CpButton(
                key: const Key('hub.next'),
                label: actionLabel,
                icon: PhosphorIconsRegular.arrowRight,
                expand: true,
                onPressed: hasAddress.isLoading ? null : () => context.go(actionPath),
              ),
            const SizedBox(height: CpSpace.s2),
            CpButton(
              label: l10n.signOut,
              variant: CpButtonVariant.ghost,
              expand: true,
              onPressed: () => unawaited(ref.read(sessionControllerProvider.notifier).signOut()),
            ),
          ],
        ),
      ),
      bottomNavigationBar: SafeArea(child: CpSosBar(onPressed: () => context.push(Routes.sos))),
    );
  }
}

class _StepTile extends StatelessWidget {
  const new({required this.index, required this.step});

  final int index;
  final OnboardingStep step;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final (String title, String help) = switch (step.id) {
      OnboardingStepId.account => (l10n.onboardingStepAccount, l10n.onboardingStepAccountHelp),
      OnboardingStepId.address => (l10n.onboardingStepAddress, l10n.onboardingStepAddressHelp),
      OnboardingStepId.identity => (l10n.onboardingStepKyc, l10n.onboardingStepKycHelp),
      OnboardingStepId.review => (
        l10n.onboardingStepReview,
        switch (step.state) {
          OnboardingStepState.waiting => l10n.onboardingStepReviewPending,
          OnboardingStepState.rejected => l10n.onboardingStepReviewRejected,
          _ => l10n.onboardingStepReviewHelp,
        },
      ),
    };
    final Widget leading = switch (step.state) {
      OnboardingStepState.done => Icon(PhosphorIconsFill.checkCircle, color: c.success, size: CpSize.iconLg),
      OnboardingStepState.waiting => Icon(PhosphorIconsRegular.hourglassMedium, color: c.warning, size: CpSize.iconLg),
      OnboardingStepState.rejected => Icon(PhosphorIconsRegular.xCircle, color: c.danger, size: CpSize.iconLg),
      OnboardingStepState.current || OnboardingStepState.upcoming => CircleAvatar(
        radius: CpSize.iconLg / 2,
        backgroundColor: step.state == OnboardingStepState.current ? c.primary : c.surfaceSunken,
        child: Text(
          '$index',
          style: CpText.of(CpType.label).copyWith(color: step.state == OnboardingStepState.current ? c.onPrimary : c.textMuted),
        ),
      ),
    };
    return Semantics(
      key: Key('hub.step.${step.id.name}.${step.state.name}'),
      container: true,
      child: ListTile(
        contentPadding: EdgeInsetsDirectional.zero,
        leading: leading,
        title: Text(
          title,
          style: CpText.of(CpType.bodyLg)
              .copyWith(color: c.text, fontWeight: step.state == OnboardingStepState.current ? CpText.weight(CpType.h3.weight) : null),
        ),
        subtitle: Text(help, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
      ),
    );
  }
}
