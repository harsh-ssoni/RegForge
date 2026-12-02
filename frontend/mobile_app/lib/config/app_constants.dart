class AppConstants {
  AppConstants._();

  static const String appName = 'RegForge';
  static const String appTagline = 'AI DevOps & Repository Intelligence';

  // Session & Cookie keys matching FastAPI backend
  static const String sessionCookieName = 'regforge_session';
  static const String oauthStateCookieName = 'github_oauth_state';
  static const String secureStorageSessionKey = 'regforge_session_id';
  static const String secureStorageUserKey = 'regforge_cached_user';

  // Network Timeouts
  static const Duration connectTimeout = Duration(seconds: 15);
  static const Duration receiveTimeout = Duration(seconds: 20);
  static const Duration sendTimeout = Duration(seconds: 15);

  // Polling Intervals
  static const Duration documentationPollingInterval = Duration(seconds: 4);

  // Storage / Preferences Keys
  static const String readNotificationsKey = 'regforge_read_notification_ids';
}

