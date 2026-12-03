import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:material_ui/material_ui.dart';

/// DESIGN_SYSTEM §6 `CpButton` variants.
enum CpButtonVariant {
  /// Blue, filled. One per screen.
  primary,

  /// Outline `borderStrong`.
  secondary,

  /// Text only.
  ghost,

  /// Red outline. Pass `filled: true` only inside a confirm dialog.
  danger,

  /// SOS contexts only.
  emergency,
}

/// Token-driven button. Touch target ≥ 48 dp. While [loading], a spinner
/// replaces the icon and the label and width stay the same.
class CpButton extends StatelessWidget {
  const new({
    required this.label,
    required this.onPressed,
    super.key,
    this.variant = CpButtonVariant.primary,
    this.icon,
    this.loading = false,
    this.filled = false,
    this.expand = false,
  });

  final String label;
  final VoidCallback? onPressed;
  final CpButtonVariant variant;
  final IconData? icon;
  final bool loading;

  /// Only for [CpButtonVariant.danger] inside a confirm dialog.
  final bool filled;

  /// Stretch to the available width.
  final bool expand;

  bool get _enabled => onPressed != null && !loading;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final (Color bg, Color fg, Color? border) = switch (variant) {
      CpButtonVariant.primary => (c.primary, c.onPrimary, null),
      CpButtonVariant.secondary => (c.surface, c.text, c.borderStrong),
      CpButtonVariant.ghost => (c.bg.withValues(alpha: 0), c.primary, null),
      CpButtonVariant.danger when filled => (c.emergency, c.onEmergency, null),
      CpButtonVariant.danger => (c.surface, c.danger, c.danger),
      CpButtonVariant.emergency => (c.emergency, c.onEmergency, null),
    };
    final disabled = onPressed == null;
    final effectiveBg = disabled && bg.a > 0 ? c.surfaceSunken : bg;
    final effectiveFg = disabled ? c.textMuted : fg;
    final effectiveBorder = disabled && border != null ? c.border : border;

    final textStyle = CpText.of(CpType.bodyLg).copyWith(color: effectiveFg, fontWeight: CpText.weight(CpType.label.weight));

    Widget leading(Widget child) => SizedBox.square(
      dimension: CpSize.iconMd,
      child: Center(child: child),
    );
    final spinner = leading(CircularProgressIndicator(strokeWidth: 2, color: effectiveFg));

    final Widget content;
    if (icon != null) {
      content = Row(
        mainAxisSize: MainAxisSize.min,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          if (loading) spinner else leading(Icon(icon, size: CpSize.iconMd, color: effectiveFg)),
          const SizedBox(width: CpSpace.s2),
          Flexible(
            child: Text(label, style: textStyle, overflow: TextOverflow.ellipsis),
          ),
        ],
      );
    } else {
      // No icon: overlay the spinner so the width does not change.
      content = Stack(
        alignment: Alignment.center,
        children: [
          Opacity(
            opacity: loading ? 0 : 1,
            child: Text(label, style: textStyle, overflow: TextOverflow.ellipsis),
          ),
          if (loading) spinner,
        ],
      );
    }

    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(CpRadius.md),
      side: effectiveBorder == null ? BorderSide.none : BorderSide(color: effectiveBorder),
    );

    final button = Semantics(
      button: true,
      enabled: _enabled,
      label: label,
      excludeSemantics: true,
      child: Material(
        color: effectiveBg,
        shape: shape,
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: _enabled ? onPressed : null,
          customBorder: shape,
          focusColor: c.focusRing.withValues(alpha: 0.24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: CpSize.touchTargetMobile, minWidth: CpSize.touchTargetMobile),
            child: Padding(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4, vertical: CpSpace.s3),
              child: Center(widthFactor: expand ? null : 1, child: content),
            ),
          ),
        ),
      ),
    );

    return expand ? SizedBox(width: double.infinity, child: button) : button;
  }
}
