import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/kyc_api_repository.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_capture_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/widgets/kyc_scaffold.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/onboarding/kyc` (P2-05 R1): what you need, privacy line, Start.
/// Start first asks `GET /kyc/status`: PENDING → status screen, VERIFIED →
/// refresh + home, otherwise → ID front.
class KycIntroScreen extends ConsumerStatefulWidget {
  const new({super.key});

  @override
  ConsumerState<KycIntroScreen> createState() => _KycIntroScreenState();
}

class _KycIntroScreenState extends ConsumerState<KycIntroScreen> {
  bool _checking = false;

  @override
  void initState() {
    super.initState();
    // A previous run may have been cut off: drop its photos.
    unawaited(Future.microtask(() => ref.read(kycCaptureControllerProvider.notifier).clear()));
  }

  Future<void> _start() async {
    setState(() => _checking = true);
    try {
      final status = await ref.read(kycRepositoryProvider).status();
      if (!mounted) return;
      switch (status.status) {
        case KycStatus.pending:
          context.go(KycRoutes.status);
        case KycStatus.verified:
          await ref.read(sessionControllerProvider.notifier).refresh();
          if (mounted) context.go(Routes.home);
        case KycStatus.unverified || KycStatus.rejected:
          context.go(KycRoutes.idFront);
      }
    } on Problem catch (p) {
      if (mounted) CpToast.show(context, ProblemMapper.message(AppLocalizations.of(context), p), tone: CpToastTone.error);
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    Widget need(IconData icon, String text) => Padding(
      padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s3),
      child: Row(
        children: [
          Icon(icon, size: CpSize.iconLg, color: c.primary),
          const SizedBox(width: CpSpace.s3),
          Expanded(
            child: Text(text, style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
          ),
        ],
      ),
    );

    return KycScaffold(
      title: l10n.kycIntroTitle,
      body: ListView(
        padding: const EdgeInsetsDirectional.all(CpSpace.s4),
        children: [
          Text(l10n.kycIntroBody, style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
          const SizedBox(height: CpSpace.s4),
          need(PhosphorIconsRegular.identificationCard, l10n.kycIntroNeedId),
          need(PhosphorIconsRegular.sun, l10n.kycIntroNeedLight),
          need(PhosphorIconsRegular.smiley, l10n.kycIntroNeedSelfie),
          const SizedBox(height: CpSpace.s2),
          DecoratedBox(
            decoration: BoxDecoration(color: c.primarySubtle, borderRadius: BorderRadius.circular(CpRadius.md)),
            child: Padding(
              padding: const EdgeInsetsDirectional.all(CpSpace.s3),
              child: Row(
                children: [
                  Icon(PhosphorIconsRegular.lockSimple, size: CpSize.iconMd, color: c.primary),
                  const SizedBox(width: CpSpace.s2),
                  Expanded(
                    child: Text(l10n.kycIntroPrivacy, style: CpText.of(CpType.body).copyWith(color: c.text)),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: CpSpace.s6),
          CpButton(
            label: l10n.kycIntroStart,
            icon: PhosphorIconsRegular.camera,
            loading: _checking,
            expand: true,
            onPressed: _checking ? null : _start,
          ),
        ],
      ),
    );
  }
}
