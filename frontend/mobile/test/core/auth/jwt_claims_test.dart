import 'dart:convert';

import 'package:citypulse_mobile/core/auth/jwt_claims.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../helpers/fake_session.dart';

void main() {
  test('decodes sub, role, kyc_status and exp (without verifying)', () {
    final claims = JwtClaims.tryDecode(fakeJwt(sub: 'user-1', role: UserRole.worker, kyc: KycStatus.pending))!;
    expect(claims.sub, 'user-1');
    expect(claims.role, UserRole.worker);
    expect(claims.kycStatus, KycStatus.pending);
    expect(claims.expiresAt.isUtc, isTrue);
    expect(claims.expiresAt.difference(DateTime.now().toUtc()).inMinutes, inInclusiveRange(14, 15));
  });

  test('expiresWithin uses exp', () {
    final soon = JwtClaims.tryDecode(fakeJwt(ttl: const Duration(seconds: 30)))!;
    final later = JwtClaims.tryDecode(fakeJwt())!;
    expect(soon.expiresWithin(const Duration(seconds: 60)), isTrue);
    expect(later.expiresWithin(const Duration(seconds: 60)), isFalse);
    expect(JwtClaims.tryDecode(fakeJwt(ttl: const Duration(minutes: -1)))!.expiresWithin(Duration.zero), isTrue);
  });

  test('unknown role / kyc values decode to null, never throw', () {
    final payload = base64Url.encode(utf8.encode(jsonEncode({'sub': 'x', 'exp': 4102444800, 'role': 'ADMIN', 'kyc_status': '?'})));
    final c = JwtClaims.tryDecode('h.$payload.s')!;
    expect(c.role, isNull);
    expect(c.kycStatus, isNull);
  });

  test('garbage → null', () {
    for (final bad in ['', 'abc', 'a.b', 'a.b.c', 'a.!!!.c', 'eyJhbGciOiJSUzI1NiJ9.eyJyb2xlIjoiQ0lUSVpFTiJ9.sig']) {
      expect(JwtClaims.tryDecode(bad), isNull, reason: bad);
    }
  });

  test('the phone claim is never decoded or printed', () {
    final c = JwtClaims.tryDecode(fakeJwt())!;
    expect(c.toString(), isNot(contains('+20')));
    expect(c.toString(), isNot(contains(c.sub)));
  });
}
