class AgentActivityItem {
  final String id;
  final String name;
  final String task;
  final String status;
  final String time;

  const AgentActivityItem({
    required this.id,
    required this.name,
    required this.task,
    required this.status,
    required this.time,
  });

  factory AgentActivityItem.fromJson(Map<String, dynamic> json) {
    return AgentActivityItem(
      id: json['id'] as String? ?? '',
      name: json['name'] as String? ?? 'Agent',
      task: json['task'] as String? ?? '',
      status: json['status'] as String? ?? 'completed',
      time: json['time'] as String? ?? 'Recently',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'name': name,
      'task': task,
      'status': status,
      'time': time,
    };
  }
}

class OverviewTelemetryModel {
  final int activeAgents;
  final int totalExecutions;
  final bool aiModelsConfigured;
  final bool firstWorkflowCompleted;
  final List<AgentActivityItem> recentActivities;

  const OverviewTelemetryModel({
    required this.activeAgents,
    required this.totalExecutions,
    required this.aiModelsConfigured,
    required this.firstWorkflowCompleted,
    required this.recentActivities,
  });

  factory OverviewTelemetryModel.fromJson(Map<String, dynamic> json) {
    final rawActivities = json['recent_activities'] as List<dynamic>? ?? [];
    return OverviewTelemetryModel(
      activeAgents: json['active_agents'] as int? ?? 0,
      totalExecutions: json['total_executions'] as int? ?? 0,
      aiModelsConfigured: json['ai_models_configured'] as bool? ?? false,
      firstWorkflowCompleted: json['first_workflow_completed'] as bool? ?? false,
      recentActivities: rawActivities
          .map((item) => AgentActivityItem.fromJson(item as Map<String, dynamic>))
          .toList(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'active_agents': activeAgents,
      'total_executions': totalExecutions,
      'ai_models_configured': aiModelsConfigured,
      'first_workflow_completed': firstWorkflowCompleted,
      'recent_activities': recentActivities.map((a) => a.toJson()).toList(),
    };
  }
}

