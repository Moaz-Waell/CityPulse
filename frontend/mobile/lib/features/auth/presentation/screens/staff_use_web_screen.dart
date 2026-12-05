import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// DISPATCHER / MANAGER sessions land here: the mobile app is for citizens
/// and field crew only.
class StaffUseWebScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: CpEmptyState(
            icon: PhosphorIconsRegular.desktop,
            title: l10n.staffUseWebTitle,
            help: l10n.staffUseWebBody,
            actionLabel: l10n.signOut,
            onAction: () => ref.read(sessionControllerProvider.notifier).signOut(),
          ),
        ),
      ),
    );
  }
}
