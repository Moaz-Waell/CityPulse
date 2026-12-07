import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/presentation/otp_messages.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/ascii_digits_formatter.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Phone-number step shared by sign-up and reset: one field (Egyptian
/// format hint, Arabic-Indic digits converted) and a "Send code" button.
class PhoneStepView extends StatefulWidget {
  const new({required this.intro, required this.busy, required this.onSubmit, super.key, this.failure, this.footer = const []});

  final String intro;
  final bool busy;
  final OtpFailure? failure;
  final ValueChanged<String> onSubmit;

  /// Extra widgets under the button (e.g. "Sign in instead").
  final List<Widget> footer;

  @override
  State<PhoneStepView> createState() => _PhoneStepViewState();
}

class _PhoneStepViewState extends State<PhoneStepView> {
  final _phone = TextEditingController();

  @override
  void dispose() {
    _phone.dispose();
    super.dispose();
  }

  void _submit() {
    FocusScope.of(context).unfocus();
    widget.onSubmit(_phone.text);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final f = widget.failure;
    final fieldError = f?.kind == OtpFailureKind.invalidPhone ? l10n.loginPhoneInvalid : null;
    return ListView(
      padding: const EdgeInsetsDirectional.all(CpSpace.s4),
      children: [
        Text(widget.intro, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
        const SizedBox(height: CpSpace.s6),
        TextField(
          key: const Key('flow.phone'),
          controller: _phone,
          keyboardType: TextInputType.phone,
          textInputAction: TextInputAction.done,
          autofillHints: const [AutofillHints.telephoneNumber],
          textDirection: TextDirection.ltr,
          inputFormatters: [AsciiDigitsFormatter.phone()],
          onSubmitted: (_) => _submit(),
          decoration: InputDecoration(
            labelText: l10n.loginPhoneLabel,
            hintText: l10n.loginPhoneHint,
            prefixIcon: const Icon(PhosphorIconsRegular.phone),
            errorText: fieldError,
          ),
        ),
        if (f != null && fieldError == null) ...[
          const SizedBox(height: CpSpace.s3),
          Semantics(
            liveRegion: true,
            child: Text(
              otpFailureMessage(l10n, f),
              key: const Key('flow.error'),
              style: CpText.of(CpType.body).copyWith(color: c.danger),
            ),
          ),
        ],
        const SizedBox(height: CpSpace.s6),
        CpButton(
          key: const Key('flow.sendCode'),
          label: l10n.signupPhoneSubmit,
          icon: PhosphorIconsRegular.paperPlaneTilt,
          loading: widget.busy,
          expand: true,
          onPressed: _submit,
        ),
        ...widget.footer,
      ],
    );
  }
}
