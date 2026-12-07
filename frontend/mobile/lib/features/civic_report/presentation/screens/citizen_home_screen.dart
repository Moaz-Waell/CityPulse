import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Citizen home: "Report a problem" and "My reports" (P3-03); `CpSosBar` is
/// pinned at the bottom of every citizen screen (D6-3). Notifications and
/// profile come in later phases.
class CitizenHomeScreen extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.homeTitle),
        actions: [
          IconButton(
            tooltip: l10n.signOut,
            icon: const Icon(PhosphorIconsRegular.signOut),
            onPressed: () => ref.read(sessionControllerProvider.notifier).signOut(),
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsetsDirectional.all(CpSpace.s4),
          children: [
            Text(l10n.reportHomeIntro, style: CpText.of(CpType.bodyLg).copyWith(color: CpSemanticColors.of(context).text)),
            const SizedBox(height: CpSpace.s4),
            CpButton(
              key: const Key('home.report'),
              label: l10n.reportHomeReport,
              icon: PhosphorIconsRegular.camera,
              expand: true,
              onPressed: () {
                ref.read(reportFlowControllerProvider.notifier).start();
                unawaited(context.push(Routes.report));
              },
            ),
            const SizedBox(height: CpSpace.s3),
            CpButton(
              key: const Key('home.myReports'),
              label: l10n.reportHomeMyReports,
              icon: PhosphorIconsRegular.listBullets,
              variant: CpButtonVariant.secondary,
              expand: true,
              onPressed: () => unawaited(context.push(Routes.tickets)),
            ),
          ],
        ),
      ),
      bottomNavigationBar: SafeArea(child: CpSosBar(onPressed: () => context.push(Routes.sos))),
    );
  }
}
