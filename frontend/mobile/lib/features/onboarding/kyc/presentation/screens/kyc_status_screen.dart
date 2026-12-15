import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_status_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_messages.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/widgets/kyc_scaffold.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/onboarding/kyc/status` (P2-05 R6). Also asks once for the Android 13+
/// notification permission, so the verdict can arrive as a push (R7).
class KycStatusScreen extends ConsumerStatefulWidget {
  const new({super.key});

  @override
  ConsumerState<KycStatusScreen> createState() => _KycStatusScreenState();
}

/// Asked at most once per app run, and only from this screen.
bool _notificationPermissionAsked = false;

class _KycStatusScreenState extends ConsumerState<KycStatusScreen> {
  @override
  void initState() {
    super.initState();
    final gateway = ref.read(pushGatewayProvider);
    if (gateway != null && !_notificationPermissionAsked) {
      _notificationPermissionAsked = true;
      unawaited(gateway.requestPermission().catchError((Object _) {}));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final view = ref.watch(kycStatusControllerProvider);

    ref
      ..listen(kycStatusControllerProvider.select((s) => s.done), (_, done) {
        if (done) context.go(Routes.home);
      })
      ..listen(pushEventsProvider, (_, next) {
        final event = next.value;
        // Only KYC pushes reach this toast; every other template (civic,
        // crew, or one added later) belongs to its own screens.
        if (event == null || event.opened || !event.isKyc) return;
        CpToast.show(
          context,
          event.template == PushTemplate.kycVerified ? l10n.pushKycVerified : l10n.pushKycRejected,
          tone: event.template == PushTemplate.kycVerified ? CpToastTone.success : CpToastTone.warning,
        );
      });

    final result = view.result;
    final List<Widget> content;
    if (result == null) {
      content = [
        if (view.error == null)
          const Center(child: CircularProgressIndicator())
        else
          Text(ProblemMapper.message(l10n, view.error!), style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
      ];
    } else {
      switch (result.status) {
        case KycStatus.pending || KycStatus.unverified:
          content = [
            _Badge(status: CpStatus.queued, label: l10n.kycBadgePending),
            const SizedBox(height: CpSpace.s4),
            Text(l10n.kycStatusPending, style: CpText.of(CpType.h3).copyWith(color: c.text)),
            const SizedBox(height: CpSpace.s2),
            Text(l10n.kycStatusPendingHelp, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
            const SizedBox(height: CpSpace.s6),
            const LinearProgressIndicator(),
          ];
        case KycStatus.verified:
          content = [
            _Badge(status: CpStatus.accepted, label: l10n.kycBadgeVerified),
            const SizedBox(height: CpSpace.s4),
            Text(
              view.refreshFailed ? l10n.kycStatusRefreshFailed : l10n.kycStatusVerified,
              style: CpText.of(CpType.h3).copyWith(color: c.text),
            ),
            const SizedBox(height: CpSpace.s6),
            if (view.refreshFailed)
              CpButton(
                label: l10n.kycTryAgain,
                expand: true,
                onPressed: () => unawaited(ref.read(kycStatusControllerProvider.notifier).retryRefresh()),
              )
            else
              const LinearProgressIndicator(),
          ];
        case KycStatus.rejected:
          final code = result.rejectionCode;
          content = [
            _Badge(status: CpStatus.failed, label: l10n.kycBadgeRejected),
            const SizedBox(height: CpSpace.s4),
            Text(l10n.kycStatusRejectedTitle, style: CpText.of(CpType.h2).copyWith(color: c.text)),
            const SizedBox(height: CpSpace.s2),
            Text(l10n.kycRejection(code), style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
            const SizedBox(height: CpSpace.s6),
            if (code?.canRetry ?? true)
              CpButton(
                label: l10n.kycTryAgain,
                icon: PhosphorIconsRegular.arrowCounterClockwise,
                expand: true,
                onPressed: () => context.go(KycRoutes.intro),
              ),
          ];
      }
    }

    return KycScaffold(
      title: l10n.kycStatusTitle,
      body: ListView(padding: const EdgeInsetsDirectional.all(CpSpace.s4), children: content),
    );
  }
}

/// Status pill in the shared badge style (DESIGN_SYSTEM §3).
class _Badge extends StatelessWidget {
  const new({required this.status, required this.label});

  final CpStatus status;
  final String label;

  @override
  Widget build(BuildContext context) {
    final pair = CpStatusColors.of(context).status(status);
    return Align(
      alignment: AlignmentDirectional.centerStart,
      child: CpPill(foreground: pair.fg, background: pair.bg, label: label, icon: status.icon),
    );
  }
}
