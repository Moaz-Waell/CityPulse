import 'package:citypulse_mobile/features/auth/domain/digits.dart';
import 'package:flutter/services.dart';

/// Converts Arabic-Indic / Persian digits to ASCII while typing or pasting
/// ([toAsciiDigits]), then keeps only the allowed characters and at most
/// [maxLength] of them. Put it first in `inputFormatters`.
class AsciiDigitsFormatter extends TextInputFormatter {
  new({this._allowed, this.maxLength});

  /// Digits only (OTP boxes).
  new digitsOnly({int? maxLength}) : this(allowed: RegExp('[0-9]'), maxLength: maxLength);

  /// What a phone field accepts after conversion: digits, `+`, spaces, `-().`.
  new phone() : this(allowed: RegExp(r'[0-9+\s\-().]'));

  final RegExp? _allowed;
  final int? maxLength;

  /// Applies the same conversion and filter to a whole string (e.g. a paste).
  String apply(String input) {
    final ascii = toAsciiDigits(input);
    final allowed = _allowed;
    var out = allowed == null ? ascii : ascii.split('').where(allowed.hasMatch).join();
    final max = maxLength;
    if (max != null && out.length > max) out = out.substring(0, max);
    return out;
  }

  @override
  TextEditingValue formatEditUpdate(TextEditingValue oldValue, TextEditingValue newValue) {
    final text = apply(newValue.text);
    if (text == newValue.text) return newValue;
    return TextEditingValue(
      text: text,
      selection: TextSelection.collapsed(offset: text.length),
    );
  }
}
