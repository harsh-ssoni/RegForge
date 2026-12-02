# RegForge Mobile Application

The official Flutter mobile application for **RegForge**, an AI-powered DevOps and repository-intelligence platform.

RegForge Mobile connects directly to the existing RegForge FastAPI backend, sharing the same PostgreSQL database, GitHub App synchronization, Celery workers, and Ollama documentation generation pipelines.

---

## 1. Technology Stack

| Layer | Technology |
|---|---|
| **Framework** | Flutter 3.47+ / Dart 3.14+ |
| **State Management** | Riverpod (`flutter_riverpod`) |
| **Routing** | GoRouter (`go_router`) with `StatefulShellRoute` |
| **Networking** | Dio (`dio`) with custom cookie & error interceptors |
| **Secure Storage** | `flutter_secure_storage` (Hardware encrypted Keystore / Keychain) |
| **Configuration** | `flutter_dotenv` (.env environment loading) |
| **Markdown Rendering** | `flutter_markdown` with code blocks and link handling |
| **Local Notifications** | `flutter_local_notifications` |
| **Authentication** | In-app OAuth Webview (`webview_flutter`) with session cookie extraction |
| **External Navigation** | `url_launcher` |

---

## 2. Directory Structure

```
frontend/mobile_app/
├── lib/
│   ├── main.dart                                   # App entry point & ProviderScope
│   │
│   ├── config/
│   │   ├── env/app_env.dart                        # Environment loader (.env)
│   │   ├── app_config.dart                         # Runtime app config (Base URLs, timeouts)
│   │   └── app_constants.dart                      # Session cookies, timeouts, storage keys
│   │
│   ├── core/
│   │   ├── errors/                                 # Typed exceptions & failure mappings
│   │   ├── network/                                # DioClient, ApiEndpoints, Interceptors
│   │   ├── theme/                                  # AppColors, AppTypography, AppTheme
│   │   └── utils/                                  # DateFormatter, TextUtils (SHA, word count)
│   │
│   ├── models/
│   │   ├── auth/user_model.dart                    # User profile mapping /api/users/me
│   │   ├── documentation/documentation_models.dart # Version, Catalog, Commit, Generation models
│   │   ├── documentation/documentation_status_model.dart # Stale & divergence tracking
│   │   ├── notification/app_notification_model.dart# Typed notifications
│   │   ├── overview/telemetry_model.dart           # KPIs & recent activities
│   │   ├── project/project_model.dart              # RegForge projects
│   │   ├── project/analysis_model.dart             # AST & code analysis metrics
│   │   └── repository/repository_model.dart        # Synced GitHub repositories
│   │
│   ├── services/
│   │   ├── api/                                    # Documentation, Project, Overview, GitHub APIs
│   │   ├── auth/auth_service.dart                  # Session management & user profile
│   │   ├── notifications/                          # LocalNotificationService & Storage
│   │   └── storage/secure_storage_service.dart     # Hardware encrypted storage
│   │
│   ├── features/
│   │   ├── splash/                                 # Startup session verification
│   │   ├── authentication/                         # Login screen & GitHub OAuth webview
│   │   ├── dashboard/                              # 2x2 KPI grid & Recent activities
│   │   ├── projects/                               # Project listing, search & details
│   │   ├── documentations/                         # Catalog, Workspace, Editor, Commit Dialog
│   │   ├── notifications/                          # Notification center & unread filtering
│   │   └── profile/                                # User identity, settings & sign out
│   │
│   ├── shared/
│   │   ├── layouts/scaffold_with_nav_bar.dart      # 5-tab bottom navigation with live badge
│   │   └── widgets/                                # AppButton, StatusBadge, MarkdownViewer...
│   │
│   ├── router/
│   │   ├── app_router.dart                         # GoRouter configuration
│   │   └── route_guards.dart                       # Session protection
│   │
│   └── providers/app_providers.dart                # Core Riverpod providers
│
├── test/                                           # Unit & integration test suites
├── .env.example                                    # Environment template
└── pubspec.yaml                                    # Dependencies
```

---

## 3. Quick Start & Setup

### Prerequisites
1. Flutter SDK (`3.47.0` or later)
2. Running RegForge FastAPI Backend (`http://127.0.0.1:8001`)

### Step 1: Install Dependencies
Open a developer terminal and run:
```powershell
cd D:\ReqForge\frontend\mobile_app
flutter pub get
```

### Step 2: Configure Environment
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```

Default hosts configured in `.env`:
- **Android Emulator:** `http://10.0.2.2:8001` (AppEnv automatically handles this resolution)
- **Windows / Web / iOS Simulator:** `http://127.0.0.1:8001`
- **Physical Device on LAN:** Set `API_BASE_URL=http://<YOUR_LAN_IP>:8001`

### Step 3: Run the Application
```powershell
# For Android
flutter run -d android

# For Windows Desktop
flutter run -d windows
```

### Step 4: Run Tests
```powershell
flutter test
```

---

## 4. Key Architectural Highlights

### GitHub OAuth & Cookie Bridging
FastAPI manages sessions via an `HttpOnly` cookie (`regforge_session`). On mobile, the app opens `/api/auth/github/login` inside an in-app webview (`webview_flutter`), handles the CSRF `github_oauth_state` cookie, intercepts the final 302 navigation settling on `http://localhost:3000/{username}`, extracts `regforge_session` via `WebViewCookieManager`, stores it in `FlutterSecureStorage`, and injects `Cookie: regforge_session=<id>` into all subsequent Dio requests.

### Real-Time AI Documentation Generation
The workspace features a live 5-stage progress indicator:
1. *Task Queued*
2. *Repository Snapshot*
3. *RAG & Graph Indexing*
4. *Ollama AI Writer (`qwen2.5-coder:7b`)*
5. *Markdown Assembly & Persistence*

With a live elapsed stopwatch timer, 4-second polling during synthesis, and local system notification dispatch upon completion.
