import 'package:citypulse_mobile/features/auth/domain/auth_repository.dart';
import 'package:citypulse_mobile/features/auth/domain/login_failure.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('accepts exactly what the server accepts (amendment 6)', () {
    test('valid 01xxxxxxxxx → +201xxxxxxxxx', () {
      expect(PhoneNumber.tryParse('01012345678')?.e164, '+201012345678');
    });

    test('valid +201xxxxxxxxx stays as is', () {
      expect(PhoneNumber.tryParse('+201012345678')?.e164, '+201012345678');
    });

    // Mirrors identity/domain/users.py normalize_phone: other spellings it accepts.
    for (final (input, e164) in [
      ('010 1234 5678', '+201012345678'),
      ('010-1234-5678', '+201012345678'),
      ('(010) 1234.5678', '+201012345678'),
      ('  01112345678 ', '+201112345678'),
      ('01212345678', '+201212345678'),
      ('01512345678', '+201512345678'),
      ('00201012345678', '+201012345678'),
      ('201012345678', '+201012345678'),
      ('1012345678', '+201012345678'),
      ('+20 101 234 5678', '+201012345678'),
    ]) {
      test('"$input" → $e164', () => expect(PhoneNumber.tryParse(input)?.e164, e164));
    }
  });

  group('rejects what the server rejects', () {
    for (final input in [
      '',
      '0101234567', // 10 digits
      '010123456789', // 12 digits
      '01312345678', // operator 3
      '01412345678', // operator 4
      '02012345678', // landline
      '+2001012345678', // stray 0 after +20
      '+441012345678',
      '0101234567a',
      '٠١٠١٢٣٤٥٦٧٨', // all Arabic-Indic: no ASCII "0"/"1" prefix, the server rejects it too
    ]) {
      test('"$input"', () => expect(PhoneNumber.tryParse(input), isNull));
    }
  });

  test('toString masks the number like the server audit log', () {
    expect(PhoneNumber.tryParse('01000000001').toString(), 'PhoneNumber(+20********01)');
  });

  test('validateCredentials: invalid phone, then empty password', () {
    expect(
      () => validateCredentials(phone: '123', password: 'x'),
      throwsA(isA<LoginFailure>().having((f) => f.kind, 'kind', LoginFailureKind.invalidPhone)),
    );
    expect(
      () => validateCredentials(phone: '01000000001', password: ''),
      throwsA(isA<LoginFailure>().having((f) => f.kind, 'kind', LoginFailureKind.missingPassword)),
    );
    expect(validateCredentials(phone: '01000000001', password: 'x').e164, '+201000000001');
  });
}
