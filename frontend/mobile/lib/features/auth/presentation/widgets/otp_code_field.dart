import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/auth/domain/account_rules.dart';
import 'package:citypulse_mobile/features/auth/presentation/widgets/ascii_digits_formatter.dart';
import 'package:material_ui/material_ui.dart';

/// Lets a screen clear the [OtpCodeField] (e.g. after `OTP_INVALID`).
class OtpCodeController extends ChangeNotifier {
  final TextEditingController _text = TextEditingController();

  /// The ASCII digits typed so far (0–6).
  String get value => _text.text;

  void clear() {
    _text.clear();
    notifyListeners();
  }

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }
}

/// Six single-digit boxes for an SMS code (P2-04 R1).
///
/// - One hidden text input drives the boxes, so a paste (or the SMS
///   autofill suggestion) fills all six at once.
/// - Numeric keyboard; Arabic-Indic / Persian digits become ASCII.
/// - [onCompleted] fires once when the sixth digit is entered.
/// - Always laid out left-to-right (digits), also in Arabic.
class OtpCodeField extends StatefulWidget {
  const new({required this.onCompleted, super.key, this.controller, this.enabled = true, this.hasError = false, this.autofocus = true});

  final ValueChanged<String> onCompleted;
  final OtpCodeController? controller;
  final bool enabled;

  /// Draws the boxes in the danger colour.
  final bool hasError;
  final bool autofocus;

  static const int length = AccountRules.otpLength;

  @override
  State<OtpCodeField> createState() => _OtpCodeFieldState();
}

class _OtpCodeFieldState extends State<OtpCodeField> {
  OtpCodeController? _own;
  final _focus = FocusNode();
  String _lastCompleted = '';

  OtpCodeController get _controller => widget.controller ?? (_own ??= OtpCodeController());

  @override
  void initState() {
    super.initState();
    _controller._text.addListener(_changed);
  }

  @override
  void didUpdateWidget(OtpCodeField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.controller != widget.controller) {
      (oldWidget.controller ?? _own)?._text.removeListener(_changed);
      _controller._text.addListener(_changed);
    }
  }

  @override
  void dispose() {
    _controller._text.removeListener(_changed);
    _own?.dispose();
    _focus.dispose();
    super.dispose();
  }

  void _changed() {
    final code = _controller.value;
    if (code.length < OtpCodeField.length) _lastCompleted = '';
    setState(() {});
    if (code.length == OtpCodeField.length && code != _lastCompleted) {
      _lastCompleted = code;
      widget.onCompleted(code);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final code = _controller.value;
    final transparent = c.bg.withValues(alpha: 0);
    return Semantics(
      label: AppLocalizations.of(context).otpBoxesLabel,
      textField: true,
      child: Directionality(
        textDirection: TextDirection.ltr,
        child: Stack(
          children: [
            Row(
              children: [
                for (var i = 0; i < OtpCodeField.length; i++) ...[
                  if (i > 0) const SizedBox(width: CpSpace.s2),
                  Expanded(
                    child: _Box(
                      key: Key('otp.box.$i'),
                      digit: i < code.length ? code[i] : '',
                      active: _focus.hasFocus && i == code.length.clamp(0, OtpCodeField.length - 1),
                      hasError: widget.hasError,
                    ),
                  ),
                ],
              ],
            ),
            Positioned.fill(
              child: TextField(
                key: const Key('otp.input'),
                controller: _controller._text,
                focusNode: _focus,
                enabled: widget.enabled,
                autofocus: widget.autofocus,
                keyboardType: TextInputType.number,
                autofillHints: const [AutofillHints.oneTimeCode],
                showCursor: false,
                enableSuggestions: false,
                autocorrect: false,
                inputFormatters: [AsciiDigitsFormatter.digitsOnly(maxLength: OtpCodeField.length)],
                style: TextStyle(color: transparent),
                decoration: const InputDecoration(
                  border: InputBorder.none,
                  enabledBorder: InputBorder.none,
                  focusedBorder: InputBorder.none,
                  disabledBorder: InputBorder.none,
                  filled: false,
                  counterText: '',
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Box extends StatelessWidget {
  const new({required this.digit, required this.active, required this.hasError, super.key});

  final String digit;
  final bool active;
  final bool hasError;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final border = hasError
        ? c.danger
        : active
        ? c.primary
        : c.borderStrong;
    return AspectRatio(
      aspectRatio: 0.85,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: c.surface,
          borderRadius: BorderRadius.circular(CpRadius.md),
          border: Border.all(color: border, width: active || hasError ? 2 : 1),
        ),
        child: Center(
          child: Text(
            digit,
            style: CpText.of(CpType.h1, family: CpFont.mono).copyWith(color: c.text),
          ),
        ),
      ),
    );
  }
}
