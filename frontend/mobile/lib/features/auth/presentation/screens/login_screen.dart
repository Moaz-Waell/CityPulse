import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/features/auth/domain/login_failure.dart';
import 'package:citypulse_mobile/features/auth/presentation/controllers/login_controller.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Sign-up arrives in P2-04; the row stays hidden until then.
const kSignUpEnabled = false;

/// `/login` (P1-05 R4): phone + password → `POST /api/identity/auth/login`.
/// On success the session changes and the router redirects by role.
class LoginScreen extends ConsumerStatefulWidget {
  const new({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _phone = TextEditingController();
  final _password = TextEditingController();
  bool _obscure = true;

  @override
  void dispose() {
    _phone.dispose();
    _password.dispose();
    super.dispose();
  }

  void _submit() {
    FocusScope.of(context).unfocus();
    unawaited(ref.read(loginControllerProvider.notifier).submit(phone: _phone.text, password: _password.text));
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final state = ref.watch(loginControllerProvider);
    final failure = state.error is LoginFailure ? state.error! as LoginFailure : null;

    ref.listen(loginControllerProvider, (_, next) {
      final f = next.error;
      if (f is! LoginFailure) return;
      final message = loginFailureMessage(l10n, f);
      if (message != null) CpToast.show(context, message, tone: CpToastTone.error);
    });

    return Scaffold(
      appBar: AppBar(title: Text(l10n.loginTitle)),
      body: SafeArea(
        child: AutofillGroup(
          child: ListView(
            padding: const EdgeInsetsDirectional.all(CpSpace.s4),
            children: [
              Text(l10n.loginIntro, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
              const SizedBox(height: CpSpace.s6),
              TextField(
                key: const Key('login.phone'),
                controller: _phone,
                keyboardType: TextInputType.phone,
                textInputAction: TextInputAction.next,
                autofillHints: const [AutofillHints.telephoneNumber],
                // Digits read left-to-right in Arabic too.
                textDirection: TextDirection.ltr,
                inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9+\s\-().]'))],
                decoration: InputDecoration(
                  labelText: l10n.loginPhoneLabel,
                  hintText: l10n.loginPhoneHint,
                  prefixIcon: const Icon(PhosphorIconsRegular.phone),
                  errorText: failure?.kind == LoginFailureKind.invalidPhone ? l10n.loginPhoneInvalid : null,
                ),
              ),
              const SizedBox(height: CpSpace.s4),
              TextField(
                key: const Key('login.password'),
                controller: _password,
                obscureText: _obscure,
                enableSuggestions: false,
                autocorrect: false,
                textInputAction: TextInputAction.done,
                autofillHints: const [AutofillHints.password],
                onSubmitted: (_) => _submit(),
                decoration: InputDecoration(
                  labelText: l10n.loginPasswordLabel,
                  prefixIcon: const Icon(PhosphorIconsRegular.lockSimple),
                  errorText: failure?.kind == LoginFailureKind.missingPassword ? l10n.loginPasswordRequired : null,
                  suffixIcon: IconButton(
                    tooltip: _obscure ? l10n.loginPasswordShow : l10n.loginPasswordHide,
                    icon: Icon(_obscure ? PhosphorIconsRegular.eye : PhosphorIconsRegular.eyeSlash),
                    onPressed: () => setState(() => _obscure = !_obscure),
                  ),
                ),
              ),
              const SizedBox(height: CpSpace.s6),
              CpButton(
                key: const Key('login.submit'),
                label: l10n.loginSubmit,
                icon: PhosphorIconsRegular.signIn,
                loading: state.isLoading,
                expand: true,
                onPressed: _submit,
              ),
              if (kSignUpEnabled) ...[
                const SizedBox(height: CpSpace.s4),
                CpButton(label: l10n.loginSignUpPrompt, variant: CpButtonVariant.ghost, expand: true, onPressed: null),
              ],
              if (kDebugMode) ...[
                const SizedBox(height: CpSpace.s8),
                CpButton(
                  label: l10n.devKitTitle,
                  variant: CpButtonVariant.ghost,
                  expand: true,
                  onPressed: () => context.push(Routes.devKit),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// Toast text for a sign-in failure; `null` for field errors shown inline.
String? loginFailureMessage(AppLocalizations l10n, LoginFailure f) => switch (f.kind) {
  LoginFailureKind.invalidPhone || LoginFailureKind.missingPassword => null,
  LoginFailureKind.invalidCredentials => l10n.errorInvalidCredentials,
  LoginFailureKind.accountDisabled => l10n.errorAccountDisabled,
  LoginFailureKind.offline => l10n.errorOffline,
  LoginFailureKind.unexpected => f.cause is Problem ? ProblemMapper.message(l10n, f.cause! as Problem) : l10n.errorUnexpected,
};
