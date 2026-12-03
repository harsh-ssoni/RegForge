import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/core/network/api_endpoints.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/providers/app_providers.dart';
import 'package:mobile_app/shared/widgets/error_view.dart';
import 'package:mobile_app/shared/widgets/loading_indicator.dart';

/// Live platform status from `GET /api/monitoring/status`.
final systemHealthProvider = FutureProvider.autoDispose<Map<String, dynamic>>((ref) async {
  final response = await ref.read(dioClientProvider).get(ApiEndpoints.monitoringStatus);
  return response.data as Map<String, dynamic>;
});

class SystemHealthScreen extends ConsumerWidget {
  const SystemHealthScreen({super.key});

  static const _labels = {
    'database': 'PostgreSQL (Supabase)',
    'redis': 'Redis queue',
    'qdrant': 'Qdrant vectors',
    'neo4j': 'Neo4j graph',
    'ollama': 'Ollama LLM',
    'celery_workers': 'Documentation workers',
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final health = ref.watch(systemHealthProvider);

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('System Health'),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh_rounded),
            tooltip: 'Refresh',
            onPressed: () => ref.invalidate(systemHealthProvider),
          ),
        ],
      ),
      body: RefreshIndicator(
        color: AppColors.primaryPurple,
        onRefresh: () => ref.refresh(systemHealthProvider.future),
        child: health.when(
          loading: () => const LoadingIndicator(message: 'Checking services...'),
          error: (e, _) => ErrorView(
            message: 'Could not load platform status. $e',
            onRetry: () => ref.invalidate(systemHealthProvider),
          ),
          data: (data) {
            final components = (data['components'] as List<dynamic>? ?? []).cast<Map<String, dynamic>>();
            final jobs = data['documentation_jobs_24h'] as Map<String, dynamic>? ?? {};
            final api = data['api'] as Map<String, dynamic>? ?? {};
            return ListView(
              padding: const EdgeInsets.all(16),
              children: [
                _OverallBanner(status: data['status'] as String? ?? 'unknown'),
                const SizedBox(height: 20),
                const Text('Services', style: AppTypography.h4),
                const SizedBox(height: 10),
                _Card(
                  children: [
                    for (final (i, c) in components.indexed) ...[
                      if (i > 0) const Divider(height: 1),
                      _ComponentRow(
                        label: _labels[c['name']] ?? '${c['name']}',
                        status: c['status'] as String? ?? 'down',
                        latencyMs: (c['latency_ms'] as num?)?.toDouble() ?? 0,
                        detail: c['detail'] as String?,
                      ),
                    ],
                  ],
                ),
                const SizedBox(height: 20),
                const Text('Documentation jobs (24h)', style: AppTypography.h4),
                const SizedBox(height: 10),
                _Card(
                  children: [
                    _StatRow('Succeeded', '${jobs['succeeded'] ?? 0}'),
                    const Divider(height: 1),
                    _StatRow('Failed', '${jobs['failed'] ?? 0}'),
                    const Divider(height: 1),
                    _StatRow('Running / queued', '${(jobs['running'] ?? 0) + (jobs['queued'] ?? 0)}'),
                  ],
                ),
                const SizedBox(height: 20),
                const Text('API (since last restart)', style: AppTypography.h4),
                const SizedBox(height: 10),
                _Card(
                  children: [
                    _StatRow('Requests', '${api['requests_total'] ?? 0}'),
                    const Divider(height: 1),
                    _StatRow('From this app', '${api['mobile_requests_total'] ?? 0}'),
                    const Divider(height: 1),
                    _StatRow('5xx error rate', '${(((api['error_rate'] as num?) ?? 0) * 100).toStringAsFixed(2)}%'),
                    const Divider(height: 1),
                    _StatRow('Average latency', '${api['avg_latency_ms'] ?? 0} ms'),
                  ],
                ),
                const SizedBox(height: 24),
              ],
            );
          },
        ),
      ),
    );
  }
}

Color _statusColor(String status) => switch (status) {
      'up' || 'healthy' => AppColors.success,
      'degraded' => AppColors.warning,
      _ => AppColors.error,
    };

class _OverallBanner extends StatelessWidget {
  final String status;
  const _OverallBanner({required this.status});

  @override
  Widget build(BuildContext context) {
    final color = _statusColor(status);
    final text = switch (status) {
      'healthy' => 'All RegForge services are operational',
      'degraded' => 'Some services are degraded',
      _ => 'One or more services are down',
    };
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: color.withValues(alpha: 0.3)),
      ),
      child: Row(
        children: [
          Icon(status == 'healthy' ? Icons.check_circle_rounded : Icons.warning_amber_rounded, color: color),
          const SizedBox(width: 12),
          Expanded(child: Text(text, style: AppTypography.labelMedium.copyWith(color: AppColors.textPrimary))),
        ],
      ),
    );
  }
}

class _Card extends StatelessWidget {
  final List<Widget> children;
  const _Card({required this.children});

  @override
  Widget build(BuildContext context) => Container(
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: AppColors.border),
        ),
        child: Column(children: children),
      );
}

class _ComponentRow extends StatelessWidget {
  final String label;
  final String status;
  final double latencyMs;
  final String? detail;

  const _ComponentRow({required this.label, required this.status, required this.latencyMs, this.detail});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Icon(Icons.circle, size: 10, color: _statusColor(status)),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(label, style: AppTypography.labelMedium),
                  if (detail != null && detail!.isNotEmpty) ...[
                    const SizedBox(height: 2),
                    Text(detail!, style: AppTypography.caption, maxLines: 2, overflow: TextOverflow.ellipsis),
                  ],
                ],
              ),
            ),
            Text('${status.toUpperCase()} · ${latencyMs.toStringAsFixed(0)} ms', style: AppTypography.caption),
          ],
        ),
      );
}

class _StatRow extends StatelessWidget {
  final String label;
  final String value;
  const _StatRow(this.label, this.value);

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        child: Row(
          children: [
            Expanded(child: Text(label, style: AppTypography.bodySmall)),
            Text(value, style: AppTypography.labelMedium),
          ],
        ),
      );
}
