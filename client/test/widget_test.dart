import 'package:ezchat_client/core/storage.dart';
import 'package:ezchat_client/core/url_helper.dart';
import 'package:ezchat_client/models/message_models.dart';
import 'package:ezchat_client/models/user_models.dart';
import 'package:ezchat_client/pages/login_page.dart';
import 'package:ezchat_client/pages/settings_page.dart';
import 'package:ezchat_client/providers/app_provider.dart';
import 'package:ezchat_client/services/api_client.dart';
import 'package:ezchat_client/services/notification/platform_notifier.dart';
import 'package:ezchat_client/services/ws_service.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _TestPlatformNotifier implements PlatformNotifier {
  @override
  Future<void> initialize({
    required void Function(int senderId) onNotificationTap,
  }) async {}

  @override
  Future<void> syncBackgroundGuard({required bool shouldRun}) async {}

  @override
  Future<void> showAlert(AlertEvent alert) async {}

  @override
  Future<AndroidPermissionStatus> checkPermissions() async =>
      const AndroidPermissionStatus.unsupported();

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
}) async {
  SharedPreferences.setMockInitialValues({
    'ezchat_server_url': 'https://1-2-3-4.sslip.io:18443',
  });
  final storage = await AppStorage.create();
  final provider = AppProvider(
    storage: storage,
    api: ApiClient(),
    ws: WsService(),
    notifier: _TestPlatformNotifier(),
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
}
