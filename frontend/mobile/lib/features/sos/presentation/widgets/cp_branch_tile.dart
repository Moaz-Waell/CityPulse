import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_catalog.dart';
import 'package:citypulse_mobile/features/sos/presentation/sos_messages.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// SOS action height (P4-05 R7: ≥ 64 dp for every SOS action).
const double sosActionHeight = CpSpace.s16;

/// DESIGN_SYSTEM §6 `CpBranchTile`: branch-colour icon chip + name; tapping
/// opens the four sub-options.
class CpBranchTile extends StatelessWidget {
  const new({required this.branch, required this.onTap, super.key});

  final SosBranch branch;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final kind = SosMessages.branchKind(branch);
    final label = SosMessages.branch(l10n, branch);
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(CpRadius.md),
      side: BorderSide(color: c.border),
    );
    return Semantics(
      button: true,
      enabled: onTap != null,
      label: label,
      hint: l10n.sosBranchHint,
      excludeSemantics: true,
      child: Material(
        color: c.surface,
        shape: shape,
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          customBorder: shape,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: sosActionHeight),
            child: Padding(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4, vertical: CpSpace.s2),
              child: Row(
                children: [
                  Container(
                    width: CpSpace.s10,
                    height: CpSpace.s10,
                    decoration: BoxDecoration(color: kind.color, borderRadius: BorderRadius.circular(CpRadius.sm)),
                    child: Icon(kind.icon, color: c.onEmergency, size: CpSize.iconLg),
                  ),
                  const SizedBox(width: CpSpace.s3),
                  Expanded(
                    child: Text(label, style: CpText.of(CpType.h3).copyWith(color: c.text)),
                  ),
                  Icon(
                    Directionality.of(context) == TextDirection.rtl ? PhosphorIcons.caretLeft : PhosphorIcons.caretRight,
                    color: c.textMuted,
                    size: CpSize.iconMd,
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// The four sub-options of [branch] as large list rows; tapping one sends.
class SosSubTypeSheet extends StatelessWidget {
  const new({required this.branch, required this.onPick, super.key});

  final SosBranch branch;
  final ValueChanged<SosSubType> onPick;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final kind = SosMessages.branchKind(branch);
    return SafeArea(
      child: Padding(
        padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s4, CpSpace.s4, CpSpace.s2),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Icon(kind.icon, color: kind.color, size: CpSize.iconLg),
                const SizedBox(width: CpSpace.s2),
                Expanded(
                  child: Text(
                    '${SosMessages.branch(l10n, branch)} · ${l10n.sosSubTypeTitle}',
                    style: CpText.of(CpType.h2).copyWith(color: c.text),
                  ),
                ),
              ],
            ),
            const SizedBox(height: CpSpace.s3),
            for (final sub in branch.subTypes) ...[
              Semantics(
                button: true,
                label: SosMessages.subType(l10n, sub),
                excludeSemantics: true,
                child: Material(
                  color: c.surfaceSunken,
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(CpRadius.md)),
                  clipBehavior: Clip.antiAlias,
                  child: InkWell(
                    key: ValueKey('sos-subtype-${sub.wire}'),
                    onTap: () => onPick(sub),
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(minHeight: sosActionHeight),
                      child: Padding(
                        padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4),
                        child: Align(
                          alignment: AlignmentDirectional.centerStart,
                          child: Text(SosMessages.subType(l10n, sub), style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: CpSpace.s2),
            ],
          ],
        ),
      ),
    );
  }
}
