import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Field crew shell placeholder (work orders arrive in a later phase).
class CrewHomeScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.crewTitle),
        actions: [
          IconButton(
            tooltip: l10n.signOut,
            icon: const Icon(PhosphorIconsRegular.signOut),
            onPressed: () => ref.read(sessionControllerProvider.notifier).signOut(),
          ),
        ],
      ),
      body: Center(
        child: CpEmptyState(icon: PhosphorIconsRegular.wrench, title: l10n.crewTitle, help: l10n.crewBody),
      ),
    );
  }
}
