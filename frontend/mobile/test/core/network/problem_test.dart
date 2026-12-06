import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../helpers/fake_http.dart';

Future<Problem> _problemFor(FakeReply reply) async {
  final dio = Dio(apiBaseOptions(baseUrl: 'http://gateway.test'))..httpClientAdapter = FakeAdapter((_) => reply);
  try {
    await ApiClient(dio).get('/api/civic/categories');
  } on Problem catch (p) {
    return p;
  }
  fail('expected a Problem');
}

void main() {
  group('Problem.fromJson', () {
    test('reads RFC 9457 + CityPulse fields and keeps extension members in extra', () {
      final p = Problem.fromJson(const {
        'type': 'https://citypulse.local/problems/outside-geofence',
        'title': 'Photo taken outside the work site',
        'status': 422,
        'detail': 'The completion photo was taken 63.4 m from the ticket location (limit 50 m).',
        'instance': '/api/civic/work-orders/7b1c/completion',
        'code': 'OUTSIDE_GEOFENCE',
        'trace_id': '4f9e2c',
        'retryable': false,
        'distance_m': 63.4,
      });
      expect(p.status, 422);
      expect(p.code, 'OUTSIDE_GEOFENCE');
      expect(p.traceId, '4f9e2c');
      expect(p.retryable, isFalse);
      expect(p.instance, '/api/civic/work-orders/7b1c/completion');
      expect(p.extra, {'distance_m': 63.4});
      expect(p.errors, isEmpty);
    });

    test('VALIDATION_FAILED carries errors[] {field, code, message}', () {
      final p = Problem.fromJson(const {
        'type': 'https://citypulse.local/problems/validation-failed',
        'title': 'Validation failed',
        'status': 422,
        'code': 'VALIDATION_FAILED',
        'trace_id': 't',
        'errors': [
          {'field': 'body.phone_number', 'code': 'value_error', 'message': 'not an Egyptian mobile number'},
          {'field': 'body.password', 'code': 'missing', 'message': 'Field required'},
        ],
      });
      expect(p.code, ProblemCodes.validationFailed);
      expect(p.errors.map((e) => e.field), ['body.phone_number', 'body.password']);
      expect(p.errors.first.code, 'value_error');
      expect(p.extra, isEmpty);
    });

    test('toString never includes detail', () {
      final p = Problem.fromJson(const {'title': 't', 'status': 401, 'code': 'TOKEN_INVALID', 'detail': 'secret-ish detail'});
      expect(p.toString(), isNot(contains('secret-ish')));
    });
  });

  group('ProblemMapper.fromDioException (through ApiClient)', () {
    test('problem+json body is parsed as is', () async {
      final p = await _problemFor(FakeReply.problem(409, 'ACTIVE_WORK_ORDER_EXISTS', extra: {'current_status': 'ASSIGNED'}));
      expect(p.status, 409);
      expect(p.code, 'ACTIVE_WORK_ORDER_EXISTS');
      expect(p.extra['current_status'], 'ASSIGNED');
    });

    test('non-JSON 502 (HTML) → synthetic HTTP_ERROR, retryable', () async {
      final p = await _problemFor(const FakeReply.html(502));
      expect(p.code, ProblemCodes.httpError);
      expect(p.status, 502);
      expect(p.retryable, isTrue);
    });

    test('non-JSON 404 → HTTP_ERROR, not retryable', () async {
      final p = await _problemFor(const FakeReply(404, 'not found', contentType: 'text/plain'));
      expect(p.code, ProblemCodes.httpError);
      expect(p.retryable, isFalse);
    });

    test('no response (offline) → synthetic NETWORK_UNAVAILABLE', () async {
      final p = await _problemFor(const FakeReply.offline());
      expect(p.code, ProblemCodes.networkUnavailable);
      expect(p.status, isNull);
      expect(p.retryable, isTrue);
      expect(p.isNetwork, isTrue);
    });

    test('timeouts → NETWORK_UNAVAILABLE', () {
      final p = ProblemMapper.fromDioException(DioException.receiveTimeout(timeout: apiTimeout, requestOptions: RequestOptions()));
      expect(p.code, ProblemCodes.networkUnavailable);
    });
  });

  group('Retry-After → Problem.retryAfter (P2-04)', () {
    test('429 OTP_LIMIT with Retry-After: 42 → retryAfter 42', () async {
      final p = await _problemFor(FakeReply.problem(429, 'OTP_LIMIT', retryable: true, headers: {'Retry-After': '42'}));
      expect(p.code, 'OTP_LIMIT');
      expect(p.retryAfter, 42);
    });

    test('503 with Retry-After: 30 → 30; also for a non-JSON body', () async {
      final p = await _problemFor(FakeReply.problem(503, 'GEOCODING_UNAVAILABLE', retryable: true, headers: {'Retry-After': '30'}));
      expect(p.retryAfter, 30);
      const html503 = FakeReply(503, '<html></html>', contentType: 'text/html', headers: {'Retry-After': '5'});
      final h = await _problemFor(html503);
      expect(h.code, ProblemCodes.httpError);
      expect(h.retryAfter, 5);
    });

    test('no header, an HTTP-date, or a status other than 429/503 → null', () async {
      expect((await _problemFor(FakeReply.problem(429, 'OTP_ATTEMPTS_EXCEEDED'))).retryAfter, isNull);
      expect(
        (await _problemFor(FakeReply.problem(429, 'OTP_LIMIT', headers: {'Retry-After': 'Wed, 21 Oct 2026 07:28:00 GMT'}))).retryAfter,
        isNull,
      );
      expect((await _problemFor(FakeReply.problem(422, 'OTP_INVALID', headers: {'Retry-After': '9'}))).retryAfter, isNull);
    });

    test('parseRetryAfter', () {
      expect(ProblemMapper.parseRetryAfter(' 7 '), 7);
      expect(ProblemMapper.parseRetryAfter('0'), 0);
      expect(ProblemMapper.parseRetryAfter('-1'), isNull);
      expect(ProblemMapper.parseRetryAfter('soon'), isNull);
      expect(ProblemMapper.parseRetryAfter(null), isNull);
    });
  });

  group('ProblemMapper.message', () {
    final l10n = lookupAppLocalizations(const Locale('en'));
    final ar = lookupAppLocalizations(const Locale('ar'));

    test('maps auth codes to plain language (en + ar)', () {
      const invalid = Problem(code: ProblemCodes.invalidCredentials, title: 't', status: 401);
      const disabled = Problem(code: ProblemCodes.accountDisabled, title: 't', status: 403);
      expect(ProblemMapper.message(l10n, invalid), 'Phone number or password is wrong.');
      expect(ProblemMapper.message(l10n, disabled), 'This account is disabled. Contact the municipality.');
      expect(ProblemMapper.message(ar, invalid), ar.errorInvalidCredentials);
      expect(ProblemMapper.message(ar, disabled), ar.errorAccountDisabled);
      expect(ar.errorInvalidCredentials, isNot(l10n.errorInvalidCredentials));
    });

    test('offline and role-forbidden', () {
      expect(ProblemMapper.message(l10n, const Problem.network()), l10n.errorOffline);
      expect(
        ProblemMapper.message(l10n, const Problem(code: ProblemCodes.authRoleForbidden, title: 't', status: 403)),
        l10n.errorRoleForbidden,
      );
    });

    test('unknown code falls back to the status (SAD Table 4.9)', () {
      Problem p(int s) => Problem(code: 'SOMETHING_NEW', title: 't', status: s);
      expect(ProblemMapper.message(l10n, p(404)), l10n.errorNotFound);
      expect(ProblemMapper.message(l10n, p(409)), l10n.errorConflict);
      expect(ProblemMapper.message(l10n, p(422)), l10n.errorValidation);
      expect(ProblemMapper.message(l10n, p(429)), l10n.errorRateLimited);
      expect(ProblemMapper.message(l10n, p(500)), l10n.errorServer);
      expect(ProblemMapper.message(l10n, p(503)), l10n.errorServiceUnavailable);
      expect(ProblemMapper.message(l10n, p(418)), l10n.errorUnexpected);
      expect(ProblemMapper.message(l10n, const Problem.http(502)), l10n.errorServer);
    });
  });
}
