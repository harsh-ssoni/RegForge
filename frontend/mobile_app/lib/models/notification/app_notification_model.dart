import 'package:mobile_app/services/notifications/deep_link.dart';

enum NotificationType {
  documentationReady,
  documentationFailed,
  general,
}

/// A notification from `GET /api/notifications` (the server-side feed).
class AppNotificationModel {
  final int id;
  final String title;
  final String description;
  final DateTime timestamp;
  final NotificationType type;
  final int? projectId;
  final int? documentationId;
  final int? versionId;
  final String? repositoryName;
  final String route;
  final bool isRead;

  const AppNotificationModel({
    required this.id,
    required this.title,
    required this.description,
    required this.timestamp,
    required this.type,
    this.projectId,
    this.documentationId,
    this.versionId,
    this.repositoryName,
    this.route = DeepLinks.fallback,
    this.isRead = false,
  });

  static NotificationType parseType(String? value) {
    switch (value) {
      case 'documentation_ready':
        return NotificationType.documentationReady;
      case 'documentation_failed':
        return NotificationType.documentationFailed;
      default:
        return NotificationType.general;
    }
  }

  static String typeToWire(NotificationType type) {
    switch (type) {
      case NotificationType.documentationReady:
        return 'documentation_ready';
      case NotificationType.documentationFailed:
        return 'documentation_failed';
      case NotificationType.general:
        return 'general';
    }
  }

  factory AppNotificationModel.fromJson(Map<String, dynamic> json) {
    int? asInt(dynamic v) => v is int ? v : int.tryParse('${v ?? ''}');
    final projectId = asInt(json['project_id']);
    final versionId = asInt(json['version_id']);
    return AppNotificationModel(
      id: asInt(json['id']) ?? 0,
      title: json['title'] as String? ?? 'Notification',
      description: json['body'] as String? ?? '',
      timestamp: DateTime.tryParse(json['created_at']?.toString() ?? '')?.toLocal() ?? DateTime.now(),
      type: parseType(json['type'] as String?),
      projectId: projectId,
      documentationId: asInt(json['documentation_id']),
      versionId: versionId,
      repositoryName: json['repository_name'] as String?,
      route: DeepLinks.fromData({
        'project_id': projectId,
        'version_id': versionId,
        'route': json['route'],
      }),
      isRead: json['is_read'] as bool? ?? false,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'title': title,
        'body': description,
        'created_at': timestamp.toUtc().toIso8601String(),
        'type': typeToWire(type),
        'project_id': projectId,
        'documentation_id': documentationId,
        'version_id': versionId,
        'repository_name': repositoryName,
        'route': route,
        'is_read': isRead,
      };

  AppNotificationModel copyWith({bool? isRead}) => AppNotificationModel(
        id: id,
        title: title,
        description: description,
        timestamp: timestamp,
        type: type,
        projectId: projectId,
        documentationId: documentationId,
        versionId: versionId,
        repositoryName: repositoryName,
        route: route,
        isRead: isRead ?? this.isRead,
      );
}
