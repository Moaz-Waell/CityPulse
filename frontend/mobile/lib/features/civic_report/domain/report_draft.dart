import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:meta/meta.dart';

/// What `POST /api/civic/tickets` will create.
enum ReportKind {
  /// A new report: `category_id` + 1–3 photos.
  report,

  /// "Upvote this report": `upvote_ticket_id` + 0–3 photos.
  upvote,
}

/// Limits of the report flow (architecture.md §17, P3-03 R2–R3).
abstract final class ReportRules {
  static const maxPhotos = 3;
  static const minReportPhotos = 1;
  static const maxLandmarkLength = 200;
}

/// The report being built (P3-03 R7). Immutable: the flow controller keeps
/// one and replaces it on every change, so back navigation never loses data.
@immutable
class ReportDraft {
  const new({this.category, this.photos = const [], this.location, this.landmark = '', this.upvoteTarget});

  final CivicCategory? category;
  final List<ReportPhoto> photos;

  /// Where the fixed centre pin points.
  final ReportLocation? location;

  /// Optional landmark text as typed (trimmed when sent).
  final String landmark;

  /// Set when the citizen chose "Upvote this report".
  final NearbyMatch? upvoteTarget;

  ReportKind get kind => upvoteTarget == null ? ReportKind.report : ReportKind.upvote;

  bool get isEmpty => category == null && photos.isEmpty && location == null && landmark.trim().isEmpty;

  bool get canAddPhoto => photos.length < ReportRules.maxPhotos;

  bool get hasEnoughPhotos => kind == ReportKind.upvote || photos.length >= ReportRules.minReportPhotos;

  bool get landmarkTooLong => landmark.trim().length > ReportRules.maxLandmarkLength;

  bool get locationOk => location != null && location!.insideEgypt;

  /// Every field the chosen [kind] needs is present and valid.
  bool get readyToSubmit {
    if (!locationOk || landmarkTooLong || photos.length > ReportRules.maxPhotos) return false;
    return switch (kind) {
      ReportKind.report => category != null && hasEnoughPhotos,
      ReportKind.upvote => true,
    };
  }

  /// `landmark_text`: trimmed, empty → `null` (the API does the same).
  String? get landmarkText {
    final t = landmark.trim();
    return t.isEmpty ? null : t;
  }

  /// The `POST /tickets` body (architecture.md §17, P3-01 report §10).
  /// A report never carries `upvote_ticket_id`; an upvote never carries
  /// `category_id` or `landmark_text`.
  Map<String, Object?> toBody(List<String> mediaKeys) {
    final loc = location;
    if (loc == null) throw StateError('no location');
    return switch (kind) {
      ReportKind.report => {
        'category_id': category!.id,
        'location': loc.toJson(),
        if (landmarkText != null) 'landmark_text': landmarkText,
        'media_keys': List<String>.of(mediaKeys),
      },
      ReportKind.upvote => {'upvote_ticket_id': upvoteTarget!.ticketId, 'location': loc.toJson(), 'media_keys': List<String>.of(mediaKeys)},
    };
  }

  ReportDraft copyWith({
    CivicCategory? category,
    List<ReportPhoto>? photos,
    ReportLocation? location,
    String? landmark,
    NearbyMatch? upvoteTarget,
    bool clearUpvote = false,
  }) => ReportDraft(
    category: category ?? this.category,
    photos: photos ?? this.photos,
    location: location ?? this.location,
    landmark: landmark ?? this.landmark,
    upvoteTarget: clearUpvote ? null : (upvoteTarget ?? this.upvoteTarget),
  );

  @override
  String toString() => 'ReportDraft(${kind.name}, ${category?.code}, ${photos.length} photos, pin: ${location != null})';
}
