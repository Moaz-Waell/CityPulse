import 'dart:async';
import 'dart:io';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/media/image_compressor.dart';
import 'package:citypulse_mobile/core/network/trace_interceptor.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/civic_report/data/civic_intake_api.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/photo_budget.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_draft.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_submit_flow.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/categories_controller.dart';
import 'package:image_picker/image_picker.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'report_flow_controller.g.dart';

/// Steps of the report flow (P3-03 R1–R5), in order.
enum ReportStep { category, photos, location, review }

/// Why a photo was not kept.
enum PhotoIssue {
  /// Still over 1 MiB at quality 60: take it again.
  tooLarge,

  /// Could not be read or compressed.
  failed,

  /// Three photos already.
  full,
}

/// Raw camera / gallery files (deleted right after compression). Injectable
/// because widget tests run without disk IO.
class ReportPhotoFiles {
  const new();

  Future<Uint8List> read(String path) => File(path).readAsBytes();

  Future<void> delete(String path) async {
    try {
      final f = File(path);
      if (f.existsSync()) await f.delete();
    } on FileSystemException {
      AppLog.warn('report: temp photo could not be deleted');
    }
  }
}

@Riverpod(keepAlive: true)
ReportPhotoFiles reportPhotoFiles(Ref ref) => const ReportPhotoFiles();

/// Decoded pixel size of an encoded image (no full decode).
typedef PhotoSizeReader = Future<({int width, int height})> Function(Uint8List bytes);

Future<({int width, int height})> _readSize(Uint8List bytes) async {
  final buffer = await ui.ImmutableBuffer.fromUint8List(bytes);
  final descriptor = await ui.ImageDescriptor.encoded(buffer);
  try {
    return (width: descriptor.width, height: descriptor.height);
  } finally {
    descriptor.dispose();
    buffer.dispose();
  }
}

@Riverpod(keepAlive: true)
PhotoSizeReader photoSizeReader(Ref ref) => _readSize;

/// "Choose from gallery" (initial report photos only): the picked file's path.
typedef GalleryPicker = Future<String?> Function();

@Riverpod(keepAlive: true)
GalleryPicker galleryPicker(Ref ref) => _pickFromGallery;

Future<String?> _pickFromGallery() async => (await ImagePicker().pickImage(source: ImageSource.gallery))?.path;

/// Waits between submit retries (tests make it instant).
@Riverpod(keepAlive: true)
Future<void> Function(Duration) reportSubmitSleep(Ref ref) => Future<void>.delayed;

/// Creates `Idempotency-Key`s: UUID v4 from `Random.secure()` (no package).
@Riverpod(keepAlive: true)
String Function() idempotencyKeyFactory(Ref ref) => uuidV4;

/// The whole report flow (P3-03 R7).
@immutable
class ReportFlowState {
  const new({
    this.step = ReportStep.category,
    this.draft = const ReportDraft(),
    this.session,
    this.submitting = false,
    this.progress,
    this.outcome,
    this.nearby,
    this.dismissedNearbyId,
    this.processingPhoto = false,
    this.lastSubmitted,
    this.retryWaitSeconds = 0,
  });

  final ReportStep step;
  final ReportDraft draft;

  /// The current submission (`Idempotency-Key` + media keys); `null` until
  /// Submit is first tapped, and again after any change to the draft.
  final SubmitSession? session;
  final bool submitting;
  final SubmitProgress? progress;

  /// Result of the last submit run (shown on the review step).
  final SubmitOutcome? outcome;

  /// The latest nearby check's match (`null` = none or not checked).
  final NearbyMatch? nearby;

  /// "It's a different problem" was chosen for this ticket: do not ask again.
  final String? dismissedNearbyId;
  final bool processingPhoto;

  /// The draft that produced the receipt on screen (for "Try again" after FAILED).
  final ReportDraft? lastSubmitted;

  /// The last failure asked to wait (`Retry-After`): Submit / "Try again"
  /// stays disabled until those seconds have passed (P3-03 report §6 #9).
  final int retryWaitSeconds;

  bool get retryWaiting => retryWaitSeconds > 0;

  /// The nearby sheet should be offered for [nearby].
  bool get offerNearby => nearby != null && draft.kind == ReportKind.report && nearby!.ticketId != dismissedNearbyId;

  ReportFlowState copyWith({
    ReportStep? step,
    ReportDraft? draft,
    SubmitSession? session,
    bool clearSession = false,
    bool? submitting,
    SubmitProgress? progress,
    bool clearProgress = false,
    SubmitOutcome? outcome,
    bool clearOutcome = false,
    NearbyMatch? nearby,
    bool clearNearby = false,
    String? dismissedNearbyId,
    bool? processingPhoto,
    ReportDraft? lastSubmitted,
    bool clearLastSubmitted = false,
    int? retryWaitSeconds,
  }) => ReportFlowState(
    step: step ?? this.step,
    draft: draft ?? this.draft,
    session: clearSession ? null : (session ?? this.session),
    submitting: submitting ?? this.submitting,
    progress: clearProgress ? null : (progress ?? this.progress),
    outcome: clearOutcome ? null : (outcome ?? this.outcome),
    nearby: clearNearby ? null : (nearby ?? this.nearby),
    dismissedNearbyId: dismissedNearbyId ?? this.dismissedNearbyId,
    processingPhoto: processingPhoto ?? this.processingPhoto,
    lastSubmitted: clearLastSubmitted ? null : (lastSubmitted ?? this.lastSubmitted),
    retryWaitSeconds: retryWaitSeconds ?? this.retryWaitSeconds,
  );

  @override
  String toString() => 'ReportFlowState(${step.name}, $draft, $session, submitting: $submitting)';
}

/// Holds the report flow across its steps, so back navigation keeps every
/// field (P3-03 R7), and runs the submission ([ReportSubmitFlow]).
@Riverpod(keepAlive: true)
class ReportFlowController extends _$ReportFlowController {
  int _photoIds = 0;

  /// Bumped per `Retry-After` hold, so an older hold never ends a newer one.
  int _retryHold = 0;

  @override
  ReportFlowState build() => const ReportFlowState();

  /// "Report a problem": starts a fresh flow (a receipt's draft is kept for
  /// its "Try again") with a fresh category list.
  void start() {
    ref.invalidate(civicCategoriesProvider);
    state = ReportFlowState(lastSubmitted: state.lastSubmitted);
  }

  /// Forgets everything ("Discard").
  void discard() => state = ReportFlowState(lastSubmitted: state.lastSubmitted);

  /// Any change to the draft starts a new submission (a new key at Submit).
  void _setDraft(ReportDraft draft) => state = state.copyWith(draft: draft, clearSession: true, clearOutcome: true, clearProgress: true);

  void goTo(ReportStep step) => state = state.copyWith(step: step, clearOutcome: true);

  /// One step back; `false` on the first step (the screen asks to discard).
  bool back() {
    if (state.submitting) return true;
    final i = state.step.index;
    if (i == 0) return false;
    goTo(ReportStep.values[i - 1]);
    return true;
  }

  void selectCategory(CivicCategory category) {
    final changed = state.draft.category?.id != category.id;
    _setDraft(state.draft.copyWith(category: category));
    if (changed) state = state.copyWith(clearNearby: true);
    goTo(ReportStep.photos);
  }

  /// Compresses the camera / gallery file at [path] (≤ 1920 × 1080, EXIF
  /// removed, quality 80 → 70 → 60 until ≤ 1 MiB) and keeps the bytes. The
  /// raw file is deleted right after, kept or not. Returns why it was not
  /// kept, or `null`.
  Future<PhotoIssue?> addPhoto(String path, {bool fromGallery = false}) async {
    final files = ref.read(reportPhotoFilesProvider);
    if (!state.draft.canAddPhoto) {
      await files.delete(path);
      return PhotoIssue.full;
    }
    state = state.copyWith(processingPhoto: true);
    try {
      final size = await ref.read(photoSizeReaderProvider)(await files.read(path));
      final compressor = ref.read(imageCompressorProvider);
      final bytes = await const PhotoBudget().fit(
        (q) => compressor.compressFile(path, width: size.width, height: size.height, jpegQuality: q),
      );
      if (!ref.mounted) return null;
      if (!state.draft.canAddPhoto) return PhotoIssue.full;
      final photo = ReportPhoto(id: ++_photoIds, bytes: bytes, fromGallery: fromGallery);
      _setDraft(state.draft.copyWith(photos: [...state.draft.photos, photo]));
      return null;
    } on PhotoTooLarge {
      return PhotoIssue.tooLarge;
    } on Object catch (e) {
      AppLog.warn('report: photo not kept (${e.runtimeType})');
      return PhotoIssue.failed;
    } finally {
      await files.delete(path);
      if (ref.mounted) state = state.copyWith(processingPhoto: false);
    }
  }

  void removePhoto(int id) => _setDraft(
    state.draft.copyWith(
      photos: [
        for (final p in state.draft.photos)
          if (p.id != id) p,
      ],
    ),
  );

  /// The fixed centre pin stopped at [location].
  void setLocation(ReportLocation location) {
    if (state.draft.location == location) return;
    _setDraft(state.draft.copyWith(location: location));
  }

  void setLandmark(String text) {
    if (state.draft.landmark == text) return;
    _setDraft(state.draft.copyWith(landmark: text));
  }

  /// Latest nearby check (P3-03 R4).
  void setNearby(NearbyMatch? match) => state = match == null ? state.copyWith(clearNearby: true) : state.copyWith(nearby: match);

  /// "Upvote this report": submit as an upvote of [match].
  void chooseUpvote(NearbyMatch match) {
    _setDraft(state.draft.copyWith(upvoteTarget: match));
    goTo(ReportStep.review);
  }

  /// "It's a different problem": continue as a new report.
  void chooseDifferentProblem(NearbyMatch match) {
    state = state.copyWith(dismissedNearbyId: match.ticketId);
    if (state.draft.upvoteTarget != null) _setDraft(state.draft.copyWith(clearUpvote: true));
  }

  /// Back from "Upvote" to a new report (review screen link).
  void cancelUpvote() {
    final target = state.draft.upvoteTarget;
    if (target == null) return;
    _setDraft(state.draft.copyWith(clearUpvote: true));
    state = state.copyWith(dismissedNearbyId: target.ticketId);
  }

  /// Submit / "Try again". Creates the `Idempotency-Key` on the first tap and
  /// keeps it (and the uploaded media keys) for every retry of this draft.
  Future<SubmitOutcome?> submit() async {
    if (state.submitting || state.retryWaiting || !state.draft.readyToSubmit) return null;
    final newKey = ref.read(idempotencyKeyFactoryProvider);
    final session = state.session ?? SubmitSession(idempotencyKey: newKey());
    state = state.copyWith(session: session, submitting: true, clearOutcome: true, clearProgress: true);
    final flow = ReportSubmitFlow(
      repository: ref.read(civicIntakeRepositoryProvider),
      uploader: ref.read(civicMediaUploaderProvider),
      newKey: newKey,
      sleep: ref.read(reportSubmitSleepProvider),
    );
    final draft = state.draft;
    final SubmitOutcome outcome;
    try {
      outcome = await flow.run(
        draft,
        session,
        onSession: (s) {
          if (ref.mounted) state = state.copyWith(session: s);
        },
        onProgress: (p) {
          if (ref.mounted) state = state.copyWith(progress: p);
        },
      );
    } on Object catch (e) {
      AppLog.warn('report: submit crashed (${e.runtimeType})');
      if (ref.mounted) state = state.copyWith(submitting: false, clearProgress: true, outcome: const SubmitFailed());
      return const SubmitFailed();
    }
    if (!ref.mounted) return outcome;
    if (outcome is SubmitKycRequired) {
      // The token still says VERIFIED: refresh it so the router lets onboarding open.
      try {
        await ref.read(sessionControllerProvider.notifier).refresh();
      } on Object catch (e) {
        AppLog.warn('report: session refresh failed (${e.runtimeType})');
      }
      if (!ref.mounted) return outcome;
    }
    if (outcome is SubmitAccepted) {
      // One successful 202: a fresh flow; the draft stays for the receipt's "Try again".
      state = ReportFlowState(lastSubmitted: draft);
      AppLog.info('report: submitted (${draft.kind.name}, ${draft.photos.length} photos)');
    } else {
      final wait = switch (outcome) {
        SubmitFailed(:final retryable, :final retryAfter) when retryable && (retryAfter ?? 0) > 0 => retryAfter!,
        _ => 0,
      };
      state = state.copyWith(submitting: false, clearProgress: true, outcome: outcome, retryWaitSeconds: wait);
      AppLog.info('report: submit ended (${outcome.runtimeType})');
      if (wait > 0) unawaited(_holdRetry(wait));
    }
    return outcome;
  }

  /// "Please wait N s": keeps Submit / "Try again" disabled for [seconds].
  Future<void> _holdRetry(int seconds) async {
    final hold = ++_retryHold;
    await ref.read(reportSubmitSleepProvider)(Duration(seconds: seconds));
    if (ref.mounted && hold == _retryHold && state.retryWaiting) state = state.copyWith(retryWaitSeconds: 0);
  }

  /// "Try again" on a FAILED receipt: reopens the flow with category, pin
  /// and landmark kept. `MEDIA_MISSING` asks for new photos; a closed upvote
  /// target becomes a new report; an inactive category asks for another.
  void retryAfterFailure(String? failureCode) {
    final last = state.lastSubmitted;
    if (last == null) {
      start();
      return;
    }
    var draft = last;
    var step = ReportStep.review;
    switch (failureCode) {
      case ReceiptFailureCodes.mediaMissing:
        draft = ReportDraft(category: last.category, location: last.location, landmark: last.landmark, upvoteTarget: last.upvoteTarget);
        step = ReportStep.photos;
      case ReceiptFailureCodes.upvoteTargetClosed:
        draft = last.copyWith(clearUpvote: true);
        if (!draft.hasEnoughPhotos) step = ReportStep.photos;
      case ReceiptFailureCodes.categoryInactive:
        draft = ReportDraft(photos: last.photos, location: last.location, landmark: last.landmark);
        step = ReportStep.category;
        ref.invalidate(civicCategoriesProvider); // the inactive one drops out
    }
    state = ReportFlowState(
      step: step,
      draft: draft,
      dismissedNearbyId: failureCode == ReceiptFailureCodes.upvoteTargetClosed ? last.upvoteTarget?.ticketId : null,
    );
  }

  /// The receipt reached ACCEPTED / MERGED: nothing to try again.
  void forgetSubmitted() => state = state.copyWith(clearLastSubmitted: true);
}
