import 'dart:ui' show PlatformDispatcher;

import 'package:citypulse_mobile/app/app_settings.dart';
import 'package:citypulse_mobile/app/router/app_router.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/core/notifications/push_registration.dart';
import 'package:citypulse_mobile/features/sos/presentation/controllers/sos_alert_controller.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

/// Root widget: `MaterialApp.router` + CpTheme light/dark + l10n (en, ar).
class CityPulseApp extends ConsumerWidget {
  const new({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(appRouterProvider);
    // Push (P2-05 R7): device registration follows the session; a tapped KYC notification opens its screen.
    ref
      ..listen(pushOpenedEventsProvider, (_, next) => next.value == null ? null : router.go(next.value!.route))
      // P5-04 R5: a foreground TICKET_RESOLVED shows a toast with "Open".
      ..listen(pushEventsProvider, (_, next) => showTicketResolvedNotice(router, next.value))
      // SOS (P4-05): a dispatcher call opens the alert's status screen, where the incoming-call sheet lives.
      ..listen(sosIncomingCallsProvider, (_, next) => openAlertOnIncomingCall(router, next));
    final locale = ref.watch(appLocaleProvider);
    final arabic = (locale ?? PlatformDispatcher.instance.locale).languageCode == 'ar';

    return MaterialApp.router(
      onGenerateTitle: (context) => AppLocalizations.of(context).appTitle,
      debugShowCheckedModeBanner: false,
      theme: CpTheme.light(arabic: arabic),
      darkTheme: CpTheme.dark(arabic: arabic),
      themeMode: ref.watch(appThemeModeProvider),
      locale: locale,
      supportedLocales: AppLocalizations.supportedLocales,
      // material_ui ships its own Material/Cupertino/Widgets delegates (Flutter 3.50 migration guide, step 2).
      localizationsDelegates: const [AppLocalizations.delegate, ...GlobalMaterialLocalizations.delegates],
      routerConfig: router,
    );
  }
}
