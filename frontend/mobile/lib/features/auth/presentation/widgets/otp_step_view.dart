import 'dart:async';

import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:citypulse_mobile/features/auth/presentation/otp_messages.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/otp_code_field.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Body of the OTP screen, shared by sign-up and reset: intro, six boxes,
/// "Code valid for N minutes", the error line, the resend countdown and the
/// local time when a new code may be requested (P7-05 R5).
class OtpStepView extends StatefulWidget {
  const new({required this.state, required this.onCompleted, required this.onResend, this.now = DateTime.now, super.key});

  final OtpFlowState state;
  final ValueChanged<String> onCompleted;
  final VoidCallback onResend;

  /// Local clock used for the "You can resend at" time.
  final DateTime Function() now;

  @override
  State<OtpStepView> createState() => _OtpStepViewState();
}

class _OtpStepViewState extends State<OtpStepView> {
  final _code = OtpCodeController();
  Timer? _timer;
  int _remaining = 0;

  /// When resend is allowed; fixed when the countdown starts.
  DateTime? _resendAt;

  @override
  void initState() {
    super.initState();
    _startCountdown(widget.state.cooldown);
  }

  @override
  void didUpdateWidget(OtpStepView old) {
    super.didUpdateWidget(old);
    if (old.state.cooldownEpoch != widget.state.cooldownEpoch) _startCountdown(widget.state.cooldown);
    if (old.state.clearEpoch != widget.state.clearEpoch) _code.clear();
  }

  void _startCountdown(int seconds) {
    _timer?.cancel();
    _remaining = seconds;
    _resendAt = seconds > 0 ? widget.now().add(Duration(seconds: seconds)) : null;
    if (seconds <= 0) return;
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (!mounted) return t.cancel();
      setState(() => _remaining--);
      if (_remaining <= 0) t.cancel();
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    _code.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final s = widget.state;
    final failure = s.failure;
    final codeError =
        failure != null && const {OtpFailureKind.otpInvalid, OtpFailureKind.otpExpired, OtpFailureKind.tooManyTries}.contains(failure.kind);
    final minutes = ((s.challenge?.expiresIn ?? 300) / 60).ceil();
    return ListView(
      padding: const EdgeInsetsDirectional.all(CpSpace.s4),
      children: [
        Text(l10n.otpSentTo(s.phone?.e164 ?? ''), style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
        const SizedBox(height: CpSpace.s6),
        OtpCodeField(controller: _code, enabled: !s.busy, hasError: codeError, onCompleted: widget.onCompleted),
        const SizedBox(height: CpSpace.s3),
        Row(
          children: [
            Icon(PhosphorIconsRegular.timer, size: CpSize.iconSm, color: c.textMuted),
            const SizedBox(width: CpSpace.s1),
            Text(l10n.otpValidFor(minutes), style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
          ],
        ),
        if (failure != null) ...[
          const SizedBox(height: CpSpace.s4),
          Semantics(
            liveRegion: true,
            child: Text(
              otpFailureMessage(l10n, failure),
              key: const Key('otp.error'),
              style: CpText.of(CpType.body).copyWith(color: c.danger),
            ),
          ),
        ],
        const SizedBox(height: CpSpace.s6),
        CpButton(
          key: const Key('otp.resend'),
          label: _remaining > 0 ? l10n.otpResendIn(_remaining) : l10n.otpResend,
          icon: PhosphorIconsRegular.arrowClockwise,
          variant: CpButtonVariant.secondary,
          loading: s.busy,
          expand: true,
          onPressed: _remaining > 0 ? null : widget.onResend,
        ),
        if (_remaining > 0 && _resendAt != null) ...[
          const SizedBox(height: CpSpace.s2),
          Text(
            l10n.otpResendAt(DateFormat.Hm(Localizations.localeOf(context).toLanguageTag()).format(_resendAt!)),
            key: const Key('otp.resendAt'),
            textAlign: TextAlign.center,
            style: CpText.of(CpType.caption).copyWith(color: c.textMuted),
          ),
        ],
      ],
    );
  }
}
