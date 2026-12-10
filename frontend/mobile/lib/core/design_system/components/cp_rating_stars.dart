import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// DESIGN_SYSTEM §6 `CpRatingStars`: two rows, "Response speed" and
/// "Repair quality", 1–5, 40 dp amber stars, labels under 1 and 5. Both are
/// required: with [showErrors] an unset row says so under its stars.
class CpRatingStars extends StatelessWidget {
  const new({
    required this.speed,
    required this.quality,
    required this.onSpeed,
    required this.onQuality,
    this.showErrors = false,
    this.enabled = true,
    super.key,
  });

  final int? speed;
  final int? quality;
  final ValueChanged<int> onSpeed;
  final ValueChanged<int> onQuality;
  final bool showErrors;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        CpStarRow(
          key: const Key('rating.speed'),
          label: l10n.ratingSpeed,
          lowLabel: l10n.ratingVerySlow,
          highLabel: l10n.ratingVeryFast,
          value: speed,
          onChanged: enabled ? onSpeed : null,
          showError: showErrors && speed == null,
        ),
        const SizedBox(height: CpSpace.s4),
        CpStarRow(
          key: const Key('rating.quality'),
          label: l10n.ratingQuality,
          lowLabel: l10n.ratingVeryPoor,
          highLabel: l10n.ratingExcellent,
          value: quality,
          onChanged: enabled ? onQuality : null,
          showError: showErrors && quality == null,
        ),
      ],
    );
  }
}

/// One labelled row of five 40 dp stars (48 dp touch targets).
class CpStarRow extends StatelessWidget {
  const new({
    required this.label,
    required this.lowLabel,
    required this.highLabel,
    required this.value,
    required this.onChanged,
    this.showError = false,
    super.key,
  });

  static const double starSize = CpSpace.s10;

  final String label;
  final String lowLabel;
  final String highLabel;
  final int? value;
  final ValueChanged<int>? onChanged;
  final bool showError;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final caption = CpText.of(CpType.caption).copyWith(color: c.textMuted);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: CpText.of(CpType.label).copyWith(color: c.text)),
        const SizedBox(height: CpSpace.s1),
        Semantics(
          container: true,
          label: label,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              for (var i = 1; i <= 5; i++)
                Semantics(
                  button: true,
                  selected: value != null && i <= value!,
                  label: l10n.ratingStars(i),
                  excludeSemantics: true,
                  child: InkResponse(
                    key: Key('star.$i'),
                    onTap: onChanged == null ? null : () => onChanged!(i),
                    radius: CpSpace.s6,
                    child: SizedBox.square(
                      dimension: CpSize.touchTargetMobile,
                      child: Center(
                        child: Icon(
                          value != null && i <= value! ? PhosphorIconsFill.star : PhosphorIconsRegular.star,
                          size: starSize,
                          color: value != null && i <= value! ? CpDataviz.ratingStar : c.textMuted,
                        ),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
        SizedBox(
          width: CpSize.touchTargetMobile * 5,
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(lowLabel, style: caption),
              Text(highLabel, style: caption),
            ],
          ),
        ),
        if (showError)
          Padding(
            padding: const EdgeInsetsDirectional.only(top: CpSpace.s1),
            child: Text(l10n.ratingRequired, style: caption.copyWith(color: c.danger)),
          ),
      ],
    );
  }
}
