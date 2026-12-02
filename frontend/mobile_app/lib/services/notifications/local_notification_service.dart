import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:mobile_app/core/utils/text_utils.dart';

class LocalNotificationService {
  final FlutterLocalNotificationsPlugin _notificationsPlugin = FlutterLocalNotificationsPlugin();
  bool _isInitialized = false;
  void Function(String? payload)? onNotificationTapped;

  LocalNotificationService({this.onNotificationTapped});

  Future<void> initialize() async {
    if (_isInitialized) return;

    try {
      const androidSettings = AndroidInitializationSettings('@mipmap/ic_launcher');
      const iosSettings = DarwinInitializationSettings(
        requestAlertPermission: true,
        requestBadgePermission: true,
        requestSoundPermission: true,
      );

      const initSettings = InitializationSettings(
        android: androidSettings,
        iOS: iosSettings,
      );

      await _notificationsPlugin.initialize(
        initSettings,
        onDidReceiveNotificationResponse: (NotificationResponse response) {
          final payload = response.payload;
          if (onNotificationTapped != null) {
            onNotificationTapped!(payload);
          }
        },
      );

      _isInitialized = true;
    } catch (e) {
      if (kDebugMode) {
        debugPrint('LocalNotificationService init notice (graceful desktop/test fallback): $e');
      }
    }
  }

  Future<void> showNotification({
    required int id,
    required String title,
    required String body,
    String? payload,
  }) async {
    try {
      const androidDetails = AndroidNotificationDetails(
        'regforge_notifications',
        'RegForge Notifications',
        channelDescription: 'Updates for documentation generation, codebase analysis, and GitHub commits.',
        importance: Importance.high,
        priority: Priority.high,
        icon: '@mipmap/ic_launcher',
      );

      const iosDetails = DarwinNotificationDetails(
        presentAlert: true,
        presentBadge: true,
        presentSound: true,
      );

      const notificationDetails = NotificationDetails(
        android: androidDetails,
        iOS: iosDetails,
      );

      await _notificationsPlugin.show(
        id,
        title,
        body,
        notificationDetails,
        payload: payload,
      );
    } catch (e) {
      if (kDebugMode) {
        debugPrint('LocalNotificationService: Failed to display notification: $e');
      }
    }
  }

  Future<void> showDocumentationReadyNotification({
    required String repositoryName,
    required String commitSha,
    required int projectId,
    required int versionId,
  }) async {
    final title = 'RegForge Documentation Ready';
    final body =
        'Your documentation for $repositoryName has been generated successfully for commit ${TextUtils.shortSha(commitSha)}.';
    final payload = '/documentations/project/$projectId/version/$versionId';

    await showNotification(
      id: versionId,
      title: title,
      body: body,
      payload: payload,
    );
  }
}
