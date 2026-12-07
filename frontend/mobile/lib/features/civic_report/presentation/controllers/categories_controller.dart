import 'package:citypulse_mobile/features/civic_report/data/civic_intake_api.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'categories_controller.g.dart';

/// `GET /api/civic/categories`, kept in memory once loaded (P3-03 R1). The
/// category step's "Try again" invalidates it. My reports reads the names
/// from it too.
/// The step shows its own "Try again"; no automatic retries (Riverpod 3 default).
Duration? _noRetry(int retryCount, Object error) => null;

@Riverpod(keepAlive: true, retry: _noRetry)
Future<List<CivicCategory>> civicCategories(Ref ref) => ref.watch(civicIntakeRepositoryProvider).categories();
