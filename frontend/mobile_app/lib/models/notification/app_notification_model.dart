enum NotificationType {
  documentationReady,
  documentationGenerating,
  documentationFailed,
  documentationStale,
  commitPushed,
  analysisComplete,
  general,
}

class AppNotificationModel {
  final String id;
  final String title;
  final String description;
  final DateTime timestamp;
  final NotificationType type;
  final int? projectId;
  final String? projectName;
  final String? repositoryName;
  final int? versionId;
  final bool isRead;

  const AppNotificationModel({
    required this.id,
    required this.title,
    required this.description,
    required this.timestamp,
    required this.type,
    this.projectId,
    this.projectName,
    this.repositoryName,
    this.versionId,
    this.isRead = false,
  });

  AppNotificationModel copyWith({
    String? id,
    String? title,
    String? description,
    DateTime? timestamp,
    NotificationType? type,
    int? projectId,
    String? projectName,
    String? repositoryName,
    int? versionId,
    bool? isRead,
  }) {
    return AppNotificationModel(
      id: id ?? this.id,
      title: title ?? this.title,
      description: description ?? this.description,
      timestamp: timestamp ?? this.timestamp,
      type: type ?? this.type,
      projectId: projectId ?? this.projectId,
      projectName: projectName ?? this.projectName,
      repositoryName: repositoryName ?? this.repositoryName,
      versionId: versionId ?? this.versionId,
      isRead: isRead ?? this.isRead,
    );
  }

  factory AppNotificationModel.fromJson(Map<String, dynamic> json) {
    NotificationType parseType(String? val) {
      switch (val) {
        case 'documentationReady':
          return NotificationType.documentationReady;
        case 'documentationGenerating':
          return NotificationType.documentationGenerating;
        case 'documentationFailed':
          return NotificationType.documentationFailed;
        case 'documentationStale':
          return NotificationType.documentationStale;
        case 'commitPushed':
          return NotificationType.commitPushed;
        case 'analysisComplete':
          return NotificationType.analysisComplete;
        default:
          return NotificationType.general;
      }
    }

    return AppNotificationModel(
      id: json['id'] as String? ?? '',
      title: json['title'] as String? ?? 'Notification',
      description: json['description'] as String? ?? '',
      timestamp: DateTime.tryParse(json['timestamp']?.toString() ?? '') ?? DateTime.now(),
      type: parseType(json['type'] as String?),
      projectId: json['project_id'] as int?,
      projectName: json['project_name'] as String?,
      repositoryName: json['repository_name'] as String?,
      versionId: json['version_id'] as int?,
      isRead: json['is_read'] as bool? ?? false,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'title': title,
      'description': description,
      'timestamp': timestamp.toIso8601String(),
      'type': type.name,
      'project_id': projectId,
      'project_name': projectName,
      'repository_name': repositoryName,
      'version_id': versionId,
      'is_read': isRead,
    };
  }
}
