import 'dart:convert';
import 'dart:ui' show Color;

import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

/// Visual + audio identity of one kind of RegForge notification.
///
/// On Android 8+ the sound belongs to the *channel* and can't be changed
/// after the channel exists, so each kind has its own channel. The backend
/// sends FCM messages with the same channel id, sound, icon and colour, so
/// notifications look and sound identical whether the app was closed (shown
/// by Android) or open (shown here).
class NotificationStyle {
  final AndroidNotificationChannel channel;
  final String largeIcon; // drawable shown on the right of the notification
  final Color color; // tint for the small icon / app name

  const NotificationStyle(this.channel, this.largeIcon, this.color);
}

const String smallIcon = 'ic_stat_regforge';

const NotificationStyle readyStyle = NotificationStyle(
  AndroidNotificationChannel(
    'regforge_ready',
    'Documentation ready',
    description: 'Plays a chime when RegForge finishes generating documentation.',
    importance: Importance.high,
    playSound: true,
    sound: RawResourceAndroidNotificationSound('regforge_ready'),
  ),
  'notif_status_ready',
  Color(0xFF16A34A),
);

const NotificationStyle failedStyle = NotificationStyle(
  AndroidNotificationChannel(
    'regforge_failed',
    'Documentation failed',
    description: 'Alerts when RegForge could not generate documentation.',
    importance: Importance.high,
    playSound: true,
    sound: RawResourceAndroidNotificationSound('regforge_failed'),
  ),
  'notif_status_failed',
  Color(0xFFD94A4A),
);

/// Channel used before per-kind channels existed (no custom sound).
const String _legacyChannelId = 'regforge_documentation';

NotificationStyle styleForType(String? type) =>
    type == 'documentation_failed' ? failedStyle : readyStyle;

/// Wraps flutter_local_notifications: channel setup, foreground display,
/// and tap callbacks. The payload is a JSON object of the FCM data fields.
class LocalNotificationService {
  final FlutterLocalNotificationsPlugin _plugin = FlutterLocalNotificationsPlugin();
  bool _initialized = false;

  /// Called with the decoded payload when a notification shown by this
  /// service is tapped while the app process is alive.
  void Function(Map<String, dynamic> data)? onTap;

  bool get isSupportedPlatform =>
      !kIsWeb &&
      (defaultTargetPlatform == TargetPlatform.android || defaultTargetPlatform == TargetPlatform.iOS);

  Future<void> initialize() async {
    if (_initialized || !isSupportedPlatform) return;
    try {
      const settings = InitializationSettings(
        android: AndroidInitializationSettings(smallIcon),
        // Permission is requested by firebase_messaging, not at init.
        iOS: DarwinInitializationSettings(
          requestAlertPermission: false,
          requestBadgePermission: false,
          requestSoundPermission: false,
        ),
      );
      await _plugin.initialize(
        settings,
        onDidReceiveNotificationResponse: (response) => _dispatch(response.payload),
      );
      final android = _plugin.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();
      if (android != null) {
        await android.createNotificationChannel(readyStyle.channel);
        await android.createNotificationChannel(failedStyle.channel);
        await android.deleteNotificationChannel(_legacyChannelId);
      }
      _initialized = true;
    } catch (e) {
      debugPrint('LocalNotificationService: init failed: $e');
    }
  }

  /// Payload of a local notification that launched the app from terminated
  /// state (only possible for one shown while the app was in foreground and
  /// then the app was killed).
  Future<Map<String, dynamic>?> launchPayload() async {
    if (!isSupportedPlatform) return null;
    try {
      final details = await _plugin.getNotificationAppLaunchDetails();
      if (details?.didNotificationLaunchApp ?? false) {
        return decodePayload(details!.notificationResponse?.payload);
      }
    } catch (e) {
      debugPrint('LocalNotificationService: launch details unavailable: $e');
    }
    return null;
  }

  Future<void> show({
    required int id,
    required String title,
    required String body,
    required Map<String, dynamic> data,
    String? tag,
  }) async {
    if (!_initialized) return;
    final style = styleForType(data['type']?.toString());
    try {
      await _plugin.show(
        id,
        title,
        body,
        NotificationDetails(
          android: AndroidNotificationDetails(
            style.channel.id,
            style.channel.name,
            channelDescription: style.channel.description,
            importance: Importance.high,
            priority: Priority.high,
            visibility: NotificationVisibility.public,
            icon: smallIcon,
            color: style.color,
            largeIcon: DrawableResourceAndroidBitmap(style.largeIcon),
            styleInformation: BigTextStyleInformation(body),
            // Same tag as the FCM message => replaces instead of duplicating.
            tag: tag,
          ),
          iOS: const DarwinNotificationDetails(
            presentAlert: true,
            presentBadge: true,
            presentSound: true,
          ),
        ),
        payload: jsonEncode(data),
      );
    } catch (e) {
      debugPrint('LocalNotificationService: show failed: $e');
    }
  }

  void _dispatch(String? payload) {
    final data = decodePayload(payload);
    if (data != null) onTap?.call(data);
  }

  @visibleForTesting
  static Map<String, dynamic>? decodePayload(String? payload) {
    if (payload == null || payload.isEmpty) return null;
    try {
      final decoded = jsonDecode(payload);
      return decoded is Map<String, dynamic> ? decoded : null;
    } catch (_) {
      // Legacy payloads were bare route strings.
      return payload.startsWith('/') ? {'route': payload} : null;
    }
  }
}
