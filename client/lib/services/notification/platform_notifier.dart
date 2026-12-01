import '../../models/message_models.dart';
import 'notifier_mobile.dart' if (dart.library.html) 'notifier_web.dart' as impl;

/// 安卓提醒所需的关键系统权限体检快照。
class AndroidPermissionStatus {
  final bool supported;
  final bool notificationGranted;
  final bool batteryOptimizationIgnored;
  final bool overlayGranted;

  const AndroidPermissionStatus({
    required this.supported,
    required this.notificationGranted,
    required this.batteryOptimizationIgnored,
    required this.overlayGranted,
  });

  const AndroidPermissionStatus.unsupported()
      : supported = false,
        notificationGranted = true,
        batteryOptimizationIgnored = true,
        overlayGranted = true;

  bool get allReady =>
      !supported ||
      (notificationGranted && batteryOptimizationIgnored && overlayGranted);
}

/// 跨平台提醒适配器统一接口：
/// - 安卓端（notifier_mobile.dart）负责低功耗前台保活、系统通知与全屏强提醒；
/// - 网页端/Safari（notifier_web.dart）绝不加载任何安卓保活代码，预留 M5 Safari Web Push。
abstract class PlatformNotifier {
  Future<void> initialize({
    required void Function(int senderId) onNotificationTap,
  });

  /// 按需启停后台守护：仅安卓端且管理员开启通知判断时启动，否则彻底停止做到 0 耗电。
  Future<void> syncBackgroundGuard({required bool shouldRun});

  /// 触发高优提醒（important 弹标准系统通知；urgent 弹全屏强提醒通知）。
  Future<void> showAlert(AlertEvent alert);

  /// 查询安卓端提醒权限状态（非安卓平台返回 unsupported）。
  Future<AndroidPermissionStatus> checkPermissions();

  /// 请求指定权限：notification / battery / overlay。
  Future<void> requestPermission(String permissionType);
}

PlatformNotifier createPlatformNotifier() => impl.createPlatformNotifierImpl();
