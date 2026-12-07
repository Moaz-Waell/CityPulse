import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/presentation/otp_messages.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/otp_flow_navigation.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/otp_step_view.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/password_field.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/phone_step_view.dart';
import 'package:citypulse_mobile/features/onboarding/account/presentation/controllers/signup_flow_controller.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

const _paths = OtpFlowPaths(phone: Routes.signup, otp: Routes.signupOtp, details: Routes.signupDetails);

/// "Sign in instead" link shown with `PHONE_ALREADY_REGISTERED`.
class _SignInInstead extends StatelessWidget {
  const new();

  @override
  Widget build(BuildContext context) => CpButton(
    key: const Key('signup.signIn'),
    label: AppLocalizations.of(context).signupSignInInstead,
    variant: CpButtonVariant.ghost,
    expand: true,
    onPressed: () => context.go(Routes.login),
  );
}

/// `/signup` (P2-04 R1): the phone number.
class SignupPhoneScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final state = ref.watch(signupFlowControllerProvider);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.signupTitle)),
      body: SafeArea(
        child: PhoneStepView(
          intro: l10n.signupPhoneIntro,
          busy: state.busy,
          failure: state.failure,
          onSubmit: (phone) async {
            final step = await ref.read(signupFlowControllerProvider.notifier).requestCode(phone);
            if (context.mounted) _paths.go(context, step);
          },
          footer: const [
            SizedBox(height: CpSpace.s2),
            _SignInInstead(),
          ],
        ),
      ),
    );
  }
}

/// `/signup/otp`: the six-digit code (auto-advances on the sixth digit).
class SignupOtpScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final state = ref.watch(signupFlowControllerProvider);
    returnToPhoneIfNoChallenge(context, state, Routes.signup);
    final flow = ref.read(signupFlowControllerProvider.notifier);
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

/// `/signup/details`: full name + password → `POST /signup`.
class SignupDetailsScreen extends ConsumerStatefulWidget {
  const new({super.key});

  @override
  ConsumerState<SignupDetailsScreen> createState() => _SignupDetailsScreenState();
}

class _SignupDetailsScreenState extends ConsumerState<SignupDetailsScreen> {
  late final _name = TextEditingController(text: ref.read(signupFlowControllerProvider).fullName);
  late final _password = TextEditingController(text: ref.read(signupFlowControllerProvider).password);

  @override
  void dispose() {
    _name.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    final step = await ref.read(signupFlowControllerProvider.notifier).submitDetails(fullName: _name.text, password: _password.text);
    // done: the session changed and the router redirects to /onboarding.
    if (mounted) _paths.go(context, step);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final state = ref.watch(signupFlowControllerProvider);
    returnToPhoneIfNoChallenge(context, state, Routes.signup);
    final f = state.failure;
    final fieldError = f != null && (f.kind == OtpFailureKind.invalidName || f.kind == OtpFailureKind.weakPassword);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.signupDetailsTitle)),
      body: SafeArea(
        child: AutofillGroup(
          child: ListView(
            padding: const EdgeInsetsDirectional.all(CpSpace.s4),
            children: [
              Text(l10n.signupDetailsIntro, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
              const SizedBox(height: CpSpace.s6),
              TextField(
                key: const Key('signup.name'),
                controller: _name,
                textInputAction: TextInputAction.next,
                textCapitalization: TextCapitalization.words,
                autofillHints: const [AutofillHints.name],
                decoration: InputDecoration(
                  labelText: l10n.signupNameLabel,
                  prefixIcon: const Icon(PhosphorIconsRegular.user),
                  errorText: f?.kind == OtpFailureKind.invalidName ? l10n.signupNameInvalid : null,
                ),
              ),
              const SizedBox(height: CpSpace.s4),
              PasswordField(
                controller: _password,
                label: l10n.signupPasswordLabel,
                errorText: f?.kind == OtpFailureKind.weakPassword ? l10n.signupPasswordWeak : null,
                onSubmitted: (_) => unawaited(_submit()),
              ),
              if (f != null && !fieldError) ...[
                const SizedBox(height: CpSpace.s3),
                Text(
                  otpFailureMessage(l10n, f),
                  key: const Key('flow.error'),
                  style: CpText.of(CpType.body).copyWith(color: c.danger),
                ),
              ],
              const SizedBox(height: CpSpace.s6),
              CpButton(
                key: const Key('signup.submit'),
                label: l10n.signupSubmit,
                icon: PhosphorIconsRegular.userPlus,
                loading: state.busy,
                expand: true,
                onPressed: () => unawaited(_submit()),
              ),
              if (f?.kind == OtpFailureKind.phoneTaken) ...[const SizedBox(height: CpSpace.s2), const _SignInInstead()],
            ],
          ),
        ),
      ),
    );
  }
}
