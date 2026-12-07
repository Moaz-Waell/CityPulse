import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Every KYC screen: app bar + body + the SOS bar (always reachable, D6-3).
class KycScaffold extends StatelessWidget {
  const new({required this.title, required this.body, super.key, this.onClose, this.closeLabel});

  final String title;
  final Widget body;

  /// Shows a close (×) button that cancels the attempt.
  final VoidCallback? onClose;
  final String? closeLabel;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(title),
      leading: onClose == null ? null : IconButton(icon: const Icon(PhosphorIconsRegular.x), tooltip: closeLabel, onPressed: onClose),
    ),
    body: SafeArea(bottom: false, child: body),
    bottomNavigationBar: SafeArea(child: CpSosBar(onPressed: () => context.push(Routes.sos))),
  );
}
