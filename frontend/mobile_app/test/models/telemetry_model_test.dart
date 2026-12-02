import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/models/overview/telemetry_model.dart';

void main() {
  group('OverviewTelemetryModel Tests', () {
    test('Parses telemetry and activity items correctly', () {
      final json = {
        'active_agents': 2,
        'total_executions': 15,
        'ai_models_configured': true,
        'first_workflow_completed': true,
        'recent_activities': [
          {
            'id': 'job-1',
            'name': 'AI Documentation Writer',
            'task': 'Generated documentation for repository',
            'status': 'completed',
            'time': '5m ago',
          },
          {
            'id': 'job-2',
            'name': 'Repository Analysis Engine',
            'task': 'Indexed 8 chunks into Qdrant',
            'status': 'ready',
            'time': '1h ago',
          }
        ]
      };

      final model = OverviewTelemetryModel.fromJson(json);

      expect(model.activeAgents, 2);
      expect(model.totalExecutions, 15);
      expect(model.aiModelsConfigured, isTrue);
      expect(model.firstWorkflowCompleted, isTrue);
      expect(model.recentActivities.length, 2);

      final firstActivity = model.recentActivities.first;
      expect(firstActivity.id, 'job-1');
      expect(firstActivity.name, 'AI Documentation Writer');
      expect(firstActivity.status, 'completed');
    });

    test('Handles empty and fallback activity payload safely', () {
      final json = {
        'active_agents': 0,
        'total_executions': 0,
        'ai_models_configured': false,
        'first_workflow_completed': false,
        'recent_activities': null,
      };

      final model = OverviewTelemetryModel.fromJson(json);
      expect(model.activeAgents, 0);
      expect(model.recentActivities, isEmpty);
    });
  });
}

