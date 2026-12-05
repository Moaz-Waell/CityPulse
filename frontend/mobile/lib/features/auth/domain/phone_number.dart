import 'package:meta/meta.dart';

/// An Egyptian mobile number in E.164 (`+201xxxxxxxxx`).
///
/// [tryParse] mirrors the identity service's `normalize_phone`
/// (`identity/domain/users.py`) so the app accepts exactly what the server
/// accepts: `01xxxxxxxxx`, `+201xxxxxxxxx` (and the server's other spellings
/// `00201…`, `201…`, `1…`), with spaces, dashes, dots and brackets ignored.
/// National part: `1` + operator digit `0|1|2|5` + 8 digits.
@immutable
final class PhoneNumber {
  const new _(this.e164);

  static final _separators = RegExp(r'[\s\-().]');
  static final _national = RegExp(r'^1[0125]\d{8}$');

  /// `null` when [input] is not an Egyptian mobile number.
  static PhoneNumber? tryParse(String input) {
    final digits = input.trim().replaceAll(_separators, '');
    final String national;
    if (digits.startsWith('+20')) {
      national = digits.substring(3);
    } else if (digits.startsWith('0020')) {
      national = digits.substring(4);
    } else if (digits.startsWith('20') && digits.length == 12) {
      national = digits.substring(2);
    } else if (digits.startsWith('0')) {
      national = digits.substring(1);
    } else {
      national = digits;
    }
    if (!_national.hasMatch(national)) return null;
    return PhoneNumber._('+20$national');
  }

  /// `+201xxxxxxxxx`: what the app sends.
  final String e164;

  @override
  bool operator ==(Object other) => other is PhoneNumber && other.e164 == e164;

  @override
  int get hashCode => e164.hashCode;

  /// Masked like the server's audit log (`+20********01`): never the full number.
  @override
  String toString() => 'PhoneNumber(${e164.substring(0, 3)}********${e164.substring(e164.length - 2)})';
}
