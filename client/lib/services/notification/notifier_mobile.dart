import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/services.dart';
import 'package:flutter_foreground_task/flutter_foreground_task.dart'
    hide NotificationVisibility;
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:permission_handler/permission_handler.dart';

import '../../models/message_models.dart';
import 'platform_notifier.dart';

/// 移动端 / 桌面端提醒实现：
/// - 重要消息（important）：安卓独立响铃通道（ezchat_important_v2），强制开启系统提示音与震动；
/// - 紧急消息（urgent）：双管齐下——同时发 Full-Screen Intent（管黑屏/锁屏）
///   与原生 WindowManager 全屏悬浮窗（管亮屏刷别的软件时硬盖全屏 + 持续响铃）；
/// - 仅在管理员开启通知判断（shouldRun=true）时才运行极简低功耗前台服务，否则彻底停止。
class MobilePlatformNotifier implements PlatformNotifier {
  // 升级通道 ID 为 v2，确保已装旧版的安卓机重新创建“默认开启提示音 + 震动”的新通道
  static const _importantChannelId = 'ezchat_important_v2';
  static const _urgentChannelId = 'ezchat_urgent_v2';
  static const _overlayChannel = MethodChannel('com.ezchat.ezchat_client/overlay');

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

    // 接收原生全屏悬浮窗点击“立即查看”的回调，自动跳进对应好友聊天页
    _overlayChannel.setMethodCallHandler((call) async {
      if (call.method == 'onOpenChat') {
        final args = call.arguments;
        if (args is Map && args['senderId'] is int) {
          final senderId = args['senderId'] as int;
          if (senderId > 0) {
            onNotificationTap(senderId);
          }
        }
      }
    });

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

    // 预先创建带默认提示音与震动的双通知通道，防止部分安卓机型首次静默建通道
    final androidPlugin = _notifications
        .resolvePlatformSpecificImplementation<
            AndroidFlutterLocalNotificationsPlugin>();
    if (androidPlugin != null) {
      await androidPlugin.createNotificationChannel(
        AndroidNotificationChannel(
          _importantChannelId,
          '重要消息通知（响铃）',
          description: '收到重要消息时播放系统提示音并震动弹出',
          importance: Importance.max,
          playSound: true,
          enableVibration: true,
          vibrationPattern: Int64List.fromList([0, 350, 200, 350]),
          audioAttributesUsage: AudioAttributesUsage.notification,
        ),
      );
      await androidPlugin.createNotificationChannel(
        AndroidNotificationChannel(
          _urgentChannelId,
          '紧急消息强提醒',
          description: '紧急消息触发全屏亮屏强提醒与响铃',
          importance: Importance.max,
          playSound: true,
          enableVibration: true,
          vibrationPattern: Int64List.fromList([0, 600, 300, 600]),
          audioAttributesUsage: AudioAttributesUsage.alarm,
        ),
      );
    }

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
  Future<bool> showAlert(AlertEvent alert) async {
    if (!_isAndroid) return false;

    final isUrgent = alert.isUrgent;
    final androidDetails = AndroidNotificationDetails(
      isUrgent ? _urgentChannelId : _importantChannelId,
      isUrgent ? '紧急消息强提醒' : '重要消息通知（响铃）',
      channelDescription: isUrgent
          ? '紧急消息触发全屏亮屏强提醒'
          : '重要消息播放系统提示音并弹窗通知',
      importance: Importance.max,
      priority: Priority.max,
      fullScreenIntent: isUrgent,
      category: isUrgent
          ? AndroidNotificationCategory.call
          : AndroidNotificationCategory.message,
      visibility: NotificationVisibility.public,
      playSound: true,
      enableVibration: true,
      vibrationPattern: isUrgent
          ? Int64List.fromList([0, 600, 300, 600])
          : Int64List.fromList([0, 350, 200, 350]),
      audioAttributesUsage: isUrgent
          ? AudioAttributesUsage.alarm
          : AudioAttributesUsage.notification,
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

    // 紧急消息额外调用原生 WindowManager 全屏悬浮窗：即使亮屏在别的 App 里也直接盖满屏幕！
    if (isUrgent) {
      try {
        final shown = await _overlayChannel.invokeMethod<bool>(
          'showUrgentOverlay',
          {
            'senderId': alert.senderId,
            'senderName': alert.senderName,
            'preview': alert.preview,
            'reason': alert.reason,
          },
        );
        return shown ?? false;
      } catch (_) {
        return false;
      }
    }
    return false;
  }

  @override
  Future<AndroidPermissionStatus> checkPermissions() async {
    if (!_isAndroid) return const AndroidPermissionStatus.unsupported();
    final notif = await Permission.notification.isGranted;
    final battery = await Permission.ignoreBatteryOptimizations.isGranted;
    var overlay = await Permission.systemAlertWindow.isGranted;
    var fullScreenIntent = true;

    try {
      overlay =
          (await _overlayChannel.invokeMethod<bool>('canDrawOverlays')) ?? overlay;
      fullScreenIntent =
          (await _overlayChannel.invokeMethod<bool>('canUseFullScreenIntent')) ??
              true;
    } catch (_) {}

    return AndroidPermissionStatus(
      supported: true,
      notificationGranted: notif,
      batteryOptimizationIgnored: battery,
      overlayGranted: overlay,
      fullScreenIntentGranted: fullScreenIntent,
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
      case 'full_screen_intent':
        try {
          await _overlayChannel.invokeMethod<bool>('openFullScreenIntentSettings');
        } catch (_) {
          await openAppSettings();
        }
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
