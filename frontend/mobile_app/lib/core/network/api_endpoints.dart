class ApiEndpoints {
  ApiEndpoints._();

  // Auth
  static const String githubLogin = '/api/auth/github/login';
  static const String githubCallback = '/api/auth/github/callback';
  static const String logout = '/api/auth/logout';
  static const String currentUser = '/api/users/me';

  // Overview / Dashboard
  static const String overviewTelemetry = '/api/overview/telemetry';

  // GitHub
  static const String githubAppInfo = '/api/github/app-info';
  static const String githubRepositories = '/api/github/repositories';

  // Projects
  static const String projects = '/api/projects/';
  static String projectAnalyze(int projectId) => '/api/projects/$projectId/analyze';
  static String projectAnalysis(int projectId, int analysisId) => '/api/projects/$projectId/analysis/$analysisId';
  static String projectActionToken(int projectId) => '/api/projects/$projectId/action-token';

  // Documentation
  static const String documentationCatalog = '/api/documentation/catalog';
  static String generateDocumentation(int projectId, int analysisId) =>
      '/api/projects/$projectId/analysis/$analysisId/documentation/generate';
  static String documentationStatus(int projectId) => '/api/projects/$projectId/documentation/status';
  static String projectDocumentationVersions(int projectId) => '/api/projects/$projectId/documentation/versions';
  static String projectDocumentationVersion(int projectId, int versionId) =>
      '/api/projects/$projectId/documentation/versions/$versionId';
  static String commitDocumentationVersion(int projectId, int versionId) =>
      '/api/projects/$projectId/documentation/versions/$versionId/commit';
  static String catalogHistoricalVersion(int docId, int versionId) =>
      '/api/documentation/$docId/versions/$versionId';

  // Notifications (server feed + FCM device registration)
  static const String notifications = '/api/notifications';
  static String notificationRead(int id) => '/api/notifications/$id/read';
  static const String notificationsReadAll = '/api/notifications/read-all';
  static const String notificationDevices = '/api/notifications/devices';
  static const String notificationDevicesUnregister = '/api/notifications/devices/unregister';

  // Monitoring
  static const String monitoringStatus = '/api/monitoring/status';
}
