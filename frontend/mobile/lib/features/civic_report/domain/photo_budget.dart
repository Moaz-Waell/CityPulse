import 'dart:typed_data';

import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:meta/meta.dart';

/// Even quality 60 left the photo over [PhotoBudget.maxBytes]: take it again.
class PhotoTooLarge implements Exception {
  const new();

  @override
  String toString() => 'PhotoTooLarge';
}

/// Size loop for report photos (P3-03 R2): compress at 80 (≤ 1920 × 1080,
/// EXIF removed); still over [maxBytes] → 70, then 60; still too big →
/// [PhotoTooLarge].
@immutable
class PhotoBudget {
  const new({this.maxBytes = maxPhotoBytes, this.qualities = const [80, 70, 60]});

  final int maxBytes;
  final List<int> qualities;

  /// [compress] is called with each quality in turn until the output fits.
  Future<Uint8List> fit(Future<Uint8List> Function(int quality) compress) async {
    for (final q in qualities) {
      final bytes = await compress(q);
      if (bytes.length <= maxBytes) return bytes;
    }
    throw const PhotoTooLarge();
  }
}
