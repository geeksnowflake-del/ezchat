import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../providers/app_provider.dart';
import '../services/notification/platform_notifier.dart';
import '../widgets/update_dialog.dart';
import 'android_permissions_page.dart';

/// 设置页：
/// - 严格遵守分层权限规则：
///   1) 通知判断开关仅管理员在 WebUI 控制，客户端绝不显示；
///   2) 未获管理员开启“AI 自动回复权限”的用户，本页面彻底隐藏任何 AI 字样与入口；
///   3) 已获授权用户才展示“AI 自动回复”本地开关与个人回复状态说明。
class SettingsPage extends StatefulWidget {
  const SettingsPage({super.key});

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  final _personaCtrl = TextEditingController();
  String _syncedPersona = '';

  @override
  void dispose() {
    _personaCtrl.dispose();
    super.dispose();
  }

  void _toast(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> _editNickname() async {
    final provider = context.read<AppProvider>();
    final ctrl = TextEditingController(text: provider.currentUser?.nickname ?? '');
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('修改昵称'),
        content: TextField(
          controller: ctrl,
          decoration: const InputDecoration(
            labelText: '新昵称',
            border: OutlineInputBorder(),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('取消')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('保存')),
        ],
      ),
    );
    if (ok != true || ctrl.text.trim().isEmpty) return;
    try {
      await provider.updateNickname(ctrl.text.trim());
      _toast('昵称已更新');
    } catch (e) {
      _toast('$e');
    }
  }

  Future<void> _changePassword() async {
    final oldCtrl = TextEditingController();
    final newCtrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('修改登录密码'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: oldCtrl,
              obscureText: true,
              decoration: const InputDecoration(
                labelText: '当前密码',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: newCtrl,
              obscureText: true,
              decoration: const InputDecoration(
                labelText: '新密码（至少 6 位）',
                border: OutlineInputBorder(),
              ),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('取消')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('确认修改')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    try {
      await context.read<AppProvider>().changePassword(oldCtrl.text, newCtrl.text);
      _toast('密码已修改，其他设备已自动下线');
    } catch (e) {
      _toast('$e');
    }
  }

  Future<void> _showDevices() async {
    final provider = context.read<AppProvider>();
    try {
      final devices = await provider.api.listDevices();
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('已登录设备'),
          content: SizedBox(
            width: 340,
            child: ListView.separated(
              shrinkWrap: true,
              itemCount: devices.length,
              separatorBuilder: (_, _) => const Divider(height: 1),
              itemBuilder: (_, i) {
                final d = devices[i];
                return ListTile(
                  dense: true,
                  title: Text('${d.deviceName}${d.isCurrent ? "（当前设备）" : ""}'),
                  subtitle: Text('平台：${d.platform}'),
                );
              },
            ),
          ),
          actions: [
            TextButton(
              onPressed: () async {
                Navigator.pop(ctx);
                await provider.logoutOtherDevices();
                _toast('已退出其他所有设备');
              },
              child: const Text('退出其他设备', style: TextStyle(color: Colors.red)),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('关闭'),
            ),
          ],
        ),
      );
    } catch (e) {
      _toast('$e');
    }
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    final user = provider.currentUser;
    final status = provider.aiStatus;

    if (_syncedPersona != status.autoReplyPersona) {
      _syncedPersona = status.autoReplyPersona;
      _personaCtrl.text = status.autoReplyPersona;
    }

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Column(
            children: [
              ListTile(
                leading: CircleAvatar(
                  child: Text((user?.nickname ?? 'U').characters.first),
                ),
                title: Text(user?.nickname ?? ''),
                subtitle: Text('@${user?.username ?? ''} · ${provider.serverUrl}'),
                trailing: IconButton(
                  icon: const Icon(Icons.edit_outlined),
                  onPressed: _editNickname,
                ),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.lock_outline),
                title: const Text('修改登录密码'),
                trailing: const Icon(Icons.chevron_right),
                onTap: _changePassword,
              ),
              ListTile(
                leading: const Icon(Icons.devices_outlined),
                title: const Text('登录设备管理'),
                subtitle: const Text('查看已登录设备或一键退出其他设备'),
                trailing: const Icon(Icons.chevron_right),
                onTap: _showDevices,
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),

        // 常规提醒设置（对所有用户可见，绝不提及 AI 概念）
        Card(
          child: Column(
            children: [
              if (!kIsWeb)
                SwitchListTile(
                  secondary: const Icon(Icons.notifications_active_outlined),
                  title: const Text('允许紧急消息全屏强提醒'),
                  subtitle: const Text('关闭后，紧急消息将仅以普通通知栏提醒'),
                  value: status.fullscreenEnabled,
                  onChanged: (val) async {
                    try {
                      await provider.updatePreferences(fullscreenEnabled: val);
                    } catch (e) {
                      _toast('$e');
                    }
                  },
                ),
              if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) ...[
                const Divider(height: 1),
                ListTile(
                  leading: const Icon(Icons.health_and_safety_outlined),
                  title: const Text('通知与提醒权限体检'),
                  subtitle: const Text('一键开启通知、防杀后台与全屏提醒权限'),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => const AndroidPermissionsPage(),
                    ),
                  ),
                ),
                const Divider(height: 1),
                ListTile(
                  leading: const Icon(Icons.system_update_outlined),
                  title: const Text('检查应用更新'),
                  subtitle: const Text('内置下载器直接拉取最新正式签名 APK 覆盖升级'),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => showDialog<void>(
                    context: context,
                    barrierDismissible: false,
                    builder: (_) => const UpdateDialog(),
                  ),
                ),
              ],
              if (kIsWeb)
                _SafariWebPushGuide(
                  webState: provider.notifier.getWebPushState(),
                  onSubscribe: () async {
                    try {
                      await provider.enableWebPushNotifications();
                      _toast('离线锁屏通知已同步开启（0 后台耗电）');
                    } catch (e) {
                      _toast('$e');
                    }
                  },
                  onTestPush: () async {
                    _toast('已触发测试：请立刻按电源键锁屏，3 秒后弹出测试通知！');
                    try {
                      final msg = await provider.sendTestWebPush(delaySeconds: 3);
                      _toast(msg);
                    } catch (e) {
                      _toast('测试推送失败：$e');
                    }
                  },
                ),
            ],
          ),
        ),

        // 严格条件渲染：仅管理员开启 AI 自动回复权限的用户才可见此卡片
        if (status.showAiAutoReplyUi) ...[
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  SwitchListTile(
                    secondary: const Icon(Icons.auto_awesome_outlined),
                    title: const Text('AI 自动回复'),
                    subtitle: const Text('离线收到不重要消息时，结合上下文礼貌自动代回'),
                    value: status.autoReplyEnabled,
                    onChanged: (val) async {
                      try {
                        await provider.updatePreferences(autoReplyEnabled: val);
                        _toast(val ? '已开启 AI 自动回复' : '已关闭 AI 自动回复');
                      } catch (e) {
                        _toast('$e');
                      }
                    },
                  ),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        TextField(
                          controller: _personaCtrl,
                          maxLines: 2,
                          decoration: const InputDecoration(
                            labelText: '当前状态 / 自动回复说明（选填）',
                            hintText: '例如：正在开会，预计下午4点结束，请替我礼貌简短回复',
                            border: OutlineInputBorder(),
                          ),
                        ),
                        const SizedBox(height: 8),
                        Align(
                          alignment: Alignment.centerRight,
                          child: FilledButton.tonal(
                            onPressed: () async {
                              try {
                                await provider.updatePreferences(
                                  autoReplyPersona: _personaCtrl.text.trim(),
                                );
                                _toast('回复说明已保存');
                              } catch (e) {
                                _toast('$e');
                              }
                            },
                            child: const Text('保存状态说明'),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],

        const SizedBox(height: 20),
        OutlinedButton.icon(
          onPressed: provider.logout,
          icon: const Icon(Icons.logout, color: Colors.red),
          label: const Text('退出登录', style: TextStyle(color: Colors.red)),
          style: OutlinedButton.styleFrom(
            side: const BorderSide(color: Colors.redAccent),
            padding: const EdgeInsets.symmetric(vertical: 14),
          ),
        ),
      ],
    );
  }
}

/// 网页端 / iPhone Safari 离线锁屏通知两步引导组件（完全不提及 AI，0 后台耗电）。
class _SafariWebPushGuide extends StatelessWidget {
  final WebPushUiState webState;
  final Future<void> Function() onSubscribe;
  final Future<void> Function() onTestPush;

  const _SafariWebPushGuide({
    required this.webState,
    required this.onSubscribe,
    required this.onTestPush,
  });

  @override
  Widget build(BuildContext context) {
    if (!webState.isSecureContext) {
      return const ListTile(
        leading: Icon(Icons.lock_outline, color: Colors.orange),
        title: Text('需要 HTTPS 才能开启锁屏通知'),
        subtitle: Text('请使用带 SSL 证书的 https:// 地址访问本页面'),
      );
    }

    if (webState.needsAddToHomeScreen) {
      return const Padding(
        padding: EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.ios_share, color: Color(0xFF2563EB)),
                SizedBox(width: 8),
                Text(
                  '开启 iPhone 离线锁屏通知（第 1/2 步）',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                ),
              ],
            ),
            SizedBox(height: 8),
            Text(
              '1. 点击 Safari 底部中间的「分享按钮」\n'
              '2. 向下滑选择「添加到主屏幕」\n'
              '3. 返回桌面，点击新出现的 EzChat 图标重新打开即可开启通知',
              style: TextStyle(fontSize: 13, height: 1.5, color: Colors.black87),
            ),
          ],
        ),
      );
    }

    if (webState.isSubscribedReady) {
      return Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Row(
              children: [
                Icon(Icons.notifications_active, color: Colors.green),
                SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '已开启离线锁屏消息通知',
                        style: TextStyle(fontWeight: FontWeight.w600, fontSize: 15),
                      ),
                      Text(
                        '关闭网页也能收到重要消息推送，0 后台耗电',
                        style: TextStyle(fontSize: 12, color: Colors.black54),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: onSubscribe,
                    child: const Text('重新同步订阅'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: FilledButton.tonal(
                    onPressed: onTestPush,
                    child: const Text('3秒后测试锁屏通知'),
                  ),
                ),
              ],
            ),
          ],
        ),
      );
    }

    return Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            '开启离线锁屏消息通知（最后一步）',
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
          ),
          const SizedBox(height: 6),
          const Text(
            '开启后，即使关闭本页面，收到重要或紧急消息也会直接弹出到手机锁屏（0 后台耗电）。',
            style: TextStyle(fontSize: 13, color: Colors.black54),
          ),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: webState.supported ? onSubscribe : null,
            icon: const Icon(Icons.notifications_outlined),
            label: Text(
              webState.supported ? '点击允许锁屏消息通知' : '当前浏览器不支持网页推送',
            ),
          ),
        ],
      ),
    );
  }
}
