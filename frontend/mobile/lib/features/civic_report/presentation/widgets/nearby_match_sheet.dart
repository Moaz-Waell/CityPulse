import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/report_messages.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// The citizen's answer to the nearby sheet. [sos]: the SOS bar was tapped
/// (no answer; the caller opens SOS).
enum NearbyChoice { upvote, different, sos }

/// R4: "Same issue reported nearby — upvote?" Photo (placeholder when `null`
/// or broken), status badge, distance + upvotes, then **Upvote this report**
/// or **It's a different problem** (which explains the worker may still add
/// it to the nearby report). The modal barrier covers the screen's SOS bar,
/// so the sheet ends with its own (D6-3: SOS is always reachable).
class NearbyMatchSheet extends StatelessWidget {
  const new({required this.match, super.key});

  final NearbyMatch match;

  static Future<NearbyChoice?> show(BuildContext context, NearbyMatch match) => showModalBottomSheet<NearbyChoice>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (context) => NearbyMatchSheet(match: match),
  );

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final url = match.photoUrl;
    final placeholder = ColoredBox(
      key: const Key('nearby.placeholder'),
      color: c.surfaceSunken,
      child: Center(
        child: Icon(PhosphorIconsRegular.image, size: CpSpace.s10, color: c.textMuted),
      ),
    );
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Flexible(
          child: SingleChildScrollView(
            padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s0, CpSpace.s4, CpSpace.s4),
            child: Column(
              key: const Key('nearby.sheet'),
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(l10n.reportNearbyTitle, style: CpText.of(CpType.h2).copyWith(color: c.text)),
                const SizedBox(height: CpSpace.s3),
                ClipRRect(
                  borderRadius: BorderRadius.circular(CpRadius.md),
                  child: AspectRatio(
                    aspectRatio: 16 / 9,
                    child: url == null
                        ? placeholder
                        : Image.network(url, fit: BoxFit.cover, errorBuilder: (context, error, stack) => placeholder),
                  ),
                ),
                const SizedBox(height: CpSpace.s3),
                Row(
                  children: [
                    CpStatusBadge(ReportMessages.ticketStatus(match.status)),
                    const SizedBox(width: CpSpace.s2),
                    Expanded(
                      child: Text(
                        l10n.reportNearbyDistance(match.distanceM.round(), l10n.ticketsUpvotes(match.upvoteCount)),
                        key: const Key('nearby.distance'),
                        style: CpText.of(CpType.body).copyWith(color: c.textMuted),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: CpSpace.s2),
                Text(l10n.reportNearbyBody, style: CpText.of(CpType.body).copyWith(color: c.text)),
                const SizedBox(height: CpSpace.s4),
                CpButton(
                  key: const Key('nearby.upvote'),
                  label: l10n.reportNearbyUpvote,
                  icon: PhosphorIconsRegular.arrowFatUp,
                  expand: true,
                  onPressed: () => Navigator.of(context).pop(NearbyChoice.upvote),
                ),
                const SizedBox(height: CpSpace.s2),
                CpButton(
                  key: const Key('nearby.different'),
                  label: l10n.reportNearbyDifferent,
                  variant: CpButtonVariant.secondary,
                  expand: true,
                  onPressed: () => Navigator.of(context).pop(NearbyChoice.different),
                ),
                const SizedBox(height: CpSpace.s2),
                Text(l10n.reportNearbyDifferentHelp, style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
              ],
            ),
          ),
        ),
        SafeArea(
          top: false,
          child: CpSosBar(key: const Key('nearby.sos'), onPressed: () => Navigator.of(context).pop(NearbyChoice.sos)),
        ),
      ],
    );
  }
}
