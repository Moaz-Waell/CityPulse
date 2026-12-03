import 'package:material_ui/material_ui.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'app_settings.g.dart';

/// Theme mode. Citizen default = follow system (DESIGN_SYSTEM §2.3); the
/// crew "light by default" rule is applied in P1+ when the crew shell exists.
@Riverpod(keepAlive: true)
class AppThemeMode extends _$AppThemeMode {
  @override
  ThemeMode build() => ThemeMode.system;

  // ignore: use_setters_to_change_properties, Riverpod notifier actions are methods by convention.
  void set(ThemeMode mode) => state = mode;
}

/// App locale override. `null` = follow the device.
@Riverpod(keepAlive: true)
class AppLocale extends _$AppLocale {
  @override
  Locale? build() => null;

  // ignore: use_setters_to_change_properties, Riverpod notifier actions are methods by convention.
  void set(Locale? locale) => state = locale;
}
