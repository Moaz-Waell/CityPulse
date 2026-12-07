import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/presentation/controllers/reset_flow_controller.dart';
import 'package:citypulse_mobile/features/auth/presentation/otp_messages.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/otp_flow_navigation.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/otp_step_view.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/password_field.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/phone_step_view.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

const _paths = OtpFlowPaths(phone: Routes.resetPhone, otp: Routes.resetOtp, details: Routes.resetPassword);

/// `/reset` (P2-04 R2): the registered phone number.
class ResetPhoneScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final state = ref.watch(resetFlowControllerProvider);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.resetTitle)),
      body: SafeArea(
        child: PhoneStepView(
          intro: l10n.resetPhoneIntro,
          busy: state.busy,
          failure: state.failure,
          onSubmit: (phone) async {
            final step = await ref.read(resetFlowControllerProvider.notifier).requestCode(phone);
            if (context.mounted) _paths.go(context, step);
          },
          // The flow replaces the stack, so system back cannot reach /login.
          footer: [
            const SizedBox(height: CpSpace.s2),
            CpButton(
              key: const Key('reset.backToSignIn'),
              label: l10n.resetBackToSignIn,
              variant: CpButtonVariant.ghost,
              expand: true,
              onPressed: () => context.go(Routes.login),
            ),
          ],
        ),
      ),
    );
  }
}

/// `/reset/otp`: the six-digit code.
class ResetOtpScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final state = ref.watch(resetFlowControllerProvider);
    returnToPhoneIfNoChallenge(context, state, Routes.resetPhone);
    final flow = ref.read(resetFlowControllerProvider.notifier);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.otpTitle)),
      body: SafeArea(
        child: OtpStepView(
          state: state,
          onCompleted: (code) => _paths.go(context, flow.codeEntered(code)),
          onResend: () => unawaited(flow.resend()),
        ),
      ),
    );
  }
}

/// `/reset/password`: the new password → 204 → `/login` with a toast.
class ResetPasswordScreen extends ConsumerStatefulWidget {
  const new({super.key});

  @override
  ConsumerState<ResetPasswordScreen> createState() => _ResetPasswordScreenState();
}

class _ResetPasswordScreenState extends ConsumerState<ResetPasswordScreen> {
  late final _password = TextEditingController(text: ref.read(resetFlowControllerProvider).password);

  @override
  void dispose() {
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    final l10n = AppLocalizations.of(context);
    final step = await ref.read(resetFlowControllerProvider.notifier).submitNewPassword(_password.text);
    if (!mounted) return;
    if (step == OtpFlowStep.done) {
      CpToast.show(context, l10n.resetDone, tone: CpToastTone.success);
      context.go(Routes.login);
      return;
    }
    _paths.go(context, step);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final state = ref.watch(resetFlowControllerProvider);
    returnToPhoneIfNoChallenge(context, state, Routes.resetPhone);
    final f = state.failure;
    final weak = f?.kind == OtpFailureKind.weakPassword;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.resetNewPasswordTitle)),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsetsDirectional.all(CpSpace.s4),
          children: [
            PasswordField(
              controller: _password,
              label: l10n.resetNewPasswordLabel,
              errorText: weak ? l10n.signupPasswordWeak : null,
              onSubmitted: (_) => unawaited(_submit()),
            ),
            if (f != null && !weak) ...[
              const SizedBox(height: CpSpace.s3),
              Text(
                otpFailureMessage(l10n, f),
                key: const Key('flow.error'),
                style: CpText.of(CpType.body).copyWith(color: c.danger),
              ),
            ],
            const SizedBox(height: CpSpace.s6),
            CpButton(
              key: const Key('reset.submit'),
              label: l10n.resetSubmit,
              icon: PhosphorIconsRegular.check,
              loading: state.busy,
              expand: true,
              onPressed: () => unawaited(_submit()),
            ),
          ],
        ),
      ),
    );
  }
}
