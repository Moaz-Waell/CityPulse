/// Converts Arabic-Indic (`٠`–`٩`, U+0660–0669) and Persian / Extended
/// Arabic-Indic (`۰`–`۹`, U+06F0–06F9) digits to ASCII `0`–`9`. Every other
/// character is kept.
///
/// An Arabic keyboard types these digits, but the identity service accepts
/// ASCII digits only (P1-06), so phone numbers and OTP codes pass through
/// here before they are validated or sent.
String toAsciiDigits(String input) {
  if (input.isEmpty) return input;
  final out = StringBuffer();
  for (final rune in input.runes) {
    if (rune >= 0x0660 && rune <= 0x0669) {
      out.writeCharCode(0x30 + rune - 0x0660);
    } else if (rune >= 0x06F0 && rune <= 0x06F9) {
      out.writeCharCode(0x30 + rune - 0x06F0);
    } else {
      out.writeCharCode(rune);
    }
  }
  return out.toString();
}
