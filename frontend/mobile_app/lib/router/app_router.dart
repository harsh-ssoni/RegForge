import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/features/authentication/presentation/screens/github_oauth_webview.dart';
import 'package:mobile_app/features/authentication/presentation/screens/login_screen.dart';
import 'package:mobile_app/features/authentication/providers/auth_provider.dart';
import 'package:mobile_app/features/dashboard/presentation/screens/dashboard_screen.dart';
import 'package:mobile_app/features/documentations/presentation/screens/documentation_catalog_screen.dart';
import 'package:mobile_app/features/documentations/presentation/screens/documentation_workspace_screen.dart';
import 'package:mobile_app/features/documentations/presentation/screens/historical_version_screen.dart';
import 'package:mobile_app/features/notifications/presentation/screens/notification_center_screen.dart';
import 'package:mobile_app/features/profile/presentation/screens/profile_screen.dart';
import 'package:mobile_app/features/projects/presentation/screens/project_details_screen.dart';
import 'package:mobile_app/features/projects/presentation/screens/projects_screen.dart';
import 'package:mobile_app/features/profile/presentation/screens/system_health_screen.dart';
import 'package:mobile_app/features/splash/presentation/screens/splash_screen.dart';
import 'package:mobile_app/router/route_guards.dart';
import 'package:mobile_app/shared/layouts/scaffold_with_nav_bar.dart';

final _rootNavigatorKey = GlobalKey<NavigatorState>();
final _shellNavigatorDashboard = GlobalKey<NavigatorState>(debugLabel: 'dashboardNav');
final _shellNavigatorProjects = GlobalKey<NavigatorState>(debugLabel: 'projectsNav');
final _shellNavigatorDocs = GlobalKey<NavigatorState>(debugLabel: 'docsNav');
final _shellNavigatorAlerts = GlobalKey<NavigatorState>(debugLabel: 'alertsNav');
final _shellNavigatorProfile = GlobalKey<NavigatorState>(debugLabel: 'profileNav');

/// Re-runs the router's redirect when auth state changes, without
/// rebuilding the GoRouter (which would drop the navigation stack and any
/// in-flight deep link from a notification tap).
class _AuthRefresh extends ChangeNotifier {
  _AuthRefresh(Ref ref) {
    ref.listen<AuthState>(authProvider, (previous, next) {
      if (previous.runtimeType != next.runtimeType) notifyListeners();
    });
  }
}

final appRouterProvider = Provider<GoRouter>((ref) {
  final refresh = _AuthRefresh(ref);
  ref.onDispose(refresh.dispose);

  final router = GoRouter(
    navigatorKey: _rootNavigatorKey,
    initialLocation: '/splash',
    refreshListenable: refresh,
    redirect: (context, state) => RouteGuards.authGuard(context, state, ref.read(authProvider)),
    routes: [
      GoRoute(
        path: '/splash',
        builder: (context, state) => const SplashScreen(),
      ),
      GoRoute(
        path: '/login',
        builder: (context, state) => const LoginScreen(),
      ),
      GoRoute(
        path: '/auth/github-oauth',
        parentNavigatorKey: _rootNavigatorKey,
        builder: (context, state) => const GitHubOAuthWebView(),
      ),
      StatefulShellRoute.indexedStack(
        builder: (context, state, navigationShell) {
          return ScaffoldWithNavBar(navigationShell: navigationShell);
        },
        branches: [
          // Branch 0: Dashboard
          StatefulShellBranch(
            navigatorKey: _shellNavigatorDashboard,
            routes: [
              GoRoute(
                path: '/dashboard',
                builder: (context, state) => const DashboardScreen(),
              ),
            ],
          ),

          // Branch 1: Projects
          StatefulShellBranch(
            navigatorKey: _shellNavigatorProjects,
            routes: [
              GoRoute(
                path: '/projects',
                builder: (context, state) => const ProjectsScreen(),
                routes: [
                  GoRoute(
                    path: ':projectId',
                    builder: (context, state) {
                      final projectId = int.tryParse(state.pathParameters['projectId'] ?? '') ?? 0;
                      return ProjectDetailsScreen(projectId: projectId);
                    },
                  ),
                ],
              ),
            ],
          ),

          // Branch 2: Documentation Catalog & Workspaces
          StatefulShellBranch(
            navigatorKey: _shellNavigatorDocs,
            routes: [
              GoRoute(
                path: '/documentations',
                builder: (context, state) => const DocumentationCatalogScreen(),
                routes: [
                  GoRoute(
                    path: 'project/:projectId/version/:versionId',
                    parentNavigatorKey: _rootNavigatorKey,
                    builder: (context, state) {
                      final projectId = int.tryParse(state.pathParameters['projectId'] ?? '') ?? 0;
                      final versionId = int.tryParse(state.pathParameters['versionId'] ?? '') ?? 0;
                      return DocumentationWorkspaceScreen(
                        projectId: projectId,
                        versionId: versionId,
                      );
                    },
                  ),
                  GoRoute(
                    path: ':docId/history/:versionId',
                    parentNavigatorKey: _rootNavigatorKey,
                    builder: (context, state) {
                      final docId = int.tryParse(state.pathParameters['docId'] ?? '') ?? 0;
                      final versionId = int.tryParse(state.pathParameters['versionId'] ?? '') ?? 0;
                      return HistoricalVersionScreen(
                        documentationId: docId,
                        versionId: versionId,
                      );
                    },
                  ),
                ],
              ),
            ],
          ),

          // Branch 3: Notifications / Alerts
          StatefulShellBranch(
            navigatorKey: _shellNavigatorAlerts,
            routes: [
              GoRoute(
                path: '/notifications',
                builder: (context, state) => const NotificationCenterScreen(),
              ),
            ],
          ),

          // Branch 4: Profile & Settings
          StatefulShellBranch(
            navigatorKey: _shellNavigatorProfile,
            routes: [
              GoRoute(
                path: '/profile',
                builder: (context, state) => const ProfileScreen(),
                routes: [
                  GoRoute(
                    path: 'system-health',
                    parentNavigatorKey: _rootNavigatorKey,
                    builder: (context, state) => const SystemHealthScreen(),
                  ),
                ],
              ),
            ],
          ),
        ],
      ),
    ],
  );
  ref.onDispose(router.dispose);
  return router;
});
