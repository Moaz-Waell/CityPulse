import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:dio/dio.dart';

import 'fake_http.dart';
import 'fake_session.dart';

/// Fake of the P2-01 onboarding + address endpoints (JSON shapes from the
/// P2-01 report §10). Set a `*Reply` to override the next answers.
class FakeOnboardingApi {
  FakeReply? otpReply;
  FakeReply? signupReply;
  FakeReply? resetReply;
  FakeReply? lookupReply;
  FakeReply? saveAddressReply;
  FakeReply? meReply;

  int otpCalls = 0;
  int lookupCalls = 0;

  /// Bodies of requests (JSON maps), oldest first.
  final List<Map<String, dynamic>> bodies = [];

  /// Every request path, oldest first.
  final List<String> paths = [];

  FakeReply handle(RequestOptions r) {
    paths.add(r.path);
    if (r.data is Map<String, dynamic>) bodies.add(r.data as Map<String, dynamic>);
    switch (r.path) {
      case '/api/identity/otp/request':
        otpCalls++;
        return otpReply ?? FakeReply.json(202, {'otp_id': 'otp-$otpCalls', 'expires_in': 300, 'resend_after': 60});
      case '/api/identity/signup':
        return signupReply ??
            FakeReply.json(201, {
              'user': {
                'id': '9d1a0000-0000-4000-8000-000000000001',
                'full_name': 'Nour Citizen',
                'role': 'CITIZEN',
                'kyc_status': 'UNVERIFIED',
              },
              'access_token': fakeJwt(sub: '9d1a0000-0000-4000-8000-000000000001', kyc: KycStatus.unverified),
              'refresh_token': 'rt-signup',
            });
      case '/api/identity/auth/password-reset':
        return resetReply ?? const FakeReply.noContent();
      case '/api/identity/address/lookup':
        lookupCalls++;
        return lookupReply ?? FakeReply.json(200, {'governorate': 'Cairo', 'district': 'Downtown', 'street': 'Talaat Harb'});
      case '/api/identity/me/address':
        return saveAddressReply ?? FakeReply.json(200, {'address': r.data});
      case '/api/identity/me':
        return meReply ??
            FakeReply.json(200, {
              'id': '9d1a0000-0000-4000-8000-000000000001',
              'full_name': 'Nour Citizen',
              'role': 'CITIZEN',
              'kyc_status': 'UNVERIFIED',
              'address': null,
            });
    }
    return FakeReply.problem(404, 'NOT_FOUND');
  }
}
