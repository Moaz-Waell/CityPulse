import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Toast tone: picks the leading icon and its colour.
enum CpToastTone { info, success, warning, error, emergency }

/// DESIGN_SYSTEM §6 `CpToast / Snackbar`: bottom of the screen, 4 s, at most
/// one at a time (a new toast replaces the current one). Emergency toasts
/// never auto-dismiss; they carry a "Dismiss" action instead.
abstract final class CpToast {
  static const duration = Duration(seconds: 4);

  /// Long enough to never time out while the screen is open.
  static const _sticky = Duration(days: 1);

  /// [actionLabel] + [onAction] add one action (e.g. "Open") to a
  /// non-emergency toast; the toast closes when it is tapped.
  static void show(
    BuildContext context,
    String message, {
    CpToastTone tone = CpToastTone.info,
    String? actionLabel,
    VoidCallback? onAction,
  }) {
    final messenger = ScaffoldMessenger.maybeOf(context);
    if (messenger == null) return;
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final emergency = tone == CpToastTone.emergency;
    final (IconData icon, Color iconColor) = switch (tone) {
      CpToastTone.info => (PhosphorIconsRegular.info, c.info),
      CpToastTone.success => (PhosphorIconsRegular.checkCircle, c.success),
      CpToastTone.warning => (PhosphorIconsRegular.warning, c.warning),
      CpToastTone.error => (PhosphorIconsRegular.warningCircle, c.danger),
      CpToastTone.emergency => (PhosphorIconsFill.siren, c.onEmergency),
    };
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          behavior: SnackBarBehavior.floating,
          duration: emergency ? _sticky : duration,
          backgroundColor: emergency ? c.emergency : c.text,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(CpRadius.md)),
          margin: const EdgeInsetsDirectional.all(CpSpace.s4),
          padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4, vertical: CpSpace.s3),
          content: Row(
            children: [
              Icon(icon, size: CpSize.iconMd, color: iconColor),
              const SizedBox(width: CpSpace.s3),
              Expanded(
                child: Text(message, style: CpText.of(CpType.body).copyWith(color: emergency ? c.onEmergency : c.textInverse)),
              ),
            ],
          ),
          action: emergency
              ? SnackBarAction(label: l10n.toastDismiss, textColor: c.onEmergency, onPressed: messenger.hideCurrentSnackBar)
              : actionLabel != null && onAction != null
              ? SnackBarAction(label: actionLabel, textColor: c.textInverse, onPressed: onAction)
              : null,
        ),
      );
  }
}
