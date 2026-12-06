import 'dart:typed_data';

import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/media/presigned_uploader.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/kyc_api_repository.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_repository.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../../../helpers/fake_http.dart';
import '../../../../helpers/fake_session.dart';

/// P2-02 §10 shape.
Map<String, Object?> _uploadUrls() => {
  'kyc_record_id': '0b7a0000-0000-4000-8000-0000000000aa',
  'uploads': {
    for (final d in ['id_front', 'id_back', 'selfie'])
      d: {
        'url': 'http://localhost:9000/kyc-private/u/r/$d.jpg?X-Amz-Signature=s',
        'key': 'u/r/$d.jpg',
        'method': 'PUT',
        'headers': {'Content-Type': 'image/jpeg'},
        'expires_at': '2026-12-06T12:15:00Z',
      },
  },
};

class _RecordingUploader extends PresignedUploader {
  Exception? error;
  PresignedTarget? target;

  @override
  Future<void> upload(PresignedTarget target, Uint8List bytes, {void Function(double fraction)? onProgress}) async {
    this.target = target;
    if (error != null) throw error!;
  }
}

void main() {
  late FakeIdentity identity;

  setUp(() => identity = FakeIdentity(kyc: KycStatus.unverified));

  Future<(KycApiRepository, SessionHarness)> repo(FakeHandler api) async {
    final h = SessionHarness(identity: identity.handle, api: api);
    await h.restore();
    await h.session.login(testPhone, testPassword);
    return (KycApiRepository(h.client), h);
  }

  test('POST /kyc/upload-urls {} → three PUT targets with their exact headers', () async {
    final (r, h) = await repo((_) => FakeReply.json(200, _uploadUrls()));
    final s = await r.requestUploadUrls();
    expect(h.api.requests.single.path, '/api/identity/kyc/upload-urls');
    expect(h.api.requests.single.data, <String, Object?>{});
    expect(s.kycRecordId, '0b7a0000-0000-4000-8000-0000000000aa');
    expect(s.uploads.keys, KycDocument.values);
    expect(s.uploads[KycDocument.selfie]!.headers, {'Content-Type': 'image/jpeg'});
    expect(s.uploads[KycDocument.idBack]!.url, contains('id_back.jpg'));
    expect(s.uploads[KycDocument.idFront]!.expiresAt, DateTime.utc(2026, 12, 6, 12, 15));
  });

  test('a missing upload target → Problem (never a half session)', () async {
    final body = _uploadUrls();
    (body['uploads']! as Map).remove('selfie');
    final (r, _) = await repo((_) => FakeReply.json(200, body));
    await expectLater(r.requestUploadUrls(), throwsA(isA<Problem>()));
  });

  test('POST /kyc {kyc_record_id, liveness:{challenge, completed_at}}', () async {
    final (r, h) = await repo((_) => FakeReply.json(202, {'kyc_record_id': 'rec', 'status': 'PENDING'}));
    await r.submit('rec', BlinkLiveness(DateTime.utc(2026, 12, 6, 11, 59, 55, 123)));
    expect(h.api.requests.single.path, '/api/identity/kyc');
    expect(h.api.requests.single.data, {
      'kyc_record_id': 'rec',
      'liveness': {'challenge': 'BLINK', 'completed_at': '2026-12-06T11:59:55Z'},
    });
  });

  test('409 KYC_IN_PROGRESS is thrown as the server Problem', () async {
    final (r, _) = await repo((_) => FakeReply.problem(409, 'KYC_IN_PROGRESS'));
    await expectLater(
      r.submit('rec', BlinkLiveness(DateTime.utc(2026))),
      throwsA(isA<Problem>().having((p) => p.code, 'code', 'KYC_IN_PROGRESS')),
    );
  });

  test('422 ALREADY_USED keeps the bare field name in errors[]', () async {
    final (r, _) = await repo(
      (_) => FakeReply.problem(
        422,
        'VALIDATION_FAILED',
        extra: {
          'errors': [
            {'field': 'kyc_record_id', 'code': 'ALREADY_USED', 'message': 'used'},
          ],
        },
      ),
    );
    await expectLater(
      r.submit('rec', BlinkLiveness(DateTime.utc(2026))),
      throwsA(isA<Problem>().having((p) => p.errors.single.field, 'field', 'kyc_record_id')),
    );
  });

  test('GET /kyc/status: rejection_code only when REJECTED; unknown codes map to unknown', () {
    expect(KycApiRepository.parseStatus({'status': 'PENDING', 'updated_at': '2026-12-06T12:00:00Z'}).rejectionCode, isNull);
    final rejected = KycApiRepository.parseStatus({'status': 'REJECTED', 'rejection_code': 'FACE_MISMATCH'});
    expect((rejected.status, rejected.rejectionCode), (KycStatus.rejected, KycRejectionCode.faceMismatch));
    expect(KycApiRepository.parseStatus({'status': 'REJECTED', 'rejection_code': 'NEW_CODE'}).rejectionCode, KycRejectionCode.unknown);
    expect(KycApiRepository.parseStatus({'status': 'REJECTED'}).rejectionCode, KycRejectionCode.unknown);
    expect(() => KycApiRepository.parseStatus({'status': 'WHATEVER'}), throwsA(isA<Problem>()));
  });

  test('uploader adapter maps storage 403 → KycUploadExpired, other failures → KycUploadFailed', () async {
    final inner = _RecordingUploader();
    final adapter = KycPresignedUploader(inner);
    const target = KycUploadTarget(url: 'http://s/x', key: 'k', method: 'PUT', headers: {'Content-Type': 'image/jpeg'}, expiresAt: null);
    await adapter.upload(target, Uint8List(1));
    expect(inner.target!.headers, {'Content-Type': 'image/jpeg'});
    inner.error = const PresignedUrlExpired();
    await expectLater(adapter.upload(target, Uint8List(1)), throwsA(isA<KycUploadExpired>()));
    inner.error = const PresignedUploadFailed(statusCode: 500);
    await expectLater(adapter.upload(target, Uint8List(1)), throwsA(isA<KycUploadFailed>().having((e) => e.statusCode, 'status', 500)));
  });
}
