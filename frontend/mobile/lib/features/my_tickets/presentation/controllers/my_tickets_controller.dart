import 'dart:async';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/my_tickets/data/tickets_api.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'my_tickets_controller.g.dart';

/// The My reports list (P3-03 R8).
@immutable
class MyTicketsState {
  const new({this.items = const [], this.nextCursor, this.loading = false, this.loadingMore = false, this.loaded = false, this.error});

  final List<TicketSummary> items;
  final String? nextCursor;

  /// First page (or a refresh) in flight.
  final bool loading;
  final bool loadingMore;

  /// At least one page arrived.
  final bool loaded;
  final Problem? error;

  bool get hasMore => nextCursor != null;

  bool get isEmpty => loaded && items.isEmpty;
}

/// `GET /tickets/mine` with keyset pages (`next_cursor`), pull to refresh,
/// and a refresh on every `REPORT_*` and `TICKET_*` push.
@riverpod
class MyTicketsController extends _$MyTicketsController {
  int _generation = 0;

  @override
  MyTicketsState build() {
    ref.listen(pushEventsProvider, (_, next) {
      final event = next.value;
      if (event != null && (event.isReport || event.isTicket)) unawaited(refresh());
    });
    unawaited(Future.microtask(refresh));
    return const MyTicketsState(loading: true);
  }

  /// First page again (pull to refresh, push, "Try again").
  Future<void> refresh() async {
    final gen = ++_generation;
    state = MyTicketsState(items: state.items, nextCursor: state.nextCursor, loaded: state.loaded, loading: true);
    try {
      final page = await ref.read(ticketsRepositoryProvider).mine();
      if (!ref.mounted || gen != _generation) return;
      state = MyTicketsState(items: page.items, nextCursor: page.nextCursor, loaded: true);
    } on Problem catch (p) {
      if (!ref.mounted || gen != _generation) return;
      state = MyTicketsState(items: state.items, nextCursor: state.nextCursor, loaded: state.loaded, error: p);
    }
  }

  /// Next page, when the list scrolls near its end.
  Future<void> loadMore() async {
    final cursor = state.nextCursor;
    if (cursor == null || state.loading || state.loadingMore) return;
    final gen = _generation;
    state = MyTicketsState(items: state.items, nextCursor: cursor, loaded: true, loadingMore: true);
    try {
      final page = await ref.read(ticketsRepositoryProvider).mine(cursor: cursor);
      if (!ref.mounted || gen != _generation) return;
      final seen = {for (final t in state.items) t.id};
      state = MyTicketsState(
        items: [...state.items, ...page.items.where((t) => !seen.contains(t.id))],
        nextCursor: page.nextCursor,
        loaded: true,
      );
    } on Problem catch (p) {
      if (!ref.mounted || gen != _generation) return;
      state = MyTicketsState(items: state.items, nextCursor: cursor, loaded: true, error: p);
    }
  }
}

/// The detail screen shows its own "Try again"; no automatic retries.
Duration? _noRetry(int retryCount, Object error) => null;

/// `GET /tickets/{id}` for the detail screen.
@Riverpod(retry: _noRetry)
Future<TicketDetail> ticketDetail(Ref ref, String ticketId) => ref.watch(ticketsRepositoryProvider).detail(ticketId);
