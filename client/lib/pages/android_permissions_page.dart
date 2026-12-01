import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/message_models.dart';
import '../providers/app_provider.dart';
import '../services/notification/platform_notifier.dart';

/// 安卓通知与后台守护权限一键体检引导页（文案通俗易懂，不向普通用户暴露 AI 概念）。
class AndroidPermissionsPage extends StatefulWidget {
  const AndroidPermissionsPage({super.key});

  @override
  State<AndroidPermissionsPage> createState() => _AndroidPermissionsPageState();
}

class _AndroidPermissionsPageState extends State<AndroidPermissionsPage>
    with WidgetsBindingObserver {
  AndroidPermissionStatus _status = const AndroidPermissionStatus.unsupported();
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _refresh();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // 用户在系统设置里授完权按返回键回到 App 时，自动刷新绿色勾选状态
    if (state == AppLifecycleState.resumed) {
      _refresh();
    }
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    final status = await context.read<AppProvider>().notifier.checkPermissions();
    if (mounted) {
      setState(() {
        _status = status;
        _loading = false;
      });
    }
  }

  Future<void> _request(String type) async {
    await context.read<AppProvider>().notifier.requestPermission(type);
    await _refresh();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('通知与提醒权限体检')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                const Text(
                  '为确保无论手机亮屏还是锁屏都不错过重要和紧急消息，请开启以下权限（平时采用低功耗长心跳守护，省电不打扰）：',
                  style: TextStyle(color: Colors.black54, fontSize: 14),
                ),
                const SizedBox(height: 16),
                _PermissionTile(
                  title: '1. 允许发送消息通知',
                  subtitle: '收到重要消息时在通知栏和锁屏响铃弹出',
                  granted: _status.notificationGranted,
                  onTap: () => _request('notification'),
                ),
                _PermissionTile(
                  title: '2. 忽略电池优化（允许后台守护）',
                  subtitle: '防止手机锁屏后把连接强行清理掉，错过紧急消息',
                  granted: _status.batteryOptimizationIgnored,
                  onTap: () => _request('battery'),
                ),
                _PermissionTile(
                  title: '3. 悬浮窗权限（亮屏强提醒）',
                  subtitle: '刷别的软件时收到紧急消息，直接弹出全屏悬浮窗 + 响铃',
                  granted: _status.overlayGranted,
                  onTap: () => _request('overlay'),
                ),
                _PermissionTile(
                  title: '4. 锁屏全屏通知权限（Android 14+）',
                  subtitle: '手机黑屏/锁屏放兜里时，遇到紧急消息直接亮屏提醒',
                  granted: _status.fullScreenIntentGranted,
                  onTap: () => _request('full_screen_intent'),
                ),
                const SizedBox(height: 12),
                FilledButton.tonalIcon(
                  onPressed: () async {
                    await context.read<AppProvider>().notifier.showAlert(
                          const AlertEvent(
                            senderId: 0,
                            senderName: '重要消息测试',
                            level: 'important',
                            originalLevel: 'important',
                            reason: '测试重要通知响铃与震动',
                            preview: '如果你听到了提示音并看到顶部弹窗，说明重要通知响铃已生效！',
                            messageId: 99998,
                          ),
                        );
                  },
                  icon: const Icon(Icons.volume_up_outlined),
                  label: const Text('一键测试重要通知声音'),
                ),
                const SizedBox(height: 8),
                FilledButton.icon(
                  onPressed: () async {
                    final ok = await context.read<AppProvider>().notifier.showAlert(
                          const AlertEvent(
                            senderId: 0,
                            senderName: '提醒效果测试',
                            level: 'urgent',
                            originalLevel: 'urgent',
                            reason: '这是本地模拟测试，点“我知道了”即可关闭',
                            preview: '如果你看到了这个红色全屏界面并听见响铃，说明原生全屏悬浮窗已完美生效！',
                            messageId: 99999,
                          ),
                        );
                    if (!ok && context.mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content: Text('请先开启上面的「第 3 项：悬浮窗权限」后再测试全屏悬浮窗'),
                        ),
                      );
                    }
                  },
                  icon: const Icon(Icons.notifications_active_outlined),
                  label: const Text('一键测试原生全屏悬浮窗效果'),
                ),
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  onPressed: () => _request('app_settings'),
                  icon: const Icon(Icons.settings_applications_outlined),
                  label: const Text('打开系统应用详情（设置自启动 / 后台管理）'),
                ),
                const SizedBox(height: 8),
                TextButton.icon(
                  onPressed: _refresh,
                  icon: const Icon(Icons.refresh),
                  label: const Text('重新检测权限状态'),
                ),
              ],
            ),
    );
  }
}

class _PermissionTile extends StatelessWidget {
  final String title;
  final String subtitle;
  final bool granted;
  final VoidCallback onTap;

  const _PermissionTile({
    required this.title,
    required this.subtitle,
    required this.granted,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: ListTile(
        leading: Icon(
          granted ? Icons.check_circle : Icons.error_outline,
          color: granted ? Colors.green : Colors.orange,
          size: 30,
        ),
        title: Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
        subtitle: Text(subtitle),
        trailing: granted
            ? const Text('已开启', style: TextStyle(color: Colors.green))
            : FilledButton.tonal(onPressed: onTap, child: const Text('去开启')),
      ),
    );
  }
}
