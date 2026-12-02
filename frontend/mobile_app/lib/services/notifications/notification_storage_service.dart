import 'dart:convert';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/models/notification/app_notification_model.dart';
import 'package:shared_preferences/shared_preferences.dart';

class NotificationStorageService {
  static const String _customNotificationsKey = 'regforge_custom_notifications';

  Future<Set<String>> getReadNotificationIds() async {
    final prefs = await SharedPreferences.getInstance();
    final list = prefs.getStringList(AppConstants.readNotificationsKey) ?? [];
    return list.toSet();
  }

  Future<void> markNotificationAsRead(String id) async {
    final prefs = await SharedPreferences.getInstance();
    final list = prefs.getStringList(AppConstants.readNotificationsKey) ?? [];
    final set = list.toSet()..add(id);
    await prefs.setStringList(AppConstants.readNotificationsKey, set.toList());
  }

  Future<void> markAllAsRead(List<String> ids) async {
    final prefs = await SharedPreferences.getInstance();
    final list = prefs.getStringList(AppConstants.readNotificationsKey) ?? [];
    final set = list.toSet()..addAll(ids);
    await prefs.setStringList(AppConstants.readNotificationsKey, set.toList());
  }

  Future<List<AppNotificationModel>> getCustomNotifications() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_customNotificationsKey);
    if (raw == null || raw.isEmpty) return [];

    try {
      final list = jsonDecode(raw) as List<dynamic>;
      return list
          .map((item) => AppNotificationModel.fromJson(item as Map<String, dynamic>))
          .toList();
    } catch (_) {
      return [];
    }
  }

  Future<void> saveCustomNotification(AppNotificationModel notification) async {
    final prefs = await SharedPreferences.getInstance();
    final existing = await getCustomNotifications();
    final updated = [notification, ...existing.where((n) => n.id != notification.id)];

    // Cap at 50 local notifications
    final capped = updated.take(50).toList();
    final jsonStr = jsonEncode(capped.map((n) => n.toJson()).toList());
    await prefs.setString(_customNotificationsKey, jsonStr);
  }

  Future<void> clearAll() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(AppConstants.readNotificationsKey);
    await prefs.remove(_customNotificationsKey);
  }
}
