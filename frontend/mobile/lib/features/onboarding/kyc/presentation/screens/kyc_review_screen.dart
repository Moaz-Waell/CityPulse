import 'dart:async';
import 'dart:typed_data';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_submit_flow.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_capture_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_submit_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_messages.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/widgets/kyc_scaffold.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/onboarding/kyc/review` (P2-05 R1, R4): three thumbnails (tap to
/// retake), then "Upload and submit" with progress.
class KycReviewScreen extends ConsumerWidget {
  const new({super.key});

  Future<void> _submit(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context);
    final outcome = await ref.read(kycSubmitControllerProvider.notifier).submit();
    if (!context.mounted) return;
    switch (outcome) {
      case KycSubmitted() || KycAlreadyInProgress():
        context.go(KycRoutes.status);
      case KycAlreadyVerified():
        context.go(Routes.home);
      case KycSelfieTooOld():
        CpToast.show(context, l10n.kycSelfieTooOld, tone: CpToastTone.warning);
        context.go(KycRoutes.capture(KycDocument.selfie, retake: true));
      case KycSubmitFailed(:final problem):
        CpToast.show(context, problem == null ? l10n.kycUploadFailed : ProblemMapper.message(l10n, problem), tone: CpToastTone.error);
    }
  }

  Future<void> _cancel(BuildContext context, WidgetRef ref) async {
    await ref.read(kycCaptureControllerProvider.notifier).clear();
    if (context.mounted) context.go(Routes.onboarding);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final capture = ref.watch(kycCaptureControllerProvider);
    final submit = ref.watch(kycSubmitControllerProvider);

    final Widget action;
    if (submit.busy) {
      action = Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          LinearProgressIndicator(value: submit.progress, color: c.primary, backgroundColor: c.surfaceSunken),
          const SizedBox(height: CpSpace.s2),
          Text(
            submit.phase == KycSubmitPhase.submitting ? l10n.kycSubmitting : l10n.kycUploadProgress((submit.progress * 100).round()),
            style: CpText.of(CpType.body).copyWith(color: c.textMuted),
          ),
        ],
      );
    } else {
      action = CpButton(
        label: l10n.kycReviewSubmit,
        icon: PhosphorIconsRegular.uploadSimple,
        expand: true,
        onPressed: capture.complete ? () => unawaited(_submit(context, ref)) : null,
      );
    }

    return KycScaffold(
      title: l10n.kycReviewTitle,
      onClose: submit.busy ? null : () => unawaited(_cancel(context, ref)),
      closeLabel: MaterialLocalizations.of(context).closeButtonTooltip,
      body: ListView(
        padding: const EdgeInsetsDirectional.all(CpSpace.s4),
        children: [
          Text(l10n.kycReviewHelp, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
          const SizedBox(height: CpSpace.s4),
          for (final doc in KycDocument.values) ...[
            _Thumbnail(
              title: l10n.kycDocumentTitle(doc),
              retakeLabel: l10n.kycReviewRetakeLabel(l10n.kycDocumentTitle(doc)),
              image: capture.images[doc],
              onRetake: submit.busy ? null : () => context.go(KycRoutes.capture(doc, retake: true)),
            ),
            const SizedBox(height: CpSpace.s3),
          ],
          const SizedBox(height: CpSpace.s3),
          action,
        ],
      ),
    );
  }
}

class _Thumbnail extends StatelessWidget {
  const new({required this.title, required this.retakeLabel, required this.image, required this.onRetake});

  final String title;
  final String retakeLabel;
  final Uint8List? image;
  final VoidCallback? onRetake;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final bytes = image;
    return Material(
      color: c.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(CpRadius.md),
        side: BorderSide(color: c.border),
      ),
      clipBehavior: Clip.antiAlias,
      // One button per photo for screen readers: "Retake Front of your ID".
      child: Semantics(
        button: true,
        enabled: onRetake != null,
        label: retakeLabel,
        excludeSemantics: true,
        child: InkWell(
          onTap: onRetake,
          child: Padding(
            padding: const EdgeInsetsDirectional.all(CpSpace.s2),
            child: Row(
              children: [
                ClipRRect(
                  borderRadius: BorderRadius.circular(CpRadius.sm),
                  child: SizedBox(
                    width: CpSpace.s20 + CpSpace.s10,
                    height: CpSpace.s20,
                    child: bytes == null
                        ? ColoredBox(
                            color: c.surfaceSunken,
                            child: Icon(PhosphorIconsRegular.image, color: c.textMuted),
                          )
                        : Image.memory(bytes, fit: BoxFit.cover, gaplessPlayback: true),
                  ),
                ),
                const SizedBox(width: CpSpace.s3),
                Expanded(
                  child: Text(title, style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
                ),
                Padding(
                  padding: const EdgeInsetsDirectional.all(CpSpace.s3),
                  child: Icon(
                    PhosphorIconsRegular.arrowCounterClockwise,
                    size: CpSize.iconLg,
                    color: onRetake == null ? c.textMuted : c.primary,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
