import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/models/notification/app_notification_model.dart';

void main() {
  group('AppNotificationModel Tests', () {
    test('Serializes to and from JSON correctly', () {
      final now = DateTime.now();
      final notification = AppNotificationModel(
        id: 'notif-1',
        title: 'RegForge Documentation Ready',
        description: 'Documentation for medify_backend generated successfully.',
        timestamp: now,
        type: NotificationType.documentationReady,
        projectId: 12,
        projectName: 'Medify Backend',
        repositoryName: 'Harsh-s7-hub/medify_backend',
        versionId: 3,
        isRead: false,
      );

      final json = notification.toJson();
      expect(json['id'], 'notif-1');
      expect(json['type'], 'documentationReady');
      expect(json['project_id'], 12);
      expect(json['is_read'], isFalse);

      final deserialized = AppNotificationModel.fromJson(json);
      expect(deserialized.id, 'notif-1');
      expect(deserialized.title, 'RegForge Documentation Ready');
      expect(deserialized.type, NotificationType.documentationReady);
      expect(deserialized.versionId, 3);
    });

    test('copyWith updates fields while preserving unread flag', () {
      final notification = AppNotificationModel(
        id: 'notif-2',
        title: 'GitHub Commit Pushed',
        description: 'Commit abc1234 pushed to main.',
        timestamp: DateTime.now(),
        type: NotificationType.commitPushed,
        isRead: false,
      );

      final readNotification = notification.copyWith(isRead: true);
      expect(readNotification.isRead, isTrue);
      expect(readNotification.id, 'notif-2');
      expect(readNotification.type, NotificationType.commitPushed);
    });
  });
}
