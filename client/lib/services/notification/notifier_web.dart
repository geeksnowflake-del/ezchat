import 'dart:convert';
import 'dart:js_interop';

import '../../models/message_models.dart';
import 'platform_notifier.dart';

@JS('ezchatGetPushStatusJson')
external JSString _ezchatGetPushStatusJson();

@JS('ezchatSubscribePushJson')
external JSPromise<JSString> _ezchatSubscribePushJson(JSString vapidPublicKey);

/// 网页端 / iPhone Safari 提醒实现：
/// - 绝不加载任何安卓保活代码，0 冲突、0 后台耗电；
/// - 检测 Safari PWA “添加到主屏幕”与“通知权限”两步状态，通过免费 VAPID 接收离线锁屏通知。
class WebPlatformNotifier implements PlatformNotifier {
  @override
  Future<void> initialize({
    required void Function(int senderId) onNotificationTap,
  }) async {}

  @override
  Future<void> syncBackgroundGuard({required bool shouldRun}) async {
    // 浏览器与 Safari PWA 通过系统级 Web Push 接收离线通知，无需保活
  }

  @override
  Future<bool> showAlert(AlertEvent alert) async {
    // 离线推送由服务端 WebPushProvider 直接发往苹果/浏览器推送网关
    return false;
  }

  @override
  Future<AndroidPermissionStatus> checkPermissions() async =>
      const AndroidPermissionStatus.unsupported();

  @override
  Future<void> requestPermission(String permissionType) async {}

  @override
  WebPushUiState getWebPushState() {
    try {
      final raw = _ezchatGetPushStatusJson().toDart;
      final map = jsonDecode(raw) as Map<String, dynamic>;
      return WebPushUiState(
        isWebPlatform: true,
        supported: map['supported'] as bool? ?? false,
        isIos: map['isIos'] as bool? ?? false,
        isStandalone: map['isStandalone'] as bool? ?? false,
        isSecureContext: map['isSecureContext'] as bool? ?? false,
        permission: map['permission'] as String? ?? 'unsupported',
      );
    } catch (_) {
      return const WebPushUiState(
        isWebPlatform: true,
        supported: false,
        isIos: false,
        isStandalone: false,
        isSecureContext: false,
        permission: 'unsupported',
      );
    }
  }

  @override
  Future<WebPushCredentials> subscribeWebPush(String vapidPublicKey) async {
    final jsResult = await _ezchatSubscribePushJson(vapidPublicKey.toJS).toDart;
    final map = jsonDecode(jsResult.toDart) as Map<String, dynamic>;
    return WebPushCredentials(
      endpoint: map['endpoint'] as String,
      p256dh: map['p256dh'] as String,
      auth: map['auth'] as String,
    );
  }
}

PlatformNotifier createPlatformNotifierImpl() => WebPlatformNotifier();
