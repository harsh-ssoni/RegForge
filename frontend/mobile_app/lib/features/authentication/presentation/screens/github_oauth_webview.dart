import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/core/network/api_endpoints.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/features/authentication/providers/auth_provider.dart';
import 'package:mobile_app/providers/app_providers.dart';
import 'package:mobile_app/shared/widgets/app_button.dart';
import 'package:mobile_app/shared/widgets/app_text_field.dart';
import 'package:mobile_app/shared/widgets/status_badge.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:webview_flutter/webview_flutter.dart';

class GitHubOAuthWebView extends ConsumerStatefulWidget {
  const GitHubOAuthWebView({super.key});

  @override
  ConsumerState<GitHubOAuthWebView> createState() => _GitHubOAuthWebViewState();
}

class _GitHubOAuthWebViewState extends ConsumerState<GitHubOAuthWebView> {
  WebViewController? _controller;
  WebViewCookieManager? _cookieManager;

  bool _isLoading = true;
  int _progress = 0;
  bool _sessionCaptured = false;
  String? _errorMessage;

  // Web fallback controllers
  final TextEditingController _sessionTokenController = TextEditingController();
  bool _isConnecting = false;

  @override
  void initState() {
    super.initState();
    _initWebView();
  }

  @override
  void dispose() {
    _sessionTokenController.dispose();
    super.dispose();
  }

  void _initWebView() {
    if (kIsWeb) {
      setState(() => _isLoading = false);
      return;
    }

    _cookieManager = WebViewCookieManager();

    final config = ref.read(appConfigProvider);
    final initialUrl = '${config.apiBaseUrl}${ApiEndpoints.githubLogin}';

    _controller = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setUserAgent('Mozilla/5.0 (Linux; Android 10; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
      ..setNavigationDelegate(
        NavigationDelegate(
          onProgress: (progress) {
            if (mounted) {
              setState(() => _progress = progress);
            }
          },
          onPageStarted: (url) {
            if (mounted) {
              setState(() => _isLoading = true);
            }
            _inspectUrlAndCookies(url);
          },
          onPageFinished: (url) {
            if (mounted) {
              setState(() => _isLoading = false);
            }
            _inspectUrlAndCookies(url);
          },
          onNavigationRequest: (NavigationRequest request) {
            final destination = request.url;
            _inspectUrlAndCookies(destination);
            return NavigationDecision.navigate;
          },
          onWebResourceError: (WebResourceError error) {
            if (error.errorCode == -999 || error.description.contains('net::ERR_ABORTED')) {
              return;
            }
            if (mounted && !_sessionCaptured) {
              setState(() {
                _errorMessage = 'Connection error: ${error.description}';
              });
            }
          },
        ),
      )
      ..loadRequest(Uri.parse(initialUrl));
  }

  Future<void> _inspectUrlAndCookies(String url) async {
    if (kIsWeb || _cookieManager == null) return;
    if (_sessionCaptured) return;

    final config = ref.read(appConfigProvider);

    try {
      final backendUri = Uri.parse(config.apiBaseUrl);
      final cookies = await _cookieManager!.getCookies(domain: backendUri);
      for (final cookie in cookies) {
        if (cookie.name == AppConstants.sessionCookieName && cookie.value.isNotEmpty) {
          _onSessionFound(cookie.value);
          return;
        }
      }

      if (url.startsWith(config.webAppUrl) ||
          url.contains('/api/auth/github/callback') ||
          url.contains('code=')) {
        final refreshedCookies = await _cookieManager!.getCookies(domain: backendUri);
        for (final cookie in refreshedCookies) {
          if (cookie.name == AppConstants.sessionCookieName && cookie.value.isNotEmpty) {
            _onSessionFound(cookie.value);
            return;
          }
        }
      }
    } catch (e) {
      debugPrint('GitHubOAuthWebView cookie inspection notice: $e');
    }
  }

  Future<void> _onSessionFound(String sessionId) async {
    if (_sessionCaptured) return;
    _sessionCaptured = true;

    setState(() => _isLoading = true);

    final success = await ref.read(authProvider.notifier).handleSessionAcquired(sessionId);

    if (mounted) {
      if (success) {
        context.pop(true);
      } else {
        setState(() {
          _sessionCaptured = false;
          _isLoading = false;
          _errorMessage = 'Failed to verify session profile with backend.';
        });
      }
    }
  }

  Future<void> _onLaunchWebOAuth() async {
    final config = ref.read(appConfigProvider);
    final oauthUri = Uri.parse('${config.apiBaseUrl}${ApiEndpoints.githubLogin}');
    if (await canLaunchUrl(oauthUri)) {
      await launchUrl(oauthUri, webOnlyWindowName: '_blank');
    }
  }

  Future<void> _onCheckBackendSession() async {
    setState(() => _isConnecting = true);
    final success = await ref.read(authProvider.notifier).syncWithBackendSession();
    if (mounted) {
      setState(() => _isConnecting = false);
      if (success) {
        context.pop(true);
      }
    }
  }

  Future<void> _onConnectWithToken() async {
    final token = _sessionTokenController.text.trim();
    if (token.isEmpty) {
      setState(() {
        _errorMessage = 'Please enter a valid session ID or token.';
      });
      return;
    }

    setState(() => _isConnecting = true);
    final success = await ref.read(authProvider.notifier).handleSessionAcquired(token);
    if (mounted) {
      setState(() => _isConnecting = false);
      if (success) {
        context.pop(true);
      }
    }
  }

  Future<void> _onConnectDemoSession() async {
    setState(() => _isConnecting = true);
    final success = await ref.read(authProvider.notifier).loginWithDemoSession();
    if (mounted) {
      setState(() => _isConnecting = false);
      if (success) {
        context.pop(true);
      }
    }
  }

  Widget _buildWebAuthView(BuildContext context) {
    final config = ref.read(appConfigProvider);

    return SingleChildScrollView(
      padding: const EdgeInsets.symmetric(horizontal: 24.0, vertical: 32.0),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Container(
                padding: const EdgeInsets.all(28),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: AppColors.border),
                  boxShadow: const [
                    BoxShadow(
                      color: AppColors.shadowElevated,
                      blurRadius: 24,
                      offset: Offset(0, 8),
                    ),
                  ],
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: AppColors.primaryPurple,
                            borderRadius: BorderRadius.circular(14),
                          ),
                          child: const Icon(
                            Icons.auto_awesome,
                            color: Colors.white,
                            size: 28,
                          ),
                        ),
                        const SizedBox(width: 16),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('Connect to RegForge API', style: AppTypography.h3),
                              const SizedBox(height: 4),
                              Row(
                                children: [
                                  const StatusBadge(
                                    status: 'online',
                                    customLabel: 'FastAPI Backend',
                                  ),
                                  const SizedBox(width: 8),
                                  Expanded(
                                    child: Text(
                                      config.apiBaseUrl,
                                      style: AppTypography.caption.copyWith(
                                        fontFamily: 'monospace',
                                        color: AppColors.textSecondary,
                                      ),
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 24),
                    const Divider(color: AppColors.border),
                    const SizedBox(height: 20),

                    const Text(
                      'Option 1: Sign in with GitHub in Browser',
                      style: AppTypography.labelMedium,
                    ),
                    const SizedBox(height: 6),
                    Text(
                      'Opens ${config.apiBaseUrl}${ApiEndpoints.githubLogin} in a secure tab.',
                      style: AppTypography.bodySmall,
                    ),
                    const SizedBox(height: 12),
                    AppButton(
                      label: 'Authorize with GitHub (Opens Tab)',
                      icon: const Icon(Icons.open_in_new_rounded, size: 18),
                      onPressed: _onLaunchWebOAuth,
                      variant: AppButtonVariant.primary,
                      width: double.infinity,
                    ),
                    const SizedBox(height: 12),
                    AppButton(
                      label: 'Check Active Session',
                      icon: const Icon(Icons.sync_rounded, size: 18),
                      onPressed: _isConnecting ? null : _onCheckBackendSession,
                      isLoading: _isConnecting,
                      variant: AppButtonVariant.secondary,
                      width: double.infinity,
                    ),

                    const SizedBox(height: 28),
                    const Row(
                      children: [
                        Expanded(child: Divider(color: AppColors.border)),
                        Padding(
                          padding: EdgeInsets.symmetric(horizontal: 12),
                          child: Text('OR CONNECT DIRECTLY', style: AppTypography.caption),
                        ),
                        Expanded(child: Divider(color: AppColors.border)),
                      ],
                    ),
                    const SizedBox(height: 20),

                    AppTextField(
                      controller: _sessionTokenController,
                      label: 'Session Token / Cookie',
                      hintText: 'Enter active regforge_session ID',
                      prefixIcon: const Icon(Icons.key_rounded, size: 20, color: AppColors.primaryPurple),
                    ),
                    const SizedBox(height: 12),
                    AppButton(
                      label: 'Connect with Session ID',
                      onPressed: _isConnecting ? null : _onConnectWithToken,
                      isLoading: _isConnecting,
                      variant: AppButtonVariant.outline,
                      width: double.infinity,
                    ),

                    const SizedBox(height: 24),
                    const Divider(color: AppColors.border),
                    const SizedBox(height: 16),

                    Center(
                      child: TextButton.icon(
                        onPressed: _isConnecting ? null : _onConnectDemoSession,
                        icon: const Icon(Icons.developer_mode_rounded, size: 18),
                        label: const Text('Enter in Local Development Mode'),
                        style: TextButton.styleFrom(
                          foregroundColor: AppColors.primaryPurple,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Sign in with GitHub', style: AppTypography.h3),
        leading: IconButton(
          icon: const Icon(Icons.close_rounded),
          onPressed: () => context.pop(false),
        ),
        bottom: _isLoading
            ? PreferredSize(
                preferredSize: const Size.fromHeight(2),
                child: LinearProgressIndicator(
                  value: _progress > 0 && _progress < 100 ? _progress / 100.0 : null,
                  backgroundColor: AppColors.border,
                  valueColor: const AlwaysStoppedAnimation<Color>(AppColors.primaryPurple),
                ),
              )
            : null,
      ),
      body: Stack(
        children: [
          if (!kIsWeb && _controller != null)
            WebViewWidget(controller: _controller!)
          else
            _buildWebAuthView(context),

          if (_errorMessage != null)
            Center(
              child: Container(
                margin: const EdgeInsets.all(24),
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.errorBorder),
                  boxShadow: const [
                    BoxShadow(
                      color: AppColors.shadowElevated,
                      blurRadius: 16,
                      offset: Offset(0, 4),
                    ),
                  ],
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(Icons.warning_amber_rounded, color: AppColors.error, size: 36),
                    const SizedBox(height: 12),
                    const Text('Authentication Notice', style: AppTypography.h4),
                    const SizedBox(height: 8),
                    Text(_errorMessage!, style: AppTypography.bodySmall, textAlign: TextAlign.center),
                    const SizedBox(height: 16),
                    ElevatedButton(
                      onPressed: () {
                        setState(() {
                          _errorMessage = null;
                        });
                        if (!kIsWeb && _controller != null) {
                          final config = ref.read(appConfigProvider);
                          _controller!.loadRequest(Uri.parse('${config.apiBaseUrl}${ApiEndpoints.githubLogin}'));
                        }
                      },
                      child: const Text('Dismiss'),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}
