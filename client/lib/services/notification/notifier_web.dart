import '../../models/message_models.dart';
import 'platform_notifier.dart';

/// 网页端 / iPhone Safari 提醒实现：
/// - 绝不加载任何安卓保活或原生插件代码，0 冲突、0 额外耗电；
/// - 阶段五（M5）将在此文件补齐 Safari “添加到主屏幕”两步引导与免费 Web Push 订阅上报。
class WebPlatformNotifier implements PlatformNotifier {
  @override
  Future<void> initialize({
    required void Function(int senderId) onNotificationTap,
  }) async {}

  @override
  Future<void> syncBackgroundGuard({required bool shouldRun}) async {
    // 浏览器端无需后台常驻保活
  }

  @override
  Future<void> showAlert(AlertEvent alert) async {
    // M5 阶段接入浏览器 Notification / Service Worker Web Push
  }

  @override
  Future<AndroidPermissionStatus> checkPermissions() async =>
      const AndroidPermissionStatus.unsupported();

  @override
  Future<void> requestPermission(String permissionType) async {}
}

PlatformNotifier createPlatformNotifierImpl() => WebPlatformNotifier();
