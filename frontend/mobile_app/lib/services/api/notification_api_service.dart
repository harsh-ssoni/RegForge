import 'package:mobile_app/core/network/api_endpoints.dart';
import 'package:mobile_app/core/network/dio_client.dart';
import 'package:mobile_app/models/notification/app_notification_model.dart';

class NotificationFeed {
  final List<AppNotificationModel> notifications;
  final int unreadCount;
  final bool pushEnabledOnServer;

  const NotificationFeed({
    required this.notifications,
    required this.unreadCount,
    required this.pushEnabledOnServer,
  });
}

class NotificationApiService {
  final DioClient _dioClient;

  NotificationApiService(this._dioClient);

  Future<NotificationFeed> list({int limit = 50}) async {
    final response = await _dioClient.get(
      ApiEndpoints.notifications,
      queryParameters: {'limit': limit},
    );
    final data = response.data as Map<String, dynamic>;
    final items = (data['notifications'] as List<dynamic>? ?? [])
        .whereType<Map<String, dynamic>>()
        .map(AppNotificationModel.fromJson)
        .toList();
    return NotificationFeed(
      notifications: items,
      unreadCount: data['unread_count'] as int? ?? items.where((n) => !n.isRead).length,
      pushEnabledOnServer: data['push_enabled'] as bool? ?? false,
    );
  }

  Future<void> markRead(int id) async {
    await _dioClient.post(ApiEndpoints.notificationRead(id));
  }

  Future<void> markAllRead() async {
    await _dioClient.post(ApiEndpoints.notificationsReadAll);
  }

  /// Registers this install's FCM token for the signed-in user.
  Future<bool> registerDevice({
    required String token,
    required String platform,
    String? appVersion,
  }) async {
    final response = await _dioClient.post(
      ApiEndpoints.notificationDevices,
      data: {'fcm_token': token, 'platform': platform, 'app_version': appVersion},
    );
    final data = response.data as Map<String, dynamic>? ?? const {};
    return data['push_enabled'] as bool? ?? false;
  }

  Future<void> unregisterDevice(String token) async {
    await _dioClient.post(
      ApiEndpoints.notificationDevicesUnregister,
      data: {'fcm_token': token},
    );
  }
}
