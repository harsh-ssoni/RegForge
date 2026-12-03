import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/features/notifications/presentation/widgets/notification_item_tile.dart';
import 'package:mobile_app/features/notifications/providers/notifications_provider.dart';
import 'package:mobile_app/shared/widgets/empty_state_view.dart';
import 'package:mobile_app/shared/widgets/error_view.dart';
import 'package:mobile_app/shared/widgets/loading_indicator.dart';

class NotificationCenterScreen extends ConsumerStatefulWidget {
  const NotificationCenterScreen({super.key});

  @override
  ConsumerState<NotificationCenterScreen> createState() => _NotificationCenterScreenState();
}

class _NotificationCenterScreenState extends ConsumerState<NotificationCenterScreen> {
  @override
  void initState() {
    super.initState();
    // Fresh list every time the Alerts tab is opened.
    Future.microtask(() {
      final hasData = ref.read(notificationsProvider).notifications.isNotEmpty;
      ref.read(notificationsProvider.notifier).load(silent: hasData);
    });
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(notificationsProvider);
    final notifier = ref.read(notificationsProvider.notifier);

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Notifications'),
        actions: [
          if (state.unreadCount > 0)
            TextButton(
              onPressed: () => notifier.markAllAsRead(),
              child: const Text('Mark all read'),
            ),
        ],
      ),
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryPurple,
          onRefresh: () => notifier.load(),
          child: state.isLoading && state.notifications.isEmpty
              ? const LoadingIndicator(message: 'Loading notifications...')
              : state.error != null
                  ? ErrorView(
                      message: state.error!,
                      onRetry: () => notifier.load(),
                    )
                  : ListView(
                      padding: const EdgeInsets.all(16),
                      children: [
                        // Filter row
                        Row(
                          children: [
                            _buildFilterChip(
                              'All (${state.notifications.length})',
                              'all',
                              state.filter,
                              () => notifier.setFilter('all'),
                            ),
                            const SizedBox(width: 8),
                            _buildFilterChip(
                              'Unread (${state.unreadCount})',
                              'unread',
                              state.filter,
                              () => notifier.setFilter('unread'),
                            ),
                          ],
                        ),
                        const SizedBox(height: 16),

                        if (state.filteredNotifications.isEmpty)
                          EmptyStateView(
                            icon: Icons.notifications_none_rounded,
                            title: state.filter == 'unread'
                                ? 'All caught up!'
                                : 'No notifications yet',
                            description: state.filter == 'unread'
                                ? 'You have reviewed all repository and documentation alerts.'
                                : 'You will be notified here (and on your lock screen) when RegForge finishes generating documentation.',
                          )
                        else
                          ListView.separated(
                            shrinkWrap: true,
                            physics: const NeverScrollableScrollPhysics(),
                            itemCount: state.filteredNotifications.length,
                            separatorBuilder: (context, index) => const SizedBox(height: 10),
                            itemBuilder: (context, index) {
                              final item = state.filteredNotifications[index];
                              return NotificationItemTile(
                                notification: item,
                                onMarkAsRead: () => notifier.markAsRead(item.id).catchError((_) {}),
                              );
                            },
                          ),
                        const SizedBox(height: 24),
                      ],
                    ),
        ),
      ),
    );
  }

  Widget _buildFilterChip(
    String label,
    String value,
    String currentFilter,
    VoidCallback onSelected,
  ) {
    final isSelected = currentFilter == value;

    return ChoiceChip(
      label: Text(label),
      selected: isSelected,
      onSelected: (_) => onSelected(),
      selectedColor: AppColors.lightPurpleBg,
      backgroundColor: Colors.white,
      labelStyle: AppTypography.labelSmall.copyWith(
        color: isSelected ? AppColors.primaryPurple : AppColors.textSecondary,
        fontWeight: isSelected ? FontWeight.w700 : FontWeight.w500,
      ),
      side: BorderSide(
        color: isSelected ? AppColors.primaryPurple : AppColors.border,
      ),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
    );
  }
}
