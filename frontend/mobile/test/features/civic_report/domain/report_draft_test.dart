import 'dart:typed_data';

import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/photo_budget.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_draft.dart';
import 'package:flutter_test/flutter_test.dart';

import '../civic_fakes.dart';

void main() {
  const tahrir = ReportLocation(lat: 30.0444, lng: 31.2357);

  test('ticketRef = "CP-" + first 8 hex digits, upper case (architecture §17)', () {
    expect(ticketRef('7b1cdeaf-1234-4000-8000-000000000000'), 'CP-7B1CDEAF');
  });

  test('Egypt box: inside / outside', () {
    expect(tahrir.insideEgypt, isTrue);
    expect(const ReportLocation(lat: 51.5, lng: -0.12).insideEgypt, isFalse);
    expect(const ReportLocation(lat: 31.81, lng: 31).insideEgypt, isFalse);
    expect(tahrir.toString(), isNot(contains('30.0444')));
  });

  test('readyToSubmit: report needs category, 1–3 photos, a pin in Egypt, landmark ≤ 200', () {
    final p = ReportPhoto(id: 1, bytes: Uint8List(1));
    expect(
      const ReportDraft(category: roads, location: tahrir).readyToSubmit,
      isFalse,
      reason: 'no photo',
    );
    expect(ReportDraft(category: roads, photos: [p], location: tahrir).readyToSubmit, isTrue);
    expect(ReportDraft(category: roads, photos: [p], location: const ReportLocation(lat: 0, lng: 0)).readyToSubmit, isFalse);
    expect(ReportDraft(category: roads, photos: [p], location: tahrir, landmark: 'x' * 201).readyToSubmit, isFalse);
    expect(ReportDraft(category: roads, photos: [p, p, p, p], location: tahrir).readyToSubmit, isFalse);
    expect(
      ReportDraft(category: roads, photos: [p, p, p], location: tahrir).canAddPhoto,
      isFalse,
      reason: '4th blocked',
    );
    const upvote = ReportDraft(
      location: tahrir,
      upvoteTarget: NearbyMatch(ticketId: ticketA, status: 'SUBMITTED', distanceM: 1, upvoteCount: 0),
    );
    expect(upvote.readyToSubmit, isTrue, reason: 'upvote allows 0 photos');
  });

  test('body: empty landmark is left out; trimmed otherwise', () {
    final p = ReportPhoto(id: 1, bytes: Uint8List(1));
    expect(
      ReportDraft(category: roads, photos: [p], location: tahrir, landmark: '   ').toBody(['k']).containsKey('landmark_text'),
      isFalse,
    );
    expect(ReportDraft(category: roads, photos: [p], location: tahrir, landmark: ' a ').toBody(['k'])['landmark_text'], 'a');
  });

  group('PhotoBudget (R2 size loop)', () {
    test('fits at 80 → one compression', () async {
      final qs = <int>[];
      final out = await const PhotoBudget().fit((q) async {
        qs.add(q);
        return Uint8List(400 * 1024);
      });
      expect(qs, [80]);
      expect(out.length, 400 * 1024);
    });

    test('over 1 MiB at 80 and 70 → 60 fits', () async {
      final qs = <int>[];
      await const PhotoBudget().fit((q) async {
        qs.add(q);
        return Uint8List(q == 60 ? 1048576 : 1048577);
      });
      expect(qs, [80, 70, 60]);
    });

    test('still too big at 60 → PhotoTooLarge', () async {
      await expectLater(const PhotoBudget().fit((q) async => Uint8List(1048577)), throwsA(isA<PhotoTooLarge>()));
    });
  });
}
