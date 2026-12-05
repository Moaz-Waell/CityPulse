import 'package:citypulse_mobile/app/app.dart';
import 'package:citypulse_mobile/core/notifications/push_bootstrap.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

/// Bootstrap: env (compile-time, see `app/env/env.dart`), optional Firebase,
/// then the Riverpod scope.
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await initPush();
  runApp(const ProviderScope(child: CityPulseApp()));
}
