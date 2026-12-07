import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

/// DESIGN_SYSTEM §6 `CpReceiptTracker`: the civic submit result. Two steps,
/// "Sending…" (`QUEUED`) → the outcome ("Received" / "Added as upvote" /
/// "Not sent"), each with the shared receipt status vocabulary (§3.1:
/// icon + label + colour), and the receipt id in mono.
///
/// ```dart
/// CpReceiptTracker(status: CpStatus.queued, receiptId: '8ef9f280-…');
/// ```
class CpReceiptTracker extends StatelessWidget {
  const new({required this.status, required this.receiptId, super.key})
    : assert(
        status == CpStatus.queued || status == CpStatus.accepted || status == CpStatus.merged || status == CpStatus.failed,
        'CpReceiptTracker shows receipt states only',
      );

  /// One of [CpStatus.queued], [CpStatus.accepted], [CpStatus.merged], [CpStatus.failed].
  final CpStatus status;
  final String receiptId;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final colors = CpStatusColors.of(context);
    final done = status != CpStatus.queued;
    final queued = colors.status(CpStatus.queued);
    final result = colors.status(status);

    Widget dot(Color color, IconData icon, {required bool active}) => Container(
      width: CpSpace.s8,
      height: CpSpace.s8,
      decoration: BoxDecoration(shape: BoxShape.circle, color: active ? color : c.surfaceSunken),
      child: Icon(icon, size: CpSize.iconSm, color: active ? c.surface : c.textMuted),
    );

    return Semantics(
      container: true,
      liveRegion: true,
      label: status.label(l10n),
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: c.surfaceRaised,
          border: Border.all(color: c.border),
          borderRadius: BorderRadius.circular(CpRadius.lg),
        ),
        child: Padding(
          padding: const EdgeInsetsDirectional.all(CpSpace.s4),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  dot(queued.fg, CpStatus.queued.icon, active: true),
                  Expanded(
                    child: Padding(
                      padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s2),
                      child: Container(height: CpSpace.s0_5, color: done ? result.fg : c.border),
                    ),
                  ),
                  dot(result.fg, done ? status.icon : CpStatus.accepted.icon, active: done),
                ],
              ),
              const SizedBox(height: CpSpace.s3),
              Align(
                alignment: AlignmentDirectional.centerStart,
                child: CpStatusBadge(status, key: const Key('receipt.badge')),
              ),
              const SizedBox(height: CpSpace.s3),
              Text(l10n.receiptIdLabel, style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
              const SizedBox(height: CpSpace.s0_5),
              SelectableText(
                receiptId,
                key: const Key('receipt.id'),
                style: CpText.mono().copyWith(color: c.text),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
