import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/categories_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/report_messages.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/controllers/my_tickets_controller.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/ticket_labels.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// "Now" for relative times (tests pin it).
final ticketsClockProvider = Provider<DateTime Function()>(
  (ref) =>
      () => DateTime.now().toUtc(),
);

/// `/tickets` (P3-03 R8): My reports, newest first, infinite scroll + pull
/// to refresh.
class MyTicketsScreen extends ConsumerStatefulWidget {
  const new({super.key});

  @override
  ConsumerState<MyTicketsScreen> createState() => _MyTicketsScreenState();
}

class _MyTicketsScreenState extends ConsumerState<MyTicketsScreen> {
  final _scroll = ScrollController();

  @override
  void initState() {
    super.initState();
    _scroll.addListener(_onScroll);
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  void _onScroll() {
    if (_scroll.position.extentAfter < CpSpace.s20 * 4) unawaited(ref.read(myTicketsControllerProvider.notifier).loadMore());
  }

  void _report() {
    ref.read(reportFlowControllerProvider.notifier).start();
    unawaited(context.push(Routes.report));
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final state = ref.watch(myTicketsControllerProvider);
    final categories = ref.watch(civicCategoriesProvider).value;
    final now = ref.watch(ticketsClockProvider)();
    final controller = ref.read(myTicketsControllerProvider.notifier);

    Widget body;
    if (!state.loaded && state.error != null) {
      body = Center(
        child: CpErrorState(
          key: const Key('tickets.error'),
          title: ProblemMapper.message(l10n, state.error!),
          retryable: true,
          onRetry: () => unawaited(controller.refresh()),
        ),
      );
    } else if (!state.loaded) {
      body = const Center(child: CircularProgressIndicator());
    } else if (state.isEmpty) {
      body = Center(
        child: CpEmptyState(
          key: const Key('tickets.empty'),
          icon: PhosphorIconsRegular.mapPinLine,
          title: l10n.emptyTicketsTitle,
          help: l10n.emptyTicketsHelp,
          actionLabel: l10n.emptyTicketsAction,
          onAction: _report,
        ),
      );
    } else {
      body = ListView.separated(
        key: const Key('tickets.list'),
        controller: _scroll,
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsetsDirectional.all(CpSpace.s4),
        itemCount: state.items.length + (state.hasMore || state.loadingMore ? 1 : 0),
        separatorBuilder: (context, index) => const SizedBox(height: CpSpace.s2),
        itemBuilder: (context, i) {
          if (i >= state.items.length) {
            return const Padding(
              padding: EdgeInsetsDirectional.all(CpSpace.s4),
              child: Center(child: CircularProgressIndicator()),
            );
          }
          final t = state.items[i];
          return TicketRow(
            ticket: t,
            category: TicketLabels.category(l10n, categories, t.categoryId),
            categoryCode: TicketLabels.categoryCode(categories, t.categoryId),
            now: now,
          );
        },
      );
    }

    return Scaffold(
      appBar: AppBar(title: Text(l10n.ticketsTitle)),
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: controller.refresh,
          child: body is ListView
              ? body
              : LayoutBuilder(
                  builder: (context, box) => SingleChildScrollView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    child: ConstrainedBox(
                      constraints: BoxConstraints(minHeight: box.maxHeight),
                      child: body,
                    ),
                  ),
                ),
        ),
      ),
      bottomNavigationBar: SafeArea(child: CpSosBar(onPressed: () => context.push(Routes.sos))),
    );
  }
}

/// One My reports row: category, `ticket_ref`, status badge, Reported /
/// Upvoted chip, relative time, upvotes.
class TicketRow extends StatelessWidget {
  const new({required this.ticket, required this.category, required this.categoryCode, required this.now, super.key});

  final TicketSummary ticket;
  final String category;
  final String categoryCode;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final upvoted = ticket.source == TicketSource.upvote;
    return Material(
      color: c.surfaceRaised,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(CpRadius.md),
        side: BorderSide(color: c.border),
      ),
      child: InkWell(
        key: Key('ticket.${ticket.id}'),
        borderRadius: BorderRadius.circular(CpRadius.md),
        onTap: () => context.push(Routes.ticket(ticket.id)),
        child: Padding(
          padding: const EdgeInsetsDirectional.all(CpSpace.s3),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(ReportMessages.categoryIcon(categoryCode), color: c.primary, size: CpSize.iconLg),
              const SizedBox(width: CpSpace.s3),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      category,
                      style: CpText.of(CpType.bodyLg).copyWith(color: c.text, fontWeight: CpText.weight(500)),
                    ),
                    const SizedBox(height: CpSpace.s0_5),
                    Text(ticket.ref, style: CpText.mono().copyWith(color: c.textMuted)),
                    const SizedBox(height: CpSpace.s2),
                    Wrap(
                      spacing: CpSpace.s2,
                      runSpacing: CpSpace.s1,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        CpStatusBadge(ReportMessages.ticketStatus(ticket.status)),
                        CpPill(
                          key: Key('ticket.source.${ticket.id}'),
                          foreground: upvoted ? c.primary : c.text,
                          background: upvoted ? c.primarySubtle : c.surfaceSunken,
                          icon: upvoted ? PhosphorIconsRegular.arrowFatUp : PhosphorIconsRegular.paperPlaneTilt,
                          label: upvoted ? l10n.ticketsUpvoted : l10n.ticketsReported,
                        ),
                      ],
                    ),
                    const SizedBox(height: CpSpace.s2),
                    Text(
                      '${TicketLabels.relative(context, ticket.createdAt, now)} · ${l10n.ticketsUpvotes(ticket.upvoteCount)}',
                      style: CpText.of(CpType.caption).copyWith(color: c.textMuted),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
