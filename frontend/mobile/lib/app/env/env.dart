/// Build-time configuration, injected with
/// `flutter run|build --dart-define-from-file=env/<flavor>.json`.
///
/// Never hard-code URLs elsewhere (CLAUDE.md §7.2). There are no map tokens
/// and no secrets in these values.
abstract final class Env {
  static const String flavor = String.fromEnvironment('APP_FLAVOR', defaultValue: 'local');

  static const String apiBaseUrl = String.fromEnvironment('API_BASE_URL', defaultValue: 'http://localhost:8080');

  static const String wsBaseUrl = String.fromEnvironment('WS_BASE_URL', defaultValue: 'ws://localhost:8080');

  /// OpenFreeMap `liberty` style (ADR-012). Public, not a secret.
  static const String mapStyleUrl = String.fromEnvironment('MAP_STYLE_URL', defaultValue: 'https://tiles.openfreemap.org/styles/liberty');
}
