import 'dart:io';

import 'package:flutter_foreground_task/flutter_foreground_task.dart'
    hide NotificationVisibility;
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:permission_handler/permission_handler.dart';

import '../../models/message_models.dart';
import 'platform_notifier.dart';

/// 移动端 / 桌面端提醒实现：
/// - 在安卓设备上配置“重要消息”与“紧急全屏强提醒（Full-Screen Intent）”双通道；
/// - 仅在管理员开启通知判断（shouldRun=true）时才运行极简低功耗前台服务，否则彻底停止。
class MobilePlatformNotifier implements PlatformNotifier {
  static const _importantChannelId = 'ezchat_important_channel';
  static const _urgentChannelId = 'ezchat_urgent_channel';

  final FlutterLocalNotificationsPlugin _notifications =
      FlutterLocalNotificationsPlugin();
  bool _initialized = false;

  bool get _isAndroid => Platform.isAndroid;

  @override
  Future<void> initialize({
    required void Function(int senderId) onNotificationTap,
  }) async {
    if (_initialized) return;
    _initialized = true;

    if (!_isAndroid) return;

    const androidInit = AndroidInitializationSettings('@mipmap/ic_launcher');
    const settings = InitializationSettings(android: androidInit);
    await _notifications.initialize(
      settings: settings,
      onDidReceiveNotificationResponse: (resp) {
        final senderId = int.tryParse(resp.payload ?? '');
        if (senderId != null && senderId > 0) {
          onNotificationTap(senderId);
        }
      },
    );

    // 初始化极简静音保活通知栏配置（安卓系统要求前台服务必须挂一条安静提示）
    FlutterForegroundTask.init(
      androidNotificationOptions: AndroidNotificationOptions(
        channelId: 'ezchat_keepalive_channel',
        channelName: '消息后台守护',
        channelDescription: '低功耗维持即时消息连接，防止错过重要与紧急通知',
        channelImportance: NotificationChannelImportance.LOW,
        priority: NotificationPriority.LOW,
      ),
      iosNotificationOptions: const IOSNotificationOptions(
        showNotification: false,
        playSound: false,
      ),
      foregroundTaskOptions: ForegroundTaskOptions(
        eventAction: ForegroundTaskEventAction.nothing(),
        autoRunOnBoot: false,
        allowWakeLock: false,
        allowWifiLock: false,
      ),
    );
  }

  @override
  Future<void> syncBackgroundGuard({required bool shouldRun}) async {
    if (!_isAndroid) return;
    try {
      final running = await FlutterForegroundTask.isRunningService;
      if (shouldRun && !running) {
        await FlutterForegroundTask.startService(
          serviceId: 202601,
          notificationTitle: 'EzChat 消息守护中',
          notificationText: '低功耗监听重要与紧急消息',
        );
      } else if (!shouldRun && running) {
        await FlutterForegroundTask.stopService();
      }
    } catch (_) {
      // 用户未授权通知权限时优雅降级，绝不闪退
    }
  }

  @override
  Future<void> showAlert(AlertEvent alert) async {
    if (!_isAndroid) return;

    final isUrgent = alert.isUrgent;
    final androidDetails = AndroidNotificationDetails(
      isUrgent ? _urgentChannelId : _importantChannelId,
      isUrgent ? '紧急消息强提醒' : '重要消息通知',
      channelDescription: isUrgent
          ? '紧急消息触发全屏亮屏强提醒'
          : '重要消息标准响铃弹窗通知',
      importance: isUrgent ? Importance.max : Importance.high,
      priority: isUrgent ? Priority.max : Priority.high,
      fullScreenIntent: isUrgent,
      category: isUrgent
          ? AndroidNotificationCategory.call
          : AndroidNotificationCategory.message,
      visibility: NotificationVisibility.public,
      playSound: true,
      enableVibration: true,
    );

    await _notifications.show(
      id: alert.messageId > 0
          ? alert.messageId % 100000
          : DateTime.now().millisecondsSinceEpoch % 100000,
      title: isUrgent
          ? '【紧急提醒】${alert.senderName}'
          : '【重要消息】${alert.senderName}',
      body: alert.preview.isNotEmpty ? alert.preview : alert.reason,
      notificationDetails: NotificationDetails(android: androidDetails),
      payload: alert.senderId.toString(),
    );
  }

  @override
  Future<AndroidPermissionStatus> checkPermissions() async {
    if (!_isAndroid) return const AndroidPermissionStatus.unsupported();
    final notif = await Permission.notification.isGranted;
    final battery = await Permission.ignoreBatteryOptimizations.isGranted;
    final overlay = await Permission.systemAlertWindow.isGranted;
    return AndroidPermissionStatus(
      supported: true,
      notificationGranted: notif,
      batteryOptimizationIgnored: battery,
      overlayGranted: overlay,
    );
  }

  @override
  Future<void> requestPermission(String permissionType) async {
    if (!_isAndroid) return;
    switch (permissionType) {
      case 'notification':
        await Permission.notification.request();
        break;
      case 'battery':
        await Permission.ignoreBatteryOptimizations.request();
        break;
      case 'overlay':
        await Permission.systemAlertWindow.request();
        break;
      default:
        await openAppSettings();
        break;
    }
  }

  @override
  WebPushUiState getWebPushState() => const WebPushUiState.notWeb();

  @override
  Future<WebPushCredentials> subscribeWebPush(String vapidPublicKey) async {
    throw UnsupportedError('移动端无需订阅浏览器 Web Push');
  }
}

PlatformNotifier createPlatformNotifierImpl() => MobilePlatformNotifier();
