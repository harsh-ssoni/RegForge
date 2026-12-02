import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/features/authentication/providers/auth_provider.dart';
import 'package:mobile_app/features/dashboard/presentation/widgets/kpi_card.dart';
import 'package:mobile_app/features/dashboard/presentation/widgets/quick_actions.dart';
import 'package:mobile_app/features/dashboard/presentation/widgets/recent_activity_list.dart';
import 'package:mobile_app/features/dashboard/providers/dashboard_provider.dart';
import 'package:mobile_app/shared/widgets/error_view.dart';
import 'package:mobile_app/shared/widgets/loading_indicator.dart';

class DashboardScreen extends ConsumerWidget {
  const DashboardScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final telemetryAsync = ref.watch(dashboardProvider);
    final authState = ref.watch(authProvider);

    String greetingName = 'Engineer';
    if (authState is Authenticated) {
      greetingName = authState.user.displayName;
    }

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: Row(
          children: [
            Container(
              width: 28,
              height: 28,
              decoration: BoxDecoration(
                color: AppColors.primaryPurple,
                borderRadius: BorderRadius.circular(8),
              ),
              child: const Icon(Icons.auto_awesome, color: Colors.white, size: 16),
            ),
            const SizedBox(width: 10),
            const Text('RegForge', style: AppTypography.h3),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.notifications_none_rounded, color: AppColors.textSecondary),
            onPressed: () => context.go('/notifications'),
          ),
          IconButton(
            icon: const Icon(Icons.person_outline_rounded, color: AppColors.textSecondary),
            onPressed: () => context.go('/profile'),
          ),
        ],
      ),
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryPurple,
          onRefresh: () => ref.read(dashboardProvider.notifier).refresh(),
          child: telemetryAsync.when(
            loading: () => const LoadingIndicator(message: 'Loading telemetry & active agents...'),
            error: (err, _) => ErrorView(
              message: 'Failed to connect to RegForge telemetry API.',
              onRetry: () => ref.read(dashboardProvider.notifier).loadTelemetry(),
            ),
            data: (telemetry) {
              return ListView(
                padding: const EdgeInsets.symmetric(horizontal: 16.0, vertical: 12.0),
                children: [
                  // Greeting & Summary
                  Text(
                    'Welcome, $greetingName',
                    style: AppTypography.h2,
                  ),
                  const SizedBox(height: 4),
                  const Text(
                    'Repository intelligence, active agents, and real-time executions.',
                    style: AppTypography.bodySmall,
                  ),
                  const SizedBox(height: 16),

                  // Quick Action shortcuts
                  const QuickActions(),
                  const SizedBox(height: 20),

                  // KPI 2x2 Grid
                  GridView.count(
                    crossAxisCount: 2,
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    crossAxisSpacing: 12,
                    mainAxisSpacing: 12,
                    childAspectRatio: 1.25,
                    children: [
                      KpiCard(
                        title: 'Active Agents',
                        value: '${telemetry.activeAgents}',
                        icon: Icons.memory_rounded,
                        subtitle: telemetry.activeAgents > 0 ? 'RUNNING' : 'IDLE',
                        iconColor: AppColors.primaryPurple,
                        iconBgColor: AppColors.lightPurpleBg,
                      ),
                      KpiCard(
                        title: 'Total Executions',
                        value: '${telemetry.totalExecutions}',
                        icon: Icons.checklist_rounded,
                        subtitle: 'HISTORIC',
                        iconColor: AppColors.info,
                        iconBgColor: AppColors.infoBg,
                      ),
                      KpiCard(
                        title: 'AI Inference',
                        value: telemetry.aiModelsConfigured ? 'Online' : 'Pending',
                        icon: Icons.hub_rounded,
                        subtitle: 'OLLAMA',
                        iconColor: telemetry.aiModelsConfigured ? AppColors.success : AppColors.warning,
                        iconBgColor: telemetry.aiModelsConfigured ? AppColors.successBg : AppColors.warningBg,
                      ),
                      KpiCard(
                        title: 'Workflow State',
                        value: telemetry.firstWorkflowCompleted ? 'Ready' : 'Setup',
                        icon: Icons.alt_route_rounded,
                        subtitle: 'PIPELINE',
                        iconColor: AppColors.primaryPurple,
                        iconBgColor: AppColors.lightPurpleBg,
                      ),
                    ],
                  ),

                  const SizedBox(height: 24),

                  // Recent Activity Header
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('Recent Activity', style: AppTypography.h4),
                      Text(
                        '${telemetry.recentActivities.length} items',
                        style: AppTypography.caption,
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),

                  // Recent Activity List
                  RecentActivityList(activities: telemetry.recentActivities),
                  const SizedBox(height: 24),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}
