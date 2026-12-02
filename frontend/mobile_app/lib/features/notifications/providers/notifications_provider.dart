import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/features/dashboard/providers/dashboard_provider.dart';
import 'package:mobile_app/models/notification/app_notification_model.dart';
import 'package:mobile_app/services/api/overview_api_service.dart';
import 'package:mobile_app/services/notifications/local_notification_service.dart';
import 'package:mobile_app/services/notifications/notification_storage_service.dart';

final localNotificationServiceProvider = Provider<LocalNotificationService>((ref) {
  final service = LocalNotificationService();
  service.initialize();
  return service;
});

final notificationStorageServiceProvider = Provider<NotificationStorageService>((ref) {
  return NotificationStorageService();
});

class NotificationsState {
  final List<AppNotificationModel> notifications;
  final bool isLoading;
  final String? error;
  final String filter; // 'all' or 'unread'

  const NotificationsState({
    this.notifications = const [],
    this.isLoading = false,
    this.error,
    this.filter = 'all',
  });

  int get unreadCount => notifications.where((n) => !n.isRead).length;

  List<AppNotificationModel> get filteredNotifications {
    if (filter == 'unread') {
      return notifications.where((n) => !n.isRead).toList();
    }
    return notifications;
  }

  NotificationsState copyWith({
    List<AppNotificationModel>? notifications,
    bool? isLoading,
    String? error,
    String? filter,
  }) {
    return NotificationsState(
      notifications: notifications ?? this.notifications,
      isLoading: isLoading ?? this.isLoading,
      error: error,
      filter: filter ?? this.filter,
    );
  }
}

class NotificationsNotifier extends StateNotifier<NotificationsState> {
  final OverviewApiService _overviewApi;
  final NotificationStorageService _storageService;

  NotificationsNotifier(this._overviewApi, this._storageService)
      : super(const NotificationsState()) {
    load();
  }

  Future<void> load() async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final readIds = await _storageService.getReadNotificationIds();
      final customNotifications = await _storageService.getCustomNotifications();

      // Fetch backend telemetry activities to turn into notifications
      List<AppNotificationModel> serverNotifications = [];
      try {
        final telemetry = await _overviewApi.getTelemetry();
        serverNotifications = telemetry.recentActivities.map((act) {
          final isRead = readIds.contains(act.id);
          NotificationType type = NotificationType.general;
          if (act.task.toLowerCase().contains('documentation')) {
            type = NotificationType.documentationReady;
          } else if (act.task.toLowerCase().contains('analysis') ||
              act.task.toLowerCase().contains('index')) {
            type = NotificationType.analysisComplete;
          }

          return AppNotificationModel(
            id: act.id,
            title: act.name,
            description: act.task,
            timestamp: DateTime.now(),
            type: type,
            isRead: isRead,
          );
        }).toList();
      } catch (_) {
        // Fallback to local only
      }

      // Merge custom notifications and server notifications (deduplicating by id)
      final allMap = <String, AppNotificationModel>{};
      for (final n in customNotifications) {
        allMap[n.id] = n.copyWith(isRead: readIds.contains(n.id) || n.isRead);
      }
      for (final n in serverNotifications) {
        if (!allMap.containsKey(n.id)) {
          allMap[n.id] = n;
        }
      }

      final combined = allMap.values.toList()
        ..sort((a, b) => b.timestamp.compareTo(a.timestamp));

      state = state.copyWith(notifications: combined, isLoading: false);
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        error: 'Failed to load notifications: $e',
      );
    }
  }

  void setFilter(String filter) {
    state = state.copyWith(filter: filter);
  }

  Future<void> markAsRead(String id) async {
    await _storageService.markNotificationAsRead(id);
    final updated = state.notifications.map((n) {
      if (n.id == id) return n.copyWith(isRead: true);
      return n;
    }).toList();
    state = state.copyWith(notifications: updated);
  }

  Future<void> markAllAsRead() async {
    final allIds = state.notifications.map((n) => n.id).toList();
    await _storageService.markAllAsRead(allIds);
    final updated = state.notifications.map((n) => n.copyWith(isRead: true)).toList();
    state = state.copyWith(notifications: updated);
  }

  Future<void> addNotification(AppNotificationModel notification) async {
    await _storageService.saveCustomNotification(notification);
    state = state.copyWith(
      notifications: [notification, ...state.notifications.where((n) => n.id != notification.id)],
    );
  }

  Future<void> clearAll() async {
    await _storageService.clearAll();
    state = state.copyWith(notifications: []);
  }
}

final notificationsProvider =
    StateNotifierProvider<NotificationsNotifier, NotificationsState>((ref) {
  final overviewApi = ref.watch(overviewApiServiceProvider);
  final storageService = ref.watch(notificationStorageServiceProvider);
  return NotificationsNotifier(overviewApi, storageService);
});
