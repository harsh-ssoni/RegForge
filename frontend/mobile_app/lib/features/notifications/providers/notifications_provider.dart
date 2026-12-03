import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/models/notification/app_notification_model.dart';
import 'package:mobile_app/providers/app_providers.dart';
import 'package:mobile_app/services/api/notification_api_service.dart';

final notificationApiServiceProvider = Provider<NotificationApiService>((ref) {
  return NotificationApiService(ref.watch(dioClientProvider));
});

class NotificationsState {
  final List<AppNotificationModel> notifications;
  final int unreadCount;
  final bool isLoading;
  final bool pushEnabledOnServer;
  final String? error;
  final String filter; // 'all' | 'unread'

  const NotificationsState({
    this.notifications = const [],
    this.unreadCount = 0,
    this.isLoading = false,
    this.pushEnabledOnServer = false,
    this.error,
    this.filter = 'all',
  });

  List<AppNotificationModel> get filteredNotifications =>
      filter == 'unread' ? notifications.where((n) => !n.isRead).toList() : notifications;

  NotificationsState copyWith({
    List<AppNotificationModel>? notifications,
    int? unreadCount,
    bool? isLoading,
    bool? pushEnabledOnServer,
    String? error,
    bool clearError = false,
    String? filter,
  }) {
    return NotificationsState(
      notifications: notifications ?? this.notifications,
      unreadCount: unreadCount ?? this.unreadCount,
      isLoading: isLoading ?? this.isLoading,
      pushEnabledOnServer: pushEnabledOnServer ?? this.pushEnabledOnServer,
      error: clearError ? null : (error ?? this.error),
      filter: filter ?? this.filter,
    );
  }
}

/// The server-side notification feed (`/api/notifications`).
///
/// The backend records one notification per documentation outcome, so this
/// list is the same whether or not the push itself reached the phone.
class NotificationsNotifier extends StateNotifier<NotificationsState> {
  final NotificationApiService _api;

  NotificationsNotifier(this._api) : super(const NotificationsState());

  /// [silent] refreshes without replacing the list with a spinner
  /// (used when a push arrives or on resume).
  Future<void> load({bool silent = false}) async {
    if (!silent) state = state.copyWith(isLoading: true, clearError: true);
    try {
      final feed = await _api.list();
      state = state.copyWith(
        notifications: feed.notifications,
        unreadCount: feed.unreadCount,
        pushEnabledOnServer: feed.pushEnabledOnServer,
        isLoading: false,
        clearError: true,
      );
    } catch (e) {
      if (silent) return;
      state = state.copyWith(isLoading: false, error: 'Could not load notifications. $e');
    }
  }

  void setFilter(String filter) => state = state.copyWith(filter: filter);

  Future<void> markAsRead(int id) async {
    final target = state.notifications.where((n) => n.id == id);
    final wasUnread = target.isNotEmpty && !target.first.isRead;
    if (wasUnread) {
      // Optimistic: update the badge immediately.
      state = state.copyWith(
        notifications: [for (final n in state.notifications) n.id == id ? n.copyWith(isRead: true) : n],
        unreadCount: (state.unreadCount - 1).clamp(0, 1 << 30),
      );
    }
    await _api.markRead(id);
  }

  Future<void> markAllAsRead() async {
    final previous = state;
    state = state.copyWith(
      notifications: [for (final n in state.notifications) n.copyWith(isRead: true)],
      unreadCount: 0,
    );
    try {
      await _api.markAllRead();
    } catch (e) {
      state = previous.copyWith(error: 'Could not mark notifications as read. $e');
    }
  }

  void clear() => state = const NotificationsState();
}

final notificationsProvider = StateNotifierProvider<NotificationsNotifier, NotificationsState>((ref) {
  return NotificationsNotifier(ref.watch(notificationApiServiceProvider));
});
