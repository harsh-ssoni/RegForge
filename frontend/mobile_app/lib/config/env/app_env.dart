import 'package:flutter/foundation.dart';

/// Build-time environment for the RegForge mobile app.
///
/// Values are injected with `--dart-define-from-file`, one JSON profile per
/// target (see `env_profiles/*.example.json`):
///
///   flutter run --dart-define-from-file=env_profiles/emulator.json   # Android emulator
///   flutter run --dart-define-from-file=env_profiles/device.json     # phone on LAN/ngrok
///   flutter build apk --dart-define-from-file=env_profiles/production.json
///
/// Nothing is read from a bundled `.env` asset, so a fresh clone always
/// builds; without a profile the app falls back to safe local defaults.
class AppEnv {
  AppEnv._();

  static const String _apiBaseUrl = String.fromEnvironment('API_BASE_URL');
  static const String _webAppUrl = String.fromEnvironment('WEB_APP_URL');
  static const String environment =
      String.fromEnvironment('ENVIRONMENT', defaultValue: 'development');

  static bool get isProduction => environment == 'production';

  /// API base URL without a trailing slash.
  ///
  /// Default: the Android emulator reaches the host machine through
  /// 10.0.2.2; every other local target uses 127.0.0.1.
  static String get apiBaseUrl {
    if (_apiBaseUrl.isNotEmpty) return _stripSlash(_apiBaseUrl);
    final isAndroid = !kIsWeb && defaultTargetPlatform == TargetPlatform.android;
    return isAndroid ? 'http://10.0.2.2:8001' : 'http://127.0.0.1:8001';
  }

  static String get webAppUrl {
    if (_webAppUrl.isNotEmpty) return _stripSlash(_webAppUrl);
    final isAndroid = !kIsWeb && defaultTargetPlatform == TargetPlatform.android;
    return isAndroid ? 'http://10.0.2.2:3000' : 'http://127.0.0.1:3000';
  }

  static String _stripSlash(String value) =>
      value.endsWith('/') ? value.substring(0, value.length - 1) : value;
}
