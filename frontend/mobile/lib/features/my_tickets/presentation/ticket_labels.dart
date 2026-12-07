import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/report_messages.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

/// Shared texts of the My reports screens.
abstract final class TicketLabels {
  /// Category name for [categoryId] from the loaded list, or a generic label.
  static String category(AppLocalizations l10n, List<CivicCategory>? categories, int categoryId) {
    for (final c in categories ?? const <CivicCategory>[]) {
      if (c.id == categoryId) return ReportMessages.category(l10n, c);
    }
    return l10n.ticketsCategoryUnknown;
  }

  static String categoryCode(List<CivicCategory>? categories, int categoryId) {
    for (final c in categories ?? const <CivicCategory>[]) {
      if (c.id == categoryId) return c.code;
    }
    return '';
  }

  /// "just now", "5 min ago", "3 h ago", "2 d ago", then the date.
  static String relative(BuildContext context, DateTime at, DateTime now) {
    final l10n = AppLocalizations.of(context);
    final d = now.difference(at);
    if (d.inMinutes < 1) return l10n.ticketsJustNow;
    if (d.inHours < 1) return l10n.ticketsMinutesAgo(d.inMinutes);
    if (d.inDays < 1) return l10n.ticketsHoursAgo(d.inHours);
    if (d.inDays < 7) return l10n.ticketsDaysAgo(d.inDays);
    return DateFormat.yMMMd(Localizations.localeOf(context).toLanguageTag()).format(at.toLocal());
  }

  /// Full local date and time (history timeline).
  static String dateTime(BuildContext context, DateTime at) =>
      DateFormat.yMMMd(Localizations.localeOf(context).toLanguageTag()).add_Hm().format(at.toLocal());
}
