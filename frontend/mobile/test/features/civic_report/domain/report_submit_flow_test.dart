import 'dart:typed_data';

import 'package:citypulse_mobile/core/media/presigned_uploader.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/features/civic_report/data/civic_intake_api.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_draft.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_submit_flow.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_session.dart';
import '../civic_fakes.dart';

const tahrir = ReportLocation(lat: 30.0444, lng: 31.2357);
const match = NearbyMatch(ticketId: ticketA, status: 'SUBMITTED', distanceM: 20, upvoteCount: 4);

ReportPhoto photo(int id) => ReportPhoto(id: id, bytes: Uint8List(1000 + id));

/// The submit rules (P3-03 R5, SAD Table 4.9) through the real
/// [CivicIntakeApi] and [PresignedUploader] against [FakeCivicApi].
void main() {
  late FakeCivicApi api;
  late List<Duration> sleeps;
  late List<SubmitSession> sessions;
  late List<SubmitProgress> progress;
  late int keys;

  ReportSubmitFlow flow() => ReportSubmitFlow(
    repository: CivicIntakeApi(ApiClient(Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(api.handle))),
    uploader: CivicPresignedUploader(PresignedUploader(dio: Dio()..httpClientAdapter = FakeAdapter(api.storage), sleep: (_) async {})),
    newKey: () => 'key-${++keys}',
    sleep: (d) async => sleeps.add(d),
  );

  Future<SubmitOutcome> run(ReportDraft draft, [SubmitSession? session]) => flow().run(
    draft,
    session ?? sessions.lastOrNull ?? SubmitSession(idempotencyKey: 'key-${++keys}'),
    onSession: sessions.add,
    onProgress: progress.add,
  );

  final report = ReportDraft(category: roads, photos: [photo(1), photo(2)], location: tahrir, landmark: '  Near the metro exit ');
  const upvoteNoPhotos = ReportDraft(category: roads, location: tahrir, upvoteTarget: match);

  void reset() {
    api = FakeCivicApi();
    sleeps = [];
    sessions = [];
    progress = [];
    keys = 0;
  }

  setUp(reset);

  test('report: upload-urls (count 2) → 2 PUTs → POST with the report body and the key', () async {
    final outcome = await run(report);

    expect(outcome, isA<SubmitAccepted>().having((o) => o.receipt.receiptId, 'receipt', receiptA));
    expect(api.uploadUrlCounts, [2]);
    expect(api.storagePuts, hasLength(2));
    expect(api.submitKeys, ['key-1']);
    final body = api.submitBodies.single;
    expect(body.keys, unorderedEquals(['category_id', 'location', 'landmark_text', 'media_keys']));
    expect(body['category_id'], 1);
    expect(body['location'], {'lat': 30.0444, 'lng': 31.2357});
    expect(body['landmark_text'], 'Near the metro exit');
    expect(body['media_keys'], hasLength(2));
    expect((body['media_keys'] as List).every((k) => (k as String).startsWith('uploads/$citizenSub/')), isTrue);
    expect(progress.whereType<SubmitUploading>().last.fraction, 1);
  });

  test('rule 1: upvote with 0 photos skips upload-urls; body has upvote_ticket_id, no category_id', () async {
    await run(upvoteNoPhotos);

    expect(api.uploadUrlCounts, isEmpty);
    expect(api.storagePuts, isEmpty);
    expect(api.submitBodies.single, {
      'upvote_ticket_id': ticketA,
      'location': {'lat': 30.0444, 'lng': 31.2357},
      'media_keys': <String>[],
    });
  });

  test('upvote with a photo uploads it and still sends no category_id / landmark', () async {
    await run(ReportDraft(category: roads, photos: [photo(1)], location: tahrir, landmark: 'x', upvoteTarget: match));
    final body = api.submitBodies.single;
    expect(body['upvote_ticket_id'], ticketA);
    expect(body.containsKey('category_id'), isFalse);
    expect(body.containsKey('landmark_text'), isFalse);
    expect(body['media_keys'], hasLength(1));
  });

  test('rule 2: storage 403 → new URLs once and re-upload; a second 403 → failed (expired)', () async {
    api.storageReplies.add(const FakeReply(403, '', contentType: 'application/xml'));
    expect(await run(report), isA<SubmitAccepted>());
    expect(api.uploadUrlCounts, [2, 2]);

    reset();
    api.storageReplies.addAll([
      const FakeReply(403, '', contentType: 'application/xml'),
      const FakeReply(403, '', contentType: 'application/xml'),
    ]);
    final outcome = await run(report);
    expect(outcome, isA<SubmitFailed>().having((f) => f.uploadExpired, 'expired', isTrue).having((f) => f.retryable, 'retryable', isTrue));
    expect(api.uploadUrlCounts, [2, 2]);
    expect(api.submitBodies, isEmpty);
  });

  test('AC4: one submission keeps the same Idempotency-Key and body across 503 retries and "Try again", '
      'and never uploads twice', () async {
    api.submitReplies.addAll([
      FakeCivicApi.intakeUnavailable(),
      const FakeReply.offline(),
      FakeCivicApi.intakeUnavailable(),
      FakeCivicApi.intakeUnavailable(),
    ]);
    // A Retry-After header longer than the back-off step wins (CLAUDE.md §7.1): 5 s > 2 s and 4 s.
    final first = await run(report);
    expect(first, isA<SubmitFailed>().having((f) => f.retryable, 'retryable', isTrue));
    expect(sleeps, [const Duration(seconds: 5), const Duration(seconds: 4), const Duration(seconds: 8)]);

    // "Try again" reuses the stored session.
    final second = await run(report, sessions.last);
    expect(second, isA<SubmitAccepted>());

    expect(api.submitKeys, hasLength(5));
    expect(api.submitKeys.toSet(), {'key-1'});
    expect(api.submitBodies.every((b) => b.toString() == api.submitBodies.first.toString()), isTrue, reason: 'same body on every retry');
    expect(api.uploadUrlCounts, [2], reason: 'a 503 retry never re-uploads photos');
    expect(api.storagePuts, hasLength(2));
  });

  test('rule 3: plain 503 / network without Retry-After backs off exactly 2 s, 4 s, 8 s', () async {
    api.submitReplies.addAll([
      FakeReply.problem(503, 'INTAKE_UNAVAILABLE', retryable: true),
      const FakeReply.offline(),
      const FakeReply.html(503),
      FakeReply.problem(503, 'INTAKE_UNAVAILABLE', retryable: true),
    ]);
    final outcome = await run(report);
    expect(outcome, isA<SubmitFailed>());
    expect(sleeps, [const Duration(seconds: 2), const Duration(seconds: 4), const Duration(seconds: 8)]);
    expect(progress.whereType<SubmitWaiting>().map((w) => w.attempt), [1, 2, 3]);
  });

  test('rule 4: 429 waits Retry-After and resends with the same key', () async {
    api.submitReplies.add(FakeReply.problem(429, 'RATE_LIMITED', headers: const {'Retry-After': '7'}));
    expect(await run(report), isA<SubmitAccepted>());
    expect(sleeps, [const Duration(seconds: 7)]);
    expect(progress.whereType<SubmitWaiting>().single.rateLimited, isTrue);
    expect(api.submitKeys, ['key-1', 'key-1']);
  });

  test('rule 5: 403 KYC_REQUIRED → onboarding outcome, no retry', () async {
    api.submitReplies.add(FakeReply.problem(403, 'KYC_REQUIRED'));
    expect(await run(report), isA<SubmitKycRequired>());
    expect(api.submitKeys, hasLength(1));
  });

  test('rule 6: 403 MEDIA_KEY_NOT_OWNED → upload again and send with a NEW key (once)', () async {
    api.submitReplies.add(FakeReply.problem(403, 'MEDIA_KEY_NOT_OWNED'));
    expect(await run(report), isA<SubmitAccepted>());
    expect(api.uploadUrlCounts, [2, 2]);
    expect(api.submitKeys, ['key-1', 'key-2']);
    expect(api.submitBodies[0]['media_keys'], isNot(api.submitBodies[1]['media_keys']));

    reset();
    api.submitReplies.addAll([FakeReply.problem(403, 'MEDIA_KEY_NOT_OWNED'), FakeReply.problem(403, 'MEDIA_KEY_NOT_OWNED')]);
    expect(await run(report), isA<SubmitFailed>());
    expect(api.submitKeys, hasLength(2));
  });

  test('rule 7: 422 IDEMPOTENCY_KEY_REUSED → new key, same media, resend once', () async {
    api.submitReplies.add(FakeReply.problem(422, 'IDEMPOTENCY_KEY_REUSED'));
    expect(await run(report), isA<SubmitAccepted>());
    expect(api.submitKeys, ['key-1', 'key-2']);
    expect(api.uploadUrlCounts, [2]);
    expect(api.submitBodies[0], api.submitBodies[1]);

    reset();
    api.submitReplies.addAll([FakeReply.problem(422, 'IDEMPOTENCY_KEY_REUSED'), FakeReply.problem(422, 'IDEMPOTENCY_KEY_REUSED')]);
    expect(await run(report), isA<SubmitFailed>().having((f) => f.problem?.code, 'code', 'IDEMPOTENCY_KEY_REUSED'));
  });

  test('rule 8: other 422 → field errors', () async {
    api.submitReplies.add(
      FakeReply.problem(
        422,
        'VALIDATION_FAILED',
        extra: {
          'errors': [
            {'field': 'landmark_text', 'code': 'TOO_LONG', 'message': 'too long'},
          ],
        },
      ),
    );
    final outcome = await run(report);
    expect(outcome, isA<SubmitInvalid>().having((i) => i.errors.single.field, 'field', 'landmark_text'));
    expect(api.submitKeys, hasLength(1));
  });

  test('upload-urls answering 403 KYC_REQUIRED → onboarding outcome', () async {
    api.uploadUrlReplies.add(FakeReply.problem(403, 'KYC_REQUIRED'));
    expect(await run(report), isA<SubmitKycRequired>());
  });

  test('new media keys after a POST with the key → a new key (the body changed)', () async {
    // Uploaded + sent once (503), then the photos are re-uploaded on a later run (e.g. MEDIA_KEY_NOT_OWNED).
    const session = SubmitSession(idempotencyKey: 'key-0', mediaKeys: ['uploads/old.jpg'], keySent: true);
    final flowRun = flow().run(report, session.copyWith(clearMediaKeys: true), onSession: sessions.add);
    expect(await flowRun, isA<SubmitAccepted>());
    expect(api.submitKeys, ['key-1']);
  });

  test('session toString hides the key and storage keys', () {
    const s = SubmitSession(idempotencyKey: 'secret-key', mediaKeys: ['uploads/$citizenSub/x.jpg']);
    expect(s.toString(), isNot(contains('secret-key')));
    expect(s.toString(), isNot(contains('uploads/')));
  });
}
