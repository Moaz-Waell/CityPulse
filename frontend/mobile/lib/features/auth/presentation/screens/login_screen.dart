import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// Placeholder sign-in (real flow: P1-05). Offers stub sessions so the
/// routing guard can be exercised on a device.
class LoginScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final session = ref.read(sessionControllerProvider.notifier);

    Widget stub(String label, SessionState s) => Padding(
      padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s3),
      child: CpButton(label: label, variant: CpButtonVariant.secondary, expand: true, onPressed: () => session.setStub(s)),
    );

    return Scaffold(
      appBar: AppBar(title: Text(l10n.loginTitle)),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsetsDirectional.all(CpSpace.s4),
          children: [
            Text(l10n.loginStubNote, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
            const SizedBox(height: CpSpace.s6),
            stub(l10n.loginAsCitizenUnverified, const SessionState.signedIn(role: UserRole.citizen)),
            stub(l10n.loginAsCitizenVerified, const SessionState.signedIn(role: UserRole.citizen, kycStatus: KycStatus.verified)),
            stub(l10n.loginAsWorker, const SessionState.signedIn(role: UserRole.worker, kycStatus: KycStatus.verified)),
            stub(l10n.loginAsDispatcher, const SessionState.signedIn(role: UserRole.dispatcher, kycStatus: KycStatus.verified)),
            if (kDebugMode)
              CpButton(label: l10n.devKitTitle, variant: CpButtonVariant.ghost, expand: true, onPressed: () => context.push(Routes.devKit)),
          ],
        ),
      ),
    );
  }
}
