import '../../models/message_models.dart';
import 'notifier_mobile.dart'
    if (dart.library.js_interop) 'notifier_web.dart' as impl;

/// 安卓提醒所需的关键系统权限体检快照。
class AndroidPermissionStatus {
  final bool supported;
  final bool notificationGranted;
  final bool batteryOptimizationIgnored;
  final bool overlayGranted;
  final bool fullScreenIntentGranted;

  const AndroidPermissionStatus({
    required this.supported,
    required this.notificationGranted,
    required this.batteryOptimizationIgnored,
    required this.overlayGranted,
    this.fullScreenIntentGranted = true,
  });

  const AndroidPermissionStatus.unsupported()
      : supported = false,
        notificationGranted = true,
        batteryOptimizationIgnored = true,
        overlayGranted = true,
        fullScreenIntentGranted = true;

  bool get allReady =>
      !supported ||
      (notificationGranted &&
          batteryOptimizationIgnored &&
          overlayGranted &&
          fullScreenIntentGranted);
}

/// 网页端 / iPhone Safari 离线推送环境状态（用于自动展示两步引导）。
class WebPushUiState {
  final bool isWebPlatform;
  final bool supported;
  final bool isIos;
  final bool isStandalone;
  final bool isSecureContext;
  final String permission; // granted / default / denied / unsupported

  const WebPushUiState({
    required this.isWebPlatform,
    required this.supported,
    required this.isIos,
    required this.isStandalone,
    required this.isSecureContext,
    required this.permission,
  });

  const WebPushUiState.notWeb()
      : isWebPlatform = false,
        supported = false,
        isIos = false,
        isStandalone = false,
        isSecureContext = false,
        permission = 'unsupported';

  bool get isSubscribedReady => permission == 'granted';
  bool get needsAddToHomeScreen => isWebPlatform && isIos && !isStandalone;
}

/// 浏览器 Web Push 订阅三元组凭证。
class WebPushCredentials {
  final String endpoint;
  final String p256dh;
  final String auth;

  const WebPushCredentials({
    required this.endpoint,
    required this.p256dh,
    required this.auth,
  });
}

/// 跨平台提醒适配器统一接口：
/// - 安卓端（notifier_mobile.dart）：低功耗前台保活、系统通知与全屏强提醒；
/// - 网页端/Safari（notifier_web.dart）：零保活，提供 Safari PWA 两步引导与免费 Web Push 订阅。
abstract class PlatformNotifier {
  Future<void> initialize({
    required void Function(int senderId) onNotificationTap,
  });

  /// 按需启停后台守护：仅安卓端且管理员开启通知判断时启动，否则彻底停止做到 0 耗电。
  Future<void> syncBackgroundGuard({required bool shouldRun});

  /// 触发高优提醒（important 弹标准系统通知；urgent 同步弹全屏通知与原生全屏悬浮窗）。
  /// 返回 true 表示已由系统原生全屏悬浮窗接管展示，Flutter 无需再重复推入页面。
  Future<bool> showAlert(AlertEvent alert);

  /// 查询安卓端提醒权限状态（非安卓平台返回 unsupported）。
  Future<AndroidPermissionStatus> checkPermissions();

  /// 请求指定安卓权限：notification / battery / overlay。
  Future<void> requestPermission(String permissionType);

  /// 查询网页端 / Safari PWA 当前所处步骤状态（移动端返回 notWeb）。
  WebPushUiState getWebPushState();

  /// 在用户点击按钮后申请浏览器通知权限并生成免费 Web Push 订阅凭证。
  Future<WebPushCredentials> subscribeWebPush(String vapidPublicKey);
}

PlatformNotifier createPlatformNotifier() => impl.createPlatformNotifierImpl();
