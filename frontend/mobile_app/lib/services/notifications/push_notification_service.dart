import 'dart:async';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/features/notifications/providers/notifications_provider.dart';
import 'package:mobile_app/services/notifications/deep_link.dart';
import 'package:mobile_app/services/notifications/local_notification_service.dart';

/// Where push delivery stands on this device; shown on the Profile screen.
enum PushStatus {
  /// Web/desktop: FCM push isn't used.
  unsupported,

  /// Firebase isn't configured in this build (no google-services.json).
  notConfigured,

  /// The user declined the notification permission.
  permissionDenied,

  /// Token registered with RegForge, but the backend has no Firebase
  /// credentials, so it records notifications without pushing them.
  serverPushDisabled,

  /// Fully working.
  enabled,

  /// Not attempted yet (signed out).
  idle,
}

final pushStatusProvider = StateProvider<PushStatus>((ref) => PushStatus.idle);

/// Runs in a background isolate when a message arrives while the app is in
/// the background or terminated. Notification messages are displayed by the
/// OS itself (lock screen included); this only has to exist and initialise
/// Firebase so the plugin can deliver data to it.
@pragma('vm:entry-point')
Future<void> firebaseMessagingBackgroundHandler(RemoteMessage message) async {
  try {
    await Firebase.initializeApp();
  } catch (_) {}
}

class PushNotificationService {
  final Ref _ref;
  final LocalNotificationService _local = LocalNotificationService();
  final Set<String> _shownForeground = {};
  bool _started = false;
  bool _firebaseReady = false;
  String? _token;
  StreamSubscription<String>? _tokenRefreshSub;

  PushNotificationService(this._ref);

  bool get _isMobile =>
      !kIsWeb &&
      (defaultTargetPlatform == TargetPlatform.android || defaultTargetPlatform == TargetPlatform.iOS);

  /// Call once at startup. Sets up channels and tap handling, and captures a
  /// notification that launched the app from terminated state.
  Future<void> start() async {
    if (_started) return;
    _started = true;
    if (!_isMobile) {
      _setStatus(PushStatus.unsupported);
      return;
    }

    await _local.initialize();
    _local.onTap = _openFromData;

    try {
      if (Firebase.apps.isEmpty) await Firebase.initializeApp();
      _firebaseReady = true;
    } catch (e) {
      debugPrint('Push: Firebase not configured ($e). Notifications still sync in-app.');
      _setStatus(PushStatus.notConfigured);
    }

    if (_firebaseReady) {
      final messaging = FirebaseMessaging.instance;
      FirebaseMessaging.onMessage.listen(_onForegroundMessage);
      FirebaseMessaging.onMessageOpenedApp.listen((m) => _openFromData(m.data));
      // iOS shows foreground notifications natively; Android needs a local one.
      await messaging.setForegroundNotificationPresentationOptions(
        alert: true,
        badge: true,
        sound: true,
      );
      final initial = await messaging.getInitialMessage();
      if (initial != null) _openFromData(initial.data);
    }

    final localLaunch = await _local.launchPayload();
    if (localLaunch != null) _openFromData(localLaunch);
  }

  /// Call after sign-in (and on every app start while signed in): asks for
  /// permission once and registers this device's token with the backend.
  Future<void> registerForCurrentUser() async {
    if (!_isMobile || !_firebaseReady) return;
    final messaging = FirebaseMessaging.instance;
    try {
      final settings = await messaging.requestPermission(alert: true, badge: true, sound: true);
      if (settings.authorizationStatus == AuthorizationStatus.denied) {
        _setStatus(PushStatus.permissionDenied);
        return;
      }
      final token = await messaging.getToken();
      if (token == null) return;
      await _register(token);
      _tokenRefreshSub ??= messaging.onTokenRefresh.listen(_register);
    } catch (e) {
      debugPrint('Push: registration failed: $e');
    }
  }

  /// Call before signing out so this phone stops receiving the user's alerts.
  Future<void> unregisterCurrentDevice() async {
    final token = _token;
    _token = null;
    await _tokenRefreshSub?.cancel();
    _tokenRefreshSub = null;
    _setStatus(PushStatus.idle);
    if (token == null) return;
    try {
      await _ref.read(notificationApiServiceProvider).unregisterDevice(token);
    } catch (e) {
      debugPrint('Push: unregister failed (continuing sign-out): $e');
    }
  }

  Future<void> _register(String token) async {
    _token = token;
    try {
      final serverPush = await _ref.read(notificationApiServiceProvider).registerDevice(
            token: token,
            platform: defaultTargetPlatform == TargetPlatform.iOS ? 'ios' : 'android',
            appVersion: AppConstants.appVersion,
          );
      _setStatus(serverPush ? PushStatus.enabled : PushStatus.serverPushDisabled);
    } catch (e) {
      debugPrint('Push: backend device registration failed: $e');
    }
  }

  void _onForegroundMessage(RemoteMessage message) {
    // Keep the in-app feed and badge current regardless of display.
    _ref.read(notificationsProvider.notifier).load(silent: true);

    if (defaultTargetPlatform != TargetPlatform.android) return;
    final notification = message.notification;
    if (notification == null) return;

    final key = message.data['notification_id']?.toString() ?? message.messageId ?? '';
    if (key.isNotEmpty && !_shownForeground.add(key)) return; // duplicate delivery
    _local.show(
      id: int.tryParse(message.data['notification_id']?.toString() ?? '') ?? key.hashCode,
      title: notification.title ?? 'RegForge',
      body: notification.body ?? '',
      data: message.data,
      tag: key.isEmpty ? null : 'regforge-$key',
    );
  }

  void _openFromData(Map<String, dynamic> data) {
    final route = DeepLinks.fromData(data);
    final id = int.tryParse(data['notification_id']?.toString() ?? '');
    if (id != null) {
      // Best effort; requires a valid session, which may not exist yet.
      _ref.read(notificationsProvider.notifier).markAsRead(id).catchError((_) {});
    }
    // The app shell navigates once the user is authenticated (see main.dart).
    _ref.read(pendingDeepLinkProvider.notifier).set(route);
  }

  void _setStatus(PushStatus status) {
    _ref.read(pushStatusProvider.notifier).state = status;
  }
}

final pushNotificationServiceProvider = Provider<PushNotificationService>(
  (ref) => PushNotificationService(ref),
);
