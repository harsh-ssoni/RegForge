import 'package:flutter/material.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';

class StatusBadge extends StatelessWidget {
  final String status;
  final bool showDot;
  final String? customLabel;

  const StatusBadge({
    super.key,
    required this.status,
    this.showDot = true,
    this.customLabel,
  });

  @override
  Widget build(BuildContext context) {
    Color bg;
    Color fg;
    Border border;
    String display = (customLabel ?? status).toUpperCase();

    final normalized = status.toLowerCase();

    switch (normalized) {
      case 'active':
      case 'ready':
      case 'completed':
      case 'online':
        bg = AppColors.successBg;
        fg = AppColors.success;
        border = Border.all(color: AppColors.successBorder, width: 1);
        display = customLabel?.toUpperCase() ??
            (normalized == 'active'
                ? 'ACTIVE'
                : normalized == 'online'
                    ? 'ONLINE'
                    : 'READY');
        break;
      case 'stale':
        bg = AppColors.warningBg;
        fg = AppColors.warning;
        border = Border.all(color: AppColors.warningBorder, width: 1);
        display = customLabel?.toUpperCase() ?? 'STALE';
        break;
      case 'generating':
      case 'running':
        bg = AppColors.lightPurpleBg;
        fg = AppColors.primaryPurple;
        border = Border.all(color: AppColors.secondaryPurple, width: 1);
        display = customLabel?.toUpperCase() ?? 'GENERATING';
        break;
      case 'queued':
      case 'pending':
        bg = AppColors.infoBg;
        fg = AppColors.info;
        border = Border.all(color: AppColors.infoBorder, width: 1);
        display = customLabel?.toUpperCase() ?? 'QUEUED';
        break;
      case 'failed':
        bg = AppColors.errorBg;
        fg = AppColors.error;
        border = Border.all(color: AppColors.errorBorder, width: 1);
        display = customLabel?.toUpperCase() ?? 'FAILED';
        break;
      default:
        bg = AppColors.surfaceSubtle;
        fg = AppColors.textSecondary;
        border = Border.all(color: AppColors.border, width: 1);
        display = customLabel?.toUpperCase() ?? status.toUpperCase();
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(12),
        border: border,
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (showDot) ...[
            Container(
              width: 6,
              height: 6,
              decoration: BoxDecoration(
                color: fg,
                shape: BoxShape.circle,
              ),
            ),
            const SizedBox(width: 5),
          ],
          Text(
            display,
            style: AppTypography.labelSmall.copyWith(
              color: fg,
              fontWeight: FontWeight.w700,
              fontSize: 10,
              letterSpacing: 0.5,
            ),
          ),
        ],
      ),
    );
  }
}
