import 'package:flutter/material.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/date_formatter.dart';
import 'package:mobile_app/core/utils/text_utils.dart';
import 'package:mobile_app/models/project/analysis_model.dart';
import 'package:mobile_app/shared/widgets/status_badge.dart';

class AnalysisSummaryCard extends StatelessWidget {
  final ProjectAnalysisModel analysis;

  const AnalysisSummaryCard({
    super.key,
    required this.analysis,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.border),
        boxShadow: const [
          BoxShadow(
            color: AppColors.shadow,
            blurRadius: 10,
            offset: Offset(0, 3),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                children: [
                  const Icon(Icons.analytics_outlined, color: AppColors.primaryPurple, size: 20),
                  const SizedBox(width: 8),
                  Text('Analysis #${analysis.analysisNumber}', style: AppTypography.h4),
                ],
              ),
              StatusBadge(status: analysis.status, showDot: true),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppColors.surfaceSubtle,
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: AppColors.border),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.commit_rounded, size: 14, color: AppColors.textSecondary),
                    const SizedBox(width: 4),
                    Text(
                      TextUtils.shortSha(analysis.commitSha),
                      style: AppTypography.code.copyWith(fontSize: 12, color: AppColors.textPrimary),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              Text(
                analysis.completedAt != null
                    ? DateFormatter.formatRelative(analysis.completedAt)
                    : 'Running...',
                style: AppTypography.caption,
              ),
            ],
          ),
          const SizedBox(height: 16),
          const Divider(height: 1),
          const SizedBox(height: 14),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              _buildStat('Files Scanned', '${analysis.filesScanned}', Icons.file_copy_outlined),
              _buildStat('Parsed', '${analysis.filesParsed}', Icons.check_circle_outline_rounded),
              _buildStat('Errors', '${analysis.parseErrors}', Icons.error_outline_rounded,
                  isError: analysis.parseErrors > 0),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildStat(String label, String value, IconData icon, {bool isError = false}) {
    return Column(
      children: [
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              icon,
              size: 14,
              color: isError ? AppColors.error : AppColors.textSecondary,
            ),
            const SizedBox(width: 4),
            Text(
              value,
              style: AppTypography.h4.copyWith(
                color: isError ? AppColors.error : AppColors.textPrimary,
              ),
            ),
          ],
        ),
        const SizedBox(height: 2),
        Text(
          label,
          style: AppTypography.caption.copyWith(fontSize: 11),
        ),
      ],
    );
  }
}

