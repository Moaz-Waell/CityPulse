/// Client-side mirrors of the identity service rules (P1-03 password policy,
/// P2-01 R2 name length). The server checks again; these only spare a round
/// trip and give a field error early.
abstract final class AccountRules {
  static const passwordMin = 8;
  static const passwordMax = 128;
  static const nameMin = 2;
  static const nameMax = 100;
  static const otpLength = 6;

  static final _letter = RegExp(r'\p{L}', unicode: true);
  static final _digit = RegExp(r'\d');

  /// 8–128 characters, at least one letter and one digit, not only whitespace
  /// (`identity/domain/passwords.py`).
  static bool isValidPassword(String password) =>
      password.length >= passwordMin &&
      password.length <= passwordMax &&
      password.trim().isNotEmpty &&
      _letter.hasMatch(password) &&
      _digit.hasMatch(password);

  /// 2–100 characters after trimming.
  static bool isValidFullName(String name) {
    final n = name.trim().length;
    return n >= nameMin && n <= nameMax;
  }

  /// Exactly six ASCII digits.
  static bool isCompleteOtp(String code) => code.length == otpLength && RegExp(r'^\d{6}$').hasMatch(code);
}
