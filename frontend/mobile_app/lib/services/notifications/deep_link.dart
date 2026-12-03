import 'package:flutter_riverpod/flutter_riverpod.dart';

/// Deep links that a notification is allowed to open.
///
/// Payloads come from the network (FCM data) and from persisted local
/// notifications, so they are treated as untrusted: anything that does not
/// match an allowed in-app route falls back to the Alerts tab instead of
/// navigating somewhere unexpected or crashing the router.
class DeepLinks {
  DeepLinks._();

  static const String fallback = '/notifications';

  static final List<RegExp> _allowed = [
    RegExp(r'^/documentations/project/\d+/version/\d+$'),
    RegExp(r'^/documentations/\d+/history/\d+$'),
    RegExp(r'^/projects/\d+$'),
    RegExp(r'^/documentations$'),
    RegExp(r'^/notifications$'),
    RegExp(r'^/dashboard$'),
  ];

  static bool isAllowed(String? route) =>
      route != null && _allowed.any((pattern) => pattern.hasMatch(route));

  /// Builds the target route from a notification data map.
  ///
  /// Prefers explicit ids over the server-provided `route` so that an
  /// outdated route format still resolves to the right document.
  static String fromData(Map<String, dynamic> data) {
    final projectId = int.tryParse('${data['project_id'] ?? ''}');
    final versionId = int.tryParse('${data['version_id'] ?? ''}');
    if (projectId != null && projectId > 0 && versionId != null && versionId > 0) {
      return '/documentations/project/$projectId/version/$versionId';
    }
    final route = data['route']?.toString();
    if (isAllowed(route)) return route!;
    if (projectId != null && projectId > 0) return '/projects/$projectId';
    return fallback;
  }

  static String sanitize(String? route) => isAllowed(route) ? route! : fallback;
}

/// A route requested by a notification tap that has not been opened yet.
///
/// Set when the user taps a notification (possibly before the app finished
/// starting or while signed out); consumed by the router once the user is
/// authenticated, so the tap survives cold start and re-login.
class PendingDeepLinkNotifier extends StateNotifier<String?> {
  PendingDeepLinkNotifier() : super(null);

  void set(String route) => state = DeepLinks.sanitize(route);

  /// Returns the pending route and clears it.
  String? take() {
    final route = state;
    state = null;
    return route;
  }
}

final pendingDeepLinkProvider =
    StateNotifierProvider<PendingDeepLinkNotifier, String?>((ref) => PendingDeepLinkNotifier());
