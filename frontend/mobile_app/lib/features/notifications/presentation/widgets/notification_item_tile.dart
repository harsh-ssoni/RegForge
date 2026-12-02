import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/date_formatter.dart';
import 'package:mobile_app/models/notification/app_notification_model.dart';

class NotificationItemTile extends StatelessWidget {
  final AppNotificationModel notification;
  final VoidCallback onMarkAsRead;

  const NotificationItemTile({
    super.key,
    required this.notification,
    required this.onMarkAsRead,
  });

  void _onTap(BuildContext context) {
    onMarkAsRead();

    if (notification.projectId != null && notification.versionId != null) {
      context.push('/documentations/project/${notification.projectId}/version/${notification.versionId}');
    } else if (notification.projectId != null) {
      context.push('/projects/${notification.projectId}');
    } else {
      context.go('/documentations');
    }
  }

  @override
  Widget build(BuildContext context) {
    Color iconBg;
    Color iconFg;
    IconData icon;

    switch (notification.type) {
      case NotificationType.documentationReady:
        iconBg = AppColors.lightPurpleBg;
        iconFg = AppColors.primaryPurple;
        icon = Icons.auto_awesome;
        break;
      case NotificationType.commitPushed:
        iconBg = AppColors.successBg;
        iconFg = AppColors.success;
        icon = Icons.commit_rounded;
        break;
      case NotificationType.documentationStale:
        iconBg = AppColors.warningBg;
        iconFg = AppColors.warning;
        icon = Icons.warning_amber_rounded;
        break;
      case NotificationType.analysisComplete:
        iconBg = AppColors.infoBg;
        iconFg = AppColors.info;
        icon = Icons.analytics_outlined;
        break;
      case NotificationType.documentationFailed:
        iconBg = AppColors.errorBg;
        iconFg = AppColors.error;
        icon = Icons.error_outline_rounded;
        break;
      default:
        iconBg = AppColors.surfaceSubtle;
        iconFg = AppColors.textSecondary;
        icon = Icons.notifications_none_rounded;
    }

    return Container(
      decoration: BoxDecoration(
        color: notification.isRead ? Colors.white : const Color(0xFFFAF8FF),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: notification.isRead ? AppColors.border : AppColors.secondaryPurple.withOpacity(0.4),
        ),
      ),
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          onTap: () => _onTap(context),
          borderRadius: BorderRadius.circular(12),
          child: Padding(
            padding: const EdgeInsets.all(14.0),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    color: iconBg,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Icon(icon, color: iconFg, size: 20),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Expanded(
                            child: Text(
                              notification.title,
                              style: AppTypography.labelMedium.copyWith(
                                fontWeight: notification.isRead ? FontWeight.w500 : FontWeight.w700,
                                color: AppColors.textPrimary,
                              ),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          if (!notification.isRead) ...[
                            const SizedBox(width: 6),
                            Container(
                              width: 8,
                              height: 8,
                              decoration: const BoxDecoration(
                                color: AppColors.primaryPurple,
                                shape: BoxShape.circle,
                              ),
                            ),
                          ],
                        ],
                      ),
                      const SizedBox(height: 4),
                      Text(
                        notification.description,
                        style: AppTypography.bodySmall.copyWith(fontSize: 12),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          if (notification.repositoryName != null) ...[
                            Text(
                              notification.repositoryName!,
                              style: AppTypography.caption.copyWith(
                                fontWeight: FontWeight.w600,
                                color: AppColors.primaryPurple,
                              ),
                            ),
                            const Text(' • ', style: AppTypography.caption),
                          ],
                          Text(
                            DateFormatter.formatRelative(notification.timestamp),
                            style: AppTypography.caption,
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
