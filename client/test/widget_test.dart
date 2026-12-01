import 'package:ezchat_client/core/storage.dart';
import 'package:ezchat_client/core/url_helper.dart';
import 'package:ezchat_client/models/message_models.dart';
import 'package:ezchat_client/models/user_models.dart';
import 'package:ezchat_client/pages/home_page.dart';
import 'package:ezchat_client/pages/login_page.dart';
import 'package:ezchat_client/pages/settings_page.dart';
import 'package:ezchat_client/providers/app_provider.dart';
import 'package:ezchat_client/services/api_client.dart';
import 'package:ezchat_client/services/app_updater.dart';
import 'package:ezchat_client/services/notification/platform_notifier.dart';
import 'package:ezchat_client/services/ws_service.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _TestPlatformNotifier implements PlatformNotifier {
  final AndroidPermissionStatus mockPermStatus;

  _TestPlatformNotifier({
    this.mockPermStatus = const AndroidPermissionStatus.unsupported(),
  });

  @override
  Future<void> initialize({
    required void Function(int senderId) onNotificationTap,
  }) async {}

  @override
  Future<void> syncBackgroundGuard({required bool shouldRun}) async {}

  @override
  Future<bool> showAlert(AlertEvent alert) async => false;

  @override
  Future<AndroidPermissionStatus> checkPermissions() async => mockPermStatus;

  @override
  Future<void> requestPermission(String permissionType) async {}

  @override
  WebPushUiState getWebPushState() => const WebPushUiState.notWeb();

  @override
  Future<WebPushCredentials> subscribeWebPush(String vapidPublicKey) async =>
      const WebPushCredentials(endpoint: '', p256dh: '', auth: '');
}

Future<AppProvider> _createTestProvider({
  required AiClientStatus aiStatus,
  AndroidPermissionStatus permStatus =
      const AndroidPermissionStatus.unsupported(),
}) async {
  SharedPreferences.setMockInitialValues({
    'ezchat_server_url': 'https://1-2-3-4.sslip.io:18443',
  });
  final storage = await AppStorage.create();
  final provider = AppProvider(
    storage: storage,
    api: ApiClient(),
    ws: WsService(),
    notifier: _TestPlatformNotifier(mockPermStatus: permStatus),
  );
  provider.initialized = true;
  provider.currentUser = UserProfile(
    id: 2,
    username: 'alice',
    nickname: '爱丽丝',
    role: 'user',
    isActive: true,
    createdAt: DateTime(2026, 12, 1),
  );
  provider.aiStatus = aiStatus;
  return provider;
}

void main() {
  test('UrlHelper 正确保留自定义高位端口并转换 WSS', () {
    final uri = UrlHelper.buildWebSocketUri(
      baseUrl: 'https://1-2-3-4.sslip.io:18443/',
      token: 'abc',
      deviceId: 'dev-1',
    );
    expect(uri.scheme, 'wss');
    expect(uri.host, '1-2-3-4.sslip.io');
    expect(uri.port, 18443);
    expect(uri.path, '/ws');
    expect(uri.queryParameters['token'], 'abc');
    expect(uri.queryParameters['device_id'], 'dev-1');
  });

  testWidgets('登录页支持切换到邀请码注册模式并展示自定义端口地址框', (tester) async {
    final provider = await _createTestProvider(aiStatus: AiClientStatus.empty());
    provider.currentUser = null;

    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: provider,
        child: const MaterialApp(home: LoginPage()),
      ),
    );

    expect(find.text('服务器地址（支持自定义端口）'), findsOneWidget);
    expect(find.text('邀请码（必填）'), findsNothing);

    await tester.tap(find.text('还没有账号？使用邀请码注册'));
    await tester.pumpAndSettle();

    expect(find.text('邀请码（必填）'), findsOneWidget);
  });

  testWidgets('未获 AI 回复权限的用户在设置页完全看不到 AI 字样', (tester) async {
    final provider = await _createTestProvider(
      aiStatus: const AiClientStatus(
        userId: 2,
        showAiAutoReplyUi: false,
        autoReplyEnabled: false,
        autoReplyPersona: '',
        fullscreenEnabled: true,
        backgroundGuardNeeded: true,
      ),
    );

    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: provider,
        child: const MaterialApp(home: Scaffold(body: SettingsPage())),
      ),
    );

    expect(find.text('允许紧急消息全屏强提醒'), findsOneWidget);
    expect(find.text('AI 自动回复'), findsNothing);
    expect(find.textContaining('AI'), findsNothing);
  });

  testWidgets('已获 AI 回复权限的用户在设置页看到本地开关与状态说明输入框', (tester) async {
    final provider = await _createTestProvider(
      aiStatus: const AiClientStatus(
        userId: 2,
        showAiAutoReplyUi: true,
        autoReplyEnabled: true,
        autoReplyPersona: '开会中请稍等',
        fullscreenEnabled: true,
        backgroundGuardNeeded: true,
      ),
    );

    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: provider,
        child: const MaterialApp(home: Scaffold(body: SettingsPage())),
      ),
    );

    expect(find.text('AI 自动回复'), findsOneWidget);
    expect(find.text('保存状态说明'), findsOneWidget);
  });

  testWidgets('安卓端权限未开全时进入主页自动弹出引导并展示顶部横幅', (tester) async {
    final provider = await _createTestProvider(
      aiStatus: AiClientStatus.empty(),
      permStatus: const AndroidPermissionStatus(
        supported: true,
        notificationGranted: false,
        batteryOptimizationIgnored: false,
        overlayGranted: true,
      ),
    );

    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: provider,
        child: const MaterialApp(home: HomePage()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('开启提醒权限，不错过重要消息'), findsOneWidget);
    expect(find.text('还有 2 项提醒权限未开启，可能错过紧急消息'), findsOneWidget);
  });

  test('AppUpdater 镜像加速前缀与 version.json 解析正确', () {
    expect(
      AppUpdater.applyMirrorPrefix('https://github.com/a/b.apk', ''),
      'https://github.com/a/b.apk',
    );
    expect(
      AppUpdater.applyMirrorPrefix(
        'https://github.com/a/b.apk',
        'https://gh-proxy.com',
      ),
      'https://gh-proxy.com/https://github.com/a/b.apk',
    );
    final info = RemoteReleaseInfo.fromJson({
      'build_number': 12,
      'version_name': '1.0.12',
      'apk_url': 'https://github.com/a/b.apk',
      'notes': '新版更新',
    });
    expect(info.buildNumber, 12);
    expect(info.versionName, '1.0.12');
  });
}
