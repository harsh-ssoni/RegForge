import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/models/notification/app_notification_model.dart';

void main() {
  group('AppNotificationModel', () {
    // Exact shape returned by GET /api/notifications (NotificationItem).
    final serverJson = <String, dynamic>{
      'id': 42,
      'type': 'documentation_ready',
      'title': 'Documentation ready: acme/api',
      'body': 'Version v3 for commit a1b2c3d is ready. Tap to review and approve it.',
      'project_id': 7,
      'documentation_id': 2,
      'version_id': 19,
      'repository_name': 'acme/api',
      'route': '/documentations/project/7/version/19',
      'is_read': false,
      'created_at': '2026-12-02T08:30:00Z',
    };

    test('parses the backend feed item', () {
      final n = AppNotificationModel.fromJson(serverJson);
      expect(n.id, 42);
      expect(n.type, NotificationType.documentationReady);
      expect(n.description, startsWith('Version v3'));
      expect(n.projectId, 7);
      expect(n.versionId, 19);
      expect(n.repositoryName, 'acme/api');
      expect(n.route, '/documentations/project/7/version/19');
      expect(n.isRead, isFalse);
      expect(n.timestamp.toUtc(), DateTime.utc(2026, 12, 2, 8, 30));
    });

    test('maps failure notifications', () {
      final n = AppNotificationModel.fromJson({...serverJson, 'type': 'documentation_failed'});
      expect(n.type, NotificationType.documentationFailed);
    });

    test('falls back to the Alerts tab for an unsafe route without ids', () {
      final n = AppNotificationModel.fromJson({
        ...serverJson,
        'project_id': null,
        'version_id': null,
        'route': 'https://evil.example/phish',
      });
      expect(n.route, '/notifications');
    });

    test('round-trips through toJson', () {
      final n = AppNotificationModel.fromJson(serverJson);
      final again = AppNotificationModel.fromJson(n.toJson());
      expect(again.id, n.id);
      expect(again.route, n.route);
      expect(again.type, n.type);
    });

    test('copyWith marks as read and preserves other fields', () {
      final n = AppNotificationModel.fromJson(serverJson).copyWith(isRead: true);
      expect(n.isRead, isTrue);
      expect(n.versionId, 19);
    });
  });
}
