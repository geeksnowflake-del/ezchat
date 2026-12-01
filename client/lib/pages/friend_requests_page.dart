import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/friend_models.dart';
import '../providers/app_provider.dart';

/// 好友请求与搜索添加好友页面：展示收到的好友申请（同意/拒绝）、发出的申请及账号搜索。
class FriendRequestsPage extends StatefulWidget {
  const FriendRequestsPage({super.key});

  @override
  State<FriendRequestsPage> createState() => _FriendRequestsPageState();
}

class _FriendRequestsPageState extends State<FriendRequestsPage> {
  final _searchCtrl = TextEditingController();
  List<UserSearchItem> _searchResults = [];
  bool _searching = false;

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _search() async {
    final kw = _searchCtrl.text.trim();
    if (kw.isEmpty) return;
    setState(() => _searching = true);
    try {
      final list = await context.read<AppProvider>().api.searchUsers(kw);
      if (mounted) setState(() => _searchResults = list);
    } catch (e) {
      _toast('搜索失败：$e');
    } finally {
      if (mounted) setState(() => _searching = false);
    }
  }

  Future<void> _sendRequest(UserSearchItem user) async {
    final msgCtrl = TextEditingController();
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('添加 ${user.nickname} 为好友'),
        content: TextField(
          controller: msgCtrl,
          decoration: const InputDecoration(
            labelText: '验证附言（选填）',
            hintText: '例如：你好，我是小明',
            border: OutlineInputBorder(),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('发送申请'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    try {
      final provider = context.read<AppProvider>();
      await provider.api.sendFriendRequest(
        targetUsername: user.username,
        message: msgCtrl.text.trim(),
      );
      await provider.refreshAll();
      await _search();
      _toast('好友申请已发送');
    } catch (e) {
      _toast('$e');
    }
  }

  Future<void> _handleRequest(int requestId, {required bool accept}) async {
    try {
      final provider = context.read<AppProvider>();
      if (accept) {
        await provider.api.acceptFriendRequest(requestId);
        _toast('已同意好友申请');
      } else {
        await provider.api.rejectFriendRequest(requestId);
        _toast('已拒绝该申请');
      }
      await provider.refreshAll();
    } catch (e) {
      _toast('操作失败：$e');
    }
  }

  void _toast(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    final reqs = provider.friendRequests;

    return RefreshIndicator(
      onRefresh: provider.refreshAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // 搜索添加好友区
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _searchCtrl,
                  onSubmitted: (_) => _search(),
                  decoration: const InputDecoration(
                    hintText: '输入对方账号搜索并添加好友',
                    prefixIcon: Icon(Icons.search),
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              FilledButton(
                onPressed: _searching ? null : _search,
                child: const Text('搜索'),
              ),
            ],
          ),
          if (_searchResults.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text('搜索结果', style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 6),
            ..._searchResults.map(
              (u) => Card(
                child: ListTile(
                  leading: CircleAvatar(child: Text(u.nickname.characters.first)),
                  title: Text(u.nickname),
                  subtitle: Text('@${u.username}'),
                  trailing: u.isFriend
                      ? const Text('已是好友', style: TextStyle(color: Colors.green))
                      : u.hasPendingOutgoing
                          ? const Text('等待验证', style: TextStyle(color: Colors.orange))
                          : u.hasPendingIncoming
                              ? const Text('对方已申请', style: TextStyle(color: Colors.blue))
                              : FilledButton.tonal(
                                  onPressed: () => _sendRequest(u),
                                  child: const Text('加好友'),
                                ),
                ),
              ),
            ),
          ],
          const SizedBox(height: 20),
          Text(
            '收到的好友请求 (${reqs.pendingIncomingCount} 待处理)',
            style: Theme.of(context).textTheme.titleSmall,
          ),
          const SizedBox(height: 8),
          if (reqs.incoming.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Text('暂无收到的好友请求', style: TextStyle(color: Colors.grey)),
              ),
            )
          else
            ...reqs.incoming.map(
              (r) => Card(
                child: ListTile(
                  leading: CircleAvatar(
                    child: Text(r.fromNickname.characters.first),
                  ),
                  title: Text('${r.fromNickname} (@${r.fromUsername})'),
                  subtitle: Text(
                    r.message.isNotEmpty ? '附言：${r.message}' : '请求添加你为好友',
                  ),
                  trailing: r.status == 'pending'
                      ? Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            TextButton(
                              onPressed: () =>
                                  _handleRequest(r.id, accept: false),
                              child: const Text('拒绝'),
                            ),
                            FilledButton(
                              onPressed: () =>
                                  _handleRequest(r.id, accept: true),
                              child: const Text('同意'),
                            ),
                          ],
                        )
                      : Text(
                          r.status == 'accepted' ? '已同意' : '已拒绝',
                          style: TextStyle(
                            color: r.status == 'accepted'
                                ? Colors.green
                                : Colors.grey,
                          ),
                        ),
                ),
              ),
            ),
          const SizedBox(height: 20),
          Text('我发出的申请', style: Theme.of(context).textTheme.titleSmall),
          const SizedBox(height: 8),
          if (reqs.outgoing.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Text('暂无发出的好友请求', style: TextStyle(color: Colors.grey)),
              ),
            )
          else
            ...reqs.outgoing.map(
              (r) => Card(
                child: ListTile(
                  title: Text('${r.toNickname} (@${r.toUsername})'),
                  subtitle: Text(
                    r.message.isNotEmpty ? '附言：${r.message}' : '好友申请',
                  ),
                  trailing: Text(
                    r.status == 'pending'
                        ? '等待处理'
                        : r.status == 'accepted'
                            ? '已通过'
                            : '已拒绝',
                    style: TextStyle(
                      color: r.status == 'accepted'
                          ? Colors.green
                          : r.status == 'pending'
                              ? Colors.orange
                              : Colors.grey,
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
