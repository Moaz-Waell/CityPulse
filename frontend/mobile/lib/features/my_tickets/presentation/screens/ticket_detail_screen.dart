import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_map.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_map_pin.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/categories_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/report_messages.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/controllers/my_tickets_controller.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/ticket_labels.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/widgets/ticket_feedback_panel.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:maplibre_gl/maplibre_gl.dart' show LatLng;
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// The map snapshot under the ticket pin. Tests override it (no platform view).
final ticketMapBuilderProvider = Provider<Widget Function(BuildContext context, ReportLocation location)>(
  (ref) =>
      (context, location) => IgnorePointer(child: CpMap(center: LatLng(location.lat, location.lng), zoom: 16)),
);

/// `/tickets/:ticketId` (P3-03 R8): photos (swipe), status, map + pin,
/// landmark, upvotes, history. A storage `403` on a photo refetches the
/// detail once (fresh presigned URLs); `404 TICKET_NOT_FOUND` → not-found.
/// P5-04: before/after once a `COMPLETION` photo exists, the reporter's
/// Confirm & rate / Dispute (or the upvoter's "following" note), and a
/// reload on a foreground `TICKET_*` push for this ticket.
class TicketDetailScreen extends ConsumerStatefulWidget {
  const new({required this.ticketId, super.key});

  final String ticketId;

  @override
  ConsumerState<TicketDetailScreen> createState() => _TicketDetailScreenState();
}

class _TicketDetailScreenState extends ConsumerState<TicketDetailScreen> {
  bool _refetchedForPhotos = false;

  void _photoFailed() {
    if (_refetchedForPhotos) return;
    _refetchedForPhotos = true;
    // After this frame: a photo's errorBuilder runs during build.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) ref.invalidate(ticketDetailProvider(widget.ticketId));
    });
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final detail = ref.watch(ticketDetailProvider(widget.ticketId));
    ref.listen(pushEventsProvider, (_, next) {
      final event = next.value;
      if (event != null && event.isTicket && event.ticketId == widget.ticketId) ref.invalidate(ticketDetailProvider(widget.ticketId));
    });

    final body = switch (detail) {
      AsyncValue(:final value?) => _Detail(detail: value, onPhotoFailed: _photoFailed),
      AsyncError(:final error) when error is Problem && (error.code == CivicProblemCodes.ticketNotFound || error.status == 404) => Center(
        child: CpEmptyState(
          key: const Key('ticket.notFound'),
          icon: PhosphorIconsRegular.magnifyingGlass,
          title: l10n.ticketsNotFoundTitle,
          help: l10n.ticketsNotFoundHelp,
          actionLabel: l10n.ticketsBackToList,
          onAction: () => context.go(Routes.tickets),
        ),
      ),
      AsyncError(:final error) => Center(
        child: CpErrorState(
          key: const Key('ticket.error'),
          title: error is Problem ? ProblemMapper.message(l10n, error) : l10n.errorUnexpected,
          retryable: true,
          onRetry: () => ref.invalidate(ticketDetailProvider(widget.ticketId)),
        ),
      ),
      _ => const Center(child: CircularProgressIndicator()),
    };

    return Scaffold(
      appBar: AppBar(
        title: Text(detail.value == null ? l10n.ticketsDetailTitle : detail.value!.summary.ref),
        leading: IconButton(
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          icon: const Icon(PhosphorIconsRegular.arrowLeft),
          onPressed: () => context.canPop() ? context.pop() : context.go(Routes.tickets),
        ),
      ),
      body: SafeArea(child: body),
      bottomNavigationBar: SafeArea(child: CpSosBar(onPressed: () => context.push(Routes.sos))),
    );
  }
}

class _Detail extends ConsumerWidget {
  const new({required this.detail, required this.onPhotoFailed});

  final TicketDetail detail;
  final VoidCallback onPhotoFailed;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final t = detail.summary;
    final categories = ref.watch(civicCategoriesProvider).value;
    final status = ReportMessages.ticketStatus(t.status);
    final photos = detail.photos;
    final pair = beforeAfter(photos);
    final map = ref.watch(ticketMapBuilderProvider);

    return ListView(
      padding: const EdgeInsetsDirectional.all(CpSpace.s4),
      children: [
        if (pair != null)
          TicketBeforeAfter(pair: pair, onImageError: onPhotoFailed)
        else if (photos.isNotEmpty)
          ClipRRect(
            borderRadius: BorderRadius.circular(CpRadius.md),
            child: AspectRatio(
              aspectRatio: 4 / 3,
              child: PageView.builder(
                key: const Key('ticket.photos'),
                itemCount: photos.length,
                itemBuilder: (context, i) => Image.network(
                  photos[i].url,
                  fit: BoxFit.cover,
                  errorBuilder: (context, error, stack) {
                    // Expired presigned URL (storage 403): fresh URLs, once.
                    onPhotoFailed();
                    return ColoredBox(
                      color: c.surfaceSunken,
                      child: Center(
                        child: Icon(PhosphorIconsRegular.image, size: CpSpace.s10, color: c.textMuted),
                      ),
                    );
                  },
                ),
              ),
            ),
          ),
        if (pair == null && photos.length > 1)
          Padding(
            padding: const EdgeInsetsDirectional.only(top: CpSpace.s1),
            child: Text(l10n.ticketsPhotoSwipe(photos.length), style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
          ),
        const SizedBox(height: CpSpace.s3),
        Text(TicketLabels.category(l10n, categories, t.categoryId), style: CpText.of(CpType.h2).copyWith(color: c.text)),
        const SizedBox(height: CpSpace.s2),
        Row(
          children: [
            CpStatusBadge(status, key: const Key('ticket.status')),
            const SizedBox(width: CpSpace.s2),
            Text(l10n.ticketsUpvotes(t.upvoteCount), style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
          ],
        ),
        if (canAct(detail) || isFollower(detail)) ...[const SizedBox(height: CpSpace.s3), TicketFeedbackPanel(detail: detail)],
        if (t.landmarkText != null) ...[
          const SizedBox(height: CpSpace.s3),
          Row(
            children: [
              Icon(PhosphorIconsRegular.mapPinLine, size: CpSize.iconMd, color: c.textMuted),
              const SizedBox(width: CpSpace.s2),
              Expanded(
                child: Text(t.landmarkText!, style: CpText.of(CpType.body).copyWith(color: c.text)),
              ),
            ],
          ),
        ],
        const SizedBox(height: CpSpace.s3),
        ClipRRect(
          borderRadius: BorderRadius.circular(CpRadius.md),
          child: SizedBox(
            height: CpSpace.s20 * 2,
            child: Stack(
              children: [
                Positioned.fill(child: map(context, t.location)),
                Center(child: CpMapPin.civic(group: CpPinGroup.forStatus(status))),
              ],
            ),
          ),
        ),
        const SizedBox(height: CpSpace.s4),
        Text(l10n.ticketsHistory, style: CpText.of(CpType.h3).copyWith(color: c.text)),
        const SizedBox(height: CpSpace.s2),
        for (final h in detail.history.reversed)
          Padding(
            padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s2),
            child: Row(
              children: [
                CpStatusBadge(ReportMessages.ticketStatus(h.toStatus)),
                const SizedBox(width: CpSpace.s2),
                Expanded(
                  child: Text(TicketLabels.dateTime(context, h.changedAt), style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
                ),
              ],
            ),
          ),
      ],
    );
  }
}
