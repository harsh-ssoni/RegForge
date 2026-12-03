import 'package:flutter/material.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';

class GenerationProgressCard extends StatelessWidget {
  final int elapsedSeconds;
  final int stage; // 1 to 5
  final String status;

  const GenerationProgressCard({
    super.key,
    required this.elapsedSeconds,
    required this.stage,
    required this.status,
  });

  String _formatTimer(int totalSeconds) {
    final minutes = totalSeconds ~/ 60;
    final seconds = totalSeconds % 60;
    final minStr = minutes.toString().padLeft(2, '0');
    final secStr = seconds.toString().padLeft(2, '0');
    return '$minStr:$secStr';
  }

  double get _progressPercent {
    switch (stage) {
      case 1:
        return 0.15;
      case 2:
        return 0.35;
      case 3:
        return 0.60;
      case 4:
        return 0.85;
      case 5:
        return 1.0;
      default:
        return 0.1;
    }
  }

  @override
  Widget build(BuildContext context) {
    final isReady = stage >= 5;

    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
        boxShadow: const [
          BoxShadow(
            color: AppColors.shadow,
            blurRadius: 14,
            offset: Offset(0, 4),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              // Title block takes the remaining width and ellipsizes, so the
              // timer pill never pushes the row past narrow phone screens.
              Expanded(
                child: Row(
                children: [
                  Container(
                    width: 34,
                    height: 34,
                    decoration: BoxDecoration(
                      color: isReady ? AppColors.successBg : AppColors.lightPurpleBg,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Icon(
                      isReady ? Icons.check_circle_rounded : Icons.auto_awesome,
                      color: isReady ? AppColors.success : AppColors.primaryPurple,
                      size: 20,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          isReady ? 'Documentation Synthesized' : 'AI Documentation Synthesis',
                          style: AppTypography.h4,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        Text(
                          isReady
                              ? '100% Assembly Complete'
                              : status.toLowerCase() == 'queued'
                                  ? 'Waiting for the documentation worker...'
                                  : 'Executing background pipeline...',
                          style: AppTypography.caption,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ],
                    ),
                  ),
                ],
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: AppColors.surfaceSubtle,
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: AppColors.border),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(Icons.timer_outlined, size: 14, color: AppColors.textSecondary),
                    const SizedBox(width: 4),
                    Text(
                      _formatTimer(elapsedSeconds),
                      style: AppTypography.code.copyWith(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: AppColors.textPrimary,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),

          const SizedBox(height: 16),

          // Animated Linear Progress
          ClipRRect(
            borderRadius: BorderRadius.circular(6),
            child: LinearProgressIndicator(
              value: _progressPercent,
              minHeight: 6,
              backgroundColor: AppColors.borderLight,
              valueColor: AlwaysStoppedAnimation<Color>(
                isReady ? AppColors.success : AppColors.primaryPurple,
              ),
            ),
          ),

          const SizedBox(height: 18),
          const Divider(height: 1),
          const SizedBox(height: 14),

          // 5-Stage Pipeline Checklist
          _buildStageItem(1, 'Task Queued & Session Verified', stage),
          _buildStageItem(2, 'Repository Snapshot Download', stage),
          _buildStageItem(3, 'Neo4j Graph & Qdrant RAG Scoping', stage),
          _buildStageItem(4, 'Ollama AI Technical Writer (qwen2.5-coder:7b)', stage),
          _buildStageItem(5, 'Markdown Assembly & PostgreSQL Persistence', stage),
        ],
      ),
    );
  }

  Widget _buildStageItem(int itemStage, String title, int currentStage) {
    final isDone = currentStage > itemStage;
    final isCurrent = currentStage == itemStage;

    Color iconColor;
    IconData icon;

    if (isDone) {
      iconColor = AppColors.success;
      icon = Icons.check_circle_rounded;
    } else if (isCurrent) {
      iconColor = AppColors.primaryPurple;
      icon = Icons.radio_button_checked_rounded;
    } else {
      iconColor = AppColors.textMuted;
      icon = Icons.radio_button_unchecked_rounded;
    }

    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          Icon(icon, size: 16, color: iconColor),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              title,
              style: AppTypography.bodySmall.copyWith(
                color: isDone
                    ? AppColors.textPrimary
                    : isCurrent
                        ? AppColors.primaryPurple
                        : AppColors.textMuted,
                fontWeight: isCurrent ? FontWeight.w600 : FontWeight.w400,
              ),
            ),
          ),
          if (isCurrent && currentStage < 5)
            const SizedBox(
              width: 12,
              height: 12,
              child: CircularProgressIndicator(
                strokeWidth: 1.5,
                valueColor: AlwaysStoppedAnimation<Color>(AppColors.primaryPurple),
              ),
            ),
        ],
      ),
    );
  }
}

