import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Password input with show / hide and the P1-03 policy as helper text.
class PasswordField extends StatefulWidget {
  const new({
    required this.controller,
    required this.label,
    super.key,
    this.errorText,
    this.onSubmitted,
    this.newPassword = true,
    this.fieldKey = const Key('flow.password'),
  });

  /// Key of the inner [TextField] (tests).
  final Key fieldKey;

  final TextEditingController controller;
  final String label;
  final String? errorText;
  final ValueChanged<String>? onSubmitted;

  /// Autofill as a new password.
  final bool newPassword;

  @override
  State<PasswordField> createState() => _PasswordFieldState();
}

class _PasswordFieldState extends State<PasswordField> {
  bool _obscure = true;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return TextField(
      key: widget.fieldKey,
      controller: widget.controller,
      obscureText: _obscure,
      enableSuggestions: false,
      autocorrect: false,
      textInputAction: TextInputAction.done,
      autofillHints: [if (widget.newPassword) AutofillHints.newPassword else AutofillHints.password],
      onSubmitted: widget.onSubmitted,
      decoration: InputDecoration(
        labelText: widget.label,
        helperText: l10n.signupPasswordHint,
        helperMaxLines: 2,
        errorText: widget.errorText,
        errorMaxLines: 2,
        prefixIcon: const Icon(PhosphorIconsRegular.lockSimple),
        suffixIcon: IconButton(
          tooltip: _obscure ? l10n.loginPasswordShow : l10n.loginPasswordHide,
          icon: Icon(_obscure ? PhosphorIconsRegular.eye : PhosphorIconsRegular.eyeSlash),
          onPressed: () => setState(() => _obscure = !_obscure),
        ),
      ),
    );
  }
}
