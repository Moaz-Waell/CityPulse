import 'dart:typed_data';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_repository.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_submit_flow.dart';
import 'package:flutter_test/flutter_test.dart';

import '../kyc_fakes.dart';

final _now = DateTime.utc(2026, 12, 6, 12);

Problem _p(int status, String code, {bool retryable = false, List<ProblemFieldError> errors = const []}) =>
    Problem(code: code, title: code, status: status, retryable: retryable, errors: errors);

void main() {
  late FakeKycRepository repo;
  late FakeKycUploader uploader;
  late List<Duration> sleeps;

  setUp(() {
    repo = FakeKycRepository();
    uploader = FakeKycUploader();
    sleeps = [];
  });

  KycSubmitFlow flow({int? Function(Problem)? retryAfterOf}) => KycSubmitFlow(
    repository: repo,
    uploader: uploader,
    readImage: (d) async => Uint8List.fromList([d.index, 1, 2]),
    now: () => _now,
    sleep: (d) async => sleeps.add(d),
    retryAfterOf: retryAfterOf ?? (_) => null,
  );

  Future<KycSubmitOutcome> run({Duration blinkAge = const Duration(seconds: 20), int? Function(Problem)? retryAfterOf}) =>
      flow(retryAfterOf: retryAfterOf).run(blinkCompletedAt: _now.subtract(blinkAge));

  test('happy path: URLs → three PUTs in order → POST /kyc with BLINK + completed_at (Z) → submitted', () async {
    final progress = <(KycDocument, double)>[];
    final outcome = await flow().run(
      blinkCompletedAt: _now.subtract(const Duration(seconds: 20)),
      onProgress: (d, f) => progress.add((d, f)),
    );
    expect(outcome, isA<KycSubmitted>());
    expect(repo.uploadUrlCalls, 1);
    expect(uploader.uploads.map((u) => u.$1.split('/').last.split('?').first), ['id_front.jpg', 'id_back.jpg', 'selfie.jpg']);
    expect(repo.submittedIds, ['rec-1']);
    expect(repo.submittedLiveness.single.toJson(), {'challenge': 'BLINK', 'completed_at': '2026-12-06T11:59:40Z'});
    expect(progress.last, (KycDocument.selfie, 1.0));
  });

  test('storage 403 (URL expired) → new URLs once and all three re-uploaded', () async {
    uploader.replies.addAll([null, const KycUploadExpired()]);
    final outcome = await run();
    expect(outcome, isA<KycSubmitted>());
    expect(repo.uploadUrlCalls, 2);
    expect(uploader.uploads, hasLength(1 + 3));
    expect(repo.submittedIds, ['rec-2']);
  });

  test('storage 403 twice → failed, no POST /kyc', () async {
    uploader.replies.addAll([const KycUploadExpired(), const KycUploadExpired()]);
    final outcome = await run();
    expect(outcome, isA<KycSubmitFailed>());
    expect(repo.uploadUrlCalls, 2);
    expect(repo.submittedIds, isEmpty);
  });

  test('network failure after the uploader retries → failed (retryable), no POST', () async {
    uploader.replies.add(const KycUploadFailed());
    final outcome = await run();
    expect(outcome, isA<KycSubmitFailed>().having((f) => f.retryable, 'retryable', isTrue));
    expect(repo.submittedIds, isEmpty);
  });

  test('503 → retry POST /kyc with the SAME id, back-off 1 s, 2 s', () async {
    repo.submitReplies.addAll([
      _p(503, ProblemCodes.serviceUnavailable, retryable: true),
      _p(503, ProblemCodes.serviceUnavailable, retryable: true),
    ]);
    final outcome = await run();
    expect(outcome, isA<KycSubmitted>());
    expect(repo.submittedIds, ['rec-1', 'rec-1', 'rec-1']);
    expect(repo.uploadUrlCalls, 1);
    expect(uploader.uploads, hasLength(3), reason: 'no re-upload for a 503');
    expect(sleeps, [const Duration(seconds: 1), const Duration(seconds: 2)]);
  });

  test('503 uses Retry-After when the app has it', () async {
    repo.submitReplies.add(_p(503, ProblemCodes.serviceUnavailable, retryable: true));
    await run(retryAfterOf: (_) => 7);
    expect(sleeps, [const Duration(seconds: 7)]);
  });

  test('503 more than 3 times → failed after 3 retries', () async {
    repo.submitReplies.addAll(List.filled(5, _p(503, ProblemCodes.serviceUnavailable, retryable: true)));
    final outcome = await run();
    expect(outcome, isA<KycSubmitFailed>());
    expect(repo.submittedIds, hasLength(4));
    expect(sleeps, hasLength(3));
  });

  test('422 kyc_record_id ALREADY_USED → new URLs, re-upload, submit the new id', () async {
    repo.submitReplies.add(
      _p(
        422,
        ProblemCodes.validationFailed,
        errors: const [ProblemFieldError(field: 'kyc_record_id', code: 'ALREADY_USED', message: '')],
      ),
    );
    final outcome = await run();
    expect(outcome, isA<KycSubmitted>());
    expect(repo.submittedIds, ['rec-1', 'rec-2']);
    expect(uploader.uploads, hasLength(6));
  });

  test('another 422 VALIDATION_FAILED → failed, no restart', () async {
    repo.submitReplies.add(
      _p(
        422,
        ProblemCodes.validationFailed,
        errors: const [ProblemFieldError(field: 'liveness.completed_at', code: 'X', message: '')],
      ),
    );
    expect(await run(), isA<KycSubmitFailed>());
    expect(repo.uploadUrlCalls, 1);
  });

  test('403 KYC_KEY_NOT_OWNED → start again with new URLs (once)', () async {
    repo.submitReplies.addAll([_p(403, KycProblemCodes.keyNotOwned), _p(403, KycProblemCodes.keyNotOwned)]);
    final outcome = await run();
    expect(outcome, isA<KycSubmitFailed>());
    expect(repo.uploadUrlCalls, 2);
    expect(repo.submittedIds, ['rec-1', 'rec-2']);
  });

  test('409 KYC_IN_PROGRESS from upload-urls or submit → in progress', () async {
    repo.uploadUrlReplies.add(_p(409, KycProblemCodes.inProgress));
    expect(await run(), isA<KycAlreadyInProgress>());
    repo.submitReplies.add(_p(409, KycProblemCodes.inProgress));
    expect(await run(), isA<KycAlreadyInProgress>());
  });

  test('409 KYC_ALREADY_VERIFIED → already verified', () async {
    repo.uploadUrlReplies.add(_p(409, KycProblemCodes.alreadyVerified));
    expect(await run(), isA<KycAlreadyVerified>());
    expect(uploader.uploads, isEmpty);
  });

  test('blink older than 8 min → selfie too old, nothing sent', () async {
    expect(await run(blinkAge: const Duration(minutes: 8, seconds: 1)), isA<KycSelfieTooOld>());
    expect(repo.uploadUrlCalls, 0);
    expect(await run(blinkAge: const Duration(minutes: 7, seconds: 59)), isA<KycSubmitted>());
  });

  test('upload-urls 503 is not retried (nothing uploaded yet) → failed, retryable', () async {
    repo.uploadUrlReplies.add(_p(503, ProblemCodes.serviceUnavailable, retryable: true));
    final outcome = await run();
    expect(outcome, isA<KycSubmitFailed>().having((f) => f.retryable, 'retryable', isTrue));
    expect(sleeps, isEmpty);
  });

  test('targets and sessions never print their URL or key', () {
    final s = FakeKycRepository.session('rec-9');
    expect('$s ${s.uploads.values.first}', isNot(contains('storage.test')));
    expect('${s.uploads.values.first}', isNot(contains('user/')));
  });
}
