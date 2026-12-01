import 'package:dio/dio.dart';
import 'package:material_ui/material_ui.dart';

import '../services/app_updater.dart';

/// 安卓内置更新下载弹窗：比对版本、实时展示下载进度条并一键拉起覆盖安装。
class UpdateDialog extends StatefulWidget {
  const UpdateDialog({super.key});

  @override
  State<UpdateDialog> createState() => _UpdateDialogState();
}

class _UpdateDialogState extends State<UpdateDialog> {
  final _mirrorCtrl = TextEditingController();
  LocalAppVersion? _local;
  RemoteReleaseInfo? _remote;

  bool _checking = true;
  bool _downloading = false;
  int _receivedBytes = 0;
  int _totalBytes = 0;
  String? _downloadedPath;
  String? _statusMessage;
  String? _errorText;
  CancelToken? _cancelToken;

  @override
  void initState() {
    super.initState();
    _check();
  }

  @override
  void dispose() {
    _cancelToken?.cancel();
    _mirrorCtrl.dispose();
    super.dispose();
  }

  Future<void> _check() async {
    setState(() {
      _checking = true;
      _errorText = null;
      _statusMessage = null;
    });
    try {
      final local = await AppUpdater.getLocalVersion();
      final remote = await AppUpdater.checkLatestRelease(
        mirrorPrefix: _mirrorCtrl.text,
      );
      if (!mounted) return;
      setState(() {
        _local = local;
        _remote = remote;
        _checking = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _checking = false;
        _errorText = '检查更新失败（若国内直连 GitHub 较慢，可在下方填一个 GitHub 加速前缀后点重试）：\n$e';
      });
    }
  }

  Future<void> _startDownload() async {
    final apkUrl = _remote?.apkUrl ?? AppUpdater.defaultApkUrl;
    _cancelToken = CancelToken();
    setState(() {
      _downloading = true;
      _receivedBytes = 0;
      _totalBytes = 0;
      _errorText = null;
      _statusMessage = '正在连接下载服务器...';
    });

    try {
      final path = await AppUpdater.downloadApk(
        apkUrl: apkUrl,
        mirrorPrefix: _mirrorCtrl.text,
        cancelToken: _cancelToken,
        onProgress: (received, total) {
          if (!mounted) return;
          setState(() {
            _receivedBytes = received;
            _totalBytes = total;
            _statusMessage = total > 0
                ? '正在下载：${_fmtMb(received)} / ${_fmtMb(total)} (${(received * 100 / total).toStringAsFixed(0)}%)'
                : '正在下载：${_fmtMb(received)}';
          });
        },
      );
      if (!mounted) return;
      setState(() {
        _downloading = false;
        _downloadedPath = path;
        _statusMessage = '下载完成，正在拉起系统安装器...';
      });
      await _triggerInstall();
    } on DioException catch (e) {
      if (!mounted) return;
      final cancelled = CancelToken.isCancel(e);
      setState(() {
        _downloading = false;
        _errorText = cancelled ? '已取消下载' : '下载中断：$e';
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _downloading = false;
        _errorText = '下载失败：$e';
      });
    }
  }

  Future<void> _triggerInstall() async {
    final path = _downloadedPath;
    if (path == null) return;
    final res = await AppUpdater.installApk(path);
    if (!mounted) return;
    if (res == 'need_permission') {
      setState(() {
        _statusMessage = '已为你打开系统设置，请开启「允许安装未知应用」后返回再点下方【立即安装】！';
      });
    } else if (res == 'ok') {
      setState(() {
        _statusMessage = '已拉起安卓系统更新界面，请点击“更新”完成覆盖安装';
      });
    } else {
      setState(() {
        _errorText = '安装包读取失败，请重新下载';
      });
    }
  }

  String _fmtMb(int bytes) => '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';

  @override
  Widget build(BuildContext context) {
    final hasNewer = _local != null &&
        _remote != null &&
        _remote!.buildNumber > _local!.buildNumber;
    final progress = (_totalBytes > 0)
        ? (_receivedBytes / _totalBytes).clamp(0.0, 1.0)
        : null;

    return AlertDialog(
      title: const Text('应用更新（内置下载器）'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (_local != null)
              Text(
                '当前本机版本：v${_local!.versionName} (build ${_local!.buildNumber})',
                style: const TextStyle(fontSize: 13, color: Colors.black54),
              ),
            const SizedBox(height: 8),
            if (_checking)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 16),
                child: Row(
                  children: [
                    SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    ),
                    SizedBox(width: 12),
                    Text('正在检查 GitHub 最新发行版...'),
                  ],
                ),
              )
            else if (_remote != null) ...[
              Text(
                hasNewer
                    ? '发现新版本：v${_remote!.versionName} (build ${_remote!.buildNumber})'
                    : '当前已是最新版：v${_remote!.versionName} (build ${_remote!.buildNumber})',
                style: TextStyle(
                  fontWeight: FontWeight.bold,
                  color: hasNewer ? Colors.blue.shade700 : Colors.green.shade700,
                ),
              ),
              const SizedBox(height: 6),
              Text(_remote!.notes, style: const TextStyle(fontSize: 13)),
            ],
            if (_downloading) ...[
              const SizedBox(height: 14),
              LinearProgressIndicator(value: progress),
            ],
            if (_statusMessage != null) ...[
              const SizedBox(height: 10),
              Text(
                _statusMessage!,
                style: TextStyle(fontSize: 13, color: Colors.blue.shade800),
              ),
            ],
            if (_errorText != null) ...[
              const SizedBox(height: 10),
              Text(
                _errorText!,
                style: const TextStyle(fontSize: 13, color: Colors.red),
              ),
            ],
            const SizedBox(height: 14),
            TextField(
              controller: _mirrorCtrl,
              enabled: !_downloading,
              decoration: const InputDecoration(
                labelText: '可选：GitHub 下载加速前缀（直连顺畅请留空）',
                hintText: '例如：https://gh-proxy.com/',
                border: OutlineInputBorder(),
                isDense: true,
              ),
            ),
          ],
        ),
      ),
      actions: [
        if (_downloading)
          TextButton(
            onPressed: () => _cancelToken?.cancel(),
            child: const Text('取消下载', style: TextStyle(color: Colors.red)),
          )
        else ...[
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('关闭'),
          ),
          TextButton(
            onPressed: _checking ? null : _check,
            child: const Text('重新检查'),
          ),
          if (_downloadedPath != null)
            FilledButton(
              onPressed: _triggerInstall,
              child: const Text('立即安装'),
            )
          else
            FilledButton(
              onPressed: _checking ? null : _startDownload,
              child: Text(hasNewer ? '下载并更新' : '下载最新版本'),
            ),
        ],
      ],
    );
  }
}
