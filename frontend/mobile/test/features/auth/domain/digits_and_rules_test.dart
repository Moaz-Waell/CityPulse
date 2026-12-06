import 'package:citypulse_mobile/features/auth/domain/account_rules.dart';
import 'package:citypulse_mobile/features/auth/domain/auth_repository.dart';
import 'package:citypulse_mobile/features/auth/domain/digits.dart';
import 'package:citypulse_mobile/features/auth/domain/login_failure.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('toAsciiDigits (P2-04)', () {
    test('Arabic-Indic ٠-٩ → 0-9', () => expect(toAsciiDigits('٠١٢٣٤٥٦٧٨٩'), '0123456789'));
    test('Persian ۰-۹ → 0-9', () => expect(toAsciiDigits('۰۱۲۳۴۵۶۷۸۹'), '0123456789'));
    test('mixed text keeps everything else', () => expect(toAsciiDigits('+٢٠ 10-۱2 abc'), '+20 10-12 abc'));
    test('ASCII and empty unchanged', () {
      expect(toAsciiDigits('0123'), '0123');
      expect(toAsciiDigits(''), '');
    });
  });

  group('phone validation with Eastern digits', () {
    test('PhoneNumber itself still rejects non-ASCII digits (mirrors the server, P1-06)', () {
      expect(PhoneNumber.tryParse('٠١٠١٢٣٤٥٦٧٨'), isNull);
    });
    test('…but the app converts first, so ٠١٠… and ۰۱۰… are accepted as +2010…', () {
      expect(PhoneNumber.tryParse(toAsciiDigits('٠١٠١٢٣٤٥٦٧٨'))?.e164, '+201012345678');
      expect(PhoneNumber.tryParse(toAsciiDigits('۰۱۰ ۱۲۳۴ ۵۶۷۸'))?.e164, '+201012345678');
    });
    test('validateCredentials (login) converts too', () {
      expect(validateCredentials(phone: '٠١٠١٢٣٤٥٦٧٨', password: 'x').e164, '+201012345678');
      expect(
        () => validateCredentials(phone: '٠١٣١', password: 'x'),
        throwsA(isA<LoginFailure>().having((f) => f.kind, 'kind', LoginFailureKind.invalidPhone)),
      );
    });
  });

  group('AccountRules', () {
    test('password policy: 8–128, a letter and a digit', () {
      expect(AccountRules.isValidPassword('Live-pass-2026'), isTrue);
      expect(AccountRules.isValidPassword('كلمةسر12'), isTrue);
      expect(AccountRules.isValidPassword('short1a'), isFalse);
      expect(AccountRules.isValidPassword('onlyletters'), isFalse);
      expect(AccountRules.isValidPassword('1234567890'), isFalse);
      expect(AccountRules.isValidPassword('a1${'x' * 127}'), isFalse);
    });
    test('full name 2–100 after trim', () {
      expect(AccountRules.isValidFullName(' Nour Citizen '), isTrue);
      expect(AccountRules.isValidFullName(' N '), isFalse);
      expect(AccountRules.isValidFullName('x' * 101), isFalse);
    });
    test('complete OTP = six ASCII digits', () {
      expect(AccountRules.isCompleteOtp('123456'), isTrue);
      expect(AccountRules.isCompleteOtp('12345'), isFalse);
      expect(AccountRules.isCompleteOtp('١٢٣٤٥٦'), isFalse);
    });
  });
}
