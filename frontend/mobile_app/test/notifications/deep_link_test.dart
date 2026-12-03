import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/services/notifications/deep_link.dart';
import 'package:mobile_app/services/notifications/local_notification_service.dart';

void main() {
  group('DeepLinks.fromData (FCM data payload -> route)', () {
    test('builds the documentation route from ids (string values, as FCM sends them)', () {
      expect(
        DeepLinks.fromData({'project_id': '7', 'version_id': '19', 'route': '/ignored'}),
        '/documentations/project/7/version/19',
      );
    });

    test('uses an allowed server route when ids are missing', () {
      expect(DeepLinks.fromData({'route': '/projects/3'}), '/projects/3');
    });

    test('falls back to the project when only project_id is present', () {
      expect(DeepLinks.fromData({'project_id': '5', 'version_id': ''}), '/projects/5');
    });

    test('rejects malformed or foreign payloads', () {
      expect(DeepLinks.fromData({}), DeepLinks.fallback);
      expect(DeepLinks.fromData({'project_id': 'abc', 'version_id': '1'}), DeepLinks.fallback);
      expect(DeepLinks.fromData({'project_id': '-1', 'version_id': '0'}), DeepLinks.fallback);
      expect(DeepLinks.fromData({'route': '/documentations/project/1/version/2/../../admin'}), DeepLinks.fallback);
      expect(DeepLinks.fromData({'route': 'regforge://anything'}), DeepLinks.fallback);
    });
  });

  group('PendingDeepLinkNotifier', () {
    test('take() returns the route once', () {
      final n = PendingDeepLinkNotifier()..set('/documentations/project/1/version/2');
      expect(n.take(), '/documentations/project/1/version/2');
      expect(n.take(), isNull);
    });

    test('sanitizes routes on set', () {
      final n = PendingDeepLinkNotifier()..set('/not/a/route');
      expect(n.take(), DeepLinks.fallback);
    });
  });

  group('LocalNotificationService.decodePayload', () {
    test('decodes JSON payloads', () {
      expect(
        LocalNotificationService.decodePayload('{"project_id":"1","version_id":"2"}'),
        {'project_id': '1', 'version_id': '2'},
      );
    });

    test('accepts legacy bare-route payloads', () {
      expect(LocalNotificationService.decodePayload('/projects/4'), {'route': '/projects/4'});
    });

    test('ignores garbage', () {
      expect(LocalNotificationService.decodePayload('not json'), isNull);
      expect(LocalNotificationService.decodePayload(''), isNull);
      expect(LocalNotificationService.decodePayload(null), isNull);
    });
  });
}
